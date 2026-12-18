import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .database import connect_database

router = APIRouter(tags=["accounts"])

_PHONE_FORMAT = re.compile(r"^\+[1-9]\d{7,14}$")
_STRIP_PHONE_CHARS = re.compile(r"[\s().-]")
_DEV_OTP_HASH_KEY = secrets.token_bytes(32)
_OTP_LIFETIME_MINUTES = 5
_MAX_OTP_ATTEMPTS = 5
_SESSION_LIFETIME_DAYS = 30
UserRole = Literal["CUSTOMER", "PHARMACIST", "STAFF", "ADMIN"]
LanguageCode = Literal["EN", "HI"]


class OtpRequest(BaseModel):
    mobile: str = Field(min_length=8, max_length=24)


class OtpRequestResult(BaseModel):
    challenge_id: str
    expires_at: datetime
    debug_otp: str
    message: str


class OtpVerification(BaseModel):
    challenge_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    mobile: str = Field(min_length=8, max_length=24)
    code: str = Field(pattern=r"^\d{6}$")


class UserRead(BaseModel):
    id: str
    mobile: str
    name: str | None
    email: str | None
    role: UserRole
    language: LanguageCode
    large_text: bool
    dark_mode: bool


class AuthSessionResult(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserRead


class UserProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    language: LanguageCode = "EN"
    large_text: bool = False
    dark_mode: bool = False


def _require_local_otp_mode() -> None:
    app_environment = os.getenv("APP_ENV", "production").strip().lower()
    otp_mode = os.getenv("PHARMACY_OTP_MODE", "local").strip().lower()
    if app_environment not in {"development", "test"} or otp_mode != "local":
        raise HTTPException(
            status_code=503,
            detail="Local OTP is available only in development; configure an SMS provider.",
        )


def normalize_mobile(mobile: str) -> str:
    normalized = _STRIP_PHONE_CHARS.sub("", mobile)
    if re.fullmatch(r"\d{10}", normalized):
        normalized = f"+91{normalized}"
    if not _PHONE_FORMAT.fullmatch(normalized):
        raise HTTPException(
            status_code=422,
            detail="Enter an E.164 phone number or a 10-digit Indian mobile number.",
        )
    return normalized


def _otp_hash(challenge_id: str, mobile: str, code: str) -> str:
    configured_key = os.getenv("PHARMACY_OTP_HASH_SECRET")
    key = configured_key.encode("utf-8") if configured_key else _DEV_OTP_HASH_KEY
    payload = f"{challenge_id}:{mobile}:{code}".encode("utf-8")
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _user_read(row: dict[str, object]) -> UserRead:
    return UserRead(
        id=row["id"],
        mobile=row["mobile"],
        name=row["name"],
        email=row["email"],
        role=row["role"],
        language=row["language"],
        large_text=row["large_text"],
        dark_mode=row["dark_mode"],
    )


@router.post("/api/auth/request-otp", response_model=OtpRequestResult)
def request_otp(payload: OtpRequest) -> OtpRequestResult:
    _require_local_otp_mode()
    mobile = normalize_mobile(payload.mobile)
    challenge_id = uuid4().hex
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = _otp_hash(challenge_id, mobile, code)

    with connect_database() as connection:
        rate = connection.execute(
            """
            SELECT
                count(*) FILTER (
                    WHERE created_at >= now() - interval '1 hour'
                ) AS recent_count,
                max(created_at) AS latest_request
            FROM otp_challenges
            WHERE mobile = %s
            """,
            (mobile,),
        ).fetchone()
        if rate["recent_count"] >= 5:
            raise HTTPException(
                status_code=429,
                detail="Too many OTP requests. Try again later.",
            )
        if rate["latest_request"] is not None:
            cooldown = connection.execute(
                """
                SELECT %s::timestamptz > now() - interval '30 seconds'
                    AS active
                """,
                (rate["latest_request"],),
            ).fetchone()["active"]
            if cooldown:
                raise HTTPException(
                    status_code=429,
                    detail="Please wait before requesting another OTP.",
                )

        connection.execute(
            """
            UPDATE otp_challenges
            SET consumed_at = now()
            WHERE mobile = %s AND consumed_at IS NULL
            """,
            (mobile,),
        )
        challenge = connection.execute(
            """
            INSERT INTO otp_challenges (id, mobile, code_hash, expires_at)
            VALUES (%s, %s, %s, now() + (%s * interval '1 minute'))
            RETURNING expires_at
            """,
            (challenge_id, mobile, code_hash, _OTP_LIFETIME_MINUTES),
        ).fetchone()

    return OtpRequestResult(
        challenge_id=challenge_id,
        expires_at=challenge["expires_at"],
        debug_otp=code,
        message="Development OTP created. No SMS was sent.",
    )


@router.post("/api/auth/verify-otp", response_model=AuthSessionResult)
def verify_otp(payload: OtpVerification) -> AuthSessionResult:
    _require_local_otp_mode()
    mobile = normalize_mobile(payload.mobile)
    failure: tuple[int, str] | None = None
    supplied_hash = _otp_hash(payload.challenge_id, mobile, payload.code)

    with connect_database() as connection:
        challenge = connection.execute(
            """
            SELECT id, code_hash, expires_at, consumed_at, attempts
            FROM otp_challenges
            WHERE id = %s AND mobile = %s
            FOR UPDATE
            """,
            (payload.challenge_id, mobile),
        ).fetchone()

        if challenge is None or challenge["consumed_at"] is not None:
            failure = (400, "OTP is invalid or expired.")
        elif challenge["expires_at"] <= datetime.now(timezone.utc):
            connection.execute(
                "UPDATE otp_challenges SET consumed_at = now() WHERE id = %s",
                (payload.challenge_id,),
            )
            failure = (400, "OTP is invalid or expired.")
        elif challenge["attempts"] >= _MAX_OTP_ATTEMPTS:
            failure = (429, "OTP attempts exceeded. Request a new OTP.")
        elif not hmac.compare_digest(challenge["code_hash"], supplied_hash):
            attempts = challenge["attempts"] + 1
            connection.execute(
                "UPDATE otp_challenges SET attempts = %s WHERE id = %s",
                (attempts, payload.challenge_id),
            )
            if attempts >= _MAX_OTP_ATTEMPTS:
                failure = (429, "OTP attempts exceeded. Request a new OTP.")
            else:
                failure = (400, "OTP is invalid or expired.")
        else:
            connection.execute(
                "UPDATE otp_challenges SET consumed_at = now() WHERE id = %s",
                (payload.challenge_id,),
            )
            user = connection.execute(
                """
                INSERT INTO users (id, mobile)
                VALUES (%s, %s)
                ON CONFLICT (mobile) DO UPDATE SET mobile = EXCLUDED.mobile
                RETURNING id, mobile, name, email, role, language,
                          large_text, dark_mode, is_active
                """,
                (uuid4().hex, mobile),
            ).fetchone()
            if not user["is_active"]:
                failure = (403, "This account is inactive.")
            else:
                raw_token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
                session = connection.execute(
                    """
                    INSERT INTO auth_sessions (id, user_id, token_hash, expires_at)
                    VALUES (%s, %s, %s, now() + (%s * interval '1 day'))
                    RETURNING expires_at
                    """,
                    (
                        uuid4().hex,
                        user["id"],
                        token_hash,
                        _SESSION_LIFETIME_DAYS,
                    ),
                ).fetchone()
                return AuthSessionResult(
                    access_token=raw_token,
                    expires_at=session["expires_at"],
                    user=_user_read(user),
                )

    if failure is not None:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    raise HTTPException(status_code=500, detail="Unable to verify OTP.")


def get_current_user(
    authorization: str | None = Header(default=None),
) -> UserRead:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    raw_token = authorization[7:].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    with connect_database() as connection:
        row = connection.execute(
            """
            SELECT u.id, u.mobile, u.name, u.email, u.role, u.language,
                   u.large_text, u.dark_mode
            FROM auth_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = %s
              AND s.revoked_at IS NULL
              AND s.expires_at > now()
              AND u.is_active = TRUE
            """,
            (token_hash,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Session is invalid or expired.")
    return _user_read(row)


def require_roles(*roles: UserRole):
    allowed_roles = set(roles)

    def role_dependency(user: UserRead = Depends(get_current_user)) -> UserRead:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions.")
        return user

    return role_dependency


@router.get("/api/me", response_model=UserRead)
def get_profile(user: UserRead = Depends(get_current_user)) -> UserRead:
    return user


@router.patch("/api/me", response_model=UserRead)
def update_profile(
    payload: UserProfileUpdate,
    user: UserRead = Depends(get_current_user),
) -> UserRead:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one profile field.")
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip() or None
    if "email" in changes and changes["email"] is not None:
        changes["email"] = changes["email"].strip() or None

    assignments = ", ".join(f"{field} = %s" for field in changes)
    values = [*changes.values(), user.id]
    with connect_database() as connection:
        row = connection.execute(
            f"""
            UPDATE users
            SET {assignments}, updated_at = now()
            WHERE id = %s AND is_active = TRUE
            RETURNING id, mobile, name, email, role, language,
                      large_text, dark_mode
            """,
            values,
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Session is invalid or expired.")
    return _user_read(row)


@router.post("/api/auth/logout", status_code=204)
def logout(
    authorization: str | None = Header(default=None),
    user: UserRead = Depends(get_current_user),
) -> None:
    raw_token = authorization[7:].strip() if authorization else ""
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    with connect_database() as connection:
        connection.execute(
            """
            UPDATE auth_sessions
            SET revoked_at = now()
            WHERE user_id = %s AND token_hash = %s AND revoked_at IS NULL
            """,
            (user.id, token_hash),
        )

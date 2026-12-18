import hashlib
import hmac
import json
import os
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .auth import UserRead, get_current_user, require_roles
from .database import connect_database

router = APIRouter(tags=["payments"])
webhook_router = APIRouter(prefix="/api/payments/razorpay", tags=["payments"])
_RAZORPAY_API = "https://api.razorpay.com/v1"
PaymentStatus = Literal[
    "CREATED",
    "PENDING",
    "PAID",
    "FAILED",
    "CANCELLED",
    "REFUNDED",
    "PARTIALLY_REFUNDED",
]
RefundStatus = Literal["PENDING", "PROCESSED", "FAILED"]


class PaymentRead(BaseModel):
    id: str
    order_id: str
    provider: Literal["RAZORPAY"]
    provider_payment_link_id: str
    provider_payment_id: str | None
    checkout_url: str
    amount_paise: int
    currency_code: str
    status: PaymentStatus
    created_at: datetime
    updated_at: datetime


class RefundRead(BaseModel):
    id: str
    provider_refund_id: str | None
    amount_paise: int
    status: RefundStatus
    reason: str | None
    created_at: datetime
    updated_at: datetime


class PaymentDetailsRead(BaseModel):
    payment: PaymentRead | None
    refunds: list[RefundRead]


class RefundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    reason: str | None = Field(default=None, max_length=300)


def _razorpay_credentials() -> tuple[str, str]:
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise HTTPException(
            status_code=503,
            detail="Razorpay is not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
        )
    return key_id, key_secret


def _provider_request(
    method: Literal["POST"],
    path: str,
    payload: dict[str, object],
) -> dict[str, object]:
    key_id, key_secret = _razorpay_credentials()
    try:
        with httpx.Client(
            base_url=_RAZORPAY_API,
            auth=(key_id, key_secret),
            timeout=15,
        ) as client:
            response = client.request(method, path, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Razorpay rejected the request (HTTP {error.response.status_code}).",
        ) from error
    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail="Razorpay could not be reached. Please retry.",
        ) from error
    try:
        result = response.json()
    except ValueError as error:
        raise HTTPException(
            status_code=502,
            detail="Razorpay returned an invalid response.",
        ) from error
    if not isinstance(result, dict):
        raise HTTPException(
            status_code=502,
            detail="Razorpay returned an invalid response.",
        )
    return result


def _payment_read(row: dict[str, object]) -> PaymentRead:
    return PaymentRead.model_validate(row)


def _refund_read(row: dict[str, object]) -> RefundRead:
    return RefundRead.model_validate(row)


@router.post(
    "/api/orders/{order_id}/payments",
    response_model=PaymentRead,
)
def create_payment_link(
    order_id: str,
    user: UserRead = Depends(get_current_user),
) -> PaymentRead:
    with connect_database() as connection:
        order = connection.execute(
            """
            SELECT o.*, u.name, u.mobile, u.email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE o.id = %s AND o.user_id = %s
            FOR UPDATE OF o
            """,
            (order_id, user.id),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        if order["status"] != "REVIEWED" or not order["payment_ready"]:
            raise HTTPException(
                status_code=409,
                detail="Payment is available only after pharmacy-confirmed pricing and availability.",
            )
        existing = connection.execute(
            """
            SELECT id, order_id, provider, provider_payment_link_id,
                   provider_payment_id, checkout_url, amount_paise,
                   currency_code, status, created_at, updated_at
            FROM payments
            WHERE order_id = %s
              AND status IN ('CREATED', 'PENDING', 'PAID')
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (order_id,),
        ).fetchone()
        if existing is not None:
            return _payment_read(existing)
        refunded = connection.execute(
            """
            SELECT 1
            FROM payments
            WHERE order_id = %s AND status IN ('PARTIALLY_REFUNDED', 'REFUNDED')
            LIMIT 1
            """,
            (order_id,),
        ).fetchone()
        if refunded is not None:
            raise HTTPException(
                status_code=409,
                detail="A refunded order cannot be charged again through this request.",
            )
        if order["final_total"] is None:
            raise HTTPException(status_code=409, detail="Final price is not available.")

        amount_paise_decimal = (Decimal(order["final_total"]) * 100).quantize(Decimal("1"))
        amount_paise = int(amount_paise_decimal)
        if amount_paise <= 0:
            raise HTTPException(status_code=409, detail="Payment amount must be positive.")
        payment_record_id = uuid4().hex
        reference_id = f"cw_{order_id[:24]}_{payment_record_id[:8]}"
        provider_result = _provider_request(
            "POST",
            "/payment_links",
            {
                "amount": amount_paise,
                "currency": order["currency_code"],
                "reference_id": reference_id,
                "description": f"Carewell order {order_id[:8]}",
                "customer": {
                    "name": order["name"] or "",
                    "email": order["email"] or "",
                    "contact": order["mobile"],
                },
                "notes": {
                    "carewell_order_id": order_id,
                    "carewell_payment_id": payment_record_id,
                },
                "reminder_enable": True,
            },
        )
        provider_link_id = provider_result.get("id")
        checkout_url = provider_result.get("short_url")
        if not isinstance(provider_link_id, str) or not isinstance(checkout_url, str):
            raise HTTPException(
                status_code=502,
                detail="Razorpay did not return a payment link.",
            )
        status: PaymentStatus = "PENDING"
        row = connection.execute(
            """
            INSERT INTO payments (
                id, order_id, provider, provider_payment_link_id, checkout_url,
                amount_paise, currency_code, status
            )
            VALUES (%s, %s, 'RAZORPAY', %s, %s, %s, %s, %s)
            RETURNING id, order_id, provider, provider_payment_link_id,
                      provider_payment_id, checkout_url, amount_paise,
                      currency_code, status, created_at, updated_at
            """,
            (
                payment_record_id,
                order_id,
                provider_link_id,
                checkout_url,
                amount_paise,
                order["currency_code"],
                status,
            ),
        ).fetchone()
        return _payment_read(row)


@router.get(
    "/api/orders/{order_id}/payments",
    response_model=PaymentDetailsRead,
)
def get_payment_details(
    order_id: str,
    user: UserRead = Depends(get_current_user),
) -> PaymentDetailsRead:
    with connect_database() as connection:
        order = connection.execute(
            "SELECT id FROM orders WHERE id = %s AND user_id = %s",
            (order_id, user.id),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        payment = connection.execute(
            """
            SELECT id, order_id, provider, provider_payment_link_id,
                   provider_payment_id, checkout_url, amount_paise,
                   currency_code, status, created_at, updated_at
            FROM payments
            WHERE order_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (order_id,),
        ).fetchone()
        refunds = connection.execute(
            """
            SELECT r.id, r.provider_refund_id, r.amount_paise, r.status,
                   r.reason, r.created_at, r.updated_at
            FROM refunds r
            JOIN payments p ON p.id = r.payment_id
            WHERE p.order_id = %s
            ORDER BY r.created_at DESC
            """,
            (order_id,),
        ).fetchall()
    return PaymentDetailsRead(
        payment=_payment_read(payment) if payment is not None else None,
        refunds=[_refund_read(row) for row in refunds],
    )


@router.post(
    "/api/orders/{order_id}/refunds",
    response_model=RefundRead,
    status_code=201,
)
def create_refund(
    order_id: str,
    payload: RefundCreate,
    user: UserRead = Depends(require_roles("PHARMACIST", "STAFF", "ADMIN")),
) -> RefundRead:
    with connect_database() as connection:
        payment = connection.execute(
            """
            SELECT p.*
            FROM payments p
            JOIN orders o ON o.id = p.order_id
            WHERE p.order_id = %s AND o.id = %s
              AND p.status IN ('PAID', 'PARTIALLY_REFUNDED')
            ORDER BY p.created_at DESC
            LIMIT 1
            FOR UPDATE OF p
            """,
            (order_id, order_id),
        ).fetchone()
        if payment is None or payment["provider_payment_id"] is None:
            raise HTTPException(
                status_code=409,
                detail="A successful provider payment is required before refunding.",
            )
        refund_totals = connection.execute(
            """
            SELECT
                coalesce(sum(amount_paise) FILTER (WHERE status != 'FAILED'), 0)
                    AS reserved_amount,
                coalesce(sum(amount_paise) FILTER (WHERE status = 'PROCESSED'), 0)
                    AS refunded_amount
            FROM refunds
            WHERE payment_id = %s
            """,
            (payment["id"],),
        ).fetchone()
        if connection.execute(
            """
            SELECT 1 FROM refunds
            WHERE payment_id = %s AND status = 'PENDING'
            LIMIT 1
            """,
            (payment["id"],),
        ).fetchone():
            raise HTTPException(
                status_code=409,
                detail="Wait for the current refund to finish before requesting another.",
            )

        if payload.amount is None:
            amount_paise = payment["amount_paise"] - int(refund_totals["reserved_amount"])
        else:
            amount_paise = int(
                (payload.amount * 100).quantize(Decimal("1"))
            )
        if (
            amount_paise <= 0
            or amount_paise + int(refund_totals["reserved_amount"]) > payment["amount_paise"]
        ):
            raise HTTPException(status_code=422, detail="Refund amount exceeds the refundable balance.")

        result = _provider_request(
            "POST",
            f"/payments/{payment['provider_payment_id']}/refund",
            {"amount": amount_paise},
        )
        provider_refund_id = result.get("id")
        if not isinstance(provider_refund_id, str):
            raise HTTPException(
                status_code=502,
                detail="Razorpay did not return a refund reference.",
            )
        provider_status = result.get("status")
        status: RefundStatus = (
            "PROCESSED"
            if provider_status == "processed"
            else "FAILED"
            if provider_status == "failed"
            else "PENDING"
        )
        refund = connection.execute(
            """
            INSERT INTO refunds (
                id, payment_id, provider_refund_id, amount_paise,
                status, reason, created_by
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, provider_refund_id, amount_paise, status,
                      reason, created_at, updated_at
            """,
            (
                uuid4().hex,
                payment["id"],
                provider_refund_id,
                amount_paise,
                status,
                payload.reason,
                user.id,
            ),
        ).fetchone()
        if status == "PROCESSED":
            resulting_status = (
                "REFUNDED"
                if int(refund_totals["refunded_amount"]) + amount_paise
                >= payment["amount_paise"]
                else "PARTIALLY_REFUNDED"
            )
            connection.execute(
                """
                UPDATE payments SET status = %s, updated_at = now() WHERE id = %s
                """,
                (resulting_status, payment["id"]),
            )
        return _refund_read(refund)


@webhook_router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
) -> dict[str, str]:
    webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook is not configured.")
    if not signature or not event_id:
        raise HTTPException(status_code=400, detail="Missing Razorpay webhook signature or event id.")
    body = await request.body()
    expected_signature = hmac.new(
        webhook_secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook signature.")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=400, detail="Invalid webhook JSON.") from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook object.")
    event_type = payload.get("event")
    if not isinstance(event_type, str):
        raise HTTPException(status_code=400, detail="Razorpay webhook event is missing.")
    event_payload = payload.get("payload")
    if not isinstance(event_payload, dict):
        raise HTTPException(status_code=400, detail="Razorpay webhook payload is missing.")

    entity: dict[str, object] = {}
    if event_type in {
        "payment_link.paid",
        "payment_link.partially_paid",
        "payment_link.cancelled",
        "payment_link.expired",
    }:
        link_payload = event_payload.get("payment_link")
        if isinstance(link_payload, dict) and isinstance(link_payload.get("entity"), dict):
            entity = link_payload["entity"]
    elif event_type == "payment.failed":
        payment_payload = event_payload.get("payment")
        if isinstance(payment_payload, dict) and isinstance(payment_payload.get("entity"), dict):
            entity = payment_payload["entity"]
    elif event_type in {"refund.processed", "refund.failed"}:
        refund_payload = event_payload.get("refund")
        if isinstance(refund_payload, dict) and isinstance(refund_payload.get("entity"), dict):
            entity = refund_payload["entity"]

    with connect_database() as connection:
        inserted = connection.execute(
            """
            INSERT INTO payment_webhook_events (provider_event_id, event_type)
            VALUES (%s, %s)
            ON CONFLICT (provider_event_id) DO NOTHING
            RETURNING provider_event_id
            """,
            (event_id, event_type),
        ).fetchone()
        if inserted is None:
            return {"status": "duplicate"}

        if event_type in {
            "payment_link.paid",
            "payment_link.partially_paid",
            "payment_link.cancelled",
            "payment_link.expired",
        }:
            link_id = entity.get("id")
            if isinstance(link_id, str):
                payment = connection.execute(
                    "SELECT id, amount_paise FROM payments WHERE provider_payment_link_id = %s FOR UPDATE",
                    (link_id,),
                ).fetchone()
                if payment is not None:
                    amount_paid_value = entity.get("amount_paid")
                    amount_paid = (
                        amount_paid_value if isinstance(amount_paid_value, int) else 0
                    )
                    if event_type in {"payment_link.cancelled", "payment_link.expired"}:
                        status = "CANCELLED"
                    elif event_type == "payment_link.paid" and amount_paid >= payment["amount_paise"]:
                        status = "PAID"
                    else:
                        status = "PENDING"
                    payment_entity = (
                        event_payload.get("payment", {})
                    )
                    payment_entity = (
                        payment_entity.get("entity", {})
                        if isinstance(payment_entity, dict)
                        else {}
                    )
                    provider_payment_id = (
                        payment_entity.get("id")
                        if isinstance(payment_entity, dict)
                        else None
                    )
                    connection.execute(
                        """
                        UPDATE payments
                        SET status = %s,
                            provider_payment_id = coalesce(%s, provider_payment_id),
                            updated_at = now()
                        WHERE id = %s
                        """,
                        (
                            status,
                            provider_payment_id if isinstance(provider_payment_id, str) else None,
                            payment["id"],
                        ),
                    )
        elif event_type == "payment.failed":
            link_id = entity.get("payment_link_id")
            provider_payment_id = entity.get("id")
            if isinstance(link_id, str):
                connection.execute(
                    """
                    UPDATE payments
                    SET status = 'FAILED',
                        provider_payment_id = coalesce(%s, provider_payment_id),
                        updated_at = now()
                    WHERE provider_payment_link_id = %s
                    """,
                    (
                        provider_payment_id if isinstance(provider_payment_id, str) else None,
                        link_id,
                    ),
                )
        elif event_type in {"refund.processed", "refund.failed"}:
            provider_refund_id = entity.get("id")
            if isinstance(provider_refund_id, str):
                status = "PROCESSED" if event_type == "refund.processed" else "FAILED"
                refund = connection.execute(
                    """
                    UPDATE refunds
                    SET status = %s, updated_at = now()
                    WHERE provider_refund_id = %s
                    RETURNING payment_id
                    """,
                    (status, provider_refund_id),
                ).fetchone()
                if refund is not None:
                    payment = connection.execute(
                        "SELECT amount_paise FROM payments WHERE id = %s FOR UPDATE",
                        (refund["payment_id"],),
                    ).fetchone()
                    refunded = connection.execute(
                        """
                        SELECT coalesce(sum(amount_paise), 0) AS amount
                        FROM refunds
                        WHERE payment_id = %s AND status = 'PROCESSED'
                        """,
                        (refund["payment_id"],),
                    ).fetchone()["amount"]
                    payment_status = (
                        "REFUNDED"
                        if int(refunded) >= payment["amount_paise"]
                        else "PARTIALLY_REFUNDED"
                        if int(refunded) > 0
                        else "PAID"
                    )
                    connection.execute(
                        "UPDATE payments SET status = %s, updated_at = now() WHERE id = %s",
                        (payment_status, refund["payment_id"]),
                    )
    return {"status": "processed"}

import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from app.database import connect_database, initialize_database
from app.main import app


class AuthApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = f"test_auth_{uuid4().hex}"
        self.environment = patch.dict(
            os.environ,
            {
                "PHARMACY_DB_SCHEMA": self.schema,
                "APP_ENV": "test",
                "PHARMACY_OTP_MODE": "local",
            },
        )
        self.environment.start()
        initialize_database()
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()

    def tearDown(self) -> None:
        self.client_context.__exit__(None, None, None)
        with connect_database(schema="public") as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema))
            )
        self.environment.stop()

    def request_otp(self, mobile: str = "9876543210") -> dict[str, object]:
        response = self.client.post("/api/auth/request-otp", json={"mobile": mobile})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def verify_otp(self, challenge: dict[str, object], mobile: str = "9876543210"):
        return self.client.post(
            "/api/auth/verify-otp",
            json={
                "challenge_id": challenge["challenge_id"],
                "mobile": mobile,
                "code": challenge["debug_otp"],
            },
        )

    def test_local_otp_sign_in_profile_and_logout(self) -> None:
        challenge = self.request_otp()
        self.assertRegex(challenge["debug_otp"], r"^\d{6}$")
        with connect_database() as connection:
            row = connection.execute(
                "SELECT mobile FROM otp_challenges WHERE id = %s",
                (challenge["challenge_id"],),
            ).fetchone()
        self.assertEqual(row["mobile"], "+919876543210")

        response = self.verify_otp(challenge)
        self.assertEqual(response.status_code, 200, response.text)
        session = response.json()
        self.assertEqual(session["user"]["role"], "CUSTOMER")
        self.assertEqual(session["user"]["mobile"], "+919876543210")
        headers = {"Authorization": f"Bearer {session['access_token']}"}

        profile = self.client.get("/api/me", headers=headers)
        self.assertEqual(profile.status_code, 200)
        self.assertIsNone(profile.json()["name"])

        updated = self.client.patch(
            "/api/me",
            headers=headers,
            json={"name": "  Carewell Customer  ", "language": "HI"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["name"], "Carewell Customer")
        self.assertEqual(updated.json()["language"], "HI")

        escalation = self.client.patch(
            "/api/me",
            headers=headers,
            json={"role": "ADMIN"},
        )
        self.assertEqual(escalation.status_code, 422)

        logout = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(logout.status_code, 204)
        self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 401)

    def test_invalid_otp_attempts_are_limited_and_committed(self) -> None:
        challenge = self.request_otp()
        wrong_code = "000000" if challenge["debug_otp"] != "000000" else "000001"
        for attempt in range(5):
            response = self.client.post(
                "/api/auth/verify-otp",
                json={
                    "challenge_id": challenge["challenge_id"],
                    "mobile": "9876543210",
                    "code": wrong_code,
                },
            )
            self.assertEqual(response.status_code, 429 if attempt == 4 else 400)

        correct_code = self.verify_otp(challenge)
        self.assertEqual(correct_code.status_code, 429)

    def test_local_otp_is_disabled_outside_development(self) -> None:
        challenge = self.request_otp()
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            response = self.verify_otp(challenge)
        self.assertEqual(response.status_code, 503)

    def test_profile_update_cors_preflight_allows_bearer_auth(self) -> None:
        origin = "http://127.0.0.1:8081"
        response = self.client.options(
            "/api/me",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], origin)
        self.assertIn(
            "authorization",
            response.headers["access-control-allow-headers"].lower(),
        )

import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from app.database import connect_database, initialize_database
from app.main import app
from app.medicine_import import import_medicine_rows


def sample_medicine() -> dict[str, str | int | None]:
    return {
        "medicine_id": 941,
        "disease_name": "Iron Supplement/Anaemia (273)",
        "disease_url": "https://example.test/iron",
        "med_name": "Orofer S Injection 2.5ml",
        "med_url": "https://example.test/medicine/1",
        "price": "MRP ₹160.72  Save 12 %",
        "prescription_required": "Rx required",
        "drug_varient": "*1 Injection",
        "drug_manufacturer": "* Mkt: Emcure Pharmaceuticals Ltd",
        "drug_manufacturer_origin": "* Country of Origin: India",
        "drug_content": "Iron supplement for iron deficiency anaemia",
        "generic_name": "Generic Name Elemental Iron 20 mg",
        "img_urls": "https://example.test/image/1.jpg",
    }


def sample_medicines() -> list[dict[str, str | int | None]]:
    first = sample_medicine()
    second = {
        **first,
        "med_name": "Orofer XT Tablet",
        "med_url": "https://example.test/medicine/2",
        "price": None,
        "prescription_required": None,
        "drug_varient": "15 Tablet(s) in a Strip",
        "drug_content": None,
        "generic_name": "Ferrous Ascorbate 100 mg",
        "img_urls": None,
    }
    return [first, second]


class CartApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = f"test_cart_{uuid4().hex}"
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
        import_medicine_rows(sample_medicines())

    def tearDown(self) -> None:
        self.client_context.__exit__(None, None, None)
        with connect_database(schema="public") as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema))
            )
        self.environment.stop()

    def sign_in(self, mobile: str = "9876543210") -> dict[str, str]:
        challenge_response = self.client.post(
            "/api/auth/request-otp",
            json={"mobile": mobile},
        )
        self.assertEqual(challenge_response.status_code, 200, challenge_response.text)
        challenge = challenge_response.json()
        session_response = self.client.post(
            "/api/auth/verify-otp",
            json={
                "challenge_id": challenge["challenge_id"],
                "mobile": mobile,
                "code": challenge["debug_otp"],
            },
        )
        self.assertEqual(session_response.status_code, 200, session_response.text)
        return {
            "Authorization": f"Bearer {session_response.json()['access_token']}",
            "merge_id": challenge["challenge_id"],
        }

    def test_cart_requires_authentication_and_isolated_between_users(self) -> None:
        self.assertEqual(self.client.get("/api/cart").status_code, 401)

        first_user = self.sign_in()
        first_cart = self.client.get("/api/cart", headers=first_user)
        self.assertEqual(first_cart.status_code, 200)
        self.assertEqual(first_cart.json(), {"items": []})

        added = self.client.post(
            "/api/cart/items/1/change",
            headers=first_user,
            json={"change": 1},
        )
        self.assertEqual(added.status_code, 200, added.text)
        self.assertEqual(added.json()["items"][0]["quantity"], 1)

        second_user = self.sign_in("9123456789")
        second_cart = self.client.get("/api/cart", headers=second_user)
        self.assertEqual(second_cart.status_code, 200)
        self.assertEqual(second_cart.json(), {"items": []})

    def test_merge_adds_matching_quantities_and_is_idempotent(self) -> None:
        headers = self.sign_in()
        merge_id = headers.pop("merge_id")

        first_merge = self.client.post(
            "/api/cart/merge",
            headers=headers,
            json={
                "merge_id": merge_id,
                "items": [{"medicine_id": 1, "quantity": 2}],
            },
        )
        self.assertEqual(first_merge.status_code, 200, first_merge.text)
        self.assertEqual(first_merge.json()["items"][0]["quantity"], 2)

        another_merge_id = uuid4().hex
        second_merge = self.client.post(
            "/api/cart/merge",
            headers=headers,
            json={
                "merge_id": another_merge_id,
                "items": [
                    {"medicine_id": 1, "quantity": 3},
                    {"medicine_id": 2, "quantity": 1},
                ],
            },
        )
        self.assertEqual(second_merge.status_code, 200, second_merge.text)
        self.assertEqual(
            {
                item["medicine_id"]: item["quantity"]
                for item in second_merge.json()["items"]
            },
            {1: 5, 2: 1},
        )

        retry = self.client.post(
            "/api/cart/merge",
            headers=headers,
            json={
                "merge_id": another_merge_id,
                "items": [{"medicine_id": 1, "quantity": 3}],
            },
        )
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(
            {
                item["medicine_id"]: item["quantity"]
                for item in retry.json()["items"]
            },
            {1: 5, 2: 1},
        )

    def test_item_changes_remove_at_zero_and_reject_unknown_medicines(self) -> None:
        headers = self.sign_in()
        added = self.client.post(
            "/api/cart/items/1/change",
            headers=headers,
            json={"change": 1},
        )
        self.assertEqual(added.status_code, 200)

        removed = self.client.post(
            "/api/cart/items/1/change",
            headers=headers,
            json={"change": -1},
        )
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(removed.json(), {"items": []})

        missing = self.client.post(
            "/api/cart/items/999/change",
            headers=headers,
            json={"change": 1},
        )
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self.client.get("/api/cart", headers=headers).json(), {"items": []})

    def test_merge_validates_all_medicines_before_writing(self) -> None:
        headers = self.sign_in()
        response = self.client.post(
            "/api/cart/merge",
            headers=headers,
            json={
                "merge_id": uuid4().hex,
                "items": [
                    {"medicine_id": 1, "quantity": 2},
                    {"medicine_id": 999, "quantity": 1},
                ],
            },
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get("/api/cart", headers=headers).json(), {"items": []})


if __name__ == "__main__":
    unittest.main()

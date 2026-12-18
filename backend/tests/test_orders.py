import hashlib
import hmac
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from app.database import connect_database, initialize_database
from app.main import app
from app.medicine_import import SOURCE_COLUMNS, import_medicine_rows


def sample_order_medicines() -> list[dict[str, str | int | None]]:
    first = dict.fromkeys(SOURCE_COLUMNS)
    first.update(
        {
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
    )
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


class OrderApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = f"test_orders_{uuid4().hex}"
        self.environment = patch.dict(
            os.environ,
            {
                "PHARMACY_DB_SCHEMA": self.schema,
                "APP_ENV": "test",
                "PHARMACY_OTP_MODE": "local",
                "RAZORPAY_KEY_ID": "",
                "RAZORPAY_KEY_SECRET": "",
                "RAZORPAY_WEBHOOK_SECRET": "",
            },
        )
        self.environment.start()
        initialize_database()
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()
        import_medicine_rows(sample_order_medicines())
        with connect_database() as connection:
            connection.execute(
                """
                INSERT INTO serviceable_pincodes (pincode, is_active)
                VALUES ('100001', TRUE)
                """
            )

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
        }

    def add_to_cart(
        self,
        headers: dict[str, str],
        medicine_id: int = 1,
        quantity: int = 1,
    ) -> None:
        for _ in range(quantity):
            response = self.client.post(
                f"/api/cart/items/{medicine_id}/change",
                headers=headers,
                json={"change": 1},
            )
            self.assertEqual(response.status_code, 200, response.text)

    def create_address(
        self,
        headers: dict[str, str],
        pincode: str = "100001",
    ):
        address = self.client.post(
            "/api/addresses",
            headers=headers,
            json={
                "label": "Home",
                "recipient_name": "Test Customer",
                "contact_mobile": "+919000000000",
                "address_line1": "1 Test Street",
                "address_line2": None,
                "locality": "Test Area",
                "city": "Test City",
                "state": "Test State",
                "pincode": pincode,
            },
        )
        self.assertEqual(address.status_code, 201, address.text)
        return address.json()

    def submit_order(
        self,
        headers: dict[str, str],
        pincode: str = "100001",
    ):
        address = self.create_address(headers, pincode)
        return self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "fulfillment_type": "DELIVERY",
                "address_id": address["id"],
            },
        )

    def test_order_endpoints_require_authentication(self) -> None:
        self.assertEqual(
            self.client.post(
                "/api/orders",
                json={"fulfillment_type": "DELIVERY", "address_id": "missing"},
            ).status_code,
            401,
        )
        self.assertEqual(self.client.get("/api/orders").status_code, 401)
        self.assertEqual(self.client.get("/api/orders/review-queue").status_code, 401)

    def test_create_order_snapshots_cart_and_clears_it(self) -> None:
        headers = self.sign_in()
        self.add_to_cart(headers, quantity=2)

        created = self.submit_order(headers)

        self.assertEqual(created.status_code, 201, created.text)
        order = created.json()
        self.assertEqual(order["status"], "PENDING_REVIEW")
        self.assertEqual(order["estimated_subtotal"], "321.44")
        self.assertTrue(order["prices_are_estimates"])
        self.assertFalse(order["availability_confirmed"])
        self.assertTrue(order["requires_pharmacist_review"])
        self.assertEqual(order["items"][0]["product_name"], "Orofer S Injection 2.5ml")
        self.assertEqual(order["fulfillment_type"], "DELIVERY")
        self.assertEqual(order["delivery_address"]["pincode"], "100001")
        self.assertEqual(order["items"][0]["quantity"], 2)
        self.assertEqual(order["items"][0]["reference_unit_price"], "160.72")
        self.assertEqual(len(order["status_history"]), 1)
        self.assertEqual(order["status_history"][0]["status"], "PENDING_REVIEW")
        self.assertEqual(
            self.client.get("/api/cart", headers=headers).json(),
            {"items": []},
        )

        with connect_database() as connection:
            connection.execute(
                """
                UPDATE medicines SET med_name = 'Updated catalog name', price = 'MRP 1.00'
                WHERE medicine_id = 1
                """
            )
        details = self.client.get(f"/api/orders/{order['id']}", headers=headers)
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()["items"][0]["product_name"], "Orofer S Injection 2.5ml")
        self.assertEqual(details.json()["items"][0]["reference_unit_price"], "160.72")

        history = self.client.get("/api/orders", headers=headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual([item["id"] for item in history.json()], [order["id"]])

    def test_empty_basket_cannot_create_an_order(self) -> None:
        headers = self.sign_in()

        response = self.submit_order(headers)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get("/api/orders", headers=headers).json(), [])

    def test_order_history_is_private_and_staff_status_updates_are_audited(self) -> None:
        customer_headers = self.sign_in()
        self.add_to_cart(customer_headers)
        order = self.submit_order(customer_headers).json()
        other_customer_headers = self.sign_in("9123456789")

        self.assertEqual(
            self.client.get(f"/api/orders/{order['id']}", headers=other_customer_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/orders", headers=other_customer_headers).json(),
            [],
        )
        self.assertEqual(
            self.client.patch(
                f"/api/orders/{order['id']}/status",
                headers=customer_headers,
                json={"status": "REVIEWED"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/orders/review-queue", headers=customer_headers).status_code,
            403,
        )

        with connect_database() as connection:
            connection.execute(
                "UPDATE users SET role = 'STAFF' WHERE mobile = %s",
                ("+919876543210",),
            )
        staff_headers = customer_headers
        review_queue = self.client.get("/api/orders/review-queue", headers=staff_headers)
        self.assertEqual(review_queue.status_code, 200, review_queue.text)
        self.assertEqual([item["id"] for item in review_queue.json()], [order["id"]])
        reviewed = self.client.patch(
            f"/api/orders/{order['id']}/status",
            headers=staff_headers,
            json={"status": "REVIEWED", "message": "Price and stock checked."},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()["status"], "REVIEWED")
        self.assertEqual(len(reviewed.json()["status_history"]), 2)
        self.assertEqual(
            reviewed.json()["status_history"][-1]["message"],
            "Price and stock checked.",
        )
        self.assertEqual(
            self.client.patch(
                f"/api/orders/{order['id']}/status",
                headers=staff_headers,
                json={"status": "REJECTED"},
            ).status_code,
            409,
        )

    def test_missing_reference_price_keeps_total_unknown_and_requires_review(self) -> None:
        headers = self.sign_in()
        self.add_to_cart(headers, medicine_id=2)

        created = self.submit_order(headers)

        self.assertEqual(created.status_code, 201, created.text)
        order = created.json()
        self.assertIsNone(order["estimated_subtotal"])
        self.assertTrue(order["requires_pharmacist_review"])
        self.assertEqual(order["items"][0]["regulatory_status"], "Unknown")
        self.assertIsNone(order["items"][0]["reference_unit_price"])

    def test_delivery_is_blocked_until_staff_enables_pincode(self) -> None:
        customer_headers = self.sign_in()
        self.add_to_cart(customer_headers)
        address = self.create_address(customer_headers, "200001")
        unavailable = self.client.get(
            "/api/serviceability/200001",
            headers=customer_headers,
        )
        self.assertEqual(unavailable.status_code, 200)
        self.assertFalse(unavailable.json()["serviceable"])
        rejected = self.client.post(
            "/api/orders",
            headers=customer_headers,
            json={"fulfillment_type": "DELIVERY", "address_id": address["id"]},
        )
        self.assertEqual(rejected.status_code, 422)

        staff_headers = self.sign_in("9111111111")
        with connect_database() as connection:
            connection.execute(
                "UPDATE users SET role = 'STAFF' WHERE mobile = %s",
                ("+919111111111",),
            )
        enabled = self.client.put(
            "/api/serviceability/pincodes",
            headers=staff_headers,
            json={"pincode": "200001", "is_active": True},
        )
        self.assertEqual(enabled.status_code, 200, enabled.text)
        self.assertTrue(enabled.json()["serviceable"])
        accepted = self.client.post(
            "/api/orders",
            headers=customer_headers,
            json={"fulfillment_type": "DELIVERY", "address_id": address["id"]},
        )
        self.assertEqual(accepted.status_code, 201, accepted.text)

    def test_pickup_slot_has_no_per_slot_order_cap(self) -> None:
        staff_headers = self.sign_in("9111111111")
        with connect_database() as connection:
            connection.execute(
                "UPDATE users SET role = 'STAFF' WHERE mobile = %s",
                ("+919111111111",),
            )
        starts_at = datetime.now(timezone.utc) + timedelta(days=2)
        slot = self.client.post(
            "/api/pickup-slots",
            headers=staff_headers,
            json={
                "starts_at": starts_at.isoformat(),
                "ends_at": (starts_at + timedelta(minutes=30)).isoformat(),
            },
        )
        self.assertEqual(slot.status_code, 201, slot.text)

        order_ids = []
        for mobile in ("9876543210", "9123456789"):
            customer_headers = self.sign_in(mobile)
            self.add_to_cart(customer_headers)
            order = self.client.post(
                "/api/orders",
                headers=customer_headers,
                json={
                    "fulfillment_type": "PICKUP",
                    "pickup_slot_id": slot.json()["id"],
                },
            )
            self.assertEqual(order.status_code, 201, order.text)
            order_ids.append(order.json()["id"])
        self.assertEqual(len(order_ids), 2)

    def test_razorpay_payment_refund_webhook_and_provisional_pdf(self) -> None:
        headers = self.sign_in()
        self.add_to_cart(headers)
        order = self.submit_order(headers).json()
        invoice = self.client.get(
            f"/api/orders/{order['id']}/invoice.pdf",
            headers=headers,
        )
        self.assertEqual(invoice.status_code, 200, invoice.text)
        self.assertEqual(invoice.headers["content-type"], "application/pdf")
        self.assertIn("attachment; filename=", invoice.headers["content-disposition"])
        self.assertTrue(invoice.content.startswith(b"%PDF"))
        with connect_database() as connection:
            snapshot = connection.execute(
                """
                SELECT i.prices_are_estimates, ii.composition, ii.batch_number,
                       ii.mfg_date, ii.expiry_date
                FROM invoices i
                JOIN invoice_items ii ON ii.invoice_id = i.id
                WHERE i.order_id = %s
                """,
                (order["id"],),
            ).fetchone()
        self.assertTrue(snapshot["prices_are_estimates"])
        self.assertEqual(snapshot["composition"], "Generic Name Elemental Iron 20 mg")
        self.assertIsNone(snapshot["batch_number"])
        self.assertIsNone(snapshot["mfg_date"])
        self.assertIsNone(snapshot["expiry_date"])

        self.assertEqual(
            self.client.post(
                f"/api/orders/{order['id']}/payments",
                headers=headers,
            ).status_code,
            409,
        )

        with connect_database() as connection:
            connection.execute(
                "UPDATE users SET role = 'PHARMACIST' WHERE mobile = %s",
                ("+919876543210",),
            )
        reviewed = self.client.patch(
            f"/api/orders/{order['id']}/status",
            headers=headers,
            json={"status": "REVIEWED"},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        item = reviewed.json()["items"][0]
        not_available = self.client.put(
            f"/api/orders/{order['id']}/pricing",
            headers=headers,
            json={
                "final_total": "170.00",
                "availability_confirmed": False,
                "items": [{"order_item_id": item["order_item_id"], "unit_price": "170.00"}],
            },
        )
        self.assertEqual(not_available.status_code, 422)
        priced = self.client.put(
            f"/api/orders/{order['id']}/pricing",
            headers=headers,
            json={
                "final_total": "170.00",
                "availability_confirmed": True,
                "items": [{"order_item_id": item["order_item_id"], "unit_price": "170.00"}],
            },
        )
        self.assertEqual(priced.status_code, 200, priced.text)
        self.assertTrue(priced.json()["payment_ready"])
        unconfigured = self.client.post(
            f"/api/orders/{order['id']}/payments",
            headers=headers,
        )
        self.assertEqual(unconfigured.status_code, 503)

        with patch.dict(
            os.environ,
            {
                "RAZORPAY_KEY_ID": "test-key",
                "RAZORPAY_KEY_SECRET": "test-secret",
                "RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret",
            },
        ), patch(
            "app.payments._provider_request",
            return_value={"id": "plink_test", "short_url": "https://pay.example.test/link"},
        ) as provider_request:
            created_payment = self.client.post(
                f"/api/orders/{order['id']}/payments",
                headers=headers,
            )
        self.assertEqual(created_payment.status_code, 200, created_payment.text)
        self.assertEqual(created_payment.json()["amount_paise"], 17000)
        provider_request.assert_called_once()

        def signed_webhook(event_id: str, payload: dict[str, object]):
            raw_body = json.dumps(payload).encode("utf-8")
            signature = hmac.new(
                b"test-webhook-secret",
                raw_body,
                hashlib.sha256,
            ).hexdigest()
            with patch.dict(
                os.environ,
                {"RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret"},
            ):
                return self.client.post(
                    "/api/payments/razorpay/webhook",
                    content=raw_body,
                    headers={
                        "X-Razorpay-Signature": signature,
                        "X-Razorpay-Event-Id": event_id,
                        "Content-Type": "application/json",
                    },
                )

        paid = signed_webhook(
            "evt_paid",
            {
                "event": "payment_link.paid",
                "payload": {
                    "payment_link": {
                        "entity": {"id": "plink_test", "amount_paid": 17000},
                    },
                    "payment": {"entity": {"id": "pay_test"}},
                },
            },
        )
        self.assertEqual(paid.status_code, 200, paid.text)
        details = self.client.get(
            f"/api/orders/{order['id']}/payments",
            headers=headers,
        )
        self.assertEqual(details.json()["payment"]["status"], "PAID")

        with patch.dict(
            os.environ,
            {
                "RAZORPAY_KEY_ID": "test-key",
                "RAZORPAY_KEY_SECRET": "test-secret",
                "RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret",
            },
        ), patch(
            "app.payments._provider_request",
            return_value={"id": "rfnd_test", "status": "pending"},
        ):
            refund = self.client.post(
                f"/api/orders/{order['id']}/refunds",
                headers=headers,
                json={},
            )
        self.assertEqual(refund.status_code, 201, refund.text)
        self.assertEqual(refund.json()["status"], "PENDING")
        processed = signed_webhook(
            "evt_refund",
            {
                "event": "refund.processed",
                "payload": {"refund": {"entity": {"id": "rfnd_test"}}},
            },
        )
        self.assertEqual(processed.status_code, 200, processed.text)
        details = self.client.get(
            f"/api/orders/{order['id']}/payments",
            headers=headers,
        )
        self.assertEqual(details.json()["payment"]["status"], "REFUNDED")


if __name__ == "__main__":
    unittest.main()

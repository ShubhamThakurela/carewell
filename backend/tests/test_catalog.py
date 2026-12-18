import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from app.database import connect_database, initialize_database
from app.main import app
from app.medicine_import import SOURCE_COLUMNS, import_medicine_rows


def sample_medicines() -> list[dict[str, str | int | None]]:
    return [
        {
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
        },
        {
            "medicine_id": 942,
            "disease_name": "Iron Supplement/Anaemia (273)",
            "disease_url": "https://example.test/iron",
            "med_name": "Orofer XT Tablet",
            "med_url": "https://example.test/medicine/2",
            "price": None,
            "prescription_required": None,
            "drug_varient": "15 Tablet(s) in a Strip",
            "drug_manufacturer": "* Mkt: Emcure Pharmaceuticals Ltd",
            "drug_manufacturer_origin": "* Country of Origin: India",
            "drug_content": None,
            "generic_name": "Ferrous Ascorbate 100 mg",
            "img_urls": None,
        },
    ]


class CatalogApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = f"test_catalog_{uuid4().hex}"
        self.environment = patch.dict(os.environ, {"PHARMACY_DB_SCHEMA": self.schema})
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

    def test_imported_categories_and_filtered_medicines_are_returned(self) -> None:
        categories = self.client.get("/api/departments")
        self.assertEqual(categories.status_code, 200)
        self.assertEqual(len(categories.json()), 1)

        department_id = categories.json()[0]["id"]
        response = self.client.get(
            "/api/products",
            params={"department": department_id, "regulatory_status": "Rx"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["medicine_id"] for item in response.json()], [1])

    def test_product_detail_maps_source_values_without_changing_database_rows(self) -> None:
        prescription_medicine = self.client.get("/api/products/1").json()
        unknown_status_medicine = self.client.get("/api/products/2").json()

        self.assertEqual(prescription_medicine["mrp"], 160.72)
        self.assertEqual(prescription_medicine["discount_percent"], 12)
        self.assertTrue(prescription_medicine["prescription_required"])
        self.assertEqual(prescription_medicine["manufacturer"], "* Mkt: Emcure Pharmaceuticals Ltd")
        self.assertEqual(len(prescription_medicine["image_urls"]), 1)
        self.assertIsNone(unknown_status_medicine["mrp"])
        self.assertIsNone(unknown_status_medicine["prescription_required"])
        self.assertEqual(unknown_status_medicine["regulatory_status"], "Unknown")
        self.assertIsNone(unknown_status_medicine["available_stock"])

        with connect_database() as connection:
            row = connection.execute(
                """
                SELECT price, prescription_required, drug_manufacturer,
                       drug_manufacturer_origin, img_urls
                FROM medicines
                WHERE med_url = %s
                """,
                ("https://example.test/medicine/1",),
            ).fetchone()
        self.assertEqual(row["price"], "MRP ₹160.72  Save 12 %")
        self.assertEqual(row["prescription_required"], "Rx required")
        self.assertEqual(row["drug_manufacturer"], "* Mkt: Emcure Pharmaceuticals Ltd")
        self.assertEqual(row["drug_manufacturer_origin"], "* Country of Origin: India")
        self.assertEqual(row["img_urls"], "https://example.test/image/1.jpg")

    def test_product_form_filter_uses_name_when_source_variant_is_blank(self) -> None:
        import_medicine_rows(
            [
                {
                    **sample_medicines()[0],
                    "med_name": "Carewell Syrup 100ml",
                    "med_url": "https://example.test/medicine/syrup",
                    "drug_varient": None,
                }
            ]
        )

        products = self.client.get(
            "/api/products",
            params={"dosage_form": "Syrup"},
        )

        self.assertEqual(products.status_code, 200, products.text)
        self.assertEqual(len(products.json()), 1)
        self.assertEqual(products.json()[0]["name"], "Carewell Syrup 100ml")
        self.assertEqual(products.json()[0]["dosage_form"], "Syrup")

    def test_database_columns_match_source_headers_with_generated_id(self) -> None:
        with connect_database() as connection:
            rows = connection.execute(
                """
                SELECT column_name, data_type, is_identity
                FROM information_schema.columns
                WHERE table_schema = %s AND table_name = 'medicines'
                ORDER BY ordinal_position
                """,
                (self.schema,),
            ).fetchall()
        columns = [row["column_name"] for row in rows]
        self.assertEqual(columns, ["medicine_id", *SOURCE_COLUMNS])
        self.assertEqual(rows[0]["data_type"], "bigint")
        self.assertEqual(rows[0]["is_identity"], "YES")
        self.assertTrue(all(row["data_type"] == "text" for row in rows[1:]))

        imported_ids = self.client.get("/api/products").json()
        self.assertEqual([item["medicine_id"] for item in imported_ids], [1, 2])

    def test_reimport_updates_by_source_url_without_duplicating_rows(self) -> None:
        import_medicine_rows(sample_medicines())
        with connect_database() as connection:
            count = connection.execute(
                "SELECT count(*) AS count FROM medicines"
            ).fetchone()["count"]
        self.assertEqual(count, 2)

    def test_product_search_matches_name_disease_salt_and_description(self) -> None:
        for term in ("Orofer", "anaemia", "Elemental Iron", "iron deficiency"):
            with self.subTest(term=term):
                response = self.client.get("/api/products", params={"search": term})
                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    1,
                    [product["medicine_id"] for product in response.json()],
                )

    def test_name_prefix_excludes_description_only_matches(self) -> None:
        template = sample_medicines()[0]
        import_medicine_rows(
            [
                {
                    **template,
                    "med_name": "Aardvark Health Tonic",
                    "med_url": "https://example.test/medicine/decoy-1",
                    "drug_content": "Information mentioning CITAL for search testing.",
                    "generic_name": None,
                },
                {
                    **template,
                    "med_name": "Acme Daily Supplement",
                    "med_url": "https://example.test/medicine/decoy-2",
                    "drug_content": "Information mentioning CITAL for search testing.",
                    "generic_name": None,
                },
                {
                    **template,
                    "med_name": "CITAL SUGAR FREE Liquid 100ml",
                    "med_url": "https://example.test/medicine/cital",
                    "drug_content": None,
                },
            ]
        )

        response = self.client.get(
            "/api/products",
            params={"search": "CITAL", "limit": 50},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [product["name"] for product in response.json()],
            ["CITAL SUGAR FREE Liquid 100ml"],
        )

    def test_product_listing_is_paginated_and_omits_long_descriptions(self) -> None:
        first_page = self.client.get("/api/products", params={"limit": 1})
        second_page = self.client.get(
            "/api/products",
            params={"limit": 1, "offset": 1},
        )

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(second_page.status_code, 200)
        self.assertEqual(len(first_page.json()), 1)
        self.assertEqual(len(second_page.json()), 1)
        self.assertNotEqual(
            first_page.json()[0]["medicine_id"],
            second_page.json()[0]["medicine_id"],
        )
        self.assertIsNone(first_page.json()[0]["drug_content"])

    def test_product_page_size_is_capped(self) -> None:
        response = self.client.get("/api/products", params={"limit": 101})
        self.assertEqual(response.status_code, 422)

    def test_missing_medicine_returns_not_found(self) -> None:
        response = self.client.get("/api/products/9999")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()

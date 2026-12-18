import csv
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from app.medicine_import import (
    SOURCE_COLUMNS,
    WORKBOOK_COLUMNS,
    ImportSummary,
    iter_medicine_rows,
)


def source_row() -> dict[str, str | None]:
    return {
        "disease_name": "Iron Supplement/Anaemia (273)",
        "disease_url": "https://example.test/disease/iron",
        "med_name": "Iron Injection ",
        "med_url": "https://example.test/medicine/iron",
        "price": " MRP ₹160.72  Save 12 %",
        "prescription_required": "Rx required",
        "drug_varient": "*1 Injection",
        "drug_manufacturer": "* Mkt: Carewell Labs ",
        "drug_manufacturer_origin": "* Country of Origin: India",
        "drug_content": "Drug, description\nwith original line break",
        "generic_name": "Generic Name Elemental Iron 20 mg",
        "img_urls": "https://example.test/one.jpg, https://example.test/two.jpg",
    }


class MedicineImportTests(unittest.TestCase):
    def test_workbook_ignores_file_id_and_preserves_source_columns(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "medicines.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.append(WORKBOOK_COLUMNS)
            row = source_row()
            worksheet.append([928] + [row[column] for column in SOURCE_COLUMNS])
            worksheet.append(
                [None] + [None] * 8 + ["India"] + [None] * 3
            )
            workbook.save(path)
            workbook.close()

            summary = ImportSummary()
            rows = list(iter_medicine_rows(path, summary))

        self.assertEqual(rows, [source_row()])
        self.assertNotIn("medicine_id", rows[0])
        self.assertEqual(summary.skipped_rows, 1)

    def test_csv_rows_are_preserved_exactly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "medicines.csv"
            row = source_row()
            with path.open("w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=SOURCE_COLUMNS)
                writer.writeheader()
                writer.writerow(row)

            rows = list(iter_medicine_rows(path))

        self.assertEqual(rows, [row])
        self.assertEqual(rows[0]["price"], " MRP ₹160.72  Save 12 %")
        self.assertEqual(
            rows[0]["drug_content"],
            "Drug, description\nwith original line break",
        )

    def test_csv_rejects_changed_source_headers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "invalid.csv"
            path.write_text("medicine_id,med_name\n1,Medicine\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "CSV columns must be exactly"):
                list(iter_medicine_rows(path))


if __name__ == "__main__":
    unittest.main()

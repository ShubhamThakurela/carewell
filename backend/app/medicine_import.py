import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping

from openpyxl import load_workbook
from psycopg import Connection

from .database import connect_database, initialize_database

SOURCE_COLUMNS = (
    "disease_name",
    "disease_url",
    "med_name",
    "med_url",
    "price",
    "prescription_required",
    "drug_varient",
    "drug_manufacturer",
    "drug_manufacturer_origin",
    "drug_content",
    "generic_name",
    "img_urls",
)
WORKBOOK_COLUMNS = ("medicine_id", *SOURCE_COLUMNS)

_INSERT_SQL = f"""
    INSERT INTO medicines ({", ".join(SOURCE_COLUMNS)})
    VALUES ({", ".join(["%s"] * len(SOURCE_COLUMNS))})
    ON CONFLICT (med_url) DO UPDATE SET
    {", ".join(f"{column} = EXCLUDED.{column}" for column in SOURCE_COLUMNS if column != "med_url")}
"""


@dataclass
class ImportSummary:
    imported_rows: int = 0
    skipped_rows: int = 0


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _as_source_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _workbook_rows(path: Path, summary: ImportSummary) -> Iterator[dict[str, str | None]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook.active
        header_values = next(
            worksheet.iter_rows(min_row=1, max_row=1, values_only=True),
            (),
        )
        headers = tuple("" if value is None else str(value) for value in header_values)
        if headers != WORKBOOK_COLUMNS:
            raise ValueError(
                f"{path}: workbook columns must be exactly "
                f"{', '.join(WORKBOOK_COLUMNS)}."
            )

        for row_number, values in enumerate(
            worksheet.iter_rows(min_row=2, values_only=True),
            start=2,
        ):
            source_row = dict(zip(SOURCE_COLUMNS, values[1:]))
            if _is_blank(source_row.get("med_name")) and _is_blank(
                source_row.get("med_url")
            ):
                populated = [
                    column
                    for column in SOURCE_COLUMNS
                    if not _is_blank(source_row.get(column))
                ]
                unexpected = [
                    column
                    for column in populated
                    if column != "drug_manufacturer_origin"
                ]
                if unexpected:
                    raise ValueError(
                        f"{path}, row {row_number}: source data is present without "
                        "med_name or med_url."
                    )
                summary.skipped_rows += 1
                continue
            yield {
                column: _as_source_text(source_row.get(column))
                for column in SOURCE_COLUMNS
            }
    finally:
        workbook.close()


def _csv_rows(path: Path, summary: ImportSummary) -> Iterator[dict[str, str | None]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source_file:
        reader = csv.DictReader(source_file)
        if tuple(reader.fieldnames or ()) != SOURCE_COLUMNS:
            raise ValueError(
                f"{path}: CSV columns must be exactly {', '.join(SOURCE_COLUMNS)}."
            )

        for row_number, source_row in enumerate(reader, start=2):
            if None in source_row:
                raise ValueError(f"{path}, row {row_number}: too many CSV fields.")
            if _is_blank(source_row.get("med_name")) and _is_blank(
                source_row.get("med_url")
            ):
                populated = [
                    column
                    for column in SOURCE_COLUMNS
                    if not _is_blank(source_row.get(column))
                ]
                if populated:
                    raise ValueError(
                        f"{path}, row {row_number}: source data is present without "
                        "med_name or med_url."
                    )
                summary.skipped_rows += 1
                continue
            yield {
                column: _as_source_text(source_row.get(column))
                for column in SOURCE_COLUMNS
            }


def iter_medicine_rows(
    path: Path,
    summary: ImportSummary | None = None,
) -> Iterator[dict[str, str | None]]:
    import_summary = summary if summary is not None else ImportSummary()
    if not path.is_file():
        raise FileNotFoundError(f"Medicine source file does not exist: {path}")
    suffix = path.suffix.casefold()
    if suffix == ".xlsx":
        yield from _workbook_rows(path, import_summary)
    elif suffix == ".csv":
        yield from _csv_rows(path, import_summary)
    else:
        raise ValueError(f"Unsupported medicine source format: {path.suffix}")


def _insert_medicine_row(
    connection: Connection,
    source_row: Mapping[str, str | None],
) -> None:
    values = tuple(source_row.get(column) for column in SOURCE_COLUMNS)
    connection.execute(_INSERT_SQL, values)


def import_medicine_rows(rows: Iterable[Mapping[str, str | None]]) -> int:
    imported_rows = 0
    with connect_database() as connection:
        for source_row in rows:
            _insert_medicine_row(connection, source_row)
            imported_rows += 1
    return imported_rows


def import_medicine_files(paths: list[Path]) -> ImportSummary:
    if not paths:
        raise ValueError("Provide at least one .xlsx or .csv medicine source file.")

    initialize_database()
    summary = ImportSummary()
    with connect_database() as connection:
        for path in paths:
            rows = iter_medicine_rows(path, summary)
            for source_row in rows:
                _insert_medicine_row(connection, source_row)
                summary.imported_rows += 1
    if summary.imported_rows == 0:
        raise ValueError("The supplied files contain no medicine rows to import.")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import unchanged Carewell medicine rows into PostgreSQL."
    )
    parser.add_argument(
        "files",
        nargs="+",
        type=Path,
        help="One or more .xlsx or .csv medicine source files.",
    )
    arguments = parser.parse_args()

    summary = import_medicine_files(arguments.files)
    print(
        f"Imported or updated {summary.imported_rows} medicine rows; "
        f"skipped {summary.skipped_rows} non-medicine rows."
    )
    print("medicine_id values were generated by PostgreSQL.")


if __name__ == "__main__":
    main()

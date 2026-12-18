import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from .database import connect_database

router = APIRouter(prefix="/api", tags=["catalog"])

_CATEGORY_COUNT_PATTERN = re.compile(r"^(?P<name>.+?)\s*\((?P<count>\d+)\)\s*$")
_PRICE_PATTERN = re.compile(r"\bMRP\b[^\d]*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_DISCOUNT_PATTERN = re.compile(r"\bSave\s+([\d.]+)\s*%", re.IGNORECASE)
_SEARCH_TOKEN_PATTERN = re.compile(r"[\w]+", re.UNICODE)
_RX_VALUES = {"rx required", "prescription required"}
_OTC_VALUES = {"otc", "not required", "no prescription required"}
_SEARCH_COLUMNS = (
    "m.med_name",
    "m.generic_name",
    "m.drug_content",
    "m.price",
    "m.disease_name",
    "m.disease_url",
    "m.drug_varient",
    "m.drug_manufacturer",
    "m.drug_manufacturer_origin",
)


class DepartmentRead(BaseModel):
    id: str
    slug: str
    name: str
    description: str
    source_url: str
    listed_medicine_count: int | None


class ProductRead(BaseModel):
    id: str
    medicine_id: int
    name: str
    generic_name: str | None
    composition: str | None
    department: DepartmentRead
    regulatory_status: Literal["OTC", "Rx", "Unknown"]
    dosage_form: str | None
    pack_size: str | None
    mrp: float | None
    available_stock: int | None
    medicine_url: str
    source_price_text: str | None
    currency_code: str
    discount_percent: float | None
    prescription_required: bool | None
    manufacturer: str | None
    manufacturer_origin: str | None
    drug_content: str | None
    image_urls: list[str]


def _category_details(
    disease_name: str | None,
    disease_url: str | None,
) -> DepartmentRead:
    source_label = disease_name or ""
    category_match = _CATEGORY_COUNT_PATTERN.fullmatch(source_label)
    name = category_match.group("name").strip() if category_match else source_label
    listed_count = int(category_match.group("count")) if category_match else None
    parsed_url = urlparse(disease_url or "")
    slug = parsed_url.path.rstrip("/").rsplit("/", 1)[-1] or name
    return DepartmentRead(
        id=disease_url or name,
        slug=slug,
        name=name,
        description="Medicine category from the supplied catalog.",
        source_url=disease_url or "",
        listed_medicine_count=listed_count,
    )


def _prescription_value(value: str | None) -> bool | None:
    normalized = (value or "").strip().casefold()
    if normalized in _RX_VALUES:
        return True
    if normalized in _OTC_VALUES:
        return False
    return None


def _price_values(value: str | None) -> tuple[float | None, float | None]:
    if not value:
        return None, None
    price_match = _PRICE_PATTERN.search(value)
    if not price_match:
        return None, None
    try:
        mrp = Decimal(price_match.group(1).replace(",", ""))
        discount_match = _DISCOUNT_PATTERN.search(value)
        discount = Decimal(discount_match.group(1)) if discount_match else None
    except InvalidOperation:
        return None, None
    return (
        float(mrp) if mrp.is_finite() and mrp >= 0 else None,
        float(discount)
        if discount is not None and discount.is_finite() and 0 <= discount <= 100
        else None,
    )


def _dosage_form(
    variant_description: str | None,
    medicine_name: str | None = None,
) -> str | None:
    forms = (
        ("tablet", "Tablet"),
        ("capsule", "Capsule"),
        ("injection", "Injection"),
        ("drop", "Drops"),
        ("syrup", "Syrup"),
        ("device", "Device"),
        ("cream", "Cream"),
        ("ointment", "Ointment"),
        ("spray", "Spray"),
        ("sachet", "Sachet"),
        ("powder", "Powder"),
        ("gel", "Gel"),
    )
    descriptions = [variant_description]
    if not variant_description or not variant_description.strip():
        descriptions.append(medicine_name)

    for description in descriptions:
        if not description:
            continue

        for token, label in forms:
            if re.search(rf"\b{token}s?\b", description, re.IGNORECASE):
                return label

    return None


def _image_urls(value: str | None) -> list[str]:
    if not value:
        return []
    return [image_url.strip() for image_url in value.split(",") if image_url.strip()]


def _product_read(row: dict[str, Any]) -> ProductRead:
    prescription_required = _prescription_value(row["prescription_required"])
    regulatory_status = (
        "Rx" if prescription_required is True
        else "OTC" if prescription_required is False
        else "Unknown"
    )
    mrp, discount_percent = _price_values(row["price"])
    disease_name = row["disease_name"]
    disease_url = row["disease_url"]
    generic_name = row["generic_name"]
    return ProductRead(
        id=str(row["medicine_id"]),
        medicine_id=row["medicine_id"],
        name=row["med_name"] or "",
        generic_name=generic_name,
        composition=generic_name,
        department=_category_details(disease_name, disease_url),
        regulatory_status=regulatory_status,
        dosage_form=_dosage_form(row["drug_varient"], row["med_name"]),
        pack_size=row["drug_varient"],
        mrp=mrp,
        available_stock=None,
        medicine_url=row["med_url"] or "",
        source_price_text=row["price"],
        currency_code="INR",
        discount_percent=discount_percent,
        prescription_required=prescription_required,
        manufacturer=row["drug_manufacturer"],
        manufacturer_origin=row["drug_manufacturer_origin"],
        drug_content=row["drug_content"],
        image_urls=_image_urls(row["img_urls"]),
    )


def list_departments() -> list[DepartmentRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT disease_name, disease_url
            FROM medicines
            ORDER BY disease_name, disease_url
            """
        ).fetchall()
    return [
        _category_details(row["disease_name"], row["disease_url"])
        for row in rows
    ]


def list_products(
    search: str | None = None,
    department: str | None = None,
    concern: str | None = None,
    dosage_form: str | None = None,
    regulatory_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ProductRead]:
    filter_clauses: list[str] = []
    filter_parameters: list[object] = []
    search_tokens = _SEARCH_TOKEN_PATTERN.findall(search.casefold()) if search else []
    order_by = "lower(coalesce(m.med_name, '')), m.medicine_id"
    order_parameters: list[object] = []
    if department:
        filter_clauses.append(
            """
            (
                m.disease_url = %s
                OR (coalesce(m.disease_url, '') = '' AND m.disease_name = %s)
            )
            """
        )
        filter_parameters.extend([department, department])
    if concern:
        filter_clauses.append("lower(coalesce(m.disease_name, '')) LIKE %s")
        filter_parameters.append(f"%{concern.strip().lower()}%")
    if dosage_form:
        filter_clauses.append(
            """
            (
                lower(coalesce(m.drug_varient, '')) LIKE %s
                OR (
                    btrim(coalesce(m.drug_varient, '')) = ''
                    AND lower(coalesce(m.med_name, '')) LIKE %s
                )
            )
            """
        )
        filter_parameters.extend(
            [f"%{dosage_form.strip().lower()}%"] * 2
        )
    if regulatory_status == "Rx":
        filter_clauses.append(
            "lower(btrim(coalesce(m.prescription_required, ''))) = ANY(%s)"
        )
        filter_parameters.append(list(_RX_VALUES))
    elif regulatory_status == "OTC":
        filter_clauses.append(
            "lower(btrim(coalesce(m.prescription_required, ''))) = ANY(%s)"
        )
        filter_parameters.append(list(_OTC_VALUES))
    elif regulatory_status == "Unknown":
        filter_clauses.append(
            """
            lower(btrim(coalesce(m.prescription_required, ''))) <> ALL(%s)
            AND lower(btrim(coalesce(m.prescription_required, ''))) <> ALL(%s)
            """
        )
        filter_parameters.extend([list(_RX_VALUES), list(_OTC_VALUES)])

    clauses = list(filter_clauses)
    parameters = list(filter_parameters)
    if search and not search_tokens:
        clauses.append("FALSE")
    elif search_tokens:
        broad_search_clauses: list[str] = []
        broad_search_parameters: list[object] = []
        for token in search_tokens:
            broad_search_clauses.append(
                "("
                + " OR ".join(
                    f"lower(coalesce({column}, '')) LIKE %s"
                    for column in _SEARCH_COLUMNS
                )
                + ")"
            )
            broad_search_parameters.extend([f"%{token}%"] * len(_SEARCH_COLUMNS))

        name_match = " AND ".join(
            "lower(coalesce(m.med_name, '')) LIKE %s"
            for _ in search_tokens
        )
        candidate_name_match = " AND ".join(
            "lower(coalesce(n.med_name, '')) LIKE %s"
            for _ in search_tokens
        )
        candidate_clauses = [
            clause.replace("m.", "n.")
            for clause in filter_clauses
        ]
        candidate_clauses.append(candidate_name_match)
        name_match_parameters = [f"%{token}%" for token in search_tokens]
        clauses.extend(broad_search_clauses)
        clauses.append(
            f"""
            (
                NOT EXISTS (
                    SELECT 1
                    FROM medicines n
                    WHERE {' AND '.join(candidate_clauses)}
                )
                OR ({name_match})
            )
            """
        )
        parameters.extend(broad_search_parameters)
        parameters.extend(filter_parameters)
        parameters.extend(name_match_parameters)
        parameters.extend(name_match_parameters)

        normalized_search = " ".join(search_tokens)
        all_generic_terms = " AND ".join(
            "lower(coalesce(m.generic_name, '')) LIKE %s"
            for _ in search_tokens
        )
        order_by = f"""
            CASE
                WHEN lower(coalesce(m.med_name, '')) = %s THEN 0
                WHEN lower(coalesce(m.med_name, '')) LIKE %s THEN 1
                WHEN ({name_match}) THEN 2
                WHEN {all_generic_terms} THEN 3
                ELSE 4
            END,
            lower(coalesce(m.med_name, '')), m.medicine_id
        """
        order_parameters = [
            normalized_search,
            f"{normalized_search}%",
            *name_match_parameters,
            *name_match_parameters,
        ]

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with connect_database() as connection:
        rows = connection.execute(
            f"""
            SELECT
                medicine_id,
                disease_name,
                disease_url,
                med_name,
                med_url,
                price,
                prescription_required,
                drug_varient,
                drug_manufacturer,
                drug_manufacturer_origin,
                generic_name,
                img_urls,
                NULL::text AS drug_content
            FROM medicines m
            {where_clause}
            ORDER BY {order_by}
            LIMIT %s OFFSET %s
            """,
            [*parameters, *order_parameters, limit, offset],
        ).fetchall()
    return [_product_read(row) for row in rows]


def get_product(medicine_id: int) -> ProductRead | None:
    with connect_database() as connection:
        row = connection.execute(
            "SELECT * FROM medicines WHERE medicine_id = %s",
            (medicine_id,),
        ).fetchone()
    return _product_read(row) if row else None


def get_products_by_ids(medicine_ids: list[int]) -> list[ProductRead]:
    if not medicine_ids:
        return []
    with connect_database() as connection:
        rows = connection.execute(
            "SELECT * FROM medicines WHERE medicine_id = ANY(%s)",
            (medicine_ids,),
        ).fetchall()
    return [_product_read(row) for row in rows]


@router.get("/departments", response_model=list[DepartmentRead])
def get_departments() -> list[DepartmentRead]:
    return list_departments()


@router.get("/products", response_model=list[ProductRead])
def get_products(
    search: str | None = Query(default=None, max_length=100),
    department: str | None = Query(default=None, max_length=500),
    concern: str | None = Query(default=None, max_length=80),
    dosage_form: str | None = Query(default=None, max_length=40),
    regulatory_status: Literal["OTC", "Rx", "Unknown"] | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[ProductRead]:
    return list_products(
        search=search,
        department=department,
        concern=concern,
        dosage_form=dosage_form,
        regulatory_status=regulatory_status,
        limit=limit,
        offset=offset,
    )


@router.get("/products/{medicine_id}", response_model=ProductRead)
def get_product_by_id(medicine_id: int) -> ProductRead:
    product = get_product(medicine_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return product

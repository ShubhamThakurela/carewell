from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from .auth import UserRead, get_current_user, normalize_mobile, require_roles
from .database import connect_database

router = APIRouter(tags=["fulfillment"])
_STAFF_ROLES = ("PHARMACIST", "STAFF", "ADMIN")


class AddressFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=40)
    recipient_name: str = Field(min_length=1, max_length=120)
    contact_mobile: str = Field(min_length=8, max_length=24)
    address_line1: str = Field(min_length=1, max_length=180)
    address_line2: str | None = Field(default=None, max_length=180)
    locality: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    pincode: str = Field(pattern=r"^\d{6}$")


class AddressCreate(AddressFields):
    pass


class AddressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=40)
    recipient_name: str | None = Field(default=None, min_length=1, max_length=120)
    contact_mobile: str | None = Field(default=None, min_length=8, max_length=24)
    address_line1: str | None = Field(default=None, min_length=1, max_length=180)
    address_line2: str | None = Field(default=None, max_length=180)
    locality: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=100)
    pincode: str | None = Field(default=None, pattern=r"^\d{6}$")


class AddressRead(AddressFields):
    id: str
    created_at: datetime
    updated_at: datetime


class ServiceabilityRead(BaseModel):
    pincode: str
    serviceable: bool


class ServiceablePincodeWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pincode: str = Field(pattern=r"^\d{6}$")
    is_active: bool = True
    note: str | None = Field(default=None, max_length=300)


class ServiceablePincodeRead(BaseModel):
    pincode: str
    is_active: bool
    note: str | None
    updated_at: datetime


class PickupSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: datetime
    ends_at: datetime


class PickupSlotUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class PickupSlotRead(BaseModel):
    id: str
    starts_at: datetime
    ends_at: datetime
    is_active: bool


def _address_read(row: dict[str, object]) -> AddressRead:
    return AddressRead.model_validate(row)


@router.get("/api/addresses", response_model=list[AddressRead])
def list_addresses(
    user: UserRead = Depends(get_current_user),
) -> list[AddressRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT id, label, recipient_name, contact_mobile, address_line1,
                   address_line2, locality, city, state, pincode,
                   created_at, updated_at
            FROM addresses
            WHERE user_id = %s
            ORDER BY created_at DESC, id
            """,
            (user.id,),
        ).fetchall()
    return [_address_read(row) for row in rows]


@router.post("/api/addresses", response_model=AddressRead, status_code=201)
def create_address(
    payload: AddressCreate,
    user: UserRead = Depends(get_current_user),
) -> AddressRead:
    values = payload.model_dump()
    required_fields = (
        "label",
        "recipient_name",
        "address_line1",
        "locality",
        "city",
        "state",
    )
    if any(not values[field].strip() for field in required_fields):
        raise HTTPException(status_code=422, detail="Required address fields cannot be blank.")
    values["contact_mobile"] = normalize_mobile(values["contact_mobile"])
    with connect_database() as connection:
        row = connection.execute(
            """
            INSERT INTO addresses (
                id, user_id, label, recipient_name, contact_mobile,
                address_line1, address_line2, locality, city, state, pincode
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, label, recipient_name, contact_mobile,
                      address_line1, address_line2, locality, city, state,
                      pincode, created_at, updated_at
            """,
            (
                uuid4().hex,
                user.id,
                values["label"].strip(),
                values["recipient_name"].strip(),
                values["contact_mobile"],
                values["address_line1"].strip(),
                values["address_line2"].strip() if values["address_line2"] else None,
                values["locality"].strip(),
                values["city"].strip(),
                values["state"].strip(),
                values["pincode"],
            ),
        ).fetchone()
    return _address_read(row)


@router.patch("/api/addresses/{address_id}", response_model=AddressRead)
def update_address(
    address_id: str,
    payload: AddressUpdate,
    user: UserRead = Depends(get_current_user),
) -> AddressRead:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one address field.")
    if any(
        value is None and key != "address_line2"
        for key, value in updates.items()
    ):
        raise HTTPException(
            status_code=422,
            detail="Required address fields cannot be cleared.",
        )
    if "contact_mobile" in updates and updates["contact_mobile"] is not None:
        updates["contact_mobile"] = normalize_mobile(updates["contact_mobile"])
    updates = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in updates.items()
    }
    if any(
        updates.get(field) == ""
        for field in (
            "label",
            "recipient_name",
            "address_line1",
            "locality",
            "city",
            "state",
        )
    ):
        raise HTTPException(status_code=422, detail="Required address fields cannot be blank.")

    with connect_database() as connection:
        row = connection.execute(
            """
            SELECT id, label, recipient_name, contact_mobile, address_line1,
                   address_line2, locality, city, state, pincode,
                   created_at, updated_at
            FROM addresses
            WHERE id = %s AND user_id = %s
            FOR UPDATE
            """,
            (address_id, user.id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Address not found.")
        values = {**row, **updates}
        updated = connection.execute(
            """
            UPDATE addresses
            SET label = %s, recipient_name = %s, contact_mobile = %s,
                address_line1 = %s, address_line2 = %s, locality = %s,
                city = %s, state = %s, pincode = %s, updated_at = now()
            WHERE id = %s AND user_id = %s
            RETURNING id, label, recipient_name, contact_mobile,
                      address_line1, address_line2, locality, city, state,
                      pincode, created_at, updated_at
            """,
            (
                values["label"],
                values["recipient_name"],
                values["contact_mobile"],
                values["address_line1"],
                values["address_line2"],
                values["locality"],
                values["city"],
                values["state"],
                values["pincode"],
                address_id,
                user.id,
            ),
        ).fetchone()
    return _address_read(updated)


@router.delete("/api/addresses/{address_id}", status_code=204)
def delete_address(
    address_id: str,
    user: UserRead = Depends(get_current_user),
) -> None:
    with connect_database() as connection:
        deleted = connection.execute(
            "DELETE FROM addresses WHERE id = %s AND user_id = %s RETURNING id",
            (address_id, user.id),
        ).fetchone()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Address not found.")


@router.get(
    "/api/serviceability/pincodes",
    response_model=list[ServiceablePincodeRead],
)
def list_serviceable_pincodes(
    _: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> list[ServiceablePincodeRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT pincode, is_active, note, updated_at
            FROM serviceable_pincodes
            ORDER BY pincode
            """
        ).fetchall()
    return [
        ServiceablePincodeRead.model_validate({
            **row,
            "pincode": row["pincode"].strip(),
        })
        for row in rows
    ]


@router.get("/api/serviceability/{pincode}", response_model=ServiceabilityRead)
def check_serviceability(
    pincode: str = Path(pattern=r"^\d{6}$"),
    _: UserRead = Depends(get_current_user),
) -> ServiceabilityRead:
    with connect_database() as connection:
        row = connection.execute(
            """
            SELECT is_active
            FROM serviceable_pincodes
            WHERE pincode = %s
            """,
            (pincode,),
        ).fetchone()
    return ServiceabilityRead(pincode=pincode, serviceable=bool(row and row["is_active"]))


@router.put("/api/serviceability/pincodes", response_model=ServiceabilityRead)
def set_serviceable_pincode(
    payload: ServiceablePincodeWrite,
    user: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> ServiceabilityRead:
    with connect_database() as connection:
        row = connection.execute(
            """
            INSERT INTO serviceable_pincodes (pincode, is_active, note, updated_by)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (pincode) DO UPDATE
            SET is_active = EXCLUDED.is_active, note = EXCLUDED.note,
                updated_by = EXCLUDED.updated_by, updated_at = now()
            RETURNING pincode, is_active
            """,
            (payload.pincode, payload.is_active, payload.note, user.id),
        ).fetchone()
    return ServiceabilityRead(pincode=row["pincode"].strip(), serviceable=row["is_active"])


@router.get("/api/pickup-slots", response_model=list[PickupSlotRead])
def list_pickup_slots(
    from_time: datetime | None = Query(default=None),
    _: UserRead = Depends(get_current_user),
) -> list[PickupSlotRead]:
    if from_time is not None and from_time.tzinfo is None:
        raise HTTPException(status_code=422, detail="from_time must include a timezone.")
    earliest = from_time or datetime.now(timezone.utc)
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT id, starts_at, ends_at, is_active
            FROM pickup_slots
            WHERE is_active = TRUE AND starts_at >= %s
            ORDER BY starts_at, id
            LIMIT 200
            """,
            (earliest,),
        ).fetchall()
    return [PickupSlotRead.model_validate(row) for row in rows]


@router.get(
    "/api/pickup-slots/manage",
    response_model=list[PickupSlotRead],
)
def list_pickup_slots_for_staff(
    limit: int = Query(default=100, ge=1, le=200),
    _: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> list[PickupSlotRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT id, starts_at, ends_at, is_active
            FROM pickup_slots
            WHERE ends_at >= now() - interval '7 days'
            ORDER BY starts_at DESC, id
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [PickupSlotRead.model_validate(row) for row in rows]


@router.post("/api/pickup-slots", response_model=PickupSlotRead, status_code=201)
def create_pickup_slot(
    payload: PickupSlotCreate,
    user: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> PickupSlotRead:
    if payload.starts_at.tzinfo is None or payload.ends_at.tzinfo is None:
        raise HTTPException(
            status_code=422,
            detail="Pickup slot times must include a timezone offset.",
        )
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(status_code=422, detail="Pickup slot end must follow its start.")
    if payload.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Pickup slots must be in the future.")

    with connect_database() as connection:
        row = connection.execute(
            """
            INSERT INTO pickup_slots (id, starts_at, ends_at, created_by)
            VALUES (%s, %s, %s, %s)
            RETURNING id, starts_at, ends_at, is_active
            """,
            (uuid4().hex, payload.starts_at, payload.ends_at, user.id),
        ).fetchone()
    return PickupSlotRead.model_validate(row)


@router.patch("/api/pickup-slots/{slot_id}", response_model=PickupSlotRead)
def update_pickup_slot(
    slot_id: str,
    payload: PickupSlotUpdate,
    _: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> PickupSlotRead:
    with connect_database() as connection:
        row = connection.execute(
            """
            UPDATE pickup_slots
            SET is_active = %s, updated_at = now()
            WHERE id = %s
            RETURNING id, starts_at, ends_at, is_active
            """,
            (payload.is_active, slot_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Pickup slot not found.")
    return PickupSlotRead.model_validate(row)


@router.delete("/api/pickup-slots/{slot_id}", status_code=204)
def deactivate_pickup_slot(
    slot_id: str,
    _: UserRead = Depends(require_roles(*_STAFF_ROLES)),
) -> None:
    with connect_database() as connection:
        row = connection.execute(
            """
            UPDATE pickup_slots
            SET is_active = FALSE, updated_at = now()
            WHERE id = %s
            RETURNING id
            """,
            (slot_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Pickup slot not found.")

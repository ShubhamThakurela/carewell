from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from psycopg import Connection
from psycopg.types.json import Jsonb

from .auth import UserRead, get_current_user, require_roles
from .catalog import ProductRead, get_products_by_ids
from .database import connect_database

router = APIRouter(prefix="/api/orders", tags=["orders"])

OrderStatus = Literal["PENDING_REVIEW", "REVIEWED", "REJECTED", "CANCELLED"]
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
_INITIAL_STATUS_MESSAGE = (
    "Order request received. The pharmacy must confirm price and availability."
)
_STATUS_MESSAGES = {
    "REVIEWED": "A pharmacy team member reviewed this order request.",
    "REJECTED": "The pharmacy could not proceed with this order request.",
    "CANCELLED": "This order request was cancelled.",
}


class OrderItemRead(BaseModel):
    order_item_id: str
    medicine_id: int | None
    product_name: str
    generic_name: str | None
    composition: str | None
    pack_size: str | None
    quantity: int
    reference_unit_price: Decimal | None
    final_unit_price: Decimal | None
    estimated_line_total: Decimal | None
    currency_code: str
    regulatory_status: Literal["OTC", "Rx", "Unknown"]
    prescription_required: bool | None
    batch_number: str | None = None
    mfg_date: date | None = None
    expiry_date: date | None = None


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fulfillment_type: Literal["DELIVERY", "PICKUP"]
    address_id: str | None = None
    pickup_slot_id: str | None = None


class OrderItemPriceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_item_id: str
    unit_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class OrderPricingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    final_total: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    availability_confirmed: bool
    items: list[OrderItemPriceUpdate] = Field(min_length=1)


class OrderStatusEventRead(BaseModel):
    status: OrderStatus
    message: str
    created_at: datetime


class OrderRead(BaseModel):
    id: str
    status: OrderStatus
    estimated_subtotal: Decimal | None
    final_total: Decimal | None
    currency_code: str
    prices_are_estimates: bool
    availability_confirmed: bool
    payment_ready: bool
    requires_pharmacist_review: bool
    fulfillment_type: Literal["DELIVERY", "PICKUP"] | None
    delivery_address: dict[str, str | None] | None
    pickup_slot_id: str | None
    pickup_slot_start: datetime | None
    pickup_slot_end: datetime | None
    payment_status: PaymentStatus | None
    refund_status: RefundStatus | None
    payment_checkout_url: str | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemRead]
    status_history: list[OrderStatusEventRead]


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["REVIEWED", "REJECTED", "CANCELLED"]
    message: str | None = Field(default=None, max_length=300)


def _build_order(connection: Connection, row: dict[str, object]) -> OrderRead:
    items = connection.execute(
        """
        SELECT id AS order_item_id, medicine_id, product_name, generic_name, composition, pack_size,
               quantity, reference_unit_price, final_unit_price,
               estimated_line_total, currency_code, regulatory_status,
               prescription_required, batch_number, mfg_date, expiry_date
        FROM order_items
        WHERE order_id = %s
        ORDER BY created_at, id
        """,
        (row["id"],),
    ).fetchall()
    events = connection.execute(
        """
        SELECT status, message, created_at
        FROM order_status_history
        WHERE order_id = %s
        ORDER BY created_at, id
        """,
        (row["id"],),
    ).fetchall()
    payment = connection.execute(
        """
        SELECT id, status, checkout_url
        FROM payments
        WHERE order_id = %s
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    refund = connection.execute(
        """
        SELECT r.status
        FROM refunds r
        JOIN payments p ON p.id = r.payment_id
        WHERE p.order_id = %s
        ORDER BY r.created_at DESC
        LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    return OrderRead.model_validate({
        "id": row["id"],
        "status": row["status"],
        "estimated_subtotal": row["estimated_subtotal"],
        "final_total": row["final_total"],
        "currency_code": row["currency_code"],
        "prices_are_estimates": row["final_total"] is None,
        "availability_confirmed": row["availability_confirmed"],
        "payment_ready": row["payment_ready"],
        "requires_pharmacist_review": row["requires_pharmacist_review"],
        "fulfillment_type": row["fulfillment_type"],
        "delivery_address": row["delivery_address_snapshot"],
        "pickup_slot_id": row["pickup_slot_id"],
        "pickup_slot_start": row["pickup_slot_start"],
        "pickup_slot_end": row["pickup_slot_end"],
        "payment_status": payment["status"] if payment is not None else None,
        "refund_status": refund["status"] if refund is not None else None,
        "payment_checkout_url": payment["checkout_url"] if payment is not None else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "items": [OrderItemRead.model_validate(item) for item in items],
        "status_history": [
            OrderStatusEventRead.model_validate(event) for event in events
        ],
    })


def _get_order(order_id: str, user_id: str) -> OrderRead:
    with connect_database() as connection:
        row = connection.execute(
            "SELECT * FROM orders WHERE id = %s AND user_id = %s",
            (order_id, user_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        return _build_order(connection, row)


@router.post("", response_model=OrderRead, status_code=201)
def create_order(
    payload: OrderCreate,
    user: UserRead = Depends(get_current_user),
) -> OrderRead:
    order_id = uuid4().hex

    with connect_database() as connection:
        address_snapshot: dict[str, str | None] | None = None
        pickup_slot_id: str | None = None
        pickup_slot_start: datetime | None = None
        pickup_slot_end: datetime | None = None
        if payload.fulfillment_type == "DELIVERY":
            if not payload.address_id or payload.pickup_slot_id:
                raise HTTPException(
                    status_code=422,
                    detail="Choose one saved delivery address.",
                )
            address = connection.execute(
                """
                SELECT id, label, recipient_name, contact_mobile, address_line1,
                       address_line2, locality, city, state, pincode
                FROM addresses
                WHERE id = %s AND user_id = %s
                FOR UPDATE
                """,
                (payload.address_id, user.id),
            ).fetchone()
            if address is None:
                raise HTTPException(status_code=404, detail="Delivery address not found.")
            serviceability = connection.execute(
                """
                SELECT is_active FROM serviceable_pincodes
                WHERE pincode = %s
                FOR SHARE
                """,
                (address["pincode"],),
            ).fetchone()
            if serviceability is None or not serviceability["is_active"]:
                raise HTTPException(
                    status_code=422,
                    detail="Delivery is not available for this pincode.",
                )
            address_snapshot = {
                key: address[key]
                for key in (
                    "label",
                    "recipient_name",
                    "contact_mobile",
                    "address_line1",
                    "address_line2",
                    "locality",
                    "city",
                    "state",
                    "pincode",
                )
            }
        else:
            if not payload.pickup_slot_id or payload.address_id:
                raise HTTPException(
                    status_code=422,
                    detail="Choose one available pickup time.",
                )
            pickup_slot = connection.execute(
                """
                SELECT id, starts_at, ends_at, is_active
                FROM pickup_slots
                WHERE id = %s
                FOR UPDATE
                """,
                (payload.pickup_slot_id,),
            ).fetchone()
            if (
                pickup_slot is None
                or not pickup_slot["is_active"]
                or pickup_slot["starts_at"] <= datetime.now(timezone.utc)
            ):
                raise HTTPException(
                    status_code=422,
                    detail="That pickup slot is no longer available.",
                )
            pickup_slot_id = pickup_slot["id"]
            pickup_slot_start = pickup_slot["starts_at"]
            pickup_slot_end = pickup_slot["ends_at"]

        cart = connection.execute(
            "SELECT id FROM carts WHERE user_id = %s FOR UPDATE",
            (user.id,),
        ).fetchone()
        if cart is None:
            raise HTTPException(status_code=409, detail="Your basket is empty.")

        cart_items = connection.execute(
            """
            SELECT medicine_id, quantity
            FROM cart_items
            WHERE cart_id = %s
            ORDER BY medicine_id
            FOR UPDATE
            """,
            (cart["id"],),
        ).fetchall()
        if not cart_items:
            raise HTTPException(status_code=409, detail="Your basket is empty.")

        products = {
            product.medicine_id: product
            for product in get_products_by_ids(
                [item["medicine_id"] for item in cart_items]
            )
        }
        missing_ids = sorted(
            item["medicine_id"]
            for item in cart_items
            if item["medicine_id"] not in products
        )
        if missing_ids:
            raise HTTPException(
                status_code=409,
                detail="A medicine in your basket is no longer available in the catalog.",
            )

        order_lines: list[tuple[int, int, ProductRead, Decimal | None, Decimal | None]] = []
        subtotal = Decimal("0.00")
        subtotal_is_complete = True
        requires_pharmacist_review = False
        for item in cart_items:
            product = products[item["medicine_id"]]
            unit_price = (
                Decimal(str(product.mrp)).quantize(Decimal("0.01"))
                if product.mrp is not None
                else None
            )
            line_total = (
                unit_price * item["quantity"] if unit_price is not None else None
            )
            if line_total is None:
                subtotal_is_complete = False
            else:
                subtotal += line_total
            if product.prescription_required is not False:
                requires_pharmacist_review = True
            order_lines.append(
                (
                    item["medicine_id"],
                    item["quantity"],
                    product,
                    unit_price,
                    line_total,
                )
            )

        estimated_subtotal = subtotal if subtotal_is_complete else None
        connection.execute(
            """
            INSERT INTO orders (
                id, user_id, status, estimated_subtotal, currency_code,
                requires_pharmacist_review, customer_name_snapshot,
                customer_mobile_snapshot, customer_email_snapshot,
                fulfillment_type, delivery_address_snapshot,
                pickup_slot_id, pickup_slot_start, pickup_slot_end
            )
            VALUES (%s, %s, 'PENDING_REVIEW', %s, 'INR', %s, %s, %s, %s,
                    %s, %s, %s, %s, %s)
            """,
            (
                order_id,
                user.id,
                estimated_subtotal,
                requires_pharmacist_review,
                user.name,
                user.mobile,
                user.email,
                payload.fulfillment_type,
                Jsonb(address_snapshot) if address_snapshot is not None else None,
                pickup_slot_id,
                pickup_slot_start,
                pickup_slot_end,
            ),
        )
        for medicine_id, quantity, product, unit_price, line_total in order_lines:
            connection.execute(
                """
                INSERT INTO order_items (
                    id, order_id, medicine_id, product_name, generic_name,
                    composition, pack_size, quantity, reference_unit_price,
                    estimated_line_total, currency_code, regulatory_status,
                    prescription_required
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'INR', %s, %s)
                """,
                (
                    uuid4().hex,
                    order_id,
                    medicine_id,
                    product.name,
                    product.generic_name,
                    product.composition,
                    product.pack_size,
                    quantity,
                    unit_price,
                    line_total,
                    product.regulatory_status,
                    product.prescription_required,
                ),
            )
        connection.execute(
            """
            INSERT INTO order_status_history (id, order_id, status, message, created_by)
            VALUES (%s, %s, 'PENDING_REVIEW', %s, %s)
            """,
            (uuid4().hex, order_id, _INITIAL_STATUS_MESSAGE, user.id),
        )
        connection.execute("DELETE FROM cart_items WHERE cart_id = %s", (cart["id"],))
        connection.execute(
            "UPDATE carts SET updated_at = now() WHERE id = %s",
            (cart["id"],),
        )
        row = connection.execute(
            "SELECT * FROM orders WHERE id = %s",
            (order_id,),
        ).fetchone()
        return _build_order(connection, row)


@router.put("/{order_id}/pricing", response_model=OrderRead)
def confirm_order_pricing(
    order_id: str,
    payload: OrderPricingUpdate,
    staff_user: UserRead = Depends(require_roles("PHARMACIST", "STAFF", "ADMIN")),
) -> OrderRead:
    if not payload.availability_confirmed:
        raise HTTPException(
            status_code=422,
            detail="Confirm availability before setting payment-ready pricing.",
        )
    item_prices = {
        item.order_item_id: item.unit_price.quantize(Decimal("0.01"))
        for item in payload.items
    }
    if len(item_prices) != len(payload.items):
        raise HTTPException(status_code=422, detail="Order item prices must be unique.")

    with connect_database() as connection:
        order = connection.execute(
            "SELECT * FROM orders WHERE id = %s FOR UPDATE",
            (order_id,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        if order["status"] != "REVIEWED":
            raise HTTPException(
                status_code=409,
                detail="Only reviewed orders can be priced for payment.",
            )
        if (
            order["requires_pharmacist_review"]
            and staff_user.role not in {"PHARMACIST", "ADMIN"}
        ):
            raise HTTPException(
                status_code=403,
                detail="A pharmacist must review Rx or unknown-status items before payment.",
            )
        existing_payment = connection.execute(
            """
            SELECT 1
            FROM payments
            WHERE order_id = %s
              AND status IN (
                  'CREATED', 'PENDING', 'PAID', 'PARTIALLY_REFUNDED', 'REFUNDED'
              )
            LIMIT 1
            """,
            (order_id,),
        ).fetchone()
        if existing_payment is not None:
            raise HTTPException(
                status_code=409,
                detail="Pricing cannot change after a payment link or payment exists.",
            )
        order_items = connection.execute(
            """
            SELECT id, quantity
            FROM order_items
            WHERE order_id = %s
            FOR UPDATE
            """,
            (order_id,),
        ).fetchall()
        if {item["id"] for item in order_items} != set(item_prices):
            raise HTTPException(
                status_code=422,
                detail="Provide a final unit price for every order item.",
            )
        calculated_total = sum(
            (item_prices[item["id"]] * item["quantity"] for item in order_items),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        final_total = payload.final_total.quantize(Decimal("0.01"))
        if calculated_total != final_total:
            raise HTTPException(
                status_code=422,
                detail="Final total must equal the sum of the final item prices.",
            )

        for item_id, unit_price in item_prices.items():
            connection.execute(
                "UPDATE order_items SET final_unit_price = %s WHERE id = %s",
                (unit_price, item_id),
            )
        connection.execute(
            """
            UPDATE orders
            SET final_total = %s, payment_ready = TRUE,
                availability_confirmed = TRUE, updated_at = now()
            WHERE id = %s
            """,
            (final_total, order_id),
        )
        connection.execute(
            """
            INSERT INTO order_status_history (id, order_id, status, message, created_by)
            VALUES (%s, %s, 'REVIEWED', %s, %s)
            """,
            (
                uuid4().hex,
                order_id,
                "Pharmacy confirmed availability and final item prices.",
                staff_user.id,
            ),
        )
        updated = connection.execute(
            "SELECT * FROM orders WHERE id = %s",
            (order_id,),
        ).fetchone()
        return _build_order(connection, updated)


@router.get("", response_model=list[OrderRead])
def list_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    user: UserRead = Depends(get_current_user),
) -> list[OrderRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM orders
            WHERE user_id = %s
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (user.id, limit, offset),
        ).fetchall()
        return [_build_order(connection, row) for row in rows]


@router.get(
    "/review-queue",
    response_model=list[OrderRead],
    dependencies=[Depends(require_roles("PHARMACIST", "STAFF", "ADMIN"))],
)
def list_review_queue(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[OrderRead]:
    with connect_database() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM orders
            WHERE status = 'PENDING_REVIEW'
            ORDER BY created_at, id
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
        return [_build_order(connection, row) for row in rows]


@router.get("/{order_id}", response_model=OrderRead)
def get_order(
    order_id: str,
    user: UserRead = Depends(get_current_user),
) -> OrderRead:
    return _get_order(order_id, user.id)


@router.patch(
    "/{order_id}/status",
    response_model=OrderRead,
)
def update_order_status(
    order_id: str,
    payload: OrderStatusUpdate,
    user: UserRead = Depends(
        require_roles("PHARMACIST", "STAFF", "ADMIN")
    ),
) -> OrderRead:
    with connect_database() as connection:
        order = connection.execute(
            "SELECT * FROM orders WHERE id = %s FOR UPDATE",
            (order_id,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        if order["status"] != "PENDING_REVIEW":
            raise HTTPException(
                status_code=409,
                detail="Only orders awaiting review can be updated.",
            )

        message = payload.message.strip() if payload.message else ""
        if not message:
            message = _STATUS_MESSAGES[payload.status]
        connection.execute(
            """
            UPDATE orders
            SET status = %s, updated_at = now()
            WHERE id = %s
            """,
            (payload.status, order_id),
        )
        connection.execute(
            """
            INSERT INTO order_status_history (id, order_id, status, message, created_by)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (uuid4().hex, order_id, payload.status, message, user.id),
        )
        updated = connection.execute(
            "SELECT * FROM orders WHERE id = %s",
            (order_id,),
        ).fetchone()
        return _build_order(connection, updated)

from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from psycopg import Connection

from .auth import UserRead, get_current_user
from .catalog import ProductRead, get_products_by_ids
from .database import connect_database

router = APIRouter(prefix="/api/cart", tags=["cart"])


class CartItemInput(BaseModel):
    medicine_id: int = Field(ge=1)
    quantity: int = Field(ge=1)


class CartMergeRequest(BaseModel):
    merge_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    items: list[CartItemInput]


class CartItemChange(BaseModel):
    change: Literal[-1, 1]


class CartItemRead(BaseModel):
    medicine_id: int
    quantity: int
    product: ProductRead


class CartRead(BaseModel):
    items: list[CartItemRead]


def _ensure_cart(connection: Connection, user_id: str) -> str:
    row = connection.execute(
        """
        INSERT INTO carts (id, user_id)
        VALUES (%s, %s)
        ON CONFLICT (user_id) DO UPDATE SET updated_at = now()
        RETURNING id
        """,
        (uuid4().hex, user_id),
    ).fetchone()
    connection.execute("SELECT id FROM carts WHERE id = %s FOR UPDATE", (row["id"],))
    return row["id"]


def _validate_medicines(connection: Connection, medicine_ids: set[int]) -> None:
    if not medicine_ids:
        return
    rows = connection.execute(
        "SELECT medicine_id FROM medicines WHERE medicine_id = ANY(%s)",
        (list(medicine_ids),),
    ).fetchall()
    existing_ids = {row["medicine_id"] for row in rows}
    missing_ids = sorted(medicine_ids - existing_ids)
    if missing_ids:
        raise HTTPException(
            status_code=404,
            detail=f"Medicine not found: {', '.join(map(str, missing_ids))}.",
        )


def _read_cart(user_id: str) -> CartRead:
    with connect_database() as connection:
        cart = connection.execute(
            "SELECT id FROM carts WHERE user_id = %s",
            (user_id,),
        ).fetchone()
        if cart is None:
            return CartRead(items=[])
        rows = connection.execute(
            """
            SELECT medicine_id, quantity
            FROM cart_items
            WHERE cart_id = %s
            ORDER BY medicine_id
            """,
            (cart["id"],),
        ).fetchall()

    products = {
        product.medicine_id: product
        for product in get_products_by_ids([row["medicine_id"] for row in rows])
    }
    items = []
    for row in rows:
        product = products.get(row["medicine_id"])
        if product is None:
            raise HTTPException(
                status_code=409,
                detail="A medicine in this cart is no longer available in the catalog.",
            )
        items.append(
            CartItemRead(
                medicine_id=row["medicine_id"],
                quantity=row["quantity"],
                product=product,
            )
        )
    return CartRead(items=items)


@router.get("", response_model=CartRead)
def get_cart(user: UserRead = Depends(get_current_user)) -> CartRead:
    return _read_cart(user.id)


@router.post("/merge", response_model=CartRead)
def merge_cart(
    payload: CartMergeRequest,
    user: UserRead = Depends(get_current_user),
) -> CartRead:
    if not payload.items:
        return _read_cart(user.id)

    with connect_database() as connection:
        cart_id = _ensure_cart(connection, user.id)
        already_merged = connection.execute(
            """
            SELECT 1
            FROM cart_merge_operations
            WHERE cart_id = %s AND merge_id = %s
            """,
            (cart_id, payload.merge_id),
        ).fetchone()
        if already_merged is None:
            _validate_medicines(
                connection,
                {item.medicine_id for item in payload.items},
            )
            for item in payload.items:
                connection.execute(
                    """
                    INSERT INTO cart_items (cart_id, medicine_id, quantity)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (cart_id, medicine_id) DO UPDATE
                    SET quantity = cart_items.quantity + EXCLUDED.quantity,
                        updated_at = now()
                    """,
                    (cart_id, item.medicine_id, item.quantity),
                )
            connection.execute(
                """
                INSERT INTO cart_merge_operations (cart_id, merge_id)
                VALUES (%s, %s)
                """,
                (cart_id, payload.merge_id),
            )
    return _read_cart(user.id)


@router.post("/items/{medicine_id}/change", response_model=CartRead)
def change_cart_item(
    medicine_id: int,
    payload: CartItemChange,
    user: UserRead = Depends(get_current_user),
) -> CartRead:
    if medicine_id < 1:
        raise HTTPException(status_code=422, detail="Medicine ID must be positive.")

    with connect_database() as connection:
        _validate_medicines(connection, {medicine_id})
        cart_id = _ensure_cart(connection, user.id)
        row = connection.execute(
            """
            SELECT quantity
            FROM cart_items
            WHERE cart_id = %s AND medicine_id = %s
            FOR UPDATE
            """,
            (cart_id, medicine_id),
        ).fetchone()

        if payload.change == 1:
            connection.execute(
                """
                INSERT INTO cart_items (cart_id, medicine_id, quantity)
                VALUES (%s, %s, 1)
                ON CONFLICT (cart_id, medicine_id) DO UPDATE
                SET quantity = cart_items.quantity + 1,
                    updated_at = now()
                """,
                (cart_id, medicine_id),
            )
        elif row is not None and row["quantity"] == 1:
            connection.execute(
                "DELETE FROM cart_items WHERE cart_id = %s AND medicine_id = %s",
                (cart_id, medicine_id),
            )
        elif row is not None:
            connection.execute(
                """
                UPDATE cart_items
                SET quantity = quantity - 1, updated_at = now()
                WHERE cart_id = %s AND medicine_id = %s
                """,
                (cart_id, medicine_id),
            )
        connection.execute(
            "UPDATE carts SET updated_at = now() WHERE id = %s",
            (cart_id,),
        )
    return _read_cart(user.id)

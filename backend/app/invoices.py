from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from uuid import uuid4
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from psycopg.types.json import Jsonb
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus.flowables import Flowable
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .auth import UserRead, get_current_user
from .database import connect_database

router = APIRouter(prefix="/api/orders", tags=["invoices"])


class InvoicePdfSnapshot(BaseModel):
    id: str
    order_id: str
    revision: int
    invoice_number: str
    customer_snapshot: dict[str, object]
    total_amount: Decimal | None
    currency_code: str
    prices_are_estimates: bool
    pdf_filename: str
    created_at: datetime


class InvoicePdfItem(BaseModel):
    product_name: str
    composition: str | None
    pack_size: str | None
    quantity: int
    unit_price: Decimal | None
    line_total: Decimal | None
    prices_are_estimates: bool
    batch_number: str | None
    mfg_date: date | None
    expiry_date: date | None


def _text(value: object | None) -> str:
    if value is None or value == "":
        return "Not supplied"
    if isinstance(value, datetime):
        return value.astimezone().strftime("%d %b %Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    return str(value)


def _money(value: Decimal | None) -> str:
    return "Not available" if value is None else f"INR {value:.2f}"


def _render_pdf(
    invoice: InvoicePdfSnapshot,
    items: list[InvoicePdfItem],
) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=10 * mm,
        leftMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"Pro-forma order document {invoice.invoice_number}",
        author="Carewell Pharmacy",
    )
    styles = getSampleStyleSheet()
    title = styles["Title"]
    title.textColor = colors.HexColor("#183F39")
    body = styles["BodyText"]
    body.fontSize = 8
    body.leading = 11
    small = styles["BodyText"]
    small.fontSize = 6.4
    small.leading = 8

    customer = invoice.customer_snapshot
    address_value = customer.get("address")
    address = address_value if isinstance(address_value, dict) else {}
    story: list[Flowable] = [
        Paragraph("PRO-FORMA ORDER DOCUMENT", title),
        Paragraph(
            "<b>NOT A TAX INVOICE.</b> This provisional document is not a "
            "confirmed sale. Pharmacy confirmation, final stock and any "
            "applicable tax details must be verified.",
            body,
        ),
        Spacer(1, 4 * mm),
    ]
    customer_lines = [
        f"<b>Document:</b> {escape(invoice.invoice_number)} "
        f"(revision {invoice.revision})",
        f"<b>Order:</b> {escape(invoice.order_id[:8].upper())}",
        f"<b>Created:</b> {escape(_text(invoice.created_at))}",
        f"<b>Customer:</b> {escape(_text(customer.get('name')))}",
        f"<b>Mobile:</b> {escape(_text(customer.get('mobile')))}",
        f"<b>Email:</b> {escape(_text(customer.get('email')))}",
    ]
    if customer.get("fulfillment_type") == "DELIVERY":
        for key in (
            "recipient_name",
            "contact_mobile",
            "address_line1",
            "address_line2",
            "locality",
            "city",
            "state",
            "pincode",
        ):
            customer_lines.append(
                f"<b>{escape(key.replace('_', ' ').title())}:</b> "
                f"{escape(_text(address.get(key)))}"
            )
    else:
        customer_lines.append(
            "<b>Fulfillment:</b> Pharmacy pickup — "
            f"{escape(_text(customer.get('pickup_slot_start')))} to "
            f"{escape(_text(customer.get('pickup_slot_end')))}"
        )
    story.append(Paragraph("<br/>".join(customer_lines), body))
    story.append(Spacer(1, 5 * mm))

    table_rows: list[list[object]] = [[
        "Item",
        "Pack",
        "Qty",
        "Unit price",
        "Line total",
        "Composition",
        "Batch",
        "MFG",
        "Expiry",
    ]]
    for item in items:
        item_name = escape(_text(item.product_name))
        composition = escape(_text(item.composition))
        if item.prices_are_estimates:
            composition += "<br/><font size='5'>Price is a reference estimate</font>"
        table_rows.append([
            Paragraph(item_name, small),
            Paragraph(escape(_text(item.pack_size)), small),
            str(item.quantity),
            _money(item.unit_price),
            _money(item.line_total),
            Paragraph(composition, small),
            Paragraph(escape(_text(item.batch_number)), small),
            Paragraph(escape(_text(item.mfg_date)), small),
            Paragraph(escape(_text(item.expiry_date)), small),
        ])
    widths = [42 * mm, 22 * mm, 10 * mm, 24 * mm, 25 * mm, 42 * mm, 24 * mm, 18 * mm, 18 * mm]
    table = Table(table_rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7F2EF")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#183F39")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 6.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B8CBC5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FBFA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([
        table,
        Spacer(1, 4 * mm),
        Paragraph(
            f"<b>{'Final pharmacy-confirmed total' if not invoice.prices_are_estimates else 'Estimated reference subtotal'}:</b> "
            f"{escape(_money(invoice.total_amount))}",
            body,
        ),
        Spacer(1, 2 * mm),
        Paragraph(
            "Composition shown is catalog text and has not been verified. "
            "Batch, manufacturing date, and expiry are shown as not supplied "
            "unless verified batch data is later recorded. No payment "
            "credentials are included in this document.",
            small,
        ),
    ])
    document.build(story)
    return buffer.getvalue()


@router.get("/{order_id}/invoice.pdf")
def download_invoice(
    order_id: str,
    user: UserRead = Depends(get_current_user),
) -> Response:
    with connect_database() as connection:
        order = connection.execute(
            """
            SELECT o.*, u.name, u.mobile, u.email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE o.id = %s AND o.user_id = %s
            FOR UPDATE OF o
            """,
            (order_id, user.id),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")

        invoice = connection.execute(
            """
            SELECT id, order_id, revision, invoice_number, customer_snapshot,
                   total_amount, currency_code, prices_are_estimates,
                   pdf_filename, created_at, order_updated_at_snapshot
            FROM invoices
            WHERE order_id = %s
            ORDER BY revision DESC
            LIMIT 1
            """,
            (order_id,),
        ).fetchone()
        if invoice is None or invoice["order_updated_at_snapshot"] != order["updated_at"]:
            address = order["delivery_address_snapshot"]
            customer_snapshot = {
                "name": order["customer_name_snapshot"] or order["name"],
                "mobile": order["customer_mobile_snapshot"] or order["mobile"],
                "email": order["customer_email_snapshot"] or order["email"],
                "fulfillment_type": order["fulfillment_type"],
                "address": address,
                "pickup_slot_start": (
                    order["pickup_slot_start"].isoformat()
                    if order["pickup_slot_start"] is not None
                    else None
                ),
                "pickup_slot_end": (
                    order["pickup_slot_end"].isoformat()
                    if order["pickup_slot_end"] is not None
                    else None
                ),
            }
            invoice_id = uuid4().hex
            revision = 1 if invoice is None else invoice["revision"] + 1
            invoice_number = f"PF-{datetime.now().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
            prices_are_estimates = order["final_total"] is None
            total_amount = (
                order["final_total"]
                if order["final_total"] is not None
                else order["estimated_subtotal"]
            )
            filename = f"carewell-proforma-{order_id[:8]}-r{revision}.pdf"
            invoice = connection.execute(
                """
                INSERT INTO invoices (
                    id, order_id, revision, invoice_number, customer_snapshot,
                    total_amount, currency_code, prices_are_estimates,
                    pdf_filename, order_updated_at_snapshot
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, order_id, revision, invoice_number,
                          customer_snapshot, total_amount, currency_code,
                          prices_are_estimates, pdf_filename, created_at,
                          order_updated_at_snapshot
                """,
                (
                    invoice_id,
                    order_id,
                    revision,
                    invoice_number,
                    Jsonb(customer_snapshot),
                    total_amount,
                    order["currency_code"],
                    prices_are_estimates,
                    filename,
                    order["updated_at"],
                ),
            ).fetchone()
            order_items = connection.execute(
                """
                SELECT product_name, composition, pack_size, quantity,
                       reference_unit_price, final_unit_price,
                       estimated_line_total, batch_number, mfg_date, expiry_date
                FROM order_items
                WHERE order_id = %s
                ORDER BY created_at, id
                """,
                (order_id,),
            ).fetchall()
            for item in order_items:
                unit_price = (
                    item["final_unit_price"]
                    if item["final_unit_price"] is not None
                    else item["reference_unit_price"]
                )
                line_total = (
                    unit_price * item["quantity"]
                    if unit_price is not None
                    else item["estimated_line_total"]
                )
                connection.execute(
                    """
                    INSERT INTO invoice_items (
                        id, invoice_id, product_name, composition, pack_size,
                        quantity, unit_price, line_total, prices_are_estimates,
                        batch_number, mfg_date, expiry_date
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        uuid4().hex,
                        invoice["id"],
                        item["product_name"],
                        item["composition"],
                        item["pack_size"],
                        item["quantity"],
                        unit_price,
                        line_total,
                        item["final_unit_price"] is None,
                        item["batch_number"],
                        item["mfg_date"],
                        item["expiry_date"],
                    ),
                )

        items = connection.execute(
            """
            SELECT product_name, composition, pack_size, quantity, unit_price,
                   line_total, prices_are_estimates, batch_number, mfg_date,
                   expiry_date
            FROM invoice_items
            WHERE invoice_id = %s
            ORDER BY created_at, id
            """,
            (invoice["id"],),
        ).fetchall()
        invoice_document = InvoicePdfSnapshot.model_validate(invoice)
        invoice_items = [
            InvoicePdfItem.model_validate(item) for item in items
        ]
        pdf = _render_pdf(invoice_document, invoice_items)

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{invoice_document.pdf_filename}"',
            "Cache-Control": "private, no-store",
        },
    )

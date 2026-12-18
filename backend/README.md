# Pharmacy AI API

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Configure PostgreSQL in this backend directory's `.env` before starting the
API. Copy `.env.example` if there is not already an `.env`, then set
`PGPASSWORD` to the local PostgreSQL role password. Defaults target `localhost:5432`, database
`carewell_db`, role `postgres`, and schema `public`. A `DATABASE_URL` variable
can be used instead of the individual `PG*` settings. Never commit or share the
database password.

On first startup, the backend connects to the maintenance database, creates
`carewell_db` when missing, then creates the configured schema, medicine, account, cart, order, address,
serviceability, pickup, payment, refund, and invoice tables. Existing schemas
are extended with idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`
statements. The
PostgreSQL role must be allowed to create databases and schemas.

The API is available at `http://127.0.0.1:8000`. Its base URL returns service
information; use `/docs` for the OpenAPI UI, `/health` for the health check,
`GET /api/departments` for medicine categories, `GET /api/products` to
search/filter medicines, and `GET /api/products/{medicine_id}` for medicine
details. Account endpoints use mobile-number OTP: request with
`POST /api/auth/request-otp`, verify with `POST /api/auth/verify-otp`, then use
the returned bearer token for `/api/me` and `POST /api/auth/logout`.
Authenticated customers can use `GET /api/cart` to restore a saved basket,
`POST /api/cart/merge` to merge the current anonymous basket on sign-in, and
`POST /api/cart/items/{medicine_id}/change` with a change of `1` or `-1` to
adjust a saved item. Merge requests are idempotent per cart and merge ID.
Signed-in baskets are stored in PostgreSQL; anonymous baskets remain in memory
until sign-in. Basket prices still use reference MRP only, not verified
Carewell stock or checkout pricing.

Signed-in customers can save addresses through `GET/POST /api/addresses`,
`PATCH /api/addresses/{address_id}`, and `DELETE /api/addresses/{address_id}`.
Delivery addresses require a six-digit Indian pincode. Check one with
`GET /api/serviceability/{pincode}`. The serviceability table starts empty:
delivery is blocked until an authorized pharmacist, staff member, or admin
adds coverage with `PUT /api/serviceability/pincodes` (or sets `is_active` to
false to disable a pincode). Staff can review configured coverage through
`GET /api/serviceability/pincodes`. No delivery coverage is assumed.

Pickup slots are listed through `GET /api/pickup-slots`. Authorized staff manage
them with `POST /api/pickup-slots`, `PATCH /api/pickup-slots/{slot_id}`, and
`DELETE /api/pickup-slots/{slot_id}`; staff can review upcoming and recently
expired slots through `GET /api/pickup-slots/manage`. Slot timestamps must
include an explicit timezone offset and be in the future. Slots deliberately
have no order-cap field or per-slot order limit.

Submit the saved basket to `POST /api/orders` with exactly one fulfillment
selection: `{"fulfillment_type":"DELIVERY","address_id":"..."}` or
`{"fulfillment_type":"PICKUP","pickup_slot_id":"..."}`. The API rechecks
serviceability or slot availability during order creation, snapshots the
selected destination/time and customer details, snapshots catalog item details
and reference MRP, and clears the saved basket in the same transaction. The
request remains non-binding with status `PENDING_REVIEW`; reference prices and
availability are unconfirmed, and Rx/unknown-prescription items are flagged
for pharmacist review. `GET /api/orders` lists the customer's order history and
`GET /api/orders/{order_id}` returns one of their orders.

Authorized pharmacists, staff, and admins can view
`GET /api/orders/review-queue` and update a pending request through
`PATCH /api/orders/{order_id}/status` to `REVIEWED`, `REJECTED`, or `CANCELLED`.
Each status update is recorded. A reviewed request is not payment-ready until
staff confirms item-level prices and availability with
`PUT /api/orders/{order_id}/pricing`; the submitted total must equal the sum of
all final item prices. This preserves the pending-request model and prevents
charging reference MRP or estimated stock.
The pricing request contains `final_total`, `availability_confirmed: true`,
and an `items` array of every `{order_item_id, unit_price}` from the review
queue response. Orders flagged for Rx or unknown prescription status require a
pharmacist or admin to set final pricing. Pricing cannot be changed after a
payment link or payment has been created.

Razorpay hosted payment links are created with
`POST /api/orders/{order_id}/payments` only after that explicit pricing and
availability confirmation. Set `RAZORPAY_KEY_ID`,
`RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in the backend `.env`.
Configure Razorpay to send signed events to
`POST /api/payments/razorpay/webhook`; payment and refund changes are applied
only from signature-verified events (or the immediate provider response).
`GET /api/orders/{order_id}/payments` exposes status and provider references.
Staff create a full or partial refund with
`POST /api/orders/{order_id}/refunds`; the request body may include `amount`
and `reason`. Only provider IDs, amounts, and statuses are stored, never card
numbers, CVVs, bank credentials, or payment tokens. Without gateway
credentials, payment creation returns an explicit configuration error.

Customers can download a generated PDF at
`GET /api/orders/{order_id}/invoice.pdf`. These are versioned pro-forma
documents, not tax invoices or confirmed sales. The PDF snapshots customer,
order, item, price, composition, batch, MFG, and expiry fields. The current
reference catalog does not contain verified batch/MFG/expiry data or final
prices, so missing values are explicitly shown as not supplied and estimates
are labeled. Catalog composition text is not represented as verified pharmacy
data. Do not populate missing medicine metadata with invented values.

Use `POST /api/chat` to send a chat message.

For local development, set `APP_ENV=development` and
`PHARMACY_OTP_MODE=local`. The request response includes a development OTP so
the flow can be tested without SMS. This mode is refused outside development;
it is not real SMS delivery and must not be used in production. No SMS provider
has been configured yet.

`GET /api/products` returns at most 50 products by default and accepts
`limit` values up to 100 and an `offset` for paging. Search splits the query
into terms and requires each term to match at least one source field, including
medicine name, generic name, disease, or supplied description. When all terms
match a medicine name, results are limited to those name matches; otherwise
search falls back to the other catalog text fields. Product-list responses omit
the long supplied description; product details include it.
Search is text matching only and does not interpret lab reports or diagnose.

The `medicines` table uses the source-file column names directly, plus a
PostgreSQL-generated `medicine_id`. The source `medicine_id` values in the
workbook are ignored. Other source fields are stored unchanged as text; images,
manufacturer, and category fields are not split into separate tables. A blank
prescription value remains blank, and no stock or batch data is fabricated.

From the backend directory, import both supplied files with:

```powershell
python -m app.medicine_import "..\Processed Schema\Carewell_medicine_db.xlsx" "..\Processed Schema\medicines_part2.csv"
```

The importer validates exact source headers and writes both files in a single
transaction. Re-running it updates a row when its `med_url` already exists.
Rows without both `med_name` and `med_url` are skipped only when the remaining
data is blank or is the workbook's known autofilled manufacturer-origin value;
other populated rows without identifiers cause an error.

The local web client is allowed to call the API from ports `localhost:8081`
and `127.0.0.1:8081`. Set `PHARMACY_CORS_ORIGINS` to a comma-separated list
of web origins when deploying the API.

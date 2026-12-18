import os
import re
from pathlib import Path

from dotenv import load_dotenv
from psycopg import Connection, connect, sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import DuplicateDatabase
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

_SCHEMA_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*$")
_TABLE_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS medicines (
        medicine_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        disease_name TEXT,
        disease_url TEXT,
        med_name TEXT,
        med_url TEXT UNIQUE,
        price TEXT,
        prescription_required TEXT,
        drug_varient TEXT,
        drug_manufacturer TEXT,
        drug_manufacturer_origin TEXT,
        drug_content TEXT,
        generic_name TEXT,
        img_urls TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS medicines_name_idx ON medicines(lower(med_name))",
    "CREATE INDEX IF NOT EXISTS medicines_generic_name_idx ON medicines(lower(generic_name))",
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        mobile TEXT NOT NULL UNIQUE,
        name TEXT,
        email TEXT,
        role TEXT NOT NULL DEFAULT 'CUSTOMER'
            CHECK (role IN ('CUSTOMER', 'PHARMACIST', 'STAFF', 'ADMIN')),
        language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN', 'HI')),
        large_text BOOLEAN NOT NULL DEFAULT FALSE,
        dark_mode BOOLEAN NOT NULL DEFAULT FALSE,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        consent_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS otp_challenges (
        id TEXT PRIMARY KEY,
        mobile TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        expires_at TIMESTAMPTZ NOT NULL,
        consumed_at TIMESTAMPTZ,
        attempts SMALLINT NOT NULL DEFAULT 0
            CHECK (attempts BETWEEN 0 AND 5),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS otp_challenges_mobile_created_idx ON otp_challenges(mobile, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS auth_sessions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TIMESTAMPTZ NOT NULL,
        revoked_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS auth_sessions_user_id_idx ON auth_sessions(user_id)",
    """
    CREATE TABLE IF NOT EXISTS carts (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cart_items (
        cart_id TEXT NOT NULL REFERENCES carts(id) ON DELETE CASCADE,
        medicine_id BIGINT NOT NULL REFERENCES medicines(medicine_id) ON DELETE CASCADE,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (cart_id, medicine_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cart_merge_operations (
        cart_id TEXT NOT NULL REFERENCES carts(id) ON DELETE CASCADE,
        merge_id TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (cart_id, merge_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
            CHECK (status IN ('PENDING_REVIEW', 'REVIEWED', 'REJECTED', 'CANCELLED')),
        estimated_subtotal NUMERIC(12, 2),
        currency_code TEXT NOT NULL DEFAULT 'INR',
        requires_pharmacist_review BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS orders_user_created_idx ON orders(user_id, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS order_items (
        id TEXT PRIMARY KEY,
        order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        medicine_id BIGINT REFERENCES medicines(medicine_id) ON DELETE SET NULL,
        product_name TEXT NOT NULL,
        generic_name TEXT,
        pack_size TEXT,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        reference_unit_price NUMERIC(12, 2),
        estimated_line_total NUMERIC(12, 2),
        currency_code TEXT NOT NULL DEFAULT 'INR',
        regulatory_status TEXT NOT NULL
            CHECK (regulatory_status IN ('OTC', 'Rx', 'Unknown')),
        prescription_required BOOLEAN,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS order_items_order_id_idx ON order_items(order_id)",
    """
    CREATE TABLE IF NOT EXISTS order_status_history (
        id TEXT PRIMARY KEY,
        order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        status TEXT NOT NULL
            CHECK (status IN ('PENDING_REVIEW', 'REVIEWED', 'REJECTED', 'CANCELLED')),
        message TEXT NOT NULL,
        created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS order_status_history_order_idx ON order_status_history(order_id, created_at)",
    """
    CREATE TABLE IF NOT EXISTS addresses (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        label TEXT NOT NULL,
        recipient_name TEXT NOT NULL,
        contact_mobile TEXT NOT NULL,
        address_line1 TEXT NOT NULL,
        address_line2 TEXT,
        locality TEXT NOT NULL,
        city TEXT NOT NULL,
        state TEXT NOT NULL,
        pincode CHAR(6) NOT NULL CHECK (pincode ~ '^[0-9]{6}$'),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS addresses_user_idx ON addresses(user_id, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS serviceable_pincodes (
        pincode CHAR(6) PRIMARY KEY CHECK (pincode ~ '^[0-9]{6}$'),
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        note TEXT,
        updated_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pickup_slots (
        id TEXT PRIMARY KEY,
        starts_at TIMESTAMPTZ NOT NULL,
        ends_at TIMESTAMPTZ NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CHECK (ends_at > starts_at)
    )
    """,
    "CREATE INDEX IF NOT EXISTS pickup_slots_active_start_idx ON pickup_slots(starts_at) WHERE is_active = TRUE",
    """
    CREATE TABLE IF NOT EXISTS payments (
        id TEXT PRIMARY KEY,
        order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        provider TEXT NOT NULL CHECK (provider IN ('RAZORPAY')),
        provider_payment_link_id TEXT NOT NULL UNIQUE,
        provider_payment_id TEXT,
        checkout_url TEXT NOT NULL,
        amount_paise BIGINT NOT NULL CHECK (amount_paise > 0),
        currency_code TEXT NOT NULL DEFAULT 'INR',
        status TEXT NOT NULL
            CHECK (status IN ('CREATED', 'PENDING', 'PAID', 'FAILED', 'CANCELLED', 'REFUNDED', 'PARTIALLY_REFUNDED')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS payments_order_created_idx ON payments(order_id, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS refunds (
        id TEXT PRIMARY KEY,
        payment_id TEXT NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
        provider_refund_id TEXT UNIQUE,
        amount_paise BIGINT NOT NULL CHECK (amount_paise > 0),
        status TEXT NOT NULL
            CHECK (status IN ('PENDING', 'PROCESSED', 'FAILED')),
        reason TEXT,
        created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS payment_webhook_events (
        provider_event_id TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,
        received_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS invoices (
        id TEXT PRIMARY KEY,
        order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL CHECK (revision > 0),
        invoice_number TEXT NOT NULL UNIQUE,
        document_type TEXT NOT NULL DEFAULT 'PRO_FORMA'
            CHECK (document_type = 'PRO_FORMA'),
        customer_snapshot JSONB NOT NULL,
        total_amount NUMERIC(12, 2),
        currency_code TEXT NOT NULL DEFAULT 'INR',
        prices_are_estimates BOOLEAN NOT NULL DEFAULT TRUE,
        pdf_filename TEXT NOT NULL,
        mime_type TEXT NOT NULL DEFAULT 'application/pdf',
        order_updated_at_snapshot TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (order_id, revision)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS invoice_items (
        id TEXT PRIMARY KEY,
        invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
        product_name TEXT NOT NULL,
        composition TEXT,
        pack_size TEXT,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        unit_price NUMERIC(12, 2),
        line_total NUMERIC(12, 2),
        prices_are_estimates BOOLEAN NOT NULL,
        batch_number TEXT,
        mfg_date DATE,
        expiry_date DATE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS invoice_items_invoice_idx ON invoice_items(invoice_id, created_at, id)",
)

_MIGRATION_STATEMENTS = (
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS customer_name_snapshot TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS customer_mobile_snapshot TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS customer_email_snapshot TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS fulfillment_type TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_address_snapshot JSONB",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS pickup_slot_id TEXT",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS pickup_slot_start TIMESTAMPTZ",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS pickup_slot_end TIMESTAMPTZ",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS final_total NUMERIC(12, 2)",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_ready BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS availability_confirmed BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS composition TEXT",
    "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS final_unit_price NUMERIC(12, 2)",
    "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS batch_number TEXT",
    "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS mfg_date DATE",
    "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS expiry_date DATE",
)


def _connection_settings() -> dict[str, str]:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        settings = conninfo_to_dict(database_url)
        settings.setdefault("dbname", os.getenv("PGDATABASE", "carewell_db"))
        return settings

    return {
        "host": os.getenv("PGHOST", "localhost"),
        "port": os.getenv("PGPORT", "5432"),
        "dbname": os.getenv("PGDATABASE", "carewell_db"),
        "user": os.getenv("PGUSER", "postgres"),
        "password": os.getenv("PGPASSWORD", ""),
    }


def _database_name(settings: dict[str, str]) -> str:
    database_name = settings.get("dbname") or "carewell_db"
    if not database_name.strip():
        raise ValueError("A PostgreSQL database name must be configured.")
    return database_name


def connect_database(schema: str | None = None) -> Connection:
    target_schema = schema or os.getenv("PHARMACY_DB_SCHEMA", "public")
    if not _SCHEMA_PATTERN.fullmatch(target_schema):
        raise ValueError("PHARMACY_DB_SCHEMA must be a lowercase PostgreSQL identifier.")

    settings = _connection_settings()
    settings["options"] = f"-c search_path={target_schema}"
    return connect(**settings, row_factory=dict_row)


def ensure_database_exists() -> None:
    settings = _connection_settings()
    database_name = _database_name(settings)
    maintenance_database = os.getenv("PHARMACY_MAINTENANCE_DB", "postgres")
    if database_name == maintenance_database:
        return

    settings["dbname"] = maintenance_database
    with connect(**settings, autocommit=True, row_factory=dict_row) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (database_name,),
        ).fetchone()
        if exists:
            return

        try:
            connection.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name))
            )
        except DuplicateDatabase:
            pass


def initialize_database() -> None:
    ensure_database_exists()
    schema = os.getenv("PHARMACY_DB_SCHEMA", "public")
    if not _SCHEMA_PATTERN.fullmatch(schema):
        raise ValueError("PHARMACY_DB_SCHEMA must be a lowercase PostgreSQL identifier.")

    with connect_database(schema="public") as connection:
        connection.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))
        )

    with connect_database(schema=schema) as connection:
        for statement in _TABLE_STATEMENTS:
            connection.execute(statement)
        for statement in _MIGRATION_STATEMENTS:
            connection.execute(statement)

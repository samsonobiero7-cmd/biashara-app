import hashlib
from pathlib import Path

from database import get_db_connection


def create_biashara_database(schema_fingerprint=None):
    if schema_fingerprint is None:
        schema_fingerprint = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS biashara_schema_versions (
                    component TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute(
                "SELECT fingerprint FROM biashara_schema_versions WHERE component = %s",
                ("core",),
            )
            current_version = cursor.fetchone()
            if current_version and current_version["fingerprint"] == schema_fingerprint:
                conn.commit()
                return
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS businesses (
                    business_id BIGSERIAL PRIMARY KEY,
                    owner_email TEXT NOT NULL,
                    business_name TEXT NOT NULL,
                    business_type TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    product_id BIGSERIAL PRIMARY KEY,
                    business_id BIGINT NOT NULL REFERENCES businesses(business_id),
                    product_name TEXT NOT NULL,
                    buying_price DOUBLE PRECISION NOT NULL DEFAULT 0,
                    selling_price DOUBLE PRECISION NOT NULL DEFAULT 0,
                    stock_quantity DOUBLE PRECISION NOT NULL DEFAULT 0,
                    reorder_level DOUBLE PRECISION NOT NULL DEFAULT 5,
                    quantity_unit TEXT NOT NULL DEFAULT 'item',
                    offline_product_id UUID
                )
            """)
            cursor.execute("""
                ALTER TABLE products
                ADD COLUMN IF NOT EXISTS quantity_unit TEXT NOT NULL DEFAULT 'item'
            """)
            cursor.execute("""
                ALTER TABLE products
                ADD COLUMN IF NOT EXISTS offline_product_id UUID
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_products_offline_product_id
                ON products (offline_product_id)
                WHERE offline_product_id IS NOT NULL
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sales (
                    sale_id BIGSERIAL PRIMARY KEY,
                    business_id BIGINT NOT NULL REFERENCES businesses(business_id),
                    sale_date TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    total_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
                    payment_method TEXT NOT NULL DEFAULT 'Cash',
                    payment_reference TEXT,
                    offline_sale_id UUID
                )
            """)
            cursor.execute("""
                ALTER TABLE sales
                ADD COLUMN IF NOT EXISTS offline_sale_id UUID
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_offline_sale_id
                ON sales (offline_sale_id)
                WHERE offline_sale_id IS NOT NULL
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sale_items (
                    sale_item_id BIGSERIAL PRIMARY KEY,
                    sale_id BIGINT NOT NULL REFERENCES sales(sale_id),
                    product_id BIGINT NOT NULL REFERENCES products(product_id),
                    quantity DOUBLE PRECISION NOT NULL,
                    unit_price DOUBLE PRECISION NOT NULL,
                    unit_buying_price DOUBLE PRECISION,
                    quantity_unit TEXT
                )
            """)
            cursor.execute("""
                ALTER TABLE sale_items
                ADD COLUMN IF NOT EXISTS unit_buying_price DOUBLE PRECISION
            """)
            cursor.execute("""
                ALTER TABLE sale_items
                ADD COLUMN IF NOT EXISTS quantity_unit TEXT
            """)
            cursor.execute("""
                UPDATE sale_items si
                SET unit_buying_price = p.buying_price,
                    quantity_unit = p.quantity_unit
                FROM products p
                WHERE p.product_id = si.product_id
                  AND (si.unit_buying_price IS NULL OR si.quantity_unit IS NULL)
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    expense_id BIGSERIAL PRIMARY KEY,
                    business_id BIGINT NOT NULL REFERENCES businesses(business_id),
                    expense_date TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    category TEXT NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    description TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    purchase_id BIGSERIAL PRIMARY KEY,
                    business_id BIGINT NOT NULL REFERENCES businesses(business_id),
                    purchase_date TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    total_cost DOUBLE PRECISION NOT NULL DEFAULT 0,
                    notes TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS purchase_items (
                    purchase_item_id BIGSERIAL PRIMARY KEY,
                    purchase_id BIGINT NOT NULL REFERENCES purchases(purchase_id),
                    product_id BIGINT NOT NULL REFERENCES products(product_id),
                    quantity_added DOUBLE PRECISION NOT NULL,
                    unit_buying_price DOUBLE PRECISION NOT NULL,
                    quantity_unit TEXT
                )
            """)
            cursor.execute("""
                ALTER TABLE purchase_items
                ADD COLUMN IF NOT EXISTS quantity_unit TEXT
            """)
            cursor.execute("""
                UPDATE purchase_items pi
                SET quantity_unit = p.quantity_unit
                FROM products p
                WHERE p.product_id = pi.product_id
                  AND pi.quantity_unit IS NULL
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS business_fields (
                    field_id BIGSERIAL PRIMARY KEY,
                    business_id BIGINT NOT NULL REFERENCES businesses(business_id),
                    field_name TEXT NOT NULL,
                    UNIQUE (business_id, field_name)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS product_field_values (
                    product_id BIGINT NOT NULL REFERENCES products(product_id),
                    field_id BIGINT NOT NULL REFERENCES business_fields(field_id),
                    field_value TEXT NOT NULL,
                    PRIMARY KEY (product_id, field_id)
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_businesses_owner_email_id
                ON businesses (owner_email, business_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_business_name
                ON products (business_id, product_name)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_sales_business_date
                ON sales (business_id, sale_date DESC)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_sale_items_sale_id
                ON sale_items (sale_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_expenses_business_date
                ON expenses (business_id, expense_date DESC)
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_unique_payment_ref
                ON sales (business_id, payment_reference)
                WHERE payment_reference IS NOT NULL AND BTRIM(payment_reference) <> ''
            """)
            cursor.execute("""
                CREATE OR REPLACE VIEW daily_sales_view AS
                SELECT
                    s.sale_id,
                    s.business_id,
                    s.sale_date::date AS sale_day,
                    s.sale_date,
                    p.product_name,
                    si.quantity,
                    si.unit_price,
                    COALESCE(si.unit_buying_price, p.buying_price) AS buying_price,
                    si.quantity * si.unit_price AS total,
                    si.quantity * (
                        si.unit_price - COALESCE(si.unit_buying_price, p.buying_price, 0)
                    )
                        AS estimated_profit,
                    CASE
                        WHEN s.payment_method = 'Cash'
                         AND NULLIF(BTRIM(s.payment_reference), '') IS NOT NULL
                        THEN 'M-Pesa'
                        ELSE s.payment_method
                    END AS payment_method,
                    NULLIF(BTRIM(s.payment_reference), '') AS payment_reference,
                    COALESCE(si.quantity_unit, p.quantity_unit) AS quantity_unit
                FROM sales s
                JOIN sale_items si ON s.sale_id = si.sale_id
                JOIN products p ON si.product_id = p.product_id
            """)
            cursor.execute("""
                CREATE OR REPLACE VIEW daily_business_summary AS
                SELECT
                    b.business_id,
                    b.owner_email,
                    b.business_name,
                    COUNT(DISTINCT s.sale_id) AS total_transactions,
                    SUM(s.total_amount) AS total_revenue,
                    (SELECT SUM(e.amount) FROM expenses e
                     WHERE e.business_id = b.business_id) AS total_expenses,
                    (SELECT SUM(p.total_cost) FROM purchases p
                     WHERE p.business_id = b.business_id) AS total_restock_cost
                FROM businesses b
                LEFT JOIN sales s ON s.business_id = b.business_id
                GROUP BY b.business_id, b.owner_email, b.business_name
            """)
            cursor.execute(
                """
                INSERT INTO biashara_schema_versions (component, fingerprint, updated_at)
                VALUES (%s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (component) DO UPDATE
                SET fingerprint = EXCLUDED.fingerprint,
                    updated_at = CURRENT_TIMESTAMP
                """,
                ("core", schema_fingerprint),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

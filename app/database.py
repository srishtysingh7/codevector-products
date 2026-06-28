import os
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL environment variable is not set.\n"
        "Set it to your Neon/Supabase/PostgreSQL connection string.\n"
        "Example: postgresql://user:password@host/dbname?sslmode=require"
    )


def get_db_connection():
    """Return a new psycopg2 connection. Caller must close it."""
    conn = psycopg2.connect(DATABASE_URL)
    return conn


def init_db():
    """
    Create the products table and indexes if they don't exist.
    Called once on startup.
    """
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id          BIGSERIAL PRIMARY KEY,
                    name        TEXT        NOT NULL,
                    category    TEXT        NOT NULL,
                    price       NUMERIC(10, 2) NOT NULL,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """)

            # Composite index for our keyset pagination query:
            # ORDER BY created_at DESC, id DESC
            # WHERE created_at <= :snapshot AND category = :cat
            # This index covers both the filter and the sort in one shot.
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_pagination
                ON products (created_at DESC, id DESC)
            """)

            # Index for category filtering
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_category_pagination
                ON products (category, created_at DESC, id DESC)
            """)

            conn.commit()
            print("✅ Database schema initialized.")
    finally:
        conn.close()

"""
Seed script: generates 200,000 products and bulk-inserts them.

Fast approach:
  - Build all rows in Python (in memory) — avoids 200k round-trips
  - Use psycopg2's execute_values() which sends a single multi-row INSERT
    batched in chunks. This is 50-100x faster than inserting one row at a time.

Usage:
  DATABASE_URL=<your_url> python scripts/seed.py
"""

import os
import random
import time
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import execute_values

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("Set DATABASE_URL before running seed.py")

TOTAL = 200_000
BATCH_SIZE = 5_000  # rows per INSERT statement

CATEGORIES = [
    "Electronics", "Clothing", "Books", "Home & Garden",
    "Sports & Outdoors", "Toys & Games", "Food & Grocery",
    "Beauty & Personal Care", "Automotive", "Office Supplies",
    "Pet Supplies", "Health & Wellness", "Music & Movies", "Jewelry",
]

ADJECTIVES = [
    "Premium", "Deluxe", "Ultra", "Pro", "Mini", "Mega", "Smart",
    "Portable", "Wireless", "Eco", "Vintage", "Modern", "Classic",
    "Advanced", "Essential", "Heavy-Duty", "Lightweight", "Compact",
]

NOUNS = [
    "Widget", "Gadget", "Tool", "Kit", "Set", "Pack", "Bundle",
    "System", "Device", "Unit", "Module", "Station", "Hub", "Rack",
    "Panel", "Board", "Case", "Stand", "Mount", "Holder",
]


def random_product(i: int):
    name = f"{random.choice(ADJECTIVES)} {random.choice(NOUNS)} {i}"
    category = random.choice(CATEGORIES)
    price = round(random.uniform(1.99, 9999.99), 2)
    days_ago = random.uniform(0, 730)
    created_at = datetime.now(timezone.utc) - timedelta(days=days_ago)
    updated_at = created_at + timedelta(days=random.uniform(0, 30))
    if updated_at > datetime.now(timezone.utc):
        updated_at = datetime.now(timezone.utc)
    return (name, category, price, created_at, updated_at)


def seed():
    print(f"Seeding {TOTAL:,} products in batches of {BATCH_SIZE:,}...")
    conn = psycopg2.connect(DATABASE_URL)
    start = time.time()

    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id          BIGSERIAL PRIMARY KEY,
                    name        TEXT           NOT NULL,
                    category    TEXT           NOT NULL,
                    price       NUMERIC(10, 2) NOT NULL,
                    created_at  TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ    NOT NULL DEFAULT NOW()
                )
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_pagination
                ON products (created_at DESC, id DESC)
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_category_pagination
                ON products (category, created_at DESC, id DESC)
            """)
            conn.commit()

            inserted = 0
            batch_num = 0

            while inserted < TOTAL:
                batch_count = min(BATCH_SIZE, TOTAL - inserted)
                rows = [random_product(inserted + j + 1) for j in range(batch_count)]
                execute_values(
                    cur,
                    "INSERT INTO products (name, category, price, created_at, updated_at) VALUES %s",
                    rows,
                    page_size=BATCH_SIZE,
                )
                conn.commit()
                inserted += batch_count
                batch_num += 1
                elapsed = time.time() - start
                rate = inserted / elapsed
                print(f"  Batch {batch_num:3d} | {inserted:>7,}/{TOTAL:,} | {rate:,.0f} rows/sec | {elapsed:.1f}s")

        print(f"\nDone! {TOTAL:,} products seeded in {time.time()-start:.1f}s")

    except Exception as e:
        conn.rollback()
        print(f"Error: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    seed()

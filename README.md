# CodeVector Product Browser

A backend service for browsing ~200,000 products with **stable cursor-based pagination** that guarantees no duplicate or missed items even as new data is inserted live.

## Live Demo
**URL:** *(add after deploying to Render)*

## Tech Stack

| Layer | Choice | Why |
|---|---|---|
| **Backend** | FastAPI (Python) | Async, automatic API docs at `/docs`, fast to write |
| **Database** | PostgreSQL (Neon free tier) | ACID, excellent index support, `TIMESTAMPTZ` precision |
| **Hosting** | Render free web service | Free, deploys from GitHub, zero config |

## The Core Engineering Problem: Stable Pagination

### Why `OFFSET` fails on live data

With `OFFSET 20` for page 2: if 50 new products were inserted at the top, the database shifts all rows down. Page 2 now overlaps with page 1 — users see duplicates or miss products.

### The solution: Keyset pagination + snapshot anchor

**Snapshot time**: On the user's first request, the server records `snapshot_time = NOW()`. Every subsequent page from that session filters `WHERE created_at <= snapshot_time`. Products inserted after the session starts are invisible — the view is perfectly stable.

**Keyset cursor**: Instead of "skip N rows", the cursor encodes the exact position:
```
cursor = base64({ snapshot_time, last_created_at, last_id })
```

The next page query becomes:
```sql
WHERE created_at <= :snapshot_time
  AND (
    created_at < :last_created_at
    OR (created_at = :last_created_at AND id < :last_id)
  )
ORDER BY created_at DESC, id DESC
LIMIT 20
```

This uses the index directly — O(1) regardless of how deep in the dataset you are.

### Indexes

```sql
-- Covers ORDER BY and snapshot filter
CREATE INDEX idx_products_pagination
  ON products (created_at DESC, id DESC);

-- Covers category filter + ORDER BY
CREATE INDEX idx_products_category_pagination
  ON products (category, created_at DESC, id DESC);
```

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/products` | Paginated product list (cursor-based) |
| `GET` | `/categories` | All distinct categories |
| `POST` | `/products/simulate-insert` | Insert N new products (to demo stable pagination) |
| `GET` | `/health` | Health check |
| `GET` | `/docs` | Auto-generated API docs |

### `/products` query params

| Param | Type | Description |
|---|---|---|
| `cursor` | string | Cursor from previous response's `next_cursor` |
| `category` | string | Filter by category (optional) |
| `limit` | int | Items per page (1–100, default 20) |

### Response shape

```json
{
  "products": [ { "id": 1, "name": "...", "category": "...", "price": 9.99, "created_at": "...", "updated_at": "..." } ],
  "next_cursor": "eyJzIjogIjIwMjQtMDEtMDFUMDA6MDA6MDAiLCAiYyI6ICIyMDI0LTAxLTAxVDAwOjAwOjAwIiwgImkiOiAxMjN9",
  "has_next": true,
  "count": 20,
  "snapshot_time": "2024-06-01T10:00:00+00:00"
}
```

## Seed Script

Generates 200,000 products using **batch inserts** (not a loop):

```bash
DATABASE_URL=<your_url> python scripts/seed.py
```

Uses `psycopg2.extras.execute_values()` in batches of 5,000 rows — typically completes in under 60 seconds.

## Local Development

```bash
# 1. Clone and install deps
git clone <your-repo>
cd codevector
pip install -r requirements.txt

# 2. Set your DB URL
cp .env.example .env
# Edit .env with your Neon connection string

# 3. Seed the database
python scripts/seed.py

# 4. Run the server
uvicorn main:app --reload

# 5. Open http://localhost:8000
```

## Deployment

See the deployment guide below for step-by-step instructions for Neon + Render.

## What I'd Improve with More Time

1. **Connection pooling** — use `psycopg2.pool` or switch to `asyncpg` for true async DB calls
2. **Cursor expiry** — cursors are currently eternal; add TTL and cleanup
3. **Redis cache** for category counts and hot filters
4. **Rate limiting** on the simulate-insert endpoint
5. **EXPLAIN ANALYZE** in production to verify index usage

## How I Used AI

- Claude helped scaffold the FastAPI boilerplate and Pydantic models quickly
- I designed the cursor encoding/pagination logic myself (AI's first attempt missed the tiebreaker on `id` when two products share the same `created_at`)
- The seed script batch approach was my own design; AI helped with the syntax for `execute_values`
- The UI was largely AI-generated; I adjusted the cursor stack logic for prev/next navigation

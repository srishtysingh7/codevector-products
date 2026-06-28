from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os
from .database import get_db_connection
from .models import ProductResponse, PaginatedResponse
from .pagination import decode_cursor, encode_cursor
from datetime import datetime, timezone

app = FastAPI(title="CodeVector Product Browser", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files if they exist
static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
async def root():
    """Serve the UI or a welcome message."""
    index_path = os.path.join(os.path.dirname(__file__), "..", "static", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {
        "message": "CodeVector Product Browser API",
        "docs": "/docs",
        "endpoints": {
            "products": "/products",
            "categories": "/categories",
            "health": "/health"
        }
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/categories")
async def get_categories():
    """Return all distinct product categories."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT category FROM products ORDER BY category")
            categories = [row[0] for row in cur.fetchall()]
        return {"categories": categories}
    finally:
        conn.close()


@app.get("/products", response_model=PaginatedResponse)
async def get_products(
    category: str = Query(None, description="Filter by category"),
    cursor: str = Query(None, description="Pagination cursor from previous response"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
):
    """
    Browse products with stable cursor-based pagination.

    How it works:
    - First request: no cursor. Server anchors a snapshot_time = NOW().
      Returns the first page + a cursor token.
    - Subsequent requests: pass the cursor token. Server uses the same
      snapshot_time so new inserts don't shift your view of the data.
    - Products are ordered by created_at DESC, id DESC (newest first).
    - The cursor encodes (snapshot_time, last_created_at, last_id) so
      we always pick up exactly where we left off — no skips, no duplicates.
    """
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            if cursor:
                # Subsequent pages — decode the cursor
                try:
                    snapshot_time, last_created_at, last_id = decode_cursor(cursor)
                except Exception:
                    raise HTTPException(status_code=400, detail="Invalid cursor")
            else:
                # First page — anchor the snapshot right now
                cur.execute("SELECT NOW()")
                snapshot_time = cur.fetchone()[0]
                last_created_at = None
                last_id = None

            # Build query with keyset pagination
            # We only see products that existed when browsing started (snapshot_time)
            # Then we page through using (created_at, id) as the keyset key
            params = {"snapshot_time": snapshot_time, "limit": limit + 1}

            base_filter = "created_at <= %(snapshot_time)s"
            if category:
                base_filter += " AND category = %(category)s"
                params["category"] = category

            if last_created_at is not None and last_id is not None:
                # Keyset condition: rows strictly after our last seen row
                # (created_at DESC, id DESC) so "after" means older or same time but smaller id
                keyset_condition = """
                    AND (
                        created_at < %(last_created_at)s
                        OR (created_at = %(last_created_at)s AND id < %(last_id)s)
                    )
                """
                params["last_created_at"] = last_created_at
                params["last_id"] = last_id
            else:
                keyset_condition = ""

            query = f"""
                SELECT id, name, category, price, created_at, updated_at
                FROM products
                WHERE {base_filter}
                {keyset_condition}
                ORDER BY created_at DESC, id DESC
                LIMIT %(limit)s
            """

            cur.execute(query, params)
            rows = cur.fetchall()

        # We fetched limit+1 rows to detect if there's a next page
        has_next = len(rows) > limit
        rows = rows[:limit]

        products = [
            ProductResponse(
                id=r[0],
                name=r[1],
                category=r[2],
                price=float(r[3]),
                created_at=r[4].isoformat(),
                updated_at=r[5].isoformat(),
            )
            for r in rows
        ]

        # Build next cursor from last item in this page
        next_cursor = None
        if has_next and products:
            last = rows[-1]
            next_cursor = encode_cursor(snapshot_time, last[4], last[0])

        return PaginatedResponse(
            products=products,
            next_cursor=next_cursor,
            has_next=has_next,
            count=len(products),
            snapshot_time=snapshot_time.isoformat(),
        )

    finally:
        conn.close()


@app.post("/products/simulate-insert")
async def simulate_insert(count: int = Query(10, ge=1, le=100)):
    """
    Insert new products to demonstrate stable pagination.
    While a user is browsing, call this to add products —
    their cursor-based session will NOT be affected.
    """
    import random
    categories = ["Electronics", "Clothing", "Books", "Home", "Sports", "Toys", "Food", "Beauty"]
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            rows = [
                (
                    f"New Live Product {random.randint(10000,99999)}",
                    random.choice(categories),
                    round(random.uniform(5.0, 999.99), 2),
                )
                for _ in range(count)
            ]
            from psycopg2.extras import execute_values
            execute_values(
                cur,
                "INSERT INTO products (name, category, price) VALUES %s",
                rows,
            )
            conn.commit()
        return {"inserted": count, "message": f"{count} new products added to DB. Existing cursors are unaffected."}
    finally:
        conn.close()

from pydantic import BaseModel
from typing import List, Optional


class ProductResponse(BaseModel):
    id: int
    name: str
    category: str
    price: float
    created_at: str
    updated_at: str


class PaginatedResponse(BaseModel):
    products: List[ProductResponse]
    next_cursor: Optional[str]
    has_next: bool
    count: int
    snapshot_time: str

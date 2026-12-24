import time
from typing import Optional

import redis.asyncio as aioredis

from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from app.services.redis_keys import PRODUCTS_SET, SEQ_PRODUCT, product_key


def _deserialize_product(product_id: str, data: dict[str, str]) -> ProductResponse:
    return ProductResponse(
        id=product_id,
        name=data["name"],
        category=data["category"],
        price=float(data["price"]),
        description=data.get("description", ""),
        available=data.get("available", "1") == "1",
        created_at=float(data["created_at"]),
        updated_at=float(data["updated_at"]),
    )


async def create_product(redis: aioredis.Redis, payload: ProductCreate) -> ProductResponse:
    """Create a product stored in HASH product:{id} and indexed in SET products."""
    product_id = str(await redis.incr(SEQ_PRODUCT))
    now = time.time()
    mapping = {
        "id": product_id,
        "name": payload.name,
        "category": payload.category,
        "price": f"{payload.price:.2f}",
        "description": payload.description,
        "available": "1" if payload.available else "0",
        "created_at": str(now),
        "updated_at": str(now),
    }
    pipe = redis.pipeline(transaction=True)
    pipe.hset(product_key(product_id), mapping=mapping)
    pipe.sadd(PRODUCTS_SET, product_id)
    await pipe.execute()
    return _deserialize_product(product_id, mapping)


async def get_product(redis: aioredis.Redis, product_id: str) -> Optional[ProductResponse]:
    """Fetch a single product by ID from HASH product:{id}."""
    data = await redis.hgetall(product_key(product_id))
    if not data:
        return None
    return _deserialize_product(product_id, data)


async def list_products(
    redis: aioredis.Redis,
    category: Optional[str] = None,
    available_only: bool = False,
) -> list[ProductResponse]:
    """List all products stored in Redis."""
    product_ids = sorted(await redis.smembers(PRODUCTS_SET), key=lambda x: int(x) if x.isdigit() else x)
    if not product_ids:
        return []

    pipe = redis.pipeline(transaction=False)
    for pid in product_ids:
        pipe.hgetall(product_key(pid))
    rows = await pipe.execute()

    products: list[ProductResponse] = []
    for pid, data in zip(product_ids, rows):
        if not data:
            continue
        product = _deserialize_product(pid, data)
        if category and product.category.lower() != category.lower():
            continue
        if available_only and not product.available:
            continue
        products.append(product)
    return products


async def update_product(
    redis: aioredis.Redis,
    product_id: str,
    payload: ProductUpdate,
) -> Optional[ProductResponse]:
    """Update fields on HASH product:{id}."""
    key = product_key(product_id)
    if not await redis.exists(key):
        return None

    updates: dict[str, str] = {"updated_at": str(time.time())}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.category is not None:
        updates["category"] = payload.category
    if payload.price is not None:
        updates["price"] = f"{payload.price:.2f}"
    if payload.description is not None:
        updates["description"] = payload.description
    if payload.available is not None:
        updates["available"] = "1" if payload.available else "0"

    await redis.hset(key, mapping=updates)
    return await get_product(redis, product_id)


async def delete_product(redis: aioredis.Redis, product_id: str) -> bool:
    """Delete product HASH and remove ID from products SET."""
    key = product_key(product_id)
    if not await redis.exists(key):
        return False
    pipe = redis.pipeline(transaction=True)
    pipe.delete(key)
    pipe.srem(PRODUCTS_SET, product_id)
    await pipe.execute()
    return True

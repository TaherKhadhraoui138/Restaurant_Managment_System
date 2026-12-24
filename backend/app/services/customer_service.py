import time
from typing import Optional

import redis.asyncio as aioredis

from app.schemas.customer import CustomerResponse
from app.services.redis_keys import CUSTOMERS_SET, SEQ_CUSTOMER, customer_key


def _deserialize_customer(customer_id: str, data: dict[str, str]) -> CustomerResponse:
    return CustomerResponse(
        id=customer_id,
        name=data["name"],
        phone=data.get("phone", ""),
        created_at=float(data["created_at"]),
        orders_count=int(data.get("orders_count", "0")),
    )


async def upsert_customer(
    redis: aioredis.Redis,
    name: str,
    phone: str = "",
    customer_id: Optional[str] = None,
) -> CustomerResponse:
    """Create or update a customer in SET customers and HASH customer:{id}."""
    now = time.time()
    cid = customer_id.strip() if customer_id and customer_id.strip() else str(await redis.incr(SEQ_CUSTOMER))
    key = customer_key(cid)
    exists = await redis.exists(key)

    if exists:
        updates: dict[str, str] = {"name": name}
        if phone:
            updates["phone"] = phone
        pipe = redis.pipeline(transaction=True)
        pipe.sadd(CUSTOMERS_SET, cid)
        pipe.hset(key, mapping=updates)
        await pipe.execute()
    else:
        mapping = {
            "id": cid,
            "name": name,
            "phone": phone,
            "created_at": str(now),
            "orders_count": "0",
        }
        pipe = redis.pipeline(transaction=True)
        pipe.sadd(CUSTOMERS_SET, cid)
        pipe.hset(key, mapping=mapping)
        await pipe.execute()

    data = await redis.hgetall(key)
    return _deserialize_customer(cid, data)


async def get_customer(redis: aioredis.Redis, customer_id: str) -> Optional[CustomerResponse]:
    """Fetch a customer from HASH customer:{id}."""
    data = await redis.hgetall(customer_key(customer_id))
    if not data:
        return None
    return _deserialize_customer(customer_id, data)


async def list_customers(redis: aioredis.Redis) -> list[CustomerResponse]:
    """List all unique customers from SET customers and HASH customer:{id}."""
    customer_ids = sorted(await redis.smembers(CUSTOMERS_SET), key=lambda x: int(x) if x.isdigit() else x)
    if not customer_ids:
        return []

    pipe = redis.pipeline(transaction=False)
    for cid in customer_ids:
        pipe.hgetall(customer_key(cid))
    rows = await pipe.execute()

    customers: list[CustomerResponse] = []
    for cid, data in zip(customer_ids, rows):
        if data:
            customers.append(_deserialize_customer(cid, data))
    return customers

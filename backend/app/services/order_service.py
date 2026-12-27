import json
import time
from typing import Optional

import redis.asyncio as aioredis

from app.schemas.order import OrderCreate, OrderItem, OrderModify, OrderResponse, OrderStatus
from app.services.customer_service import upsert_customer
from app.services.product_service import get_product
from app.services.pubsub_service import publish_event
from app.services.redis_keys import (
    CUSTOMERS_SET,
    ORDERS_TIMELINE,
    ORDER_STATUSES,
    SEQ_ORDER,
    VALID_STATUS_TRANSITIONS,
    customer_key,
    order_key,
    status_list_key,
)

# Atomic Lua script to move an order between status LISTs and update its HASH status.
# KEYS[1] = order:{id}
# ARGV[1] = order_id
# ARGV[2] = new_status
# ARGV[3] = updated_at
# ARGV[4] = allowed_from_statuses (comma-separated, e.g. "pending" or "pending,preparing,ready")
TRANSITION_ORDER_STATUS_LUA = """
if redis.call('EXISTS', KEYS[1]) == 0 then
    return {'ERR', 'ORDER_NOT_FOUND'}
end

local old_status = redis.call('HGET', KEYS[1], 'status')
local new_status = ARGV[2]

if old_status == new_status then
    return {'ERR', 'SAME_STATUS:' .. old_status}
end

local allowed = false
for token in string.gmatch(ARGV[4], '([^,]+)') do
    if token == old_status then
        allowed = true
        break
    end
end

if not allowed then
    return {'ERR', 'INVALID_TRANSITION:' .. old_status .. '->' .. new_status}
end

local old_list = 'orders:' .. old_status
local new_list = 'orders:' .. new_status

redis.call('LREM', old_list, 0, ARGV[1])
redis.call('LREM', new_list, 0, ARGV[1])
redis.call('RPUSH', new_list, ARGV[1])
redis.call('HSET', KEYS[1], 'status', new_status, 'updated_at', ARGV[3])

return {'OK', old_status, new_status}
"""


class OrderServiceError(Exception):
    """Domain error raised by order operations."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _deserialize_order(order_id: str, data: dict[str, str]) -> OrderResponse:
    raw_items = json.loads(data.get("items", "[]"))
    items = [OrderItem(**item) for item in raw_items]
    return OrderResponse(
        id=order_id,
        customer_id=data["customer_id"],
        customer_name=data["customer_name"],
        table_number=data.get("table_number", ""),
        notes=data.get("notes", ""),
        status=data["status"],  # type: ignore[arg-type]
        items=items,
        total_amount=float(data["total_amount"]),
        created_at=float(data["created_at"]),
        updated_at=float(data["updated_at"]),
    )


async def create_order(redis: aioredis.Redis, payload: OrderCreate) -> OrderResponse:
    """Create a new order in HASH order:{id}, LIST orders:pending, SORTED SET orders:timeline, and SET customers."""
    order_items: list[OrderItem] = []
    total_amount = 0.0

    for item_in in payload.items:
        product = await get_product(redis, item_in.product_id)
        if product is None:
            raise OrderServiceError(f"Product '{item_in.product_id}' not found", status_code=404)
        if not product.available:
            raise OrderServiceError(f"Product '{product.name}' is currently unavailable", status_code=400)

        subtotal = round(product.price * item_in.quantity, 2)
        total_amount = round(total_amount + subtotal, 2)
        order_items.append(
            OrderItem(
                product_id=product.id,
                name=product.name,
                unit_price=product.price,
                quantity=item_in.quantity,
                subtotal=subtotal,
            )
        )

    customer = await upsert_customer(
        redis,
        name=payload.customer_name,
        phone=payload.customer_phone,
        customer_id=payload.customer_id,
    )

    order_id = str(await redis.incr(SEQ_ORDER))
    now = time.time()
    items_json = json.dumps([item.model_dump() for item in order_items])

    mapping = {
        "id": order_id,
        "customer_id": customer.id,
        "customer_name": customer.name,
        "table_number": payload.table_number,
        "notes": payload.notes,
        "status": "pending",
        "items": items_json,
        "total_amount": f"{total_amount:.2f}",
        "created_at": str(now),
        "updated_at": str(now),
    }

    pipe = redis.pipeline(transaction=True)
    pipe.hset(order_key(order_id), mapping=mapping)
    pipe.rpush(status_list_key("pending"), order_id)
    pipe.zadd(ORDERS_TIMELINE, {order_id: now})
    pipe.hincrby(customer_key(customer.id), "orders_count", 1)
    await pipe.execute()

    order = _deserialize_order(order_id, mapping)
    await publish_event(
        redis,
        "order_created",
        {
            "order_id": order.id,
            "status": order.status,
            "customer_name": order.customer_name,
            "table_number": order.table_number,
            "total_amount": order.total_amount,
        },
    )
    return order


async def get_order(redis: aioredis.Redis, order_id: str) -> Optional[OrderResponse]:
    """Fetch an order by ID from HASH order:{id}."""
    data = await redis.hgetall(order_key(order_id))
    if not data:
        return None
    return _deserialize_order(order_id, data)


async def list_orders(
    redis: aioredis.Redis,
    status: Optional[OrderStatus] = None,
    search: Optional[str] = None,
) -> list[OrderResponse]:
    """List orders from a status LIST or chronologically (newest first) from SORTED SET orders:timeline."""
    if status is not None:
        order_ids = await redis.lrange(status_list_key(status), 0, -1)
    else:
        order_ids = await redis.zrevrange(ORDERS_TIMELINE, 0, -1)

    if not order_ids:
        return []

    pipe = redis.pipeline(transaction=False)
    for oid in order_ids:
        pipe.hgetall(order_key(oid))
    rows = await pipe.execute()

    orders: list[OrderResponse] = []
    query = search.strip().lower() if search else ""
    for oid, data in zip(order_ids, rows):
        if not data:
            continue
        order = _deserialize_order(oid, data)
        if query:
            haystack = f"{order.id} {order.customer_name} {order.table_number}".lower()
            if query not in haystack:
                continue
        orders.append(order)
    return orders


async def update_order_status(
    redis: aioredis.Redis,
    order_id: str,
    new_status: OrderStatus,
) -> OrderResponse:
    """Atomically transition an order's status using a Redis Lua script."""
    allowed_from = [
        src for src, targets in VALID_STATUS_TRANSITIONS.items() if new_status in targets
    ]
    if not allowed_from:
        raise OrderServiceError(f"Cannot transition to status '{new_status}'", status_code=400)

    now = str(time.time())
    result = await redis.eval(
        TRANSITION_ORDER_STATUS_LUA,
        1,
        order_key(order_id),
        order_id,
        new_status,
        now,
        ",".join(allowed_from),
    )

    if not result or result[0] == "ERR":
        code = result[1] if result and len(result) > 1 else "UNKNOWN_ERROR"
        if code == "ORDER_NOT_FOUND":
            raise OrderServiceError(f"Order '{order_id}' not found", status_code=404)
        if code.startswith("SAME_STATUS:"):
            raise OrderServiceError(f"Order '{order_id}' is already '{new_status}'", status_code=400)
        if code.startswith("INVALID_TRANSITION:"):
            transition = code.split(":", 1)[1]
            raise OrderServiceError(f"Invalid status transition: {transition}", status_code=400)
        raise OrderServiceError(f"Failed to update order status: {code}", status_code=400)

    old_status = result[1]
    order = await get_order(redis, order_id)
    if order is None:
        raise OrderServiceError(f"Order '{order_id}' not found after update", status_code=404)

    event_name = f"order_{new_status}"
    await publish_event(
        redis,
        event_name,
        {
            "order_id": order.id,
            "old_status": old_status,
            "new_status": new_status,
            "customer_name": order.customer_name,
            "table_number": order.table_number,
            "total_amount": order.total_amount,
        },
    )
    return order


async def modify_order(
    redis: aioredis.Redis,
    order_id: str,
    payload: OrderModify,
) -> OrderResponse:
    """Modify an eligible order (pending or accepted) before preparation starts."""
    existing = await get_order(redis, order_id)
    if existing is None:
        raise OrderServiceError(f"Order '{order_id}' not found", status_code=404)
    if existing.status not in ("pending", "accepted"):
        raise OrderServiceError(
            f"Order '{order_id}' cannot be modified once status is '{existing.status}'",
            status_code=400,
        )

    updates: dict[str, str] = {"updated_at": str(time.time())}
    if payload.table_number is not None:
        updates["table_number"] = payload.table_number
    if payload.notes is not None:
        updates["notes"] = payload.notes

    if payload.items is not None:
        order_items: list[OrderItem] = []
        total_amount = 0.0
        for item_in in payload.items:
            product = await get_product(redis, item_in.product_id)
            if product is None:
                raise OrderServiceError(f"Product '{item_in.product_id}' not found", status_code=404)
            if not product.available:
                raise OrderServiceError(f"Product '{product.name}' is currently unavailable", status_code=400)
            subtotal = round(product.price * item_in.quantity, 2)
            total_amount = round(total_amount + subtotal, 2)
            order_items.append(
                OrderItem(
                    product_id=product.id,
                    name=product.name,
                    unit_price=product.price,
                    quantity=item_in.quantity,
                    subtotal=subtotal,
                )
            )
        updates["items"] = json.dumps([item.model_dump() for item in order_items])
        updates["total_amount"] = f"{total_amount:.2f}"

    await redis.hset(order_key(order_id), mapping=updates)
    updated = await get_order(redis, order_id)
    if updated is None:
        raise OrderServiceError(f"Order '{order_id}' not found after update", status_code=404)
    return updated


async def cancel_order(redis: aioredis.Redis, order_id: str) -> OrderResponse:
    """Cancel an order using the atomic status transition."""
    return await update_order_status(redis, order_id, "cancelled")


async def get_order_stats(redis: aioredis.Redis) -> dict:
    """Compute queue counts and revenue statistics from Redis structures."""
    pipe = redis.pipeline(transaction=False)
    for st in ORDER_STATUSES:
        pipe.llen(status_list_key(st))
    pipe.zcard(ORDERS_TIMELINE)
    pipe.scard(CUSTOMERS_SET)
    counts_result = await pipe.execute()

    status_counts = dict(zip(ORDER_STATUSES, counts_result[: len(ORDER_STATUSES)]))
    total_orders = counts_result[len(ORDER_STATUSES)]
    total_customers = counts_result[len(ORDER_STATUSES) + 1]

    completed_orders = await list_orders(redis, status="completed")
    total_revenue = round(sum(o.total_amount for o in completed_orders), 2)

    return {
        "total_orders": total_orders,
        "total_customers": total_customers,
        "total_revenue": total_revenue,
        "counts_by_status": status_counts,
        "active_orders": (
            status_counts["pending"]
            + status_counts["accepted"]
            + status_counts["preparing"]
            + status_counts["ready"]
        ),
    }

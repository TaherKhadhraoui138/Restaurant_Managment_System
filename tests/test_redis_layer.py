import asyncio
import json
import sys
from pathlib import Path

import redis.asyncio as aioredis

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.schemas.order import OrderCreate, OrderItemInput
from app.schemas.product import ProductCreate
from app.services.customer_service import list_customers
from app.services.order_service import (
    OrderServiceError,
    cancel_order,
    create_order,
    get_order,
    get_order_stats,
    list_orders,
    update_order_status,
)
from app.services.product_service import create_product, list_products
from app.services.redis_keys import (
    CUSTOMERS_SET,
    EVENTS_CHANNEL,
    ORDERS_TIMELINE,
    customer_key,
    order_key,
    product_key,
    status_list_key,
)


async def _run_redis_layer_checks() -> None:
    settings = get_settings()
    redis_client = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=15,  # Isolated test DB so dev data in db 0 is untouched
        password=settings.redis_password or None,
        decode_responses=True,
    )
    await redis_client.flushdb()

    try:
        # 1. Subscribe to Pub/Sub channel before mutations
        pubsub = redis_client.pubsub()
        await pubsub.subscribe(EVENTS_CHANNEL)
        await pubsub.get_message(timeout=1.0)

        # 2. Create product (HASH product:{id} + SET products)
        burger = await create_product(
            redis_client,
            ProductCreate(
                name="Classic Burger",
                category="Mains",
                price=12.50,
                description="Beef patty",
            ),
        )
        assert await redis_client.hget(product_key(burger.id), "name") == "Classic Burger"
        assert len(await list_products(redis_client)) == 1

        # 3. Create order (HASH order:{id}, LIST orders:pending, SORTED SET orders:timeline, SET customers)
        order = await create_order(
            redis_client,
            OrderCreate(
                customer_name="Alice",
                customer_phone="555-0101",
                table_number="T4",
                notes="No onions",
                items=[OrderItemInput(product_id=burger.id, quantity=2)],
            ),
        )
        assert order.total_amount == 25.00
        assert order.status == "pending"

        # Verify raw Redis structures
        raw_hash = await redis_client.hgetall(order_key(order.id))
        assert raw_hash["status"] == "pending"
        assert json.loads(raw_hash["items"])[0]["quantity"] == 2
        assert await redis_client.lrange(status_list_key("pending"), 0, -1) == [order.id]
        assert await redis_client.zscore(ORDERS_TIMELINE, order.id) is not None
        assert await redis_client.sismember(CUSTOMERS_SET, order.customer_id) == 1
        assert await redis_client.hget(customer_key(order.customer_id), "orders_count") == "1"

        # 4. Atomic status transitions: pending -> accepted -> preparing -> ready -> completed
        order = await update_order_status(redis_client, order.id, "accepted")
        assert order.status == "accepted"
        assert await redis_client.lrange(status_list_key("pending"), 0, -1) == []
        assert await redis_client.lrange(status_list_key("accepted"), 0, -1) == [order.id]

        order = await update_order_status(redis_client, order.id, "preparing")
        assert order.status == "preparing"
        assert await redis_client.lrange(status_list_key("accepted"), 0, -1) == []
        assert await redis_client.lrange(status_list_key("preparing"), 0, -1) == [order.id]

        order = await update_order_status(redis_client, order.id, "ready")
        assert order.status == "ready"
        assert await redis_client.lrange(status_list_key("preparing"), 0, -1) == []
        assert await redis_client.lrange(status_list_key("ready"), 0, -1) == [order.id]

        order = await update_order_status(redis_client, order.id, "completed")
        assert order.status == "completed"
        assert await redis_client.lrange(status_list_key("ready"), 0, -1) == []
        assert await redis_client.lrange(status_list_key("completed"), 0, -1) == [order.id]

        # Invalid transition from terminal state must fail
        try:
            await cancel_order(redis_client, order.id)
            raise AssertionError("Expected OrderServiceError for completed -> cancelled")
        except OrderServiceError:
            pass

        # 5. Verify stats and listing
        stats = await get_order_stats(redis_client)
        assert stats["total_orders"] == 1
        assert stats["total_revenue"] == 25.00
        assert stats["counts_by_status"]["completed"] == 1
        assert len(await list_customers(redis_client)) == 1
        fetched = await get_order(redis_client, order.id)
        assert fetched is not None and fetched.id == order.id
        assert len(await list_orders(redis_client)) == 1

        # 6. Verify Pub/Sub events were received
        received_events = []
        for _ in range(5):
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg["type"] == "message":
                received_events.append(json.loads(msg["data"])["event"])
        await pubsub.unsubscribe(EVENTS_CHANNEL)
        await pubsub.aclose()

        assert received_events == [
            "order_created",
            "order_accepted",
            "order_preparing",
            "order_ready",
            "order_completed",
        ]
    finally:
        await redis_client.flushdb()
        await redis_client.aclose()


def test_redis_structures_and_atomic_order_lifecycle() -> None:
    asyncio.run(_run_redis_layer_checks())

import asyncio
import sys
from pathlib import Path

import httpx
import redis.asyncio as aioredis

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.main import app
from app.redis_client import get_redis
from app.services.redis_keys import ORDER_STATUSES, status_list_key


async def _run_concurrency_and_validation_checks() -> None:
    settings = get_settings()
    test_redis = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=13,
        password=settings.redis_password or None,
        decode_responses=True,
    )
    await test_redis.flushdb()

    async def override_get_redis():
        return test_redis

    app.dependency_overrides[get_redis] = override_get_redis

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Create available and unavailable products
            p_ok = (
                await client.post(
                    "/api/products",
                    json={"name": "Pasta", "category": "Mains", "price": 11.0, "available": True},
                )
            ).json()
            p_off = (
                await client.post(
                    "/api/products",
                    json={"name": "Sold Out Cake", "category": "Desserts", "price": 6.0, "available": False},
                )
            ).json()

            # Validation: unavailable product, empty items, invalid quantity, unknown product
            r_unavail = await client.post(
                "/api/orders",
                json={"customer_name": "Test", "items": [{"product_id": p_off["id"], "quantity": 1}]},
            )
            assert r_unavail.status_code == 400

            r_empty = await client.post(
                "/api/orders",
                json={"customer_name": "Test", "items": []},
            )
            assert r_empty.status_code == 422

            r_bad_qty = await client.post(
                "/api/orders",
                json={"customer_name": "Test", "items": [{"product_id": p_ok["id"], "quantity": 0}]},
            )
            assert r_bad_qty.status_code == 422

            r_missing = await client.post(
                "/api/orders",
                json={"customer_name": "Test", "items": [{"product_id": "99999", "quantity": 1}]},
            )
            assert r_missing.status_code == 404

            # Create a valid order
            order = (
                await client.post(
                    "/api/orders",
                    json={"customer_name": "Concurrency User", "items": [{"product_id": p_ok["id"], "quantity": 2}]},
                )
            ).json()
            oid = order["id"]

            # Fire two concurrent status transitions pending -> preparing
            res1, res2 = await asyncio.gather(
                client.patch(f"/api/orders/{oid}/status", json={"status": "preparing"}),
                client.patch(f"/api/orders/{oid}/status", json={"status": "preparing"}),
            )
            codes = sorted([res1.status_code, res2.status_code])
            assert codes == [200, 400], f"Expected one 200 and one 400, got {codes}"

            # Verify order appears in exactly ONE status LIST (orders:preparing)
            present_in = []
            for st in ORDER_STATUSES:
                members = await test_redis.lrange(status_list_key(st), 0, -1)
                if oid in members:
                    present_in.append(st)
            assert present_in == ["preparing"], f"Order found in queues: {present_in}"
    finally:
        app.dependency_overrides.clear()
        await test_redis.flushdb()
        await test_redis.aclose()


def test_concurrency_validation_and_queue_consistency() -> None:
    asyncio.run(_run_concurrency_and_validation_checks())

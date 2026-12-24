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
from app.schemas.auth import UserCreate
from app.services.auth_service import create_user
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
        await create_user(
            test_redis,
            UserCreate(username="sec_admin", password="AdminPassword1!", role="ADMIN"),
        )
        await create_user(
            test_redis,
            UserCreate(username="sec_emp", password="EmpPassword1!", role="EMPLOYEE"),
        )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = (
                await client.post("/api/auth/login", json={"username": "sec_admin", "password": "AdminPassword1!"})
            ).json()["access_token"]
            emp_token = (
                await client.post("/api/auth/login", json={"username": "sec_emp", "password": "EmpPassword1!"})
            ).json()["access_token"]
            admin_headers = {"Authorization": f"Bearer {admin_token}"}
            emp_headers = {"Authorization": f"Bearer {emp_token}"}

            # Create available and unavailable products (ADMIN)
            p_ok = (
                await client.post(
                    "/api/products",
                    headers=admin_headers,
                    json={"name": "Pasta", "category": "Mains", "price": 11.0, "available": True},
                )
            ).json()
            p_off = (
                await client.post(
                    "/api/products",
                    headers=admin_headers,
                    json={"name": "Sold Out Cake", "category": "Desserts", "price": 6.0, "available": False},
                )
            ).json()

            # Validation: unavailable product, empty items, invalid quantity, unknown product
            r_unavail = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={"customer_name": "Test", "items": [{"product_id": p_off["id"], "quantity": 1}]},
            )
            assert r_unavail.status_code == 400

            r_empty = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={"customer_name": "Test", "items": []},
            )
            assert r_empty.status_code == 422

            r_bad_qty = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={"customer_name": "Test", "items": [{"product_id": p_ok["id"], "quantity": 0}]},
            )
            assert r_bad_qty.status_code == 422

            r_missing = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={"customer_name": "Test", "items": [{"product_id": "99999", "quantity": 1}]},
            )
            assert r_missing.status_code == 404

            # Create a valid order (EMPLOYEE)
            order = (
                await client.post(
                    "/api/orders",
                    headers=emp_headers,
                    json={"customer_name": "Concurrency User", "items": [{"product_id": p_ok["id"], "quantity": 2}]},
                )
            ).json()
            oid = order["id"]

            # Fire two concurrent status transitions pending -> accepted (ADMIN)
            res1, res2 = await asyncio.gather(
                client.patch(f"/api/orders/{oid}/status", headers=admin_headers, json={"status": "accepted"}),
                client.patch(f"/api/orders/{oid}/status", headers=admin_headers, json={"status": "accepted"}),
            )
            codes = sorted([res1.status_code, res2.status_code])
            assert codes == [200, 400], f"Expected one 200 and one 400, got {codes}"

            # Verify order appears in exactly ONE status LIST (orders:accepted) without duplicates
            present_in = []
            for st in ORDER_STATUSES:
                members = await test_redis.lrange(status_list_key(st), 0, -1)
                if oid in members:
                    assert members.count(oid) == 1, f"Duplicate order ID in {st}"
                    present_in.append(st)
            assert present_in == ["accepted"], f"Order found in queues: {present_in}"
    finally:
        app.dependency_overrides.clear()
        await test_redis.flushdb()
        await test_redis.aclose()


def test_concurrency_validation_and_queue_consistency() -> None:
    asyncio.run(_run_concurrency_and_validation_checks())

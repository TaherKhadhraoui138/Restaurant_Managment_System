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


async def _run_full_rest_api_flow() -> None:
    settings = get_settings()
    test_redis = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=14,  # Isolated test DB for API tests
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
            UserCreate(username="api_admin", password="AdminPassword1!", role="ADMIN"),
        )
        await create_user(
            test_redis,
            UserCreate(username="api_emp", password="EmpPassword1!", role="EMPLOYEE"),
        )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = (
                await client.post("/api/auth/login", json={"username": "api_admin", "password": "AdminPassword1!"})
            ).json()["access_token"]
            emp_token = (
                await client.post("/api/auth/login", json={"username": "api_emp", "password": "EmpPassword1!"})
            ).json()["access_token"]
            admin_headers = {"Authorization": f"Bearer {admin_token}"}
            emp_headers = {"Authorization": f"Bearer {emp_token}"}

            # 1. Create, list, update, delete products (ADMIN)
            r = await client.post(
                "/api/products",
                headers=admin_headers,
                json={"name": "Pepperoni Pizza", "category": "Pizza", "price": 15.0, "description": "Spicy"},
            )
            assert r.status_code == 201
            product = r.json()
            pid = product["id"]

            r = await client.get("/api/products", headers=emp_headers)
            assert r.status_code == 200
            assert len(r.json()) == 1

            r = await client.put(f"/api/products/{pid}", headers=admin_headers, json={"price": 16.5})
            assert r.status_code == 200
            assert r.json()["price"] == 16.5

            # Create a second product to delete
            r2 = await client.post(
                "/api/products",
                headers=admin_headers,
                json={"name": "Temp Soda", "category": "Drinks", "price": 2.5},
            )
            assert r2.status_code == 201
            temp_id = r2.json()["id"]
            assert (await client.delete(f"/api/products/{temp_id}", headers=admin_headers)).status_code == 204
            assert (await client.delete(f"/api/products/{temp_id}", headers=admin_headers)).status_code == 404

            # 2. Create order (EMPLOYEE)
            r = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={
                    "customer_name": "Nadia",
                    "customer_phone": "0555-999999",
                    "table_number": "T3",
                    "items": [{"product_id": pid, "quantity": 2}],
                },
            )
            assert r.status_code == 201
            order = r.json()
            oid = order["id"]
            assert order["total_amount"] == 33.0
            assert order["status"] == "pending"

            # 3. Get order details & list orders
            assert (await client.get(f"/api/orders/{oid}", headers=emp_headers)).status_code == 200
            assert len((await client.get("/api/orders", headers=emp_headers)).json()) == 1
            assert len((await client.get("/api/orders?status=pending", headers=admin_headers)).json()) == 1

            # 4. Transition status: pending -> accepted -> preparing -> ready -> completed (ADMIN)
            # EMPLOYEE cannot transition status (403)
            assert (
                await client.patch(
                    f"/api/orders/{oid}/status",
                    headers=emp_headers,
                    json={"status": "accepted"},
                )
            ).status_code == 403

            # Direct pending -> preparing without acceptance is invalid (400)
            assert (
                await client.patch(
                    f"/api/orders/{oid}/status",
                    headers=admin_headers,
                    json={"status": "preparing"},
                )
            ).status_code == 400

            # EMPLOYEE can modify eligible pending order
            mod_res = await client.patch(
                f"/api/orders/{oid}",
                headers=emp_headers,
                json={"notes": "Extra hot"},
            )
            assert mod_res.status_code == 200
            assert mod_res.json()["notes"] == "Extra hot"

            for next_status in ("accepted", "preparing", "ready", "completed"):
                res = await client.patch(
                    f"/api/orders/{oid}/status",
                    headers=admin_headers,
                    json={"status": next_status},
                )
                assert res.status_code == 200
                assert res.json()["status"] == next_status

            # Cancellation once preparing/ready/completed is rejected (400)
            assert (await client.post(f"/api/orders/{oid}/cancel", headers=emp_headers)).status_code == 400

            # Invalid transition after completion returns 400
            assert (
                await client.patch(
                    f"/api/orders/{oid}/status",
                    headers=admin_headers,
                    json={"status": "pending"},
                )
            ).status_code == 400

            # 5. Create another order and cancel it (EMPLOYEE)
            r_cancel = await client.post(
                "/api/orders",
                headers=emp_headers,
                json={
                    "customer_name": "Omar",
                    "table_number": "T8",
                    "items": [{"product_id": pid, "quantity": 1}],
                },
            )
            assert r_cancel.status_code == 201
            oid2 = r_cancel.json()["id"]
            res_cancel = await client.post(f"/api/orders/{oid2}/cancel", headers=emp_headers)
            assert res_cancel.status_code == 200
            assert res_cancel.json()["status"] == "cancelled"

            # 6. Stats & Customers
            stats = await client.get("/api/orders/stats", headers=admin_headers)
            assert stats.status_code == 200
            s = stats.json()
            assert s["total_orders"] == 2
            assert s["total_revenue"] == 33.0
            assert s["counts_by_status"]["completed"] == 1
            assert s["counts_by_status"]["cancelled"] == 1

            customers = await client.get("/api/customers", headers=emp_headers)
            assert customers.status_code == 200
            assert len(customers.json()) == 2
    finally:
        app.dependency_overrides.clear()
        await test_redis.flushdb()
        await test_redis.aclose()


def test_full_rest_api_flow() -> None:
    asyncio.run(_run_full_rest_api_flow())

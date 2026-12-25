import asyncio
import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.redis_client import close_redis, get_redis
from app.schemas.auth import UserCreate
from app.services.auth_service import AuthError, create_user


async def _ensure_ws_test_users() -> None:
    redis = await get_redis()
    try:
        for username, role in (("ws_admin", "ADMIN"), ("ws_emp", "EMPLOYEE")):
            try:
                await create_user(redis, UserCreate(username=username, password="WsPassword1!", role=role))
            except AuthError:
                pass
    finally:
        await close_redis()


def test_websocket_receives_redis_pubsub_broadcast():
    asyncio.run(_ensure_ws_test_users())

    with TestClient(app) as client:
        admin_token = client.post(
            "/api/auth/login",
            json={"username": "ws_admin", "password": "WsPassword1!"},
        ).json()["access_token"]
        emp_token = client.post(
            "/api/auth/login",
            json={"username": "ws_emp", "password": "WsPassword1!"},
        ).json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        emp_headers = {"Authorization": f"Bearer {emp_token}"}

        # Ensure at least one product exists
        prod_res = client.post(
            "/api/products",
            headers=admin_headers,
            json={"name": "WS Test Tart", "category": "Desserts", "price": 5.0},
        )
        assert prod_res.status_code == 201
        product_id = prod_res.json()["id"]

        with client.websocket_connect(f"/ws/orders?token={admin_token}") as ws:
            # Give the background subscriber a brief moment to register
            time.sleep(0.2)

            order_res = client.post(
                "/api/orders",
                headers=emp_headers,
                json={
                    "customer_name": "WebSocket Tester",
                    "table_number": "T9",
                    "items": [{"product_id": product_id, "quantity": 1}],
                },
            )
            assert order_res.status_code == 201
            order_id = order_res.json()["id"]

            raw_msg = ws.receive_text()
            event_payload = json.loads(raw_msg)
            assert event_payload["event"] == "order_created"
            assert event_payload["data"]["order_id"] == order_id

            # Clean up test order & product
            client.post(f"/api/orders/{order_id}/cancel", headers=emp_headers)
            cancel_payload = json.loads(ws.receive_text())
            assert cancel_payload["event"] == "order_cancelled"
        client.delete(f"/api/products/{product_id}", headers=admin_headers)

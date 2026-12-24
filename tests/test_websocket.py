import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app


def test_websocket_receives_redis_pubsub_broadcast():
    with TestClient(app) as client:
        # Ensure at least one product exists
        prod_res = client.post(
            "/api/products",
            json={"name": "WS Test Tart", "category": "Desserts", "price": 5.0},
        )
        assert prod_res.status_code == 201
        product_id = prod_res.json()["id"]

        with client.websocket_connect("/ws/orders") as ws:
            # Give the background subscriber a brief moment to register
            time.sleep(0.2)

            order_res = client.post(
                "/api/orders",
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
            assert event_payload["event"] == "order.created"
            assert event_payload["data"]["order_id"] == order_id

            # Clean up test order & product
            client.post(f"/api/orders/{order_id}/cancel")
            ws.receive_text()  # order.cancelled event
        client.delete(f"/api/products/{product_id}")

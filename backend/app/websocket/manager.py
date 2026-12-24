import asyncio
import logging

import redis.asyncio as aioredis
from fastapi import WebSocket

from app.config import get_settings
from app.services.redis_keys import EVENTS_CHANNEL

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manage active WebSocket clients and broadcast real-time order events."""

    def __init__(self) -> None:
        self.active_connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)

    async def broadcast_text(self, message: str) -> None:
        dead: list[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception:
                dead.append(connection)
        for conn in dead:
            self.disconnect(conn)


ws_manager = ConnectionManager()


async def redis_event_listener(manager: ConnectionManager) -> None:
    """Background task: subscribe to Redis Pub/Sub and broadcast events to WebSockets."""
    settings = get_settings()
    while True:
        sub_client = aioredis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            password=settings.redis_password or None,
            decode_responses=True,
        )
        pubsub = sub_client.pubsub()
        try:
            await pubsub.subscribe(EVENTS_CHANNEL)
            logger.info("Subscribed to Redis Pub/Sub channel: %s", EVENTS_CHANNEL)
            async for message in pubsub.listen():
                if message.get("type") == "message":
                    data = message.get("data")
                    if isinstance(data, str):
                        await manager.broadcast_text(data)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Redis Pub/Sub listener error (%s); retrying in 2s...", exc)
            await asyncio.sleep(2)
        finally:
            try:
                await pubsub.unsubscribe(EVENTS_CHANNEL)
                await pubsub.aclose()
            except Exception:
                pass
            try:
                await sub_client.aclose()
            except Exception:
                pass

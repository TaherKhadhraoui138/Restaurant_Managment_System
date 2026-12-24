import json
import time
from typing import Any

import redis.asyncio as aioredis

from app.services.redis_keys import EVENTS_CHANNEL


async def publish_event(
    redis: aioredis.Redis,
    event_type: str,
    payload: dict[str, Any],
) -> int:
    """Publish a structured JSON event to the restaurant:events Pub/Sub channel."""
    message = json.dumps(
        {
            "event": event_type,
            "timestamp": time.time(),
            "data": payload,
        }
    )
    return await redis.publish(EVENTS_CHANNEL, message)

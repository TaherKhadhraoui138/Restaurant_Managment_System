from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.dependencies.auth import authenticate_websocket
from app.redis_client import get_redis
from app.websocket.manager import ws_manager

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/orders")
async def orders_websocket(websocket: WebSocket) -> None:
    """Authenticated WebSocket endpoint for real-time order updates."""
    redis = await get_redis()
    user = await authenticate_websocket(websocket, redis)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication required")
        return

    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection open; ignore client keepalive pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

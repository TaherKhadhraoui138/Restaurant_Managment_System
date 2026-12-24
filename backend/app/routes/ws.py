from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.websocket.manager import ws_manager

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/orders")
async def orders_websocket(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time order updates."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection open; ignore client keepalive pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

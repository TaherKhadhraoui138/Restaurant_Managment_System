from typing import Optional

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies.auth import get_current_user, require_role
from app.redis_client import get_redis
from app.schemas.auth import UserResponse
from app.schemas.order import OrderCreate, OrderModify, OrderResponse, OrderStatus, OrderStatusUpdate
from app.services import order_service
from app.services.order_service import OrderServiceError

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    order_status: Optional[OrderStatus] = Query(default=None, alias="status", description="Filter by order status"),
    search: Optional[str] = Query(default=None, description="Search by order ID, customer name, or table"),
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """List orders, optionally filtered by status or search query."""
    return await order_service.list_orders(redis, status=order_status, search=search)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    redis: aioredis.Redis = Depends(get_redis),
    _employee: UserResponse = Depends(require_role("EMPLOYEE")),
):
    """Create a new order (EMPLOYEE only)."""
    try:
        return await order_service.create_order(redis, payload)
    except OrderServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


# Registered before /{order_id} so "stats" is not treated as an order ID.
@router.get("/stats")
async def get_order_stats(
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """Return order counts by status and total revenue."""
    return await order_service.get_order_stats(redis)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: str,
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """Get details for a single order."""
    order = await order_service.get_order(redis, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")
    return order


@router.patch("/{order_id}", response_model=OrderResponse)
async def modify_order(
    order_id: str,
    payload: OrderModify,
    redis: aioredis.Redis = Depends(get_redis),
    _employee: UserResponse = Depends(require_role("EMPLOYEE")),
):
    """Modify an eligible (pending or accepted) order (EMPLOYEE only)."""
    try:
        return await order_service.modify_order(redis, order_id, payload)
    except OrderServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: str,
    payload: OrderStatusUpdate,
    redis: aioredis.Redis = Depends(get_redis),
    _admin: UserResponse = Depends(require_role("ADMIN", "SUPER_ADMIN")),
):
    """Atomically transition an order to a new status (ADMIN only)."""
    try:
        return await order_service.update_order_status(redis, order_id, payload.status)
    except OrderServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: str,
    redis: aioredis.Redis = Depends(get_redis),
    _employee: UserResponse = Depends(require_role("EMPLOYEE")),
):
    """Cancel an active order (EMPLOYEE only)."""
    try:
        return await order_service.cancel_order(redis, order_id)
    except OrderServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

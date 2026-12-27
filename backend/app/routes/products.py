from typing import Optional

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies.auth import get_current_user, require_role
from app.redis_client import get_redis
from app.schemas.auth import UserResponse
from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from app.services import product_service

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=list[ProductResponse])
async def list_products(
    category: Optional[str] = Query(default=None, description="Filter by category"),
    available_only: bool = Query(default=False, description="Only return available products"),
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """List all menu products."""
    return await product_service.list_products(
        redis,
        category=category,
        available_only=available_only,
    )


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    redis: aioredis.Redis = Depends(get_redis),
    _admin: UserResponse = Depends(require_role("ADMIN", "SUPER_ADMIN")),
):
    """Create a new menu product (ADMIN only)."""
    return await product_service.create_product(redis, payload)


@router.put("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    redis: aioredis.Redis = Depends(get_redis),
    _admin: UserResponse = Depends(require_role("ADMIN", "SUPER_ADMIN")),
):
    """Update an existing menu product (ADMIN only)."""
    product = await product_service.update_product(redis, product_id, payload)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: str,
    redis: aioredis.Redis = Depends(get_redis),
    _admin: UserResponse = Depends(require_role("ADMIN", "SUPER_ADMIN")),
):
    """Delete a menu product (ADMIN only)."""
    deleted = await product_service.delete_product(redis, product_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies.auth import get_current_user, require_role
from app.redis_client import get_redis
from app.schemas.auth import UserResponse
from app.schemas.customer import CustomerCreate, CustomerResponse
from app.services import customer_service

router = APIRouter(prefix="/api/customers", tags=["Customers"])


@router.get("", response_model=list[CustomerResponse])
async def list_customers(
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """List all unique customers."""
    return await customer_service.list_customers(redis)


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    redis: aioredis.Redis = Depends(get_redis),
    _employee: UserResponse = Depends(require_role("EMPLOYEE")),
):
    """Create a new customer record (EMPLOYEE only)."""
    return await customer_service.upsert_customer(
        redis,
        name=payload.name,
        phone=payload.phone,
    )


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer(
    customer_id: str,
    redis: aioredis.Redis = Depends(get_redis),
    _user: UserResponse = Depends(get_current_user),
):
    """Retrieve a single customer by ID."""
    customer = await customer_service.get_customer(redis, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail=f"Customer '{customer_id}' not found")
    return customer

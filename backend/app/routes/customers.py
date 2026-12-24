import redis.asyncio as aioredis
from fastapi import APIRouter, Depends

from app.redis_client import get_redis
from app.schemas.customer import CustomerResponse
from app.services import customer_service

router = APIRouter(prefix="/api/customers", tags=["Customers"])


@router.get("", response_model=list[CustomerResponse])
async def list_customers(
    redis: aioredis.Redis = Depends(get_redis),
):
    """List all unique customers."""
    return await customer_service.list_customers(redis)

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies.auth import (
    get_current_user,
    get_current_user_with_payload,
    require_role,
)
from app.redis_client import get_redis
from app.schemas.auth import LoginRequest, TokenResponse, UserCreate, UserResponse, UserUpdate
from app.services.auth_service import (
    AuthError,
    authenticate_user,
    create_access_token,
    create_user,
    delete_user,
    list_users,
    revoke_token,
    update_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    redis: aioredis.Redis = Depends(get_redis),
):
    """Authenticate user credentials and issue a JWT access token."""
    try:
        user = await authenticate_user(redis, payload.username, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=user,
    )


@router.post("/logout")
async def logout(
    user_and_payload: tuple[UserResponse, dict] = Depends(get_current_user_with_payload),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Revoke the current JWT access token."""
    _, jwt_payload = user_and_payload
    await revoke_token(redis, str(jwt_payload["jti"]), int(jwt_payload["exp"]))
    return {"detail": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: UserResponse = Depends(get_current_user),
):
    """Return the currently authenticated user's profile."""
    return current_user


@router.get("/users", response_model=list[UserResponse])
async def get_all_users(
    redis: aioredis.Redis = Depends(get_redis),
    _super_admin: UserResponse = Depends(require_role("SUPER_ADMIN")),
):
    """Super Admin-only endpoint to list all users."""
    return await list_users(redis)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user_account(
    payload: UserCreate,
    redis: aioredis.Redis = Depends(get_redis),
    _super_admin: UserResponse = Depends(require_role("SUPER_ADMIN")),
):
    """Super Admin-only endpoint to create employee, admin, or super admin accounts."""
    try:
        return await create_user(redis, payload)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user_account(
    user_id: str,
    payload: UserUpdate,
    redis: aioredis.Redis = Depends(get_redis),
    super_admin: UserResponse = Depends(require_role("SUPER_ADMIN")),
):
    """Super Admin-only endpoint to update a user's role, active status, or password."""
    try:
        updated = await update_user(redis, user_id, payload, acting_user_id=super_admin.id)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found")
    return updated


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_account(
    user_id: str,
    redis: aioredis.Redis = Depends(get_redis),
    super_admin: UserResponse = Depends(require_role("SUPER_ADMIN")),
):
    """Super Admin-only endpoint to delete a user account."""
    try:
        deleted = await delete_user(redis, user_id, acting_user_id=super_admin.id)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found")

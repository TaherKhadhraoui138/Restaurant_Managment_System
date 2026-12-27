from typing import Callable, Optional

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.redis_client import get_redis
from app.schemas.auth import UserResponse, UserRole
from app.services.auth_service import (
    AuthError,
    decode_access_token,
    get_user_by_id,
    is_token_revoked,
)

bearer_scheme = HTTPBearer(auto_error=False)


async def validate_token_and_get_user(
    token: str,
    redis: aioredis.Redis,
) -> tuple[UserResponse, dict]:
    """Validate a raw JWT string, check revocation, and load the active user."""
    payload = decode_access_token(token)
    jti = str(payload["jti"])
    if await is_token_revoked(redis, jti):
        raise AuthError("Token has been revoked", status_code=401)

    user = await get_user_by_id(redis, str(payload["sub"]))
    if user is None:
        raise AuthError("User account no longer exists", status_code=401)
    if not user.active:
        raise AuthError("User account is inactive", status_code=403)
    return user, payload


async def get_current_user_with_payload(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    redis: aioredis.Redis = Depends(get_redis),
) -> tuple[UserResponse, dict]:
    """FastAPI dependency returning (UserResponse, jwt_payload) or raising 401/403."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return await validate_token_and_get_user(credentials.credentials, redis)
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def get_current_user(
    user_and_payload: tuple[UserResponse, dict] = Depends(get_current_user_with_payload),
) -> UserResponse:
    """FastAPI dependency returning the authenticated active user."""
    return user_and_payload[0]


def require_role(*allowed_roles: UserRole) -> Callable[..., UserResponse]:
    """FastAPI dependency factory enforcing that the user has one of allowed_roles."""

    async def _role_checker(
        current_user: UserResponse = Depends(get_current_user),
    ) -> UserResponse:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return current_user

    return _role_checker


async def authenticate_websocket(
    websocket: WebSocket,
    redis: aioredis.Redis,
) -> Optional[UserResponse]:
    """Authenticate a WebSocket connection via ?token=... or Authorization header."""
    token = websocket.query_params.get("token", "").strip()
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        return None

    try:
        user, _ = await validate_token_and_get_user(token, redis)
        return user
    except AuthError:
        return None

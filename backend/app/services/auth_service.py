import time
import uuid
from typing import Any, Optional

import bcrypt
import jwt
import redis.asyncio as aioredis

from app.config import get_settings
from app.schemas.auth import UserCreate, UserResponse, UserRole, UserUpdate
from app.services.redis_keys import (
    SEQ_USER,
    USERS_SET,
    revoked_token_key,
    user_key,
    username_index_key,
)


class AuthError(Exception):
    """Authentication or authorization failure."""

    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _deserialize_user(user_id: str, data: dict[str, str]) -> UserResponse:
    return UserResponse(
        id=user_id,
        username=data["username"],
        role=data["role"],  # type: ignore[arg-type]
        active=data.get("active", "1") == "1",
        created_at=float(data["created_at"]),
    )


async def create_user(redis: aioredis.Redis, payload: UserCreate) -> UserResponse:
    """Create a new user in HASH user:{id}, SET users, and username index."""
    normalized = payload.username.strip().lower()
    idx_key = username_index_key(normalized)
    if await redis.exists(idx_key):
        raise AuthError(f"Username '{payload.username}' already exists", status_code=409)

    user_id = str(await redis.incr(SEQ_USER))
    now = time.time()
    mapping = {
        "id": user_id,
        "username": payload.username.strip(),
        "password_hash": hash_password(payload.password),
        "role": payload.role,
        "active": "1" if payload.active else "0",
        "created_at": str(now),
    }

    pipe = redis.pipeline(transaction=True)
    pipe.hset(user_key(user_id), mapping=mapping)
    pipe.sadd(USERS_SET, user_id)
    pipe.set(idx_key, user_id)
    await pipe.execute()

    return _deserialize_user(user_id, mapping)


async def get_user_by_id(redis: aioredis.Redis, user_id: str) -> Optional[UserResponse]:
    """Fetch a user by ID from HASH user:{id}."""
    data = await redis.hgetall(user_key(user_id))
    if not data:
        return None
    return _deserialize_user(user_id, data)


async def list_users(redis: aioredis.Redis) -> list[UserResponse]:
    """List all users stored in SET users and HASH user:{id}."""
    user_ids = sorted(
        await redis.smembers(USERS_SET),
        key=lambda x: int(x) if x.isdigit() else x,
    )
    if not user_ids:
        return []

    pipe = redis.pipeline(transaction=False)
    for uid in user_ids:
        pipe.hgetall(user_key(uid))
    rows = await pipe.execute()

    users: list[UserResponse] = []
    for uid, data in zip(user_ids, rows):
        if data:
            users.append(_deserialize_user(uid, data))
    return users


async def update_user(
    redis: aioredis.Redis,
    user_id: str,
    payload: UserUpdate,
    acting_user_id: Optional[str] = None,
) -> Optional[UserResponse]:
    """Update a user's role, active status, or password."""
    key = user_key(user_id)
    if not await redis.exists(key):
        return None

    if acting_user_id and user_id == acting_user_id:
        if payload.active is False:
            raise AuthError("You cannot deactivate your own account", status_code=400)
        if payload.role is not None and payload.role != "SUPER_ADMIN":
            raise AuthError("You cannot demote your own SUPER_ADMIN role", status_code=400)

    updates: dict[str, str] = {}
    if payload.role is not None:
        updates["role"] = payload.role
    if payload.active is not None:
        updates["active"] = "1" if payload.active else "0"
    if payload.password is not None:
        updates["password_hash"] = hash_password(payload.password)

    if updates:
        await redis.hset(key, mapping=updates)
    return await get_user_by_id(redis, user_id)


async def delete_user(
    redis: aioredis.Redis,
    user_id: str,
    acting_user_id: Optional[str] = None,
) -> bool:
    """Delete a user HASH, username index, and SET membership."""
    if acting_user_id and user_id == acting_user_id:
        raise AuthError("You cannot delete your own account", status_code=400)

    key = user_key(user_id)
    data = await redis.hgetall(key)
    if not data:
        return False

    pipe = redis.pipeline(transaction=True)
    pipe.delete(key)
    pipe.srem(USERS_SET, user_id)
    if data.get("username"):
        pipe.delete(username_index_key(data["username"]))
    await pipe.execute()
    return True


async def get_user_record_by_username(
    redis: aioredis.Redis,
    username: str,
) -> Optional[tuple[UserResponse, str]]:
    """Fetch user model and password_hash by username."""
    user_id = await redis.get(username_index_key(username.strip()))
    if not user_id:
        return None
    data = await redis.hgetall(user_key(user_id))
    if not data:
        return None
    return _deserialize_user(user_id, data), data.get("password_hash", "")


async def authenticate_user(
    redis: aioredis.Redis,
    username: str,
    password: str,
) -> UserResponse:
    """Validate username/password and ensure the account is active."""
    record = await get_user_record_by_username(redis, username)
    if record is None:
        raise AuthError("Invalid username or password", status_code=401)
    user, password_hash = record
    if not verify_password(password, password_hash):
        raise AuthError("Invalid username or password", status_code=401)
    if not user.active:
        raise AuthError("User account is inactive", status_code=403)
    return user


def create_access_token(
    user: UserResponse,
    expires_minutes: Optional[int] = None,
) -> tuple[str, int]:
    """Generate a signed JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    ttl_minutes = expires_minutes if expires_minutes is not None else settings.jwt_access_token_expire_minutes
    now = int(time.time())
    exp = now + ttl_minutes * 60
    payload: dict[str, Any] = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": exp,
    }
    token = jwt.encode(payload, settings.get_jwt_secret(), algorithm=settings.jwt_algorithm)
    return token, ttl_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.get_jwt_secret(),
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Token has expired", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Invalid authentication token", status_code=401) from exc

    if not payload.get("sub") or not payload.get("jti"):
        raise AuthError("Malformed authentication token", status_code=401)
    return payload


async def revoke_token(redis: aioredis.Redis, jti: str, exp: int) -> None:
    """Mark a token JTI as revoked until its natural expiration."""
    ttl = max(1, int(exp - time.time()))
    await redis.setex(revoked_token_key(jti), ttl, "1")


async def is_token_revoked(redis: aioredis.Redis, jti: str) -> bool:
    """Return True if a token JTI has been revoked."""
    return bool(await redis.exists(revoked_token_key(jti)))

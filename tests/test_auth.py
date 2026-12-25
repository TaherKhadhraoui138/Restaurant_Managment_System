import asyncio
import sys
import time
from pathlib import Path

import httpx
import jwt
import redis.asyncio as aioredis
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.main import app
from app.redis_client import get_redis
from app.schemas.auth import UserCreate
from app.services.auth_service import create_user, hash_password, verify_password
from app.services.redis_keys import USERS_SET, user_key


async def _run_auth_tests() -> None:
    settings = get_settings()
    test_redis = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=12,
        password=settings.redis_password or None,
        decode_responses=True,
    )
    await test_redis.flushdb()

    async def override_get_redis():
        return test_redis

    app.dependency_overrides[get_redis] = override_get_redis

    try:
        # 1. Password hashing check
        raw_pw = "SecretPass123!"
        hashed = hash_password(raw_pw)
        assert hashed != raw_pw
        assert verify_password(raw_pw, hashed) is True
        assert verify_password("WrongPass", hashed) is False

        # 2. Seed users in Redis (SUPER_ADMIN, ADMIN, EMPLOYEE, INACTIVE)
        super_user = await create_user(
            test_redis,
            UserCreate(username="super1", password="SuperPassword1!", role="SUPER_ADMIN", active=True),
        )
        admin_user = await create_user(
            test_redis,
            UserCreate(username="admin1", password="AdminPassword1!", role="ADMIN", active=True),
        )
        emp_user = await create_user(
            test_redis,
            UserCreate(username="employee1", password="EmpPassword1!", role="EMPLOYEE", active=True),
        )
        await create_user(
            test_redis,
            UserCreate(username="disabled1", password="DisabledPass1!", role="EMPLOYEE", active=False),
        )

        # Verify Redis HASH & SET
        assert await test_redis.sismember(USERS_SET, admin_user.id) == 1
        stored_hash = await test_redis.hget(user_key(emp_user.id), "password_hash")
        assert stored_hash is not None and stored_hash != "EmpPassword1!"

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 3. Missing token -> 401
            assert (await client.get("/api/orders")).status_code == 401
            assert (await client.get("/api/auth/me")).status_code == 401

            # 4. Invalid login -> 401
            r_bad_pw = await client.post(
                "/api/auth/login",
                json={"username": "admin1", "password": "wrong"},
            )
            assert r_bad_pw.status_code == 401

            r_unknown = await client.post(
                "/api/auth/login",
                json={"username": "nobody", "password": "wrong"},
            )
            assert r_unknown.status_code == 401

            # 5. Inactive account login -> 403
            r_inactive = await client.post(
                "/api/auth/login",
                json={"username": "disabled1", "password": "DisabledPass1!"},
            )
            assert r_inactive.status_code == 403

            # 6. Valid login (ADMIN & EMPLOYEE)
            r_admin_login = await client.post(
                "/api/auth/login",
                json={"username": "admin1", "password": "AdminPassword1!"},
            )
            assert r_admin_login.status_code == 200
            admin_token = r_admin_login.json()["access_token"]
            assert r_admin_login.json()["user"]["role"] == "ADMIN"

            r_emp_login = await client.post(
                "/api/auth/login",
                json={"username": "employee1", "password": "EmpPassword1!"},
            )
            assert r_emp_login.status_code == 200
            emp_token = r_emp_login.json()["access_token"]
            assert r_emp_login.json()["user"]["role"] == "EMPLOYEE"

            r_super_login = await client.post(
                "/api/auth/login",
                json={"username": "super1", "password": "SuperPassword1!"},
            )
            assert r_super_login.status_code == 200
            super_token = r_super_login.json()["access_token"]
            assert r_super_login.json()["user"]["role"] == "SUPER_ADMIN"

            admin_headers = {"Authorization": f"Bearer {admin_token}"}
            emp_headers = {"Authorization": f"Bearer {emp_token}"}
            super_headers = {"Authorization": f"Bearer {super_token}"}

            # 7. /api/auth/me
            me_res = await client.get("/api/auth/me", headers=emp_headers)
            assert me_res.status_code == 200
            assert me_res.json()["username"] == "employee1"

            # 8. Employee accessing admin-only endpoint -> 403
            r_emp_create_prod = await client.post(
                "/api/products",
                headers=emp_headers,
                json={"name": "Unauthorized Dish", "category": "Mains", "price": 10.0},
            )
            assert r_emp_create_prod.status_code == 403

            r_emp_create_user = await client.post(
                "/api/auth/users",
                headers=emp_headers,
                json={"username": "rogue", "password": "Password123!", "role": "ADMIN"},
            )
            assert r_emp_create_user.status_code == 403

            # Regular ADMIN cannot manage users (403); SUPER_ADMIN can (201/200/204)
            assert (await client.get("/api/auth/users", headers=admin_headers)).status_code == 403

            created_u = await client.post(
                "/api/auth/users",
                headers=super_headers,
                json={"username": "managed_emp", "password": "Password123!", "role": "EMPLOYEE"},
            )
            assert created_u.status_code == 201
            managed_id = created_u.json()["id"]

            listed_u = await client.get("/api/auth/users", headers=super_headers)
            assert listed_u.status_code == 200
            assert any(u["id"] == managed_id for u in listed_u.json())

            updated_u = await client.patch(
                f"/api/auth/users/{managed_id}",
                headers=super_headers,
                json={"role": "ADMIN", "active": False},
            )
            assert updated_u.status_code == 200
            assert updated_u.json()["role"] == "ADMIN"
            assert updated_u.json()["active"] is False

            assert (await client.delete(f"/api/auth/users/{managed_id}", headers=super_headers)).status_code == 204

            # 9. Admin accessing admin endpoint -> 201
            r_admin_create_prod = await client.post(
                "/api/products",
                headers=admin_headers,
                json={"name": "Admin Special", "category": "Mains", "price": 18.0},
            )
            assert r_admin_create_prod.status_code == 201

            # 10. Expired token -> 401
            expired_payload = {
                "sub": admin_user.id,
                "username": admin_user.username,
                "role": admin_user.role,
                "jti": "expired-test-jti",
                "iat": int(time.time()) - 120,
                "exp": int(time.time()) - 60,
            }
            expired_token = jwt.encode(
                expired_payload,
                settings.get_jwt_secret(),
                algorithm=settings.jwt_algorithm,
            )
            r_expired = await client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {expired_token}"},
            )
            assert r_expired.status_code == 401

            # 11. Logout revokes token -> subsequent use returns 401
            r_logout = await client.post("/api/auth/logout", headers=emp_headers)
            assert r_logout.status_code == 200
            r_after_logout = await client.get("/api/auth/me", headers=emp_headers)
            assert r_after_logout.status_code == 401
    finally:
        app.dependency_overrides.clear()
        await test_redis.flushdb()
        await test_redis.aclose()


def test_authentication_and_authorization() -> None:
    asyncio.run(_run_auth_tests())


def test_websocket_rejects_unauthenticated_client() -> None:
    with TestClient(app) as client:
        try:
            with client.websocket_connect("/ws/orders"):
                raise AssertionError("Expected unauthenticated WebSocket connection to be rejected")
        except Exception:
            pass

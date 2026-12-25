"""Development CLI to create an initial ADMIN or EMPLOYEE user in Redis."""

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.redis_client import close_redis, get_redis
from app.schemas.auth import UserCreate
from app.services.auth_service import AuthError, create_user


async def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Restaurant Management System user in Redis.")
    parser.add_argument("--username", required=True, help="Username (3-64 chars)")
    parser.add_argument("--password", required=True, help="Password (min 6 chars)")
    parser.add_argument("--role", choices=["SUPER_ADMIN", "ADMIN", "EMPLOYEE"], default="ADMIN", help="User role")
    parser.add_argument("--inactive", action="store_true", help="Create user as inactive")
    args = parser.parse_args()

    redis = await get_redis()
    try:
        user = await create_user(
            redis,
            UserCreate(
                username=args.username,
                password=args.password,
                role=args.role,
                active=not args.inactive,
            ),
        )
        print(f"Created user id={user.id} username={user.username} role={user.role} active={user.active}")
    except AuthError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        sys.exit(1)
    finally:
        await close_redis()


if __name__ == "__main__":
    asyncio.run(main())

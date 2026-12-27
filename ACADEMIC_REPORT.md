# Academic Report — Role-Based Restaurant Order Management System with Redis

## 1. System Overview
The Restaurant Order Management System is a real-time web application built with **FastAPI** (Python), **Redis**, and **Vanilla JavaScript**. It coordinates front-of-house order taking and back-of-house kitchen execution using Redis data structures, atomic Lua scripting, Redis Pub/Sub, WebSockets, and JWT-based Role-Based Access Control (RBAC).

---

## 2. Two-Role Architecture (`EMPLOYEE` and `ADMIN`)

To separate operational responsibilities and enforce least-privilege access, the system defines two distinct roles:

| Aspect | `EMPLOYEE` (Server / Front-of-House) | `ADMIN` (Cook / Kitchen & Menu Manager) |
|---|---|---|
| **Order Creation** | Allowed (`POST /api/orders`) | Denied (`403`) |
| **Order Modification** | Allowed on `pending`/`accepted` (`PATCH /api/orders/{id}`) | Denied (`403`) |
| **Order Cancellation** | Allowed before preparation starts (`pending`/`accepted`) | Denied (`403`) |
| **Kitchen Workflow** | Denied (`403`) | Allowed (`pending → accepted → preparing → ready → completed`) |
| **Menu Management** | Read-only (`GET /api/products`) | Full CRUD + availability toggle |
| **User Provisioning** | Denied (`403`) | Allowed (`POST /api/auth/users`) |

### Security Enforcement
- **Password Security**: Passwords are salted and hashed with `bcrypt` before storage; plaintext passwords are never persisted.
- **Stateless JWT + Stateful Revocation**: Login (`POST /api/auth/login`) issues an `HS256` JWT containing `sub`, `username`, `role`, `jti`, and `exp`. Logout (`POST /api/auth/logout`) records `auth:revoked:{jti}` in Redis with a TTL matching the token's remaining lifetime.
- **Backend Authority**: FastAPI dependencies (`get_current_user`, `require_role`) validate every REST request, and `authenticate_websocket` validates WebSocket connections (`WS /ws/orders?token=...`), rejecting unauthenticated clients with WebSocket close code `1008`. Frontend view hiding is strictly a usability layer.

---

## 3. How Redis Supports the Workflow

1. **Entity Storage (`HASH` + `SET`)**:
   - `user:{id}`, `product:{id}`, `customer:{id}`, and `order:{id}` store structured fields in Redis Hashes, indexed by `users`, `products`, and `customers` Sets and `user:username:{username}` lookup keys.
2. **Queue-Driven Order Lifecycle (`LIST` + `SORTED SET`)**:
   - Each order status (`pending`, `accepted`, `preparing`, `ready`, `completed`, `cancelled`) maintains a dedicated Redis `LIST` (`orders:{status}`).
   - `orders:timeline` (`SORTED SET`) indexes all order IDs by creation timestamp for chronological history queries.
3. **Concurrency & Atomicity (`Lua`)**:
   - `TRANSITION_ORDER_STATUS_LUA` atomically verifies order existence, checks `VALID_STATUS_TRANSITIONS`, removes the order ID from `orders:{old_status}`, prevents duplicates in `orders:{new_status}`, pushes to the target queue, and updates `status` and `updated_at` in `order:{id}`. This prevents race conditions when concurrent requests attempt to transition the same order.
4. **Real-Time Synchronization (`Pub/Sub` → `WebSocket`)**:
   - Every order mutation publishes a JSON event (`order_created`, `order_accepted`, `order_preparing`, `order_ready`, `order_completed`, `order_cancelled`) to the `restaurant:events` channel.
   - A background FastAPI task subscribes to `restaurant:events` and broadcasts updates to all authenticated WebSocket clients, keeping employee and kitchen screens synchronized in real time.

---

## 4. Remaining Limitations
- **Frontend Browser Automation**: Backend REST, Redis, Auth/RBAC, concurrency, and WebSocket tests are automated via `pytest`; frontend UI flows are validated via JavaScript syntax checks and manual demonstration rather than headless browser E2E tests.
- **Single-Node Redis**: The current configuration targets a single Redis instance with AOF persistence rather than Redis Sentinel/Cluster.
- **No Self-Service Password Reset**: User accounts are managed via `scripts/create_user.py` and the admin `POST /api/auth/users` endpoint.

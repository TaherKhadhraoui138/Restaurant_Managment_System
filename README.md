# Restaurant Order Management System

A real-time Restaurant Order Management System built with **FastAPI**, **Vanilla JavaScript**, and **Redis** (HASH, LIST, SET, SORTED SET, Pub/Sub, and Lua atomic scripts), featuring **JWT authentication** and **role-based access control (RBAC)** for `EMPLOYEE` and `ADMIN` users.

---

## 1. Installation & Windows Setup

### Prerequisites
- **Python 3.11+**
- **Docker Desktop** (for Redis 7 with AOF persistence) or a local Redis server on port `6379`

### 1. Start Redis (with AOF persistence)
```powershell
docker compose up -d
```
Redis is configured in `docker-compose.yml` with `--appendonly yes --appendfsync everysec` and persistent volume `redis_data`.

### 2. Create Python virtual environment & install dependencies
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure environment variables
Copy `backend/.env.example` to `backend/.env` and set a strong `JWT_SECRET_KEY`:
```powershell
Copy-Item .env.example .env
```
Key variables in `backend/.env`:
- `REDIS_HOST` (default `localhost`)
- `REDIS_PORT` (default `6379`)
- `REDIS_DB` (default `0`)
- `REDIS_PASSWORD` (optional)
- `JWT_SECRET_KEY` (required in production; set a long random string)
- `JWT_ALGORITHM` (`HS256`)
- `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` (`60`)

### 4. Create the Initial Super Admin, Admin & Employee Accounts
Public admin registration is intentionally disabled. Use the development CLI script from the project root:
```powershell
# Create initial SUPER_ADMIN (User Management + Full Admin)
backend\.venv\Scripts\python.exe scripts\create_user.py --username superadmin --password SuperAdmin1! --role SUPER_ADMIN

# Create initial ADMIN (Kitchen / Manager)
backend\.venv\Scripts\python.exe scripts\create_user.py --username admin1 --password AdminPassword1! --role ADMIN

# Create an EMPLOYEE (Server / Cashier)
backend\.venv\Scripts\python.exe scripts\create_user.py --username employee1 --password EmpPassword1! --role EMPLOYEE
```
Once logged in as `SUPER_ADMIN`, you can create, edit, activate/deactivate, reset passwords for, and delete user accounts from the **User Management** UI or via `/api/auth/users`.

### 5. Seed Sample Menu & Orders (Optional)
```powershell
backend\.venv\Scripts\python.exe scripts\seed_data.py
```

### 6. Start FastAPI
```powershell
cd backend
.venv\Scripts\uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Frontend UI: `http://localhost:8000/`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/health`

---

## 2. Login & Role Permissions

Open `http://localhost:8000/` and sign in with your `EMPLOYEE` or `ADMIN` credentials. The backend validates the JWT on every API request and WebSocket connection (`401` if unauthenticated, `403` if insufficient permissions).

### `EMPLOYEE` (Server / Front-of-House)
- **Allowed actions**:
  - Browse available menu items (`GET /api/products`)
  - Create new orders (`POST /api/orders`)
  - View orders and order stats (`GET /api/orders`, `GET /api/orders/{id}`, `GET /api/orders/stats`)
  - Modify eligible orders (`pending` or `accepted`) (`PATCH /api/orders/{id}`)
  - Cancel eligible orders (`pending` or `accepted`) (`POST /api/orders/{id}/cancel`)
  - View and create customers (`GET /api/customers`, `POST /api/customers`)
- **UI Views**: Dashboard, New Order, Orders, Order History.

### `ADMIN` (Cook / Kitchen & Menu Manager)
- **Allowed actions**:
  - View all orders and stats
  - Advance order workflow: `pending -> accepted -> preparing -> ready -> completed` (`PATCH /api/orders/{id}/status`)
  - Add, edit, enable/disable, and delete menu products (`POST/PUT/DELETE /api/products`)
- **UI Views**: Kitchen Dashboard (4-column Kanban: Pending, Accepted, Preparing, Ready), Completed Orders, Menu Management, Order History.

### `SUPER_ADMIN` (System & User Administrator)
- **Allowed actions**:
  - All `ADMIN` capabilities (kitchen workflow + menu management)
  - List, create, update (role, active status, password), and delete users (`GET/POST /api/auth/users`, `PATCH/DELETE /api/auth/users/{id}`)
- **UI Views**: User Management, Kitchen Dashboard, Completed Orders, Menu Management, Order History.

---

## 3. Order Lifecycle

```
pending ──(ADMIN)──▶ accepted ──(ADMIN)──▶ preparing ──(ADMIN)──▶ ready ──(ADMIN)──▶ completed
   │                    │
   └──(EMPLOYEE)────────┴──(EMPLOYEE)──▶ cancelled
```
- **Cancellation policy**: Orders can only be cancelled by an `EMPLOYEE` while `pending` or `accepted` (before preparation starts). Attempting to cancel `preparing`, `ready`, or `completed` orders returns `400`.
- **Atomicity**: Status transitions execute via a Redis Lua script (`TRANSITION_ORDER_STATUS_LUA`) that checks existence, validates the transition, removes the ID from the old queue, deduplicates and pushes to the new queue, and updates the order `HASH` atomically.

---

## 4. Redis Data Structures

| Structure | Key Pattern | Purpose |
|---|---|---|
| `HASH` | `user:{id}` | User credentials (`password_hash`), `role`, `active`, `created_at` |
| `SET` | `users` | Set of all user IDs |
| `STRING` | `user:username:{username}` | Username-to-user-ID lookup index |
| `STRING` (TTL) | `auth:revoked:{jti}` | Revoked JWT IDs on logout |
| `HASH` | `product:{id}` | Menu item details and `available` flag |
| `SET` | `products` | Set of all product IDs |
| `HASH` | `customer:{id}` | Customer name, phone, `orders_count` |
| `SET` | `customers` | Set of all customer IDs |
| `HASH` | `order:{id}` | Order details, serialized items JSON, `status`, timestamps |
| `LIST` | `orders:{status}` | Per-status queues (`pending`, `accepted`, `preparing`, `ready`, `completed`, `cancelled`) |
| `SORTED SET` | `orders:timeline` | Chronological order index scored by `created_at` |
| `Pub/Sub` | `restaurant:events` | Real-time events (`order_created`, `order_accepted`, `order_preparing`, `order_ready`, `order_completed`, `order_cancelled`) |

---

## 5. API Documentation

- **Auth**: `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `POST /api/auth/users` (`ADMIN`)
- **Products**: `GET /api/products` (auth), `POST /api/products` (`ADMIN`), `PUT /api/products/{id}` (`ADMIN`), `DELETE /api/products/{id}` (`ADMIN`)
- **Orders**: `GET /api/orders` (auth), `GET /api/orders/stats` (auth), `GET /api/orders/{id}` (auth), `POST /api/orders` (`EMPLOYEE`), `PATCH /api/orders/{id}` (`EMPLOYEE`), `PATCH /api/orders/{id}/status` (`ADMIN`), `POST /api/orders/{id}/cancel` (`EMPLOYEE`)
- **Customers**: `GET /api/customers` (auth), `GET /api/customers/{id}` (auth), `POST /api/customers` (`EMPLOYEE`)
- **WebSocket**: `WS /ws/orders?token=<jwt>` (authenticated real-time broadcast)

---

## 6. Inspecting Redis Data (Redis Insight & CLI)

You can visualize all Redis keys (`user:*`, `product:*`, `order:*`, `orders:*`, `orders:timeline`, etc.) and monitor `restaurant:events` Pub/Sub messages using **Redis Insight**:

- **Windows Desktop App**: Download Redis Insight from https://redis.io/insight/, click **Add database**, and connect with:
  ```text
  redis://default@127.0.0.1:6379
  ```
- **Docker**:
  ```powershell
  docker run -d --name redisinsight -p 5540:5540 redis/redisinsight:latest
  ```
  Open `http://localhost:5540`, click **Add database**, and connect with:
  ```text
  redis://host.docker.internal:6379
  ```
- **Redis CLI (Quick Inspection)**:
  ```powershell
  docker exec -it restaurant-redis redis-cli
  ```
  Useful commands: `KEYS *`, `HGETALL order:1`, `LRANGE orders:pending 0 -1`, `SMEMBERS users`, `ZRANGE orders:timeline 0 -1 WITHSCORES`.

---

## 7. Running Tests

Ensure Redis is running on `localhost:6379`, then run from the project root:
```powershell
backend\.venv\Scripts\python.exe -m pytest -v tests/
```
Tests use isolated Redis databases (`db=12..15`) and flush only those test DBs.

---

## 8. Demonstration Guide

1. Start Redis (`docker compose up -d`) and FastAPI (`uvicorn app.main:app --port 8000`).
2. Create `admin1` (`ADMIN`) and `employee1` (`EMPLOYEE`) with `scripts/create_user.py`, and run `scripts/seed_data.py`.
3. Open **Window A** (`http://localhost:8000/`) and log in as `admin1` → lands on **Kitchen Dashboard**.
4. Open **Window B** (Incognito) and log in as `employee1` → lands on **Employee Dashboard**.
5. In **Window B** (`employee1`), go to **New Order**, add items, and submit → **Window A** (`admin1`) immediately receives the `order_created` WebSocket toast and displays the order in **Pending**.
6. In **Window A** (`admin1`), click **Accept Order** → **Start Preparing** → **Mark Ready** → **Complete Order**, observing live status updates in **Window B**.
7. Test cancellation in **Window B** on a `pending` order (succeeds) vs. a `preparing` order (blocked with `400`).

| Role | Username | Password |
| --- | --- | --- |
| SUPER_ADMIN (Users + Full Admin) | `superadmin` | `SuperAdmin1!` |
| ADMIN (Kitchen & Menu) | `admin1` | `AdminPassword1!` |
| EMPLOYEE (Server / Orders) | `employee1` | `EmpPassword1!` |
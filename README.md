# Restaurant Order Management System

Real-time restaurant ordering app built with **FastAPI**, **vanilla JavaScript** and **Redis**, with JWT login, role-based access and live updates over WebSockets.

## Setup (Windows)

You need **Python 3.11+** and **Docker Desktop**. Run these from the project folder:

```powershell
docker compose up -d
py -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Set a long random `JWT_SECRET_KEY` in `backend\.env`, then create the accounts and sample data:

```powershell
backend\.venv\Scripts\python.exe scripts\create_user.py --username superadmin --password SuperAdmin1! --role SUPER_ADMIN
backend\.venv\Scripts\python.exe scripts\create_user.py --username admin1 --password AdminPassword1! --role ADMIN
backend\.venv\Scripts\python.exe scripts\create_user.py --username employee1 --password EmpPassword1! --role EMPLOYEE
backend\.venv\Scripts\python.exe scripts\seed_data.py
```

## Run

```powershell
docker compose up -d
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

- App: http://localhost:8000
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

## Roles

Demo accounts only. Change these passwords for real use.

| Role | Login | Can do |
|---|---|---|
| Employee | `employee1` / `EmpPassword1!` | Create, edit and cancel orders; manage customers |
| Admin | `admin1` / `AdminPassword1!` | Run the kitchen board; manage the menu |
| Super admin | `superadmin` / `SuperAdmin1!` | Everything an admin can, plus manage users |

## Order flow

`pending → accepted → preparing → ready → completed`

Admins move orders forward. Employees can edit or cancel only while an order is `pending` or `accepted`. Status changes are atomic (Redis Lua script).

## Redis data

| Type | Keys | Stores |
|---|---|---|
| Hash | `user:{id}`, `product:{id}`, `customer:{id}`, `order:{id}` | Records |
| Set | `users`, `products`, `customers` | IDs |
| String | `user:username:{username}` | Username lookup |
| String with TTL | `auth:revoked:{jti}` | Logged-out tokens |
| List | `orders:{status}` | Order queue per status |
| Sorted set | `orders:timeline` | Orders by date |
| Pub/Sub | `restaurant:events` | Live order events |

## Open Redis Insight

Start Redis first (`docker compose up -d`), then pick one option.

**Desktop app**

1. Install it from https://redis.io/insight/ and open it.
2. Click **Add database**.
3. Enter `redis://default@127.0.0.1:6379` and save.

**Docker (nothing to install)**

1. Run `docker run -d --name redisinsight -p 5540:5540 redis/redisinsight:latest`
2. Open http://localhost:5540 and click **Add database**.
3. Enter `redis://host.docker.internal:6379` and save.

Next time, use `docker start redisinsight`.

Click the database to browse the keys. To watch live events, open **Pub/Sub**, subscribe, then create an order.

For the command line instead: `docker exec -it restaurant-redis redis-cli`

## Tests

With Redis running:

```powershell
backend\.venv\Scripts\python.exe -m pytest -v tests/
```

Tests use Redis databases 12–15 and clear only those.

## Demo

1. Log in as `admin1` in one window and `employee1` in a private window.
2. As the employee, create an order. It appears instantly on the kitchen board.
3. As the admin, accept, prepare, mark ready and complete it.
4. Cancel a `pending` order (works), then try one that is `preparing` (blocked).
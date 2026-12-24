# Restaurant Order Management System

A real-time Restaurant Order Management System built with **FastAPI**, **Vanilla JavaScript**, and **Redis** (HASH, LIST, SET, SORTED SET, PUB/SUB).

## Phase 1 — Setup & Run

### 1. Start Redis (with AOF persistence)
```powershell
docker compose up -d
```

### 2. Create Python virtual environment & install dependencies
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Start FastAPI
```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Verify
- Health endpoint: `http://localhost:8000/api/health`
- Swagger UI: `http://localhost:8000/docs`
- Frontend: `http://localhost:8000/`

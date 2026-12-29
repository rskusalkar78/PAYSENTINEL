# PaySentinel — FastAPI Backend & PostgreSQL Integration (Phases 4 & 6)

Research prototype API serving the **10-feature `cyclical_time` XGBoost + Platt calibration** fraud risk model with persistent **PostgreSQL (SQLAlchemy 2.0 + Alembic + Psycopg 3)** storage.

> **Research Disclaimer:** Trained on synthetic PaySim data. Risk scores are **not** guaranteed real-world probabilities of fraud, and this service is **not** production-ready until validated on live payment data.

## PostgreSQL Setup (Local Windows)

1. **Install PostgreSQL** (via installer or `winget install PostgreSQL.PostgreSQL.16`).
2. **Create database** in `psql`:
   ```sql
   CREATE DATABASE paysentinel;
   ```
3. **Configure environment:** Copy `backend/.env.example` to `backend/.env` and set your own credentials:
   ```env
   DATABASE_URL="postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/paysentinel"
   ```
   *(Never commit `backend/.env` or real credentials.)*
4. **Run Alembic migrations** (from `backend/`):
   ```powershell
   cd C:\Users\ROHAN\Desktop\PAYSENTINEL\backend
   ..\.venv\Scripts\python.exe -m alembic upgrade head
   ```

## Start Backend & Frontend (Simultaneously)

**Terminal 1 — FastAPI Backend:**
```powershell
cd C:\Users\ROHAN\Desktop\PAYSENTINEL
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Swagger UI: http://127.0.0.1:8000/docs
- Health Check: http://127.0.0.1:8000/health

**Terminal 2 — React + Vite Frontend:**
```powershell
cd C:\Users\ROHAN\Desktop\PAYSENTINEL\frontend
npm run dev
```
- Dashboard UI: http://localhost:5173

## API Endpoints
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service liveness, model status, and `database_connected` flag |
| `GET` | `/api/v1/model/info` | Active model metadata and exact 10-feature contract |
| `POST` | `/api/v1/predict` | Single tx scoring (`?include_explanation=true` for SHAP) + DB persistence |
| `POST` | `/api/v1/predict/batch` | Vectorized batch scoring with partial-failure persistence reporting |
| `GET` | `/api/v1/transactions` | Paginated transactions with `transaction_type`, `classification`, date filters |
| `GET` | `/api/v1/transactions/{id}` | Single persisted transaction record (`404` if missing) |
| `GET` | `/api/v1/alerts` | Paginated `fraud_alerts` with status and date filters |
| `GET` | `/api/v1/dashboard/stats` | Aggregate KPIs computed from PostgreSQL records |

## Run Tests
```powershell
cd C:\Users\ROHAN\Desktop\PAYSENTINEL
.venv\Scripts\python.exe -m pytest backend/tests -v
```

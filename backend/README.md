# PaySentinel — FastAPI Backend (Phase 4)

Research prototype API serving the **10-feature `cyclical_time` XGBoost + Platt calibration** fraud risk model.

> **Research Disclaimer:** This backend serves a model trained on synthetic PaySim data. Risk scores are **not** guaranteed real-world probabilities of fraud, and this service is **not** production-ready until validated on real payment logs.

## Active Model Contract
- **Artifact directory:** `ml/models/temporal_robustness/cyclical_time/` (read-only)
  - `xgboost.joblib`
  - `scaler.joblib`
  - `calibrator_platt.joblib`
  - `metadata.json`
- **Exact 10 features (ordered):**
  `hour_sin`, `hour_cos`, `amount`, `oldbalanceOrg`, `amount_to_balance_ratio`, `type_CASH_IN`, `type_CASH_OUT`, `type_DEBIT`, `type_PAYMENT`, `type_TRANSFER`
- **Scaled features (`StandardScaler`):** `amount`, `oldbalanceOrg`, `amount_to_balance_ratio`
- **Default risk threshold (Platt-calibrated, validation F1-optimal):** `0.439306`

## Start the Server (from project root)
```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

- **Swagger UI:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/health

## Endpoints
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service liveness and model load status |
| `GET` | `/api/v1/model/info` | Active model metadata and exact feature contract |
| `POST` | `/api/v1/predict` | Single transaction scoring (`?include_explanation=true` for SHAP) |
| `POST` | `/api/v1/predict/batch` | Vectorized batch scoring |

## Run Tests
```powershell
.venv\Scripts\python.exe -m pytest backend/tests -v
```

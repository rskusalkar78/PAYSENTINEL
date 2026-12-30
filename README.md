## Phase 6 — PostgreSQL Database Integration

### Overview

PaySentinel now integrates PostgreSQL for persistent storage of transaction predictions and fraud alerts.

Previously, transaction monitoring data was maintained in application memory. With Phase 6, the backend can persist transaction records, retrieve historical transactions, manage fraud alerts, and provide database-backed dashboard statistics.

### Technology Stack

| Technology | Purpose |
|---|---|
| PostgreSQL 19 | Relational database |
| SQLAlchemy 2.0 | ORM and database operations |
| Alembic | Database schema migrations |
| Psycopg 3 | PostgreSQL database driver |
| FastAPI | REST API backend |
| React + TypeScript | Frontend dashboard |

### Database Architecture

The initial database schema contains two primary entities:

**1. Transactions**
- Stores transaction information and prediction results.
- Maintains transaction risk scores and model metadata.
- Supports transaction retrieval, filtering and pagination.

**2. Fraud Alerts**
- Stores alerts associated with flagged transactions.
- Maintains alert status and transaction relationships.
- Supports retrieval and monitoring of fraud alerts.

Database relationships and constraints help maintain data integrity.

### Backend API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/transactions` | Retrieve transactions |
| GET | `/api/v1/transactions/{transaction_id}` | Retrieve a specific transaction |
| GET | `/api/v1/alerts` | Retrieve fraud alerts |
| GET | `/api/v1/dashboard/stats` | Retrieve dashboard statistics |
| POST | `/api/v1/predict` | Predict and persist a transaction |
| POST | `/api/v1/predict/batch` | Process and persist batch predictions |

### Database Setup

**1. Create the PostgreSQL database**

```sql
CREATE DATABASE paysentinel;
```

**2. Configure environment variables**

Create `backend/.env` using `backend/.env.example` as the template.

Configure the database connection:

```env
DATABASE_URL="postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/paysentinel"
```

Never commit actual database credentials to GitHub.

**3. Apply database migrations**

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
```

**4. Start the FastAPI backend**

```powershell
cd ..
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

**5. Open API documentation**

Visit `http://127.0.0.1:8000/docs`.

### Integration Verification

The following integration checks have been performed:

- PostgreSQL database successfully created.
- Initial Alembic migration successfully applied.
- FastAPI dashboard statistics endpoint returned HTTP 200.
- Transaction prediction successfully returned HTTP 200.
- Transaction persistence confirmed through the prediction response.
- Transaction retrieval and fraud-alert endpoints executed successfully.

### Project Architecture

```text
PaySentinel/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   └── services/
│   ├── alembic/
│   ├── tests/
│   ├── .env.example
│   └── README.md
│
├── frontend/
│   └── src/
│
├── ml/
│   ├── models/
│   ├── notebooks/
│   └── src/
│
└── README.md
```

*Note: This is a conceptual overview of the project structure; individual filenames may differ.*

### Current Development Status

| Phase | Description | Status |
|---|---|---|
| Phase 1 | ML Model Training | Completed |
| Phase 2 | Explainable AI and Model Validation | Completed |
| Phase 3 | Chronological Training and Feature Robustness | Completed |
| Phase 4 | FastAPI Backend | Completed |
| Phase 5 | React Dashboard Integration | Completed |
| Phase 6 | PostgreSQL Database Integration | Completed |
| Phase 7 | Authentication and User Management | Upcoming |

### Engineering Limitations

PaySentinel currently uses the synthetic PaySim dataset. Its model evaluation results should not be interpreted as proof of real-world fraud detection performance.

Further development is required for production deployment, including authentication, operational monitoring, real-world validation, and robust handling of changing fraud prevalence.

---

**PaySentinel — Building an Explainable and Data-Driven Digital Payment Fraud Detection Platform.**
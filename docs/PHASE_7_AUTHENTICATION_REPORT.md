# PaySentinel — Phase 7: Authentication and Authorization Verification Report

**Project:** PaySentinel (AI-Powered Digital Payment Fraud Detection Platform)  
**Phase:** Phase 7 — Authentication and User Management  
**Status:** Implemented & Partially Manually Verified (Research Prototype — Not Production-Certified)  
**Date:** 2027-01-02

---

## 1. Authentication Architecture

### 1.1 Password Hashing (`Argon2id`)
- Implemented in `backend/app/core/security.py` using `argon2-cffi` (`argon2.PasswordHasher()`).
- Plaintext passwords are never stored, logged, or returned in API responses.
- Verification uses Argon2's constant-time verification and handles `VerifyMismatchError`, `VerificationError`, and `InvalidHashError` safely.
- During login for non-existent emails, a dummy Argon2 verification is executed to mitigate timing-based account enumeration.

### 1.2 JWT Access-Token Authentication
- Implemented using `PyJWT` (`HS256` by default via `JWT_ALGORITHM`).
- Secret key is read exclusively from environment configuration (`JWT_SECRET_KEY`, validated to be at least 32 characters; never hardcoded or committed).
- Access tokens carry `sub` (user ID), `role`, `iat`, `exp`, and `type: "access"` claims.
- Default token lifetime is configurable via `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` (`30` minutes).
- Token decoding enforces signature verification, expiration (`exp`), and required claims (`sub`, `exp`, `iat`, `type`).

### 1.3 Login Rate Limiting
- Thread-safe, in-memory sliding-window limiter (`SlidingWindowRateLimiter`) keyed by `<client_ip>:<normalized_email>`.
- Defaults: `5` failed attempts per `60`-second window (configurable via `LOGIN_RATE_LIMIT_ATTEMPTS` and `LOGIN_RATE_LIMIT_WINDOW_SECONDS`).
- Exceeding the limit returns HTTP `429 Too Many Requests` (`error_code: "TOO_MANY_REQUESTS"`).
- Failed login attempts return a uniform HTTP `401 Unauthorized` message (`"Invalid email or password."`).

### 1.4 User Registration, Login, Profile & Logout
- `POST /api/v1/auth/register` — Public self-registration. Uses `ConfigDict(extra="forbid")` and validates email format (`EmailStr`), full name length (`2–120`), and password length (`>= 8`). Always assigns the least-privileged `FRAUD_ANALYST` role. Duplicate emails return HTTP `409 Conflict`.
- `POST /api/v1/auth/login` — Verifies Argon2id hash and `is_active` flag; returns signed Bearer JWT and sanitized `UserResponse`.
- `GET /api/v1/auth/me` — Returns the currently authenticated user's profile without `hashed_password`.
- `POST /api/v1/auth/logout` — Returns stateless logout confirmation instructing the client to discard the access token.
- `backend/scripts/create_admin.py` — Secure CLI bootstrap script for creating `ADMIN` accounts using `getpass` (or `ADMIN_PASSWORD` env var); no hardcoded credentials.

---

## 2. Role-Based Access Control (RBAC)

### 2.1 Defined Roles
| Role | Intended Access | Provisioning |
| :--- | :--- | :--- |
| `ADMIN` | Full access to analyst endpoints plus user listing (`GET /api/v1/auth/users`). | Bootstrapped via `backend/scripts/create_admin.py` only. |
| `FRAUD_ANALYST` | Fraud scoring, SHAP explanations, persisted transaction monitoring, fraud alerts, dashboard KPIs, model info, `/me`, `/logout`. | Public self-registration (`POST /api/v1/auth/register`). |

### 2.2 Live Database Verification (No Blind Trust in JWT Claims)
- The `get_current_user` dependency in `backend/app/api/dependencies.py` **always** queries PostgreSQL by token `sub` (user ID) on every authenticated request.
- Access is denied with HTTP `401` if the user no longer exists or has `is_active = False`, even if the JWT signature is valid and unexpired.
- `require_roles(*allowed_roles)` checks the **live database `user.role`**, defeating stale or forged JWT role claims with HTTP `403 Forbidden`.

### 2.3 Endpoint Protection Matrix
| Method | Endpoint | Access Requirement |
| :--- | :--- | :--- |
| `GET` | `/health` | Public |
| `POST` | `/api/v1/auth/register` | Public (always creates `FRAUD_ANALYST`) |
| `POST` | `/api/v1/auth/login` | Public (rate-limited) |
| `GET` | `/api/v1/auth/me` | `FRAUD_ANALYST` or `ADMIN` |
| `POST` | `/api/v1/auth/logout` | `FRAUD_ANALYST` or `ADMIN` |
| `GET` | `/api/v1/auth/users` | **`ADMIN` only** |
| `GET` | `/api/v1/model/info` | `FRAUD_ANALYST` or `ADMIN` |
| `POST` | `/api/v1/predict` | `FRAUD_ANALYST` or `ADMIN` |
| `POST` | `/api/v1/predict/batch` | `FRAUD_ANALYST` or `ADMIN` |
| `GET` | `/api/v1/transactions` | `FRAUD_ANALYST` or `ADMIN` |
| `GET` | `/api/v1/transactions/{transaction_id}` | `FRAUD_ANALYST` or `ADMIN` |
| `GET` | `/api/v1/alerts` | `FRAUD_ANALYST` or `ADMIN` |
| `GET` | `/api/v1/dashboard/stats` | `FRAUD_ANALYST` or `ADMIN` |

---

## 3. PostgreSQL Integration

### 3.1 `users` Table (`backend/app/models/user.py`)
| Column | Type | Constraints / Indexes |
| :--- | :--- | :--- |
| `id` | `Integer` | Primary key, auto-increment |
| `email` | `String(255)` | `NOT NULL`, `UNIQUE`, unique index `ix_users_email` |
| `full_name` | `String(120)` | `NOT NULL` |
| `hashed_password` | `String(255)` | `NOT NULL` (Argon2id hash only) |
| `role` | `String(32)` | `NOT NULL`, default `'FRAUD_ANALYST'`, `CHECK (role IN ('ADMIN', 'FRAUD_ANALYST'))`, indexed |
| `is_active` | `Boolean` | `NOT NULL`, default `true` |
| `created_at` | `DateTime(timezone=True)` | `NOT NULL` |
| `updated_at` | `DateTime(timezone=True)` | `NOT NULL`, auto-updated |

Composite index: `ix_users_role_active (role, is_active)`.

### 3.2 Alembic Migration `0002_add_users_table`
- File: `backend/alembic/versions/0002_add_users_table.py`
- Revision chain: `0001_initial_schema` → `0002_add_users_table`.
- Fully reversible (`upgrade()` creates `users` and indexes; `downgrade()` drops `users`).
- Does **not** alter or drop `transactions` or `fraud_alerts` tables.
- Database connection is configured via `DATABASE_URL` environment variable in `backend/.env` (excluded from Git).

---

## 4. Frontend Integration (`frontend/src/`)

- **Login Page** (`src/pages/LoginPage.tsx`): Email/password form, loading state, structured error display, link to registration.
- **Registration Page** (`src/pages/RegisterPage.tsx`): Full name, email, and password form (minimum 8 characters), clearly notes that public registration assigns `FRAUD_ANALYST`.
- **Authentication State Management** (`src/hooks/useAuth.tsx`): React context providing `user`, `token`, `isAuthenticated`, `isLoadingAuth`, `login()`, `register()`, and `logout()`, with session restoration via `GET /api/v1/auth/me`.
- **Protected Routes** (`src/components/auth/ProtectedRoute.tsx` & `src/App.tsx`): Redirects unauthenticated users to `/login` while preserving the attempted route. All 7 dashboard pages are wrapped in `ProtectedRoute`.
- **Axios Authentication Interceptors** (`src/services/api.ts`):
  - Request interceptor attaches `Authorization: Bearer <token>` when a token is present.
  - Response interceptor clears stored tokens on HTTP `401` responses from non-login/non-register endpoints.
- **Layout Integration** (`src/layouts/DashboardLayout.tsx`): Displays the authenticated user's email, role badge (`ADMIN` / `FRAUD_ANALYST`), and Logout button.

---

## 5. Verification Results

| Check | Result | Notes |
| :--- | :---: | :--- |
| Backend test suite (`pytest backend/tests -v`) | **PASSED (29/29)** | 21 existing API/DB/ML tests + 8 new auth/JWT/RBAC/rate-limit tests (based on the Phase 7 test report). |
| Frontend TypeScript typecheck (`npm run typecheck`) | **PASSED** | `0` errors. |
| Frontend production build (`npm run build`) | **PASSED** | Clean Vite production bundle. |
| Alembic migration DDL (`0002_add_users_table`) | **PASSED** | Verified PostgreSQL DDL generation via `alembic upgrade head --sql`. |
| Admin account creation (`create_admin.py`) | **PASSED** | Manually verified successful. |
| Admin login (`POST /api/v1/auth/login`) | **PASSED** | Manually verified successful. |
| Fraud Analyst registration (`POST /api/v1/auth/register`) | **PASSED** | Manually verified successful. |

---

## 6. Remaining Security Limitations

1. **Token Stored in `localStorage`:** Access tokens are stored in browser `localStorage` for local Vite/FastAPI development. For production deployments, migrate to `HttpOnly; Secure; SameSite` cookies with CSRF protection.
2. **No Server-Side Token Revocation:** `POST /api/v1/auth/logout` is stateless (client discards the token). Previously issued tokens remain valid until expiration (`exp`) unless the user is deactivated in PostgreSQL. A Redis or database denylist plus refresh-token rotation should be added before production use.
3. **Single-Worker In-Memory Rate Limiter:** `SlidingWindowRateLimiter` stores attempt history in process memory. Multi-worker or multi-instance deployments require a shared store (e.g., Redis) or reverse-proxy rate limiting.
4. **Production Security Hardening Required:** TLS termination, strict CORS allowlists, secret rotation, centralized audit logging of auth events, account lockout/MFA policies, and external security testing are required before any production deployment.

---

## 7. Manual Verification Checklist

### Completed Manual Verifications
- [x] Admin account created securely via `backend/scripts/create_admin.py`.
- [x] Admin login succeeded via `POST /api/v1/auth/login`.
- [x] Fraud Analyst account self-registered via `POST /api/v1/auth/register`.
- [x] Automated backend suite passed (`29/29`), frontend typecheck passed, and frontend production build passed.

### Pending Manual Verifications (Not Yet Manually Confirmed)
- [ ] `FRAUD_ANALYST` login via UI and verification that role badge displays `FRAUD_ANALYST`.
- [ ] `FRAUD_ANALYST` request to `GET /api/v1/auth/users` returns HTTP `403 Forbidden` against live PostgreSQL.
- [ ] `ADMIN` request to `GET /api/v1/auth/users` returns HTTP `200 OK` without exposing `hashed_password`.
- [ ] Unauthenticated request to `/api/v1/predict`, `/api/v1/transactions`, `/api/v1/alerts`, `/api/v1/dashboard/stats`, and `/api/v1/model/info` returns HTTP `401 Unauthorized` against live server.
- [ ] Live login rate limiting triggers HTTP `429 Too Many Requests` after exceeding `LOGIN_RATE_LIMIT_ATTEMPTS`.
- [ ] Deactivating a user (`is_active = false`) in PostgreSQL immediately blocks an existing valid JWT with HTTP `401`.
- [ ] Alembic downgrade (`alembic downgrade -1`) and re-upgrade (`alembic upgrade head`) verified against live PostgreSQL without affecting `transactions` or `fraud_alerts`.
- [ ] Full browser logout flow clears token and redirects protected routes back to `/login`.

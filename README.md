# TrustVault

A production-quality confidential document-sharing web application built with **React, Vite, Tailwind CSS, Flask, MySQL 8, and private Supabase Storage**.

TrustVault enforces all authentication, permission checks (`VIEW` vs `DOWNLOAD`), immediate access revocation, and tamper-evident audit logging on the backend—never trusting client-side checks or exposing public storage URLs.

---

## Problem Statement

Conventional file-sharing tools frequently rely on guessable or long-lived file URLs, client-side UI restrictions, or mutable logs. Once a link leaks or a recipient's access is revoked, old URLs often continue working. TrustVault solves this by:

1. Storing all files inside a **private Supabase Storage bucket** behind non-predictable UUID object keys.
2. Streaming every file exclusively through **authenticated Flask endpoints** (`/view` and `/download`) after real-time database authorisation.
3. Enforcing **immediate revocation** on the next server request with `Cache-Control: no-store` headers and zero signed storage URLs.
4. Recording security-relevant events in a **MySQL-trigger-protected, SHA-256 hash-chained audit trail** written atomically inside the same database transaction.

---

## Architecture

```text
Browser (React + Vite + Tailwind + Axios)
   │  HTTPS + HttpOnly SameSite=Lax Session Cookie + X-CSRFToken
   ▼
Flask Web Service (backend/app/)
   ├── MySQLSessionInterface (opaque cookie token -> SHA-256 lookup in user_sessions)
   ├── Argon2id Auth + Flask-Limiter + Flask-WTF CSRF
   ├── Centralised Permission Service (OWNER / VIEW / DOWNLOAD / ADMIN)
   ├── Transactional Audit Service (InnoDB row lock + SHA-256 hash chain)
   ├── MySQL 8 Database (users, documents, document_permissions, audit_logs, triggers)
   └── Private Storage Client (httpx + SUPABASE_SERVICE_ROLE_KEY -> Private Bucket)
```

In production, Flask serves the compiled `frontend/dist` SPA bundle under the same origin as `/api/*`, allowing strict `HttpOnly`, `SameSite=Lax`, and `Secure` session cookies without cross-site cookie relaxation.

---

## Technology Stack

- **Frontend:** React 18, Vite 6, JavaScript, Tailwind CSS 3, React Router 6, Axios
- **Backend:** Python 3.12, Flask 3.1, Flask-SQLAlchemy, Flask-Migrate, Argon2id (`argon2-cffi`), Flask-WTF (CSRF), Flask-Limiter, Gunicorn
- **Database:** MySQL 8 (`PyMySQL` + `cryptography`, InnoDB `BEFORE UPDATE`/`BEFORE DELETE` triggers)
- **Storage:** Supabase Storage (private bucket accessed strictly via server-side service role key)
- **Testing:** Pytest against real MySQL 8 (`trustvault_test`)
- **Deployment:** Render Web Service + Managed Cloud MySQL 8 + Supabase Storage

---

## Local Setup (Windows PowerShell)

Run commands from **`D:\TrustVault`** unless noted otherwise.

### 1. Backend Environment
```powershell
python -m venv backend\venv
backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
```

### 2. Environment Variables (`.env`)
Configure `D:\TrustVault\.env` (never commit `.env` to Git):

| Variable | Description |
|----------|-------------|
| `FLASK_ENV` | `development` locally, `production` on Render |
| `SECRET_KEY` | 64-char random hex string (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `DATABASE_URL` | MySQL 8 URI (`mysql+pymysql://...` or `mysql://...?ssl-mode=REQUIRED`) |
| `TEST_DATABASE_URL` | Dedicated MySQL 8 test database URI (`trustvault_test`) |
| `MYSQL_SSL_REQUIRED` | `true` for TLS-secured Cloud MySQL |
| `MYSQL_SSL_CA` | Path to CA certificate file (e.g., `backend/certs/ca.pem`) |
| `MYSQL_SSL_CA_PEM` | Inline CA PEM content (recommended on Render) |
| `SUPABASE_URL` | Supabase Project URL (`https://<project>.supabase.co`) |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend-only Supabase `service_role` key |
| `SUPABASE_BUCKET` | Private bucket name (default: `trustvault-documents`) |
| `SESSION_COOKIE_SECURE` | `false` on HTTP localhost, `true` in HTTPS production |
| `MAX_CONTENT_LENGTH_MB` | Upload size limit in MB (default: `10`) |

### 3. Database Setup & Migrations
Ensure `trustvault` and `trustvault_test` databases exist in MySQL 8, then apply migrations:
```powershell
cd backend
.\venv\Scripts\flask.exe --app run.py db upgrade
```

Optional — create or promote an initial `ADMIN` user via CLI:
```powershell
.\venv\Scripts\flask.exe --app run.py create-admin
```

### 4. Supabase Storage Configuration
1. Open your Supabase project -> **Storage** -> **New bucket**.
2. Create a bucket named `trustvault-documents` with **Public bucket OFF (Private)**.
3. Copy your **Project URL** and **`service_role`** key from **Project Settings -> API** into `.env`.

### 5. Frontend Setup & Running Locally
```powershell
cd frontend
npm install
```

Run backend (Terminal 1 in `D:\TrustVault\backend`):
```powershell
.\venv\Scripts\flask.exe --app run.py run --port 5000
```

Run frontend dev server with `/api` proxy (Terminal 2 in `D:\TrustVault\frontend`):
```powershell
npm run dev
```
Open `http://localhost:5173`.

To test the single-origin production build locally:
```powershell
cd frontend
npm run build
cd ..\backend
.\venv\Scripts\flask.exe --app run.py run --port 5000
```

---

## REST API Reference

All state-changing routes require `X-CSRFToken` (obtained from `GET /api/auth/csrf-token`) and an authenticated `HttpOnly` session cookie where marked.

### Auth
- `GET /api/health` — MySQL connectivity health check
- `GET /api/auth/csrf-token` — Issue session-bound CSRF token
- `POST /api/auth/register` — Register standard `USER` account (rate-limited; rejects `role` escalation)
- `POST /api/auth/login` — Authenticate and rotate server-side session (`LOGIN_SUCCESS` audited)
- `POST /api/auth/logout` — Revoke server-side session immediately (auth required)
- `GET /api/auth/me` — Current user profile (auth required)
- `PATCH /api/auth/me` — Update username/email/password; rejects `role` changes (auth required)

### Documents
- `POST /api/documents` — Upload file privately (`multipart/form-data`: `file`, `title`, optional `description`)
- `GET /api/documents` — Returns `{ owned, shared_with_me, shared_by_me }`
- `GET /api/documents/<id>` — Authorised metadata (never exposes `storage_key` or bucket URL)
- `GET /api/documents/<id>/view` — Stream inline with `no-store` headers (`OWNER`, `VIEW`, `DOWNLOAD`, `ADMIN`)
- `GET /api/documents/<id>/download` — Stream attachment with `no-store` headers (`OWNER`, `DOWNLOAD`, `ADMIN`; `403` for `VIEW`)
- `DELETE /api/documents/<id>` — Delete document from private storage & MySQL (`OWNER` or `ADMIN`)

### Sharing & Revocation
- `GET /api/users/search?q=<term>` — Search active users to share with
- `GET /api/documents/<id>/shares` — List active recipients (`OWNER` or `ADMIN`)
- `POST /api/documents/<id>/shares` — Grant/update `{ user_id, permission: "VIEW" | "DOWNLOAD" }`
- `PATCH /api/documents/<id>/shares/<user_id>` — Change permission level (`OWNER` or `ADMIN`)
- `DELETE /api/documents/<id>/shares/<user_id>` — Immediately revoke recipient access (`OWNER` or `ADMIN`)

### Audit & Admin
- `GET /api/audit-logs` — Read-only audit trail (owned documents for `USER`; all events for `ADMIN`; optional `?action=` / `?document_id=`)
- `GET /api/audit-logs/verify` — Verify entire SHA-256 hash chain (`ADMIN` only)
- `GET /api/admin/overview` — Platform stats & chain integrity (`ADMIN` only)
- `GET /api/admin/users` — User directory (`ADMIN` only)
- `PATCH /api/admin/users/<id>/status` — Enable/disable user (`ADMIN` only)
- `GET /api/admin/documents` — All documents overview (`ADMIN` only)

---

## Automated Security Testing

Tests run against real MySQL 8 (`TEST_DATABASE_URL`) using `InMemoryPrivateStorage` for deterministic storage isolation.

```powershell
cd D:\TrustVault\backend
.\venv\Scripts\python.exe -m pytest -v
```

Security guarantees tested:
- **G1** (`test_g1_no_unauthorised_access`): Unauthenticated, cross-user, IDOR ID guessing, and storage URL isolation.
- **G2** (`test_g2_immediate_revocation_and_old_link_denial`): Immediate revocation blocking next view, download, and saved links.
- **G3** (`test_g3_view_vs_download_permission_enforcement`): `VIEW` download denial and live permission updates.
- **G4** (`test_g4_owner_only_operations_admin_access_and_privilege_escalation`): Owner-only sharing/deletion, admin access, and role escalation prevention.
- **G5** (`test_g5_tamper_evident_audit_deletion_and_reordering_detection` & `test_stage8_audit.py`): Transactional audit logging, duplicate/failed-event consistency, MySQL `BEFORE UPDATE`/`BEFORE DELETE` triggers, and SHA-256 hash-chain tamper/delete/reorder verification.

---

## Deployment on Render

1. Push this project to a **PRIVATE GitHub repository** (confirm `.env` and `backend/certs/` are ignored).
2. In Render, create a new **Web Service** (or Blueprint using [render.yaml](file:///D:/TrustVault/render.yaml)):
   - **Build Command:** `cd frontend && npm ci && npm run build && cd ../backend && pip install -r requirements.txt`
   - **Start Command:** `cd backend && flask --app run.py db upgrade && gunicorn run:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`
3. Set Environment Variables in Render:
   - `FLASK_ENV=production`, `FLASK_APP=run.py`
   - `SECRET_KEY` (generated)
   - `DATABASE_URL` (Cloud MySQL URI pointing to `trustvault`)
   - `MYSQL_SSL_REQUIRED=true` and `MYSQL_SSL_CA_PEM` (contents of your Aiven `ca.pem`)
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_BUCKET=trustvault-documents`
   - `SESSION_COOKIE_SECURE=true`, `SESSION_COOKIE_SAMESITE=Lax`
4. Open the Render Shell once deployed to create your `ADMIN` account:
   ```bash
   cd backend && flask --app run.py create-admin
   ```

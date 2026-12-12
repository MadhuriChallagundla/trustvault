# TrustVault AI Engineering Log (`PROMPTS.md`)

This file records actual prompts, architectural decisions, AI-identified issues or mistakes, manual/reviewed changes, and verification steps as development progresses.

---

## Session 1 — Architecture Review & Stage 1 Setup

### Prompt 1: Master Project Instruction
- **Summary of prompt:** Build TrustVault, a secure document-sharing web application (React + Vite + Tailwind frontend, Flask + SQLAlchemy + Argon2id backend, Supabase private storage, tamper-evident hash-chained audit logs, Pytest security tests for G1–G5, Render deployment), working strictly one stage at a time after inspecting the workspace.
- **Architectural discrepancy identified:** Section 2 of the specification listed `Database: MYSQL`, while Sections 2 (Testing/Deployment), 3B, 6, and Stage 2 referenced PostgreSQL. Also, Render does not offer native managed MySQL.
- **Decision / Prompt 2:** User instructed: *"use mysql instead of postgresql for this project"*.
- **Changes made to architecture plan:**
  1. Standardised database driver to **MySQL 8 (`PyMySQL`)** instead of PostgreSQL.
  2. Adapted UUID primary keys to `CHAR(36)` and metadata columns to MySQL `JSON`.
  3. Replaced PostgreSQL advisory locks with an InnoDB single-row lock (`audit_chain_state` locked with `SELECT ... FOR UPDATE` inside the same database transaction) so SHA-256 audit hash chaining remains strictly sequential and rolls back atomically on failed operations.
  4. Designed MySQL `BEFORE UPDATE` and `BEFORE DELETE` triggers using `SIGNAL SQLSTATE '45000'` to enforce append-only `audit_logs`.
  5. Noted that Render deployment in Stage 12 will connect to an external managed MySQL 8 database (since Render only provisions managed PostgreSQL natively).
- **Verification:** Workspace inspected (empty), Python 3.12.5 / Node 24.12.0 / npm 11.6.2 / Git 2.52.0 verified, Stage 1 folder skeleton and initial documentation created.

---

## Session 1 — Stage 2: Flask Backend, Cloud MySQL & Migrations

### Issues Found & Fixed
1. **Cloud MySQL SSL URI handling:** Cloud MySQL connection strings include `?ssl-mode=REQUIRED`, which `PyMySQL` rejects as an unknown keyword argument. Updated [backend/app/config.py](file:///D:/TrustVault/backend/app/config.py) (`_parse_mysql_uri` and `_build_engine_options`) to strip `ssl-mode` from the query string and configure TLS via `MYSQL_SSL_CA` (`backend/certs/ca.pem`) or `MYSQL_SSL_CA_PEM`.
2. **Python variable shadowing in `create_app()`:** `import app.models` inside `create_app()` rebound the local variable `app` to the `app` package module, causing `AttributeError: module 'app' has no attribute 'get'`. Renamed the Flask instance variable to `flask_app` and switched to `from app import models`.
3. **MySQL `CHECK` constraint exception type in `PyMySQL`:** MySQL 8 enforces `CHECK` constraints (`ck_users_role`, `ck_document_permissions_level`, `ck_documents_size_positive`) with error code `3819`, which `PyMySQL` raises as `OperationalError` rather than `IntegrityError`. Updated [backend/tests/test_stage2_db.py](file:///D:/TrustVault/backend/tests/test_stage2_db.py) to assert `(IntegrityError, OperationalError)` and verify the exact constraint name in the database error message.

### Verification
- `flask db init`, `flask db migrate -m "Initial TrustVault MySQL schema"`, and `flask db upgrade` succeeded against Cloud MySQL (`trustvault`).
- `pytest -v` passed **4/4** tests in `backend/tests/test_stage2_db.py` against Cloud MySQL (`trustvault_test`).

---

## Session 1 — Stage 3: Authentication & Server-Side Sessions

### Implemented
- `user_sessions` table ([backend/app/models/user_session.py](file:///D:/TrustVault/backend/app/models/user_session.py)) and `MySQLSessionInterface` ([backend/app/utils/session_interface.py](file:///D:/TrustVault/backend/app/utils/session_interface.py)) storing session payloads server-side in MySQL, keyed by SHA-256 of an opaque random cookie token.
- Argon2id password hashing ([backend/app/utils/security.py](file:///D:/TrustVault/backend/app/utils/security.py)), input validation ([backend/app/utils/validators.py](file:///D:/TrustVault/backend/app/utils/validators.py)), and `@login_required` / `@roles_required` decorators ([backend/app/utils/auth_decorators.py](file:///D:/TrustVault/backend/app/utils/auth_decorators.py)).
- Auth service & endpoints (`GET /api/auth/csrf-token`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PATCH /api/auth/me`) with CSRF protection, auth rate limiting, session rotation on login, and strict `role=USER` enforcement.
- Added `config_overrides` parameter to `create_app()` so tests can enable CSRF and rate limiting at extension initialization time.

### Verification
- Migration `906121164d09_add_user_sessions_table.py` applied cleanly to Cloud MySQL (`trustvault`).
- `pytest -v` passed **11/11** tests (4 Stage 2 + 7 Stage 3 tests) against Cloud MySQL (`trustvault_test`).

---

## Session 1 — Stage 4: Document Upload & Private Storage Abstraction

### Implemented & Fixed
- [backend/app/services/storage_service.py](file:///D:/TrustVault/backend/app/services/storage_service.py): `SupabaseStorageService` using `httpx` against private Supabase Storage REST endpoints with `SUPABASE_SERVICE_ROLE_KEY` (server-side only), plus `get_storage_service()` supporting test storage isolation.
- [backend/app/services/document_service.py](file:///D:/TrustVault/backend/app/services/document_service.py) & [backend/app/routes/documents.py](file:///D:/TrustVault/backend/app/routes/documents.py): `POST /api/documents`, `GET /api/documents` (`owned`, `shared_with_me`, `shared_by_me`), `GET /api/documents/<id>`, and `DELETE /api/documents/<id>` enforcing private-by-default access, UUID storage keys, MIME allowlist validation, and cleanup on DB rollback.
- **Bug found & fixed during Stage 4 tests:** `test_login_rate_limiting_enforced` in Stage 3 enabled the shared `Flask-Limiter` singleton (`limiter.enabled = True`), causing Stage 4 tests to hit `429`. Updated `create_app()` to explicitly sync `limiter.enabled` from config and added `limiter.reset()` cleanup in the rate-limit test.

### Verification
- `pytest -v` passed **15/15** tests (using `InMemoryPrivateStorage` in `tests/conftest.py` while live `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` in `.env` are awaiting user save).

---

## Session 1 — Stage 5: Document Sharing & Permissions

### Implemented
- [backend/app/services/permission_service.py](file:///D:/TrustVault/backend/app/services/permission_service.py): Centralised authorisation (`can_manage_document`, `get_effective_permission`, `can_view_document`, `can_download_document`), escaped LIKE user search (`search_shareable_users`), and owner/admin-only `grant_or_update_share` / `list_document_shares`.
- Updated [backend/app/services/document_service.py](file:///D:/TrustVault/backend/app/services/document_service.py) to delegate ownership and access checks to `permission_service.py` rather than duplicating logic.
- [backend/app/routes/sharing.py](file:///D:/TrustVault/backend/app/routes/sharing.py): `GET /api/users/search`, `GET /api/documents/<id>/shares`, `POST /api/documents/<id>/shares`, and `PATCH /api/documents/<id>/shares/<user_id>`.

### Verification
- `pytest -v` passed **17/17** tests across Stages 2–5 against Cloud MySQL (`trustvault_test`).

---

## Session 1 — Stage 6: Server-Side Viewing & Downloading

### Implemented
- `fetch_document_content()` in [backend/app/services/document_service.py](file:///D:/TrustVault/backend/app/services/document_service.py) delegating `VIEW` vs `DOWNLOAD` checks to `permission_service.py` and fetching bytes from private storage.
- `GET /api/documents/<id>/view` (`inline`) and `GET /api/documents/<id>/download` (`attachment`) in [backend/app/routes/documents.py](file:///D:/TrustVault/backend/app/routes/documents.py) with `Cache-Control: no-store, no-cache, must-revalidate, private, max-age=0` and `X-Content-Type-Options: nosniff`.

### Verification
- `pytest tests/test_stage6_access.py -v` passed (**1/1**).

---

## Session 1 — Stage 7: Immediate Revocation

### Implemented
- `revoke_share()` in [backend/app/services/permission_service.py](file:///D:/TrustVault/backend/app/services/permission_service.py) and `DELETE /api/documents/<id>/shares/<user_id>` in [backend/app/routes/sharing.py](file:///D:/TrustVault/backend/app/routes/sharing.py).
- Verified owner-only revocation (`403` for non-owners/recipients) and immediate `403` denial on the next metadata, `/view`, and `/download` requests.

### Verification
- `pytest tests/test_stage7_revocation.py -v` passed (**1/1**).

---

## Session 1 — Stage 8: Append-Only, Tamper-Evident Audit Logging

### Implemented & Fixed
- [backend/app/services/audit_service.py](file:///D:/TrustVault/backend/app/services/audit_service.py): Transactional `record_audit_event()` using InnoDB `SELECT ... FOR UPDATE` on `audit_chain_state`, canonical SHA-256 hash chaining (`compute_audit_hash`), owner-scoped vs admin-scoped `list_audit_logs_for_user()`, and `verify_audit_chain()`.
- Wired transactional audit logging into all 8 required operations (`LOGIN_SUCCESS`, `DOCUMENT_UPLOAD`, `DOCUMENT_SHARE`, `PERMISSION_CHANGE`, `DOCUMENT_REVOKE`, `DOCUMENT_VIEW`, `DOCUMENT_DOWNLOAD`, `DOCUMENT_DELETE`).
- [backend/app/utils/db_triggers.py](file:///D:/TrustVault/backend/app/utils/db_triggers.py) & migration `42d89340c3e5_audit_log_immutability_and_triggers.py`: Dropped the mutating `ON DELETE SET NULL` foreign key on `audit_logs.document_id` so deleting a document preserves historical audit hashes, seeded `audit_chain_state`, and installed MySQL `BEFORE UPDATE` / `BEFORE DELETE` triggers (`trg_audit_logs_no_update`, `trg_audit_logs_no_delete`).
- [backend/app/routes/audit.py](file:///D:/TrustVault/backend/app/routes/audit.py): Read-only `GET /api/audit-logs` and admin-only `GET /api/audit-logs/verify`.
- **Bugs caught & fixed during Stage 8 testing:**
  1. Accessing expired ORM attribute `entry.id` after `db.session.rollback()` triggered a lazy `SELECT` on `db.session` while `db.engine.begin()` held a metadata lock on `audit_logs` during trigger toggling; fixed by caching `entry_id` upfront and calling `db.session.remove()`.
  2. `tests/conftest.py`'s session-scoped `app` fixture left an uncommitted `SELECT 1` transaction open across tests, leading to remote MySQL socket drops; fixed with `db.session.commit()` and `db.session.remove()`.

### Verification
- `pytest tests/test_stage8_audit.py -v` passed **4/4** against Cloud MySQL (`trustvault_test`).

---

## Session 1 — Stage 9: Full Security Guarantee Suite (G1–G5) & Admin API

### Implemented & Fixed
- [backend/app/routes/admin.py](file:///D:/TrustVault/backend/app/routes/admin.py): Added `@roles_required("ADMIN")` endpoints (`GET /api/admin/overview`, `GET /api/admin/users`, `PATCH /api/admin/users/<id>/status`, `GET /api/admin/documents`).
- [backend/tests/test_stage9_security_guarantees.py](file:///D:/TrustVault/backend/tests/test_stage9_security_guarantees.py): Implemented end-to-end tests for G1–G5 using Alice (owner), Bob (recipient), Charlie (unauthorised), and Admin.
- **Connection pool issue caught & fixed:** During the 6-minute full suite run, `test_g4` hit a pooled Cloud MySQL `SSLEOFError` because `pool_recycle` (`280s`) exceeded the cloud proxy idle timeout. Lowered `pool_recycle` to `45s` in [backend/app/config.py](file:///D:/TrustVault/backend/app/config.py) and optimized `clean_tables` in [backend/tests/conftest.py](file:///D:/TrustVault/backend/tests/conftest.py).

### Verification
- Full backend suite `pytest -v` passed **28/28** tests (`test_stage2_db.py` through `test_stage9_security_guarantees.py`) in `371.42s` against Cloud MySQL (`trustvault_test`).
- Updated [THREATS.md](file:///D:/TrustVault/THREATS.md) with exact test mappings and observed results.

---

## Session 1 — Stages 10–12: React Frontend, Admin UI, Render Config & Docs

### Implemented
- Built complete React 18 + Vite + Tailwind CSS + React Router + Axios frontend in `frontend/src/` covering all 12 required pages (`LandingPage`, `RegisterPage`, `LoginPage`, `DashboardPage`, `MyDocumentsPage`, `SharedWithMePage`, `UploadDocumentPage`, `DocumentDetailsPage`, `ShareDocumentPage`, `AuditLogsPage`, `ProfilePage`, `AdminDashboardPage`) plus automatic CSRF token caching/retry on session rotation.
- Configured [backend/app/__init__.py](file:///D:/TrustVault/backend/app/__init__.py) to serve `frontend/dist` under the same origin in production, add security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and provide `flask --app run.py create-admin`.
- Added [render.yaml](file:///D:/TrustVault/render.yaml) and expanded [README.md](file:///D:/TrustVault/README.md) with full architecture, API docs, setup, testing, and Render deployment guide.

### Verification
- `npm run build` in `frontend/` succeeded (`dist/index.html`, CSS `21.44 kB`, JS `298.41 kB`).

### Live Supabase & Production Proxy Verification
- Added `ProxyFix(x_for=1, x_proto=1, x_host=1)` in [backend/app/__init__.py](file:///D:/TrustVault/backend/app/__init__.py) for production deployments behind Render's TLS reverse proxy.
- Verified live private Supabase Storage roundtrip (`upload` -> `download` -> public URL HTTP `400` rejection -> `delete`) against bucket `trustvault-documents` (`PUBLIC=False`).
- Re-verified `test_stage10_spa.py` (`1 passed in 7.86s`).

---

## Session 1 — Migration to Supabase PostgreSQL (Psycopg 3)

### Prompt & Architectural Change
- User obtained a **Supabase PostgreSQL** connection string and instructed configuring the Flask backend to use Supabase PostgreSQL (`DATABASE_URL` + `psycopg` 3) instead of MySQL while preserving all models, auth, permissions, sharing, revocation, Supabase private storage, existing migrations, and tamper-evident audit logs, and blocking `localhost` fallback in production.
- **Changes implemented:**
  1. Replaced `PyMySQL` with `psycopg[binary]==3.2.4` in [backend/requirements.txt](file:///D:/TrustVault/backend/requirements.txt).
  2. Updated [backend/app/config.py](file:///D:/TrustVault/backend/app/config.py) with `normalize_postgres_uri()` (`postgres://`/`postgresql://` -> `postgresql+psycopg://`), `is_localhost_uri()`, and `build_engine_options()` (`sslmode="require"` for non-localhost/production and `prepare_threshold=None` for Supabase PgBouncer transaction pooler compatibility).
  3. Updated [backend/app/__init__.py](file:///D:/TrustVault/backend/app/__init__.py) to reject missing or `localhost` `DATABASE_URL` in `production` mode.
  4. Cleaned MySQL-specific table arguments and dialect types from [backend/app/models/](file:///D:/TrustVault/backend/app/models/__init__.py) while preserving all tables, constraints, and relationships.
  5. Replaced MySQL-only `json_extract`/`json_unquote` in [backend/app/services/audit_service.py](file:///D:/TrustVault/backend/app/services/audit_service.py) with PostgreSQL-compatible `AuditLog.event_metadata["owner_id"].as_string()`.
  6. Updated [backend/app/utils/db_triggers.py](file:///D:/TrustVault/backend/app/utils/db_triggers.py) to install PostgreSQL PL/pgSQL `prevent_audit_log_mutation()` `BEFORE UPDATE` / `BEFORE DELETE` triggers on `audit_logs`.
  7. Preserved all 3 existing migrations and made [42d89340c3e5_audit_log_immutability_and_triggers.py](file:///D:/TrustVault/backend/migrations/versions/42d89340c3e5_audit_log_immutability_and_triggers.py) dialect-aware for PostgreSQL (`ON CONFLICT DO NOTHING`, dynamic FK discovery, PL/pgSQL triggers).
  8. Updated [backend/tests/conftest.py](file:///D:/TrustVault/backend/tests/conftest.py) to isolate tests in a dedicated `TEST_DB_SCHEMA=trustvault_test` schema so `public` tables are never dropped or modified, and updated trigger exception assertions in Stage 8–9 tests.

---

## Session 2 — Supabase PostgreSQL Verification & Vercel + Render Cross-Origin Fixes

### Issues Found & Fixed
1. **Test isolation `search_path` rollback bug in PostgreSQL:** Executing `SET search_path TO "trustvault_test"` inside SQLAlchemy's `connect` listener without `dbapi_conn.commit()` left the `SET` inside an uncommitted transaction, so the first `ROLLBACK` reverted `search_path` to `public` and broke subsequent tests (`ObjectDeletedError`). Fixed by committing `dbapi_conn.commit()` immediately after `SET search_path` in [backend/tests/conftest.py](file:///D:/TrustVault/backend/tests/conftest.py).
2. **Vercel (Frontend) + Render (Backend) split-origin failures:**
   - Added [frontend/vercel.json](file:///D:/TrustVault/frontend/vercel.json) SPA rewrite so refreshing client routes on Vercel never returns 404.
   - Normalized `VITE_API_BASE_URL` and exported `getDownloadUrl()` in [frontend/src/api/client.js](file:///D:/TrustVault/frontend/src/api/client.js), updating hardcoded `/api/documents/.../download` anchor links in [DocumentTable.jsx](file:///D:/TrustVault/frontend/src/components/DocumentTable.jsx) and [DocumentDetailsPage.jsx](file:///D:/TrustVault/frontend/src/pages/DocumentDetailsPage.jsx).
   - Added explicit origin-checked CORS + `OPTIONS` preflight handling in [backend/app/__init__.py](file:///D:/TrustVault/backend/app/__init__.py), automatic `SESSION_COOKIE_SAMESITE=None` (with `Secure=True`) when `FRONTEND_ORIGINS` is configured in [backend/app/config.py](file:///D:/TrustVault/backend/app/config.py), and `WTF_CSRF_SSL_STRICT=False` so cross-origin `X-CSRFToken` validation succeeds from Vercel.

### Verification
- `flask --app run.py db upgrade` applied all migrations (`d11d6d31dea2`, `906121164d09`, `42d89340c3e5`) to Supabase PostgreSQL.
- `npm run build` in `frontend/` succeeded (`8.52s`).
- Full `pytest -v` suite passed **30/30** tests in `280.27s` against Supabase PostgreSQL (`trustvault_test` isolated schema).

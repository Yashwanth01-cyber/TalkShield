# TalkShield Database Architecture (PostgreSQL 18 + SQLAlchemy 2.x + Alembic)

TalkShield stores user accounts, HMAC-SHA256 caller reputation records, community reports, and false-positive disputes in PostgreSQL using **SQLAlchemy 2.x** and **Alembic** migrations.

**Data minimization:** The raw value supplied in the dedicated phone-number field is not persisted; the database stores a keyed fingerprint. Typical digit-formatted phone-like sequences in report descriptions and dispute reasons are redacted before persistence. Obfuscated or written-out numbers may evade this heuristic, so callers should not include phone numbers or other personal information in free text.

---

## Entity-Relationship Schema

### 1. `users`
- `id` (`UUID`, PK)
- `email` (`VARCHAR(320)`, UNIQUE, indexed, NOT NULL, normalized lowercase)
- `password_hash` (`VARCHAR(255)`, NOT NULL, Argon2id hash)
- `is_active` (`BOOLEAN`, NOT NULL, default `true`)
- `trust_weight` (`FLOAT`, NOT NULL, default `1.0`)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, UTC)
- `updated_at` (`TIMESTAMPTZ`, NOT NULL, UTC)

### 2. `caller_numbers`
- `id` (`UUID`, PK)
- `number_fingerprint` (`VARCHAR(64)`, indexed, NOT NULL — hex `HMAC-SHA256` digest)
- `key_version` (`VARCHAR(32)`, NOT NULL, default `"v1"`)
- `reputation_score` (`INTEGER`, NOT NULL, default `0`, range `0..100`)
- `risk_level` (`VARCHAR(32)`, indexed, NOT NULL, default `"unknown"`)
- `classification` (`VARCHAR(32)`, NOT NULL, default `"unrated"`)
- `algorithm_version` (`VARCHAR(32)`, NOT NULL, default `"rule_v1"`)
- `total_reports` (`INTEGER`, NOT NULL, default `0`)
- `unique_reporters` (`INTEGER`, NOT NULL, default `0`)
- `last_reported_at` (`TIMESTAMPTZ`, nullable)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL, UTC)
- **Unique Constraint:** `(number_fingerprint, key_version)` (`uq_caller_numbers_fingerprint_key_version`)

### 3. `caller_reports`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` `ON DELETE CASCADE`, indexed, NOT NULL)
- `caller_number_id` (`UUID`, FK -> `caller_numbers.id` `ON DELETE CASCADE`, indexed, NOT NULL)
- `report_category` (`VARCHAR(48)`, NOT NULL)
- `description` (`VARCHAR(500)`, nullable)
- `report_status` (`VARCHAR(32)`, NOT NULL, default `"pending"`)
- `created_at` (`TIMESTAMPTZ`, indexed, NOT NULL, UTC)
- **Unique Constraint:** `(user_id, caller_number_id)` (`uq_caller_reports_user_caller`)
- **Composite Index:** `(caller_number_id, report_status)`

### 4. `caller_disputes`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` `ON DELETE CASCADE`, indexed, NOT NULL)
- `caller_number_id` (`UUID`, FK -> `caller_numbers.id` `ON DELETE CASCADE`, indexed, NOT NULL)
- `reason` (`VARCHAR(500)`, NOT NULL)
- `dispute_status` (`VARCHAR(32)`, NOT NULL, default `"pending"`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL, UTC)
- **Unique Constraint:** `(user_id, caller_number_id)` (`uq_caller_disputes_user_caller`)
- **Composite Index:** `(caller_number_id, dispute_status)`

---

## Connection Management & Pooling

Implemented in [session.py](file:///C:/Talkshield/backend/app/db/session.py):
- PostgreSQL driver: `psycopg` 3 (`postgresql+psycopg://...`).
- Pooling parameters configurable via `Settings`: `DB_POOL_SIZE` (default `5`), `DB_MAX_OVERFLOW` (default `10`), `DB_POOL_TIMEOUT` (`30s`), `DB_POOL_RECYCLE` (`1800s`), and `pool_pre_ping=True`.
- Per-request transactions via `get_db()` dependency: commits on success, rolls back on error, closes reliably, and translates `SQLAlchemyError` to a generic `DatabaseUnavailableError` (`503`) without leaking SQL or connection strings.

---

## Migration Workflow (Alembic)

Schema changes are managed strictly via Alembic (`backend/alembic/versions/`), not `Base.metadata.create_all()`.

- Initial revision: `0001_initial_schema` ([0001_initial_schema.py](file:///C:/Talkshield/backend/alembic/versions/0001_initial_schema.py)).
- Apply migrations (use the dedicated application role locally; do not use a PostgreSQL administrator for application traffic):
  ```powershell
  cd C:\Talkshield\backend
  .\.venv\Scripts\python.exe -m alembic upgrade head
  ```
- **Live verification:** PostgreSQL 18.4 at `127.0.0.1:5432`, database `talkshield_dev`, application role `talkshield_app`. Revision `0001_initial_schema` was applied successfully; the four application tables, keys, constraints, indexes, UUIDs, timestamp types, FK enforcement, and unique enforcement were verified. The app role is not a superuser and has no role/database creation attributes or inherited role memberships.
- **Development privilege note:** The local role has schema/database creation ACLs required for migrations. In production, separate runtime DML privileges from migration DDL privileges.
- Automated migrations and the full test suite use isolated SQLite test databases; the live PostgreSQL database was upgraded only (no downgrade was run).
- SQLAlchemy commit, rollback, session cleanup, pool pre-ping, invalidated-connection recovery, and PostgreSQL-backed API flows were exercised locally with synthetic data. Bounded API concurrency checks passed; this is not a production load test.

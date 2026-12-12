# TalkShield Backend

Privacy-first FastAPI backend for **TalkShield** caller identification, community spam/fraud reporting, and explainable rule-based reputation scoring.

---

## Architecture Overview

```text
backend/
├── alembic/                 # Alembic migration environment & versioned migrations
├── app/
│   ├── api/
│   │   ├── dependencies.py  # JWT auth & sliding-window rate-limit dependencies
│   │   └── routes/          # health, auth, callers, reports, disputes endpoints
│   ├── core/
│   │   ├── config.py        # Pydantic Settings with environment & secret validation
│   │   ├── logging.py       # Sensitive-data log scrubbing filter
│   │   ├── rate_limit.py    # In-memory sliding-window limiter (single-worker only)
│   │   └── security.py      # Argon2id password hashing & PyJWT tokens
│   ├── db/
│   │   ├── base.py          # DeclarativeBase & constraint naming conventions
│   │   ├── session.py       # SQLAlchemy 2.x engine, pooling, & session injection
│   │   └── models/          # User, CallerNumber, CallerReport, CallerDispute
│   ├── fraud/
│   │   ├── engine.py        # FraudDetectionEngine orchestrator
│   │   ├── rules.py         # Enums, thresholds, recency decay, & warning mappings
│   │   └── scoring.py       # Anti-abuse safeguards & explainable signal scoring
│   ├── schemas/             # Strict Pydantic request/response models
│   ├── services/            # Phone normalization/HMAC, caller lookup, reputation, reports
│   └── main.py              # FastAPI app factory, CORS, headers, & error handlers
├── tests/
│   ├── unit/                # Health, config, and fraud engine unit tests
│   ├── integration/         # Database, Alembic, auth, lookup, and reporting tests
│   └── security/            # Phone HMAC security and API security tests
├── alembic.ini
├── pyproject.toml
├── requirements.txt         # Runtime dependencies
├── requirements-dev.txt     # Development & test dependencies
└── .env.example
```

---

## Setup & Installation (Local Virtual Environment)

Use the project-local virtual environment (`backend/.venv`) with Python 3.12:

```powershell
cd C:\Talkshield\backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Copy `.env.example` to `.env` and populate strong local secrets:

```powershell
Copy-Item .env.example .env
```

Required configuration in `.env` (secrets must be 32+ characters in `staging`/`production`):
- `DATABASE_URL` — e.g. `postgresql+psycopg://<user>:<password>@127.0.0.1:5432/talkshield_dev`
- `PHONE_HMAC_SECRET` — high-entropy secret for `HMAC-SHA256` phone fingerprinting
- `JWT_SECRET_KEY` — high-entropy secret for `HS256` JWT signing

---

## PostgreSQL 18 & Alembic Migrations

1. If needed, provision the dedicated application role and development database once. Use a local administrator only for provisioning, set the role password interactively with `\password`, and never use that administrator for application traffic:
   ```sql
   CREATE ROLE talkshield_app LOGIN;
   CREATE DATABASE talkshield_dev OWNER talkshield_app;
   ```
   In `psql`, set the role password without putting it in command history:
   ```text
   \password talkshield_app
   ```
   Do not recreate an existing role or database.
2. Set `DATABASE_URL` in `backend/.env`.
3. Apply migrations:
   ```powershell
   cd C:\Talkshield\backend
   .\.venv\Scripts\alembic.exe upgrade head
   ```

---

## Running the Server

```powershell
cd C:\Talkshield\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

- In `development`: interactive docs are available at `/docs`, `/redoc`, and `/openapi.json`.
- In `production`: documentation routes are automatically disabled (`404`), and `DEBUG=true` is rejected at startup.

---

## Running Automated Tests

```powershell
cd C:\Talkshield\backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-report=term-missing
```

Tests run against isolated temporary SQLite databases and synthetic phone numbers (no live production database or real user phone datasets required).

---

## Known Limitations & Production Deployment Requirements

- **Single-Worker Rate Limiter:** `InMemorySlidingWindowRateLimiter` stores counters in process memory (bounded to `max_buckets=10_000`). It is suitable for development and single-worker deployments only; multi-worker production deployments must replace it with a distributed store (e.g., Redis) or upstream API gateway rate limiting.
- **PostgreSQL 18 Live Verification:** PostgreSQL 18.4 at `127.0.0.1:5432` was verified using the dedicated `talkshield_app` role and `talkshield_dev` database. Alembic revision `0001_initial_schema`, database-backed API flows, bounded concurrency, transaction behavior, and cleanup were exercised locally. The automated test suite still uses isolated SQLite databases.
- **Free-Text Privacy Limit:** Digit-formatted phone-like sequences are redacted from report descriptions and dispute reasons. Obfuscated or written-out numbers may evade this heuristic; avoid placing phone numbers or other personal information in free text.
- **Production Database Roles:** The local application role has the DDL privileges needed for development migrations. Production should use a separate migration role and a runtime role restricted to required DML.
- **Email Verification:** `POST /api/v1/auth/register` creates active accounts immediately. Email verification / OTP flows are not implemented because no email delivery provider is integrated yet.
- **Query Parameter Lookup:** `GET /api/v1/callers/lookup` accepts `phone_number` as a query parameter per the Phase 2 API design. Application log filters redact `phone_number=` patterns and `422` validation responses omit raw inputs, though upstream reverse proxies/load balancers must also disable or scrub query-string logging in production.
- **Warning-Only Verdicts:** In accordance with MVP safety policy, verdicts return warning recommendations (`no_warning`, `caution`, `warn`, `strong_warning`) and never trigger automatic call blocking.

---

## Remaining Work

- Add Redis-backed distributed rate limiting and containerized deployment manifests (`infra/`).
- Establish production TLS/reverse-proxy, backups, monitoring, migration and data-retention procedures.
- Implement email verification/account recovery and moderation workflows.
- Implement the Android native `CallScreeningService` and React Native mobile client (`mobile/`).

# TalkShield Backend API Reference (Phase 2 MVP)

Base prefix for versioned API endpoints: `/api/v1` (configurable via `API_V1_PREFIX`).

In `development`, interactive OpenAPI documentation is served at `/docs`, `/redoc`, and `/openapi.json`. In `production`, documentation routes are disabled.

---

## Health & Readiness

### `GET /health` and `GET /api/v1/health`
Liveness check. Does not depend on PostgreSQL availability.

- **Auth:** None
- **Response (`200 OK`):**
  ```json
  {
    "status": "healthy",
    "service": "TalkShield API"
  }
  ```

### `GET /api/v1/health/ready`
Readiness check executing a lightweight `SELECT 1` probe against the configured database without exposing credentials or internal connection details.

- **Auth:** None
- **Responses:**
  - `200 OK`:
    ```json
    {
      "status": "ready",
      "service": "TalkShield API",
      "checks": { "database": "ok" }
    }
    ```
  - `503 Service Unavailable` (`database` is `"unavailable"` or `"not_configured"`):
    ```json
    {
      "status": "not_ready",
      "service": "TalkShield API",
      "checks": { "database": "unavailable" }
    }
    ```

---

## Authentication

> **Note:** Email verification / OTP is **not yet implemented** because no email delivery provider is integrated.

### `POST /api/v1/auth/register`
Creates a new user account with Argon2id password hashing.

- **Rate limit:** `RATE_LIMIT_AUTH_REGISTER` (default `5` requests per `60s` window)
- **Request Body:**
  ```json
  {
    "email": "user@example.com",
    "password": "StrongPassword!123"
  }
  ```
  - Password must be 10–128 chars with uppercase, lowercase, digit, special character, and must not contain the email local part.
- **Responses:**
  - `201 Created`: `{"id": "<uuid>", "email": "user@example.com", "is_active": true, "created_at": "..."}`
  - `409 Conflict`: Email already registered
  - `422 Unprocessable Content`: Validation failure (password value is never echoed)
  - `429 Too Many Requests`: Rate limit exceeded (`Retry-After` header included)

### `POST /api/v1/auth/login`
Authenticates credentials and returns a short-lived Bearer JWT. The configured algorithm must be one of `HS256`, `HS384`, or `HS512` (default: `HS256`).

- **Rate limit:** `RATE_LIMIT_AUTH_LOGIN` (default `10` requests per `60s` window)
- **Request Body:**
  ```json
  {
    "email": "user@example.com",
    "password": "StrongPassword!123"
  }
  ```
- **Responses:**
  - `200 OK`: `{"access_token": "<jwt>", "token_type": "bearer", "expires_in": 1800}`
  - `401 Unauthorized`: Invalid email or password
  - `403 Forbidden`: Inactive user account
  - `429 Too Many Requests`: Rate limit exceeded

### `GET /api/v1/auth/me`
Returns the authenticated user's profile (no password hashes).

- **Auth:** `Authorization: Bearer <access_token>`
- **Responses:** `200 OK`, `401 Unauthorized`, `403 Forbidden`

---

## Caller Identification

### `GET /api/v1/callers/lookup`
Validates and normalizes a phone number in memory to E.164, computes its keyed `HMAC-SHA256` fingerprint, and returns explainable risk metadata. Raw phone numbers and internal fingerprints are never stored or returned.

- **Auth:** None (MVP API policy)
- **Rate limit:** `RATE_LIMIT_LOOKUP` (default `60` requests per `60s` window)
- **Query Parameters:**
  - `phone_number` (required, 3–32 chars)
  - `region` (optional, 2-letter ISO 3166-1 alpha-2 code for non-E.164 numbers)
- **Responses:**
  - `200 OK` (known caller):
    ```json
    {
      "found": true,
      "risk_level": "high",
      "reputation_score": 82,
      "classification": "confirmed_fraud",
      "recommendation": "warn",
      "algorithm_version": "rule_v1",
      "total_reports": 4,
      "signals": [
        {
          "code": "COMMUNITY_REPORTS",
          "impact": 93.6,
          "description": "4 unique eligible reporter(s) contributed."
        }
      ]
    }
    ```
  - `200 OK` (unknown caller):
    ```json
    {
      "found": false,
      "risk_level": "unknown",
      "reputation_score": null,
      "classification": "unrated",
      "recommendation": "no_warning",
      "algorithm_version": "rule_v1",
      "total_reports": 0,
      "signals": []
    }
    ```
  - `422 Unprocessable Content`: Invalid phone number format
  - `429 Too Many Requests`: Rate limit exceeded
  - `503 Service Unavailable`: Database or HMAC configuration unavailable

---

## Community Reporting & Disputes

### `POST /api/v1/reports`
Submits a community report for a suspicious phone number and recalculates caller reputation using the deterministic rule engine.

- **Auth:** `Authorization: Bearer <access_token>`
- **Rate limit:** `RATE_LIMIT_REPORTS` (default `20` requests per `60s` window; plus 25/day per-user anti-abuse quota)
- **Supported `category` values:**
  `spam`, `telemarketing`, `financial_fraud`, `phishing_attempt`, `impersonation`, `harassment`, `suspicious_activity`, `other`
- **Request Body (`extra="forbid"`):**
  ```json
  {
    "phone_number": "+14155550100",
    "category": "phishing_attempt",
    "description": "Claimed to be bank security team"
  }
  ```
- Digit-formatted phone-like sequences in `description` are redacted before persistence and in the response. Avoid putting other personal information in free text.
- **Responses:**
  - `201 Created`: Report summary + updated caller risk tier (`report_status` starts as `"pending"`)
  - `401 Unauthorized`: Missing/invalid token
  - `409 Conflict`: Duplicate report by the same user for the same caller
  - `422 Unprocessable Content`: Invalid phone number, category, or forbidden extra fields
  - `429 Too Many Requests`: Rate limit or daily report quota exceeded

### `GET /api/v1/reports/me`
Lists reports submitted exclusively by the authenticated user (paginated).

- **Auth:** `Authorization: Bearer <access_token>`
- **Query Parameters:** `limit` (`1..100`, default `20`), `offset` (`>= 0`, default `0`)
- **Responses:** `200 OK` (`{"items": [...], "total": <int>}`), `401 Unauthorized`

### `POST /api/v1/disputes`
Submits a false-positive dispute against an existing caller record. Disputes apply score dampening without deleting community intelligence.

- **Auth:** `Authorization: Bearer <access_token>`
- **Rate limit:** `RATE_LIMIT_DISPUTES` (default `10` requests per `60s` window; plus `10`/day per-user anti-abuse quota)
- **Dispute Status Lifecycle:** `pending`, `under_review`, `accepted`, `rejected`
- Phase 2 exposes submission only; no moderation endpoint changes a dispute's status.
- **Request Body (`extra="forbid"`):**
  ```json
  {
    "phone_number": "+14155550100",
    "reason": "Verified business callback number."
  }
  ```
- Digit-formatted phone-like sequences in `reason` are redacted before persistence and in the response. Avoid putting other personal information in free text.
- **Responses:**
  - `201 Created`: Dispute confirmation (`dispute_status="pending"`)
  - `401 Unauthorized`
  - `404 Not Found`: No caller reputation record exists for the number
  - `409 Conflict`: Duplicate dispute by the same user for the same caller
  - `422 Unprocessable Content`
  - `429 Too Many Requests`

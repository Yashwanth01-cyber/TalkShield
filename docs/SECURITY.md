# TalkShield Security & Privacy Architecture

This document describes the implemented Phase 2 security controls, privacy guarantees, and abuse-prevention mechanisms for the **TalkShield** backend, along with architectural controls for future mobile integration.

---

## 1. Threat Model & Core Guarantees

TalkShield handles sensitive telecommunications metadata and operates a community-backed reputation service. The primary threats addressed by this design are:

1. **Phone Number & Social-Graph Exposure:** Reversing stored identifiers via rainbow tables or inferring user relationships from contact lists.
2. **Unauthorized API Access & Scraping:** Automated enumeration of phone-number reputation records or unauthenticated abuse of backend resources.
3. **Report Manipulation (Brigading / Review Bombing):** Malicious actors flooding reports to get legitimate numbers falsely flagged.
4. **Denial of Service (DoS) & Information Leakage:** High-volume requests or unhandled errors exposing credentials, SQL, or raw PII.

---

## 2. Phone Number Normalization & HMAC-SHA256 Key Management

Implemented in [phone_service.py](file:///C:/Talkshield/backend/app/services/phone_service.py) and [config.py](file:///C:/Talkshield/backend/app/core/config.py):

- **International E.164 Normalization:** Uses the `phonenumbers` library (`is_possible_number`, `is_valid_number`, `PhoneNumberFormat.E164`). Numbers starting with `+` are parsed across all international regions without assuming any single country. National-format numbers require an explicit `region` parameter or configured `DEFAULT_PHONE_REGION`.
- **Keyed Hashing (`HMAC-SHA256`):**
  - Computes `HMAC-SHA256(PHONE_HMAC_SECRET, normalized_e164)` rather than plain SHA-256 (which is vulnerable to brute-force/rainbow-table reversal over the finite phone-number space).
  - Secret keys are stored in `SecretStr` via environment variables and never hardcoded or committed.
  - Staging and production environments fail safely at startup if `PHONE_HMAC_SECRET` is missing, weak, or shorter than 32 characters.
- **Constant-Time Verification:** Uses `hmac.compare_digest` when verifying computed fingerprints against expected digests.
- **Phone-Number Data Minimization:** The dedicated phone-number field is normalized and HMACed; that raw value is not persisted or returned. Digit-formatted phone-like sequences in report descriptions and dispute reasons are redacted before persistence and response. Obfuscated or written-out numbers may evade this heuristic, so users must not include phone numbers or other personal data in free text.
- **Key Rotation Strategy:**
  1. Each `caller_numbers` row stores `(number_fingerprint, key_version)`.
  2. When rotating keys, move the previous key into `PHONE_HMAC_PREVIOUS_SECRETS` (e.g., `{"v1": "<old_secret>"}`), set `PHONE_HMAC_KEY_VERSION=v2`, and set `PHONE_HMAC_SECRET` to the new secret.
  3. Lookups (`all_fingerprints_for_lookup`) compute digests across the active version first and configured previous versions second, allowing zero-downtime lookups while older records are re-keyed or age out.

---

## 3. Authentication & Password Security

Implemented in [security.py](file:///C:/Talkshield/backend/app/core/security.py) and [auth.py](file:///C:/Talkshield/backend/app/api/routes/auth.py):

- **Password Hashing:** `argon2-cffi` (`Type.ID`, Argon2id) with password complexity validation (10–128 chars, upper/lower/digit/special character, rejects email local-part inclusion).
- **JWT Access Tokens:** Signed via `PyJWT` (`HS256`/`HS384`/`HS512` allowlist; never `alg=none`) with `sub`, `iat`, `exp`, `jti`, and `type="access"` claims. Validation requires `sub`, `iat`, `exp`, and `type`; `jti` is not used for revocation. `JWT_SECRET_KEY` is enforced (>= 32 chars) in staging/production.
- **Lifecycle Limitation:** Refresh tokens, token revocation, email verification, and account recovery are not implemented.
- **Timing Mitigation & Data Minimization:** Unknown-email logins execute a dummy Argon2id check, and API responses never include `password_hash` or raw secrets.
- **Email Verification Limitation:** Email verification / OTP is **not** implemented in Phase 2 because no genuine email provider is integrated.

---

## 4. API Security, Rate Limiting, CORS & Logging Hygiene

Implemented in [main.py](file:///C:/Talkshield/backend/app/main.py), [dependencies.py](file:///C:/Talkshield/backend/app/api/dependencies.py), [rate_limit.py](file:///C:/Talkshield/backend/app/core/rate_limit.py), and [logging.py](file:///C:/Talkshield/backend/app/core/logging.py):

- **Input Validation & Sanitization:** Strict Pydantic schemas (`extra="forbid"` on report/dispute bodies) reject unexpected fields such as client-supplied reputation scores or statuses. Validation error handlers omit raw `input` values from all `422` responses so malformed JSON bodies or sensitive fields (`password`, `phone_number`) are never echoed.
- **Rate Limiting:** Thread-safe sliding-window limits with bounded bucket memory (`max_buckets=10_000`) protect login, registration, caller lookup, report submission, and dispute submission (`429 Too Many Requests` with `Retry-After` and `X-RateLimit-*` headers).
  - **Important Limitation:** The current `InMemorySlidingWindowRateLimiter` is **single-process / development-only** and does not synchronize across multiple Uvicorn/Gunicorn workers or hosts. Production multi-worker deployments must use Redis or an API gateway rate limiter.
- **CORS:** Configured via `CORS_ALLOWED_ORIGINS` (defaults to `[]`, entries validated as `http://`/`https://`); wildcard `"*"` is rejected at startup in `staging` and `production`.
- **Production Hardening:** `DEBUG=true` is rejected in `production`, and `/docs`, `/redoc`, and `/openapi.json` are disabled (`404`) in `production`.
- **Safe Error Handling & Headers:** Unhandled exceptions return generic `500` JSON without stack traces, SQL, or credentials. Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` on `/api/v1/*`.
- **Logging Hygiene:** `SensitiveDataFilter` redacts Bearer tokens, JWTs, `phone_number=` query parameters, and `password`/`secret` key-value pairs from application and Uvicorn loggers.
- **Proxy Requirement:** TLS termination, trusted-proxy configuration, access-log redaction, request-size limits, and upstream rate limiting must be provided by the deployment layer. Do not trust arbitrary forwarded client-IP headers.

---

## 5. Rule-Based Fraud Detection & Abuse Prevention

Implemented in [rules.py](file:///C:/Talkshield/backend/app/fraud/rules.py), [scoring.py](file:///C:/Talkshield/backend/app/fraud/scoring.py), and [engine.py](file:///C:/Talkshield/backend/app/fraud/engine.py):

- **Unique-Reporter Deduplication:** Enforced both in the scoring engine and by database unique constraint `(user_id, caller_number_id)`, plus a per-user daily report quota (`25/day`).
- **Single-Report & Corroboration Safeguards:** A single unverified report is capped at `25` (`risk_level="low"`, `recommendation="caution"`). Risk cannot reach `high`/`critical` without independent corroboration (`>= 3` reporters) or verified reports. Phase 2 has no moderator/API workflow to set reports as verified or disputes as accepted; those states currently require out-of-band database administration.
- **New-Account Burst Dampening:** Excess reports from accounts under 24 hours old are sharply dampened (`BURST_DAMPENING`) to resist Sybil brigading.
- **Time Decay & Disputes:** Report weights decay with age (`<= 7d`, `<= 30d`, `<= 90d`, `> 90d`). Accepted disputes dampen reputation scores (`ACCEPTED_DISPUTE_DAMPENING`) without erasing underlying community reports.
- **Warning-Only Policy:** Verdicts emit warning levels (`no_warning`, `caution`, `warn`, `strong_warning`) only; automatic call blocking is not implemented.

---

## 6. Production Readiness

Phase 2 is not production-ready. The local PostgreSQL application role has migration-related DDL privileges; use separate migration and runtime roles in production. Configure secret-manager delivery, TLS/reverse-proxy protections, distributed rate limiting, backups and restore drills, monitoring/alerting, moderation and account lifecycle workflows, and documented retention/deletion policies before production deployment.

---

## 7. Planned Mobile Privacy Controls (Future Phases)

- **Zero Contact-Book Harvesting:** On-device Android `CallScreeningService` will match local contacts strictly on the device without uploading or bulk-hashing address books to TalkShield servers.
- **Fail-Open Availability:** Network or backend unavailability on the Android client will fail open so emergency or legitimate calls are never blocked.

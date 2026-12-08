# TalkShield Security & Privacy Architecture

This document outlines the core security controls, privacy guarantees, and abuse-prevention mechanisms for **TalkShield**.

---

## 1. Threat Model & Core Guarantees

TalkShield handles sensitive telecommunications metadata and operates a community-backed reputation service. The primary threats addressed by this design are:

1. **Phone Number & Social-Graph Exposure:** Reversing stored identifiers via rainbow tables or inferring user relationships from contact lists.
2. **Unauthorized API Access & Scraping:** Automated enumeration of phone-number reputation records or unauthenticated abuse of backend resources.
3. **Report Manipulation (Brigading / Review Bombing):** Malicious actors flooding reports to get legitimate numbers (e.g., businesses, clinics, individuals) falsely blocked.
4. **Denial of Service (DoS):** High-volume lookup or report requests degrading real-time call-screening latency.

---

## 2. HMAC-SHA256 Phone-Number Identifiers

To avoid storing plaintext phone numbers in reputation databases while still supporting deterministic lookups:

- **Canonical Normalization:** Phone numbers are normalized to strict E.164 format (e.g., `+<country><subscriber>`) before hashing so formatting differences do not create duplicate identities.
- **Keyed Hashing (`HMAC-SHA256`):**
  - Instead of an unsalted hash (such as plain SHA-256, which is trivially reversible over the finite ~10¹⁰–10¹² phone-number space), TalkShield computes `HMAC-SHA256(secret_pepper, normalized_e164)`.
  - The secret pepper key is stored exclusively in secure server-side secret management (never hardcoded in source control or shipped in mobile binaries) and supports versioned key rotation.
- **No Plaintext Reputation Storage:** Reputation records, report aggregations, and lookup logs reference the `HMAC-SHA256` digest rather than the raw number.

---

## 3. No Contact-Book Harvesting

- **On-Device Only:** Contact resolution occurs strictly inside the Android client using local OS APIs solely to determine whether an incoming caller is already known to the user.
- **No Bulk Sync or Upload:** The mobile app does not read, upload, hash-and-transmit, or store the user's contact list on TalkShield servers.
- **Least-Privilege Permissions:** Only permissions strictly required for `CallScreeningService` operation are requested; contact-access permissions (if used for local allowlisting) never result in outbound network transmission of contact entries.

---

## 4. API Authentication

- **Authenticated Device Sessions:** Every backend call from the mobile client must present valid authentication credentials (e.g., signed short-lived JWT access tokens issued to an attested/registered device installation).
- **Transport Security:** All client-server traffic requires TLS 1.2+ (HTTPS) with strict certificate validation; plaintext HTTP is disabled in non-local environments.
- **Principle of Least Privilege:** API tokens are scoped to client capabilities (lookup, report, dispute) and cannot access administrative, rule-management, or cross-user audit endpoints.
- **Secret Hygiene:** Signing keys, database credentials, and HMAC peppers are injected via environment/secret managers and excluded from Git via `.gitignore`.

---

## 5. Input Validation

- **Strict Schema Enforcement:** All FastAPI request payloads, headers, and query parameters are validated using strict Pydantic models with explicit type, length, pattern, and enum constraints.
- **Normalization & Rejection:** Malformed identifiers, out-of-range timestamps, invalid report categories, and oversized payloads are rejected immediately with `4xx` status codes before touching the database or scoring engine.
- **Parameterized Persistence:** All PostgreSQL queries use parameterized statements / ORM bindings to eliminate SQL injection vectors.

---

## 6. Rate Limiting

To prevent enumeration, scraping, and resource exhaustion:

- **Tiered Quotas:**
  - **Call Screening Lookups:** Per-device and per-IP sliding-window limits sized for realistic incoming call volume, with burst protection.
  - **Report & Dispute Submissions:** Stricter daily and hourly caps per device to block automated report flooding.
  - **Auth / Registration Endpoints:** Tight IP- and device-level throttling with exponential backoff to resist credential stuffing and Sybil registration.
- **Standardized Enforcement:** Exceeded limits return `429 Too Many Requests` with `Retry-After` headers and emit security telemetry for anomaly detection.

---

## 7. User Reporting Abuse Prevention

Community-sourced spam detection is vulnerable to coordinated false reporting unless guarded by trust and consensus controls:

- **One Report Per Device Per Number Window:** Deduplicates repeated submissions from the same device against the same hashed identifier within a cooldown period.
- **Reporter Trust Scoring:** New or low-reputation client installations carry reduced weight until they establish a history of accurate reporting without high dispute rates.
- **Diversity & Consensus Thresholds:** A single report never triggers global auto-blocking; global risk elevation requires independent signals across multiple distinct, trusted reporters and/or corroborating telecom metadata.
- **Sybil & Burst Resistance:** Sudden spikes of reports targeting a single identifier from newly registered devices or correlated IP ranges are quarantined for review rather than immediately raising the risk tier.

---

## 8. False-Positive Handling

Incorrectly flagging legitimate callers (hospitals, banks, deliveries, personal contacts) erodes user trust and can cause real harm:

- **Local User Overrides:** Users can mark any number as trusted locally, immediately overriding backend risk scores on their device.
- **Structured Dispute / Not-Spam Feedback:** Users can submit false-positive feedback on screened calls; high-trust dispute signals rapidly decay a number's global risk score.
- **Time Decay & Recovery:** Historical spam scores decay automatically over time so reassigned or remediated phone numbers are not permanently penalized.
- **Conservative Auto-Block Defaults:** High-impact actions (auto-rejection) require high confidence thresholds; uncertain cases default to warning or silent flagging rather than hard blocking.
- **Fail-Open Safeguard:** Backend errors, timeouts, or malformed responses never block an incoming call.

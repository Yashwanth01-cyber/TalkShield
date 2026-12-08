# TalkShield System Architecture

This document defines the end-to-end architecture for **TalkShield**, covering the mobile application, native Android call-screening layer, backend API, relational data store, MVP rule-based detection engine, future machine-learning integration, and privacy-first design principles.

---

## 1. Architectural Principles

- **Privacy-First:** Never collect or upload device contact books. Minimize personally identifiable information (PII) by representing phone numbers via keyed `HMAC-SHA256` identifiers.
- **Low-Latency Screening:** Incoming call decisions must complete within Android's strict `CallScreeningService` response window so legitimate calls are not delayed or dropped.
- **Separation of Concerns:** Keep real-time OS call interception in native Kotlin, user-facing workflows in React Native, and risk evaluation/reputation storage in the Python FastAPI backend.
- **Incremental Intelligence:** Start with deterministic, inspectable rules for the MVP and evolve toward calibrated machine-learning models backed by clean feedback data.

---

## 2. System Components

### 2.1 React Native Application (`mobile/app/`)

The React Native layer provides the cross-cutting user experience and communicates with the native Android module and backend API:

- **Onboarding & Permissions:** Guides the user through granting the default Caller ID & Spam role (`ROLE_CALL_SCREENING`) without requesting contact-upload permissions.
- **Screening Configuration:** Lets users choose screening thresholds (e.g., warn on medium risk, auto-silence or block high-risk calls) and manage local allow/block overrides.
- **Call Insights & History:** Displays recent screened calls, risk categories, and rule explanations fetched or cached locally.
- **Community Reporting:** Enables users to report scam/spam calls or dispute false positives with structured reason codes.

### 2.2 Native Kotlin `CallScreeningService` (`mobile/android/`)

Android's `CallScreeningService` is the real-time enforcement boundary:

- **Trigger:** Invoked directly by the Android Telecom framework on incoming calls, even when the React Native UI is closed.
- **On-Device Pre-Checks:**
  - Checks if the caller matches an on-device contact or user-defined local allowlist; if so, allows the call immediately without issuing a remote lookup.
  - Checks local blocklists and cached high-confidence verdicts for sub-millisecond response.
- **Backend Lookup & Timeout Budget:**
  - Normalizes the incoming number (E.164 format) and derives or transmits the privacy-preserving identifier per the security model.
  - Queries the FastAPI screening endpoint with a strict short timeout; on timeout or network failure, fails open (allows the call) so emergency or legitimate calls are never blocked due to connectivity issues.
- **Telecom Action:** Returns a `CallResponse` to Android (`setDisallowCall`, `setRejectCall`, `setSilenceCall`, `setSkipNotification`, or allow with post-call UI notification) and emits an event to the React Native bridge.

### 2.3 Python FastAPI Backend (`backend/app/`)

The FastAPI service acts as the central decision and reputation plane:

- **API Layer:** Exposes versioned REST endpoints (e.g., call screening lookup, user report submission, feedback/dispute submission, health checks) validated with strict Pydantic schemas.
- **Authentication & Abuse Controls:** Enforces device/client authentication, request validation, and per-client/per-IP rate limiting before any database or scoring work executes.
- **Scoring Orchestrator:** Coordinates fast lookup of cached reputation state, deterministic rule evaluation, and (in future phases) ML inference, returning a structured risk score, risk tier, and human-readable reason codes.
- **Asynchronous Processing:** Decouples non-critical tasks (such as report aggregation, trust-score recalculation, and audit logging) from the hot call-screening path.

### 2.4 PostgreSQL Database

PostgreSQL serves as the system of record for reputation state, rule metadata, and anonymized reporting events:

- **Number Reputation Table:** Keyed by `HMAC-SHA256` phone identifier (never raw phone numbers in persistent reputation records). Stores aggregated risk scores, report counts, last-seen timestamps, and confidence/decay metrics.
- **Fraud Rules & Configuration:** Stores versioned rule definitions, weights, and threshold parameters so detection policies can be tuned safely.
- **User Reports & Disputes:** Records structured report submissions, reporter trust weights, reason categories, and dispute/false-positive flags for auditing and anti-abuse enforcement.
- **Device / Client Registry:** Stores registered client credentials, token metadata, and per-client reputation/trust scores used to prevent coordinated report manipulation.

---

## 3. Rule-Based Fraud Detection (MVP)

For the MVP, TalkShield uses a deterministic, explainable scoring engine rather than opaque heuristics:

- **Reputation & Velocity Rules:**
  - Elevated risk when unique, trusted reporters flag the same hashed identifier within a sliding time window.
  - Time-decay weighting so stale reports lose influence over time.
- **Caller & Telecom Signal Rules:**
  - Evaluates non-identifying metadata supplied by the client (e.g., STIR/SHAKEN attestation status where available, presentation flags such as restricted/unknown/payphone, and call-burst heuristics).
- **Threshold Mapping:**
  - **Low Risk:** Allow call normally.
  - **Medium Risk:** Allow call with caller-ID warning banner / post-call prompt.
  - **High Risk:** Silence or block according to the user's configured policy.
- **Explainability:** Every verdict includes machine- and human-readable reason codes (e.g., `HIGH_REPORT_VELOCITY`, `LOW_ATTESTATION`) to support user trust and debugging.

---

## 4. Future Machine-Learning Integration (`ml/`)

The `ml/` workspace is structured to transition TalkShield from purely rule-based scoring to hybrid rule + ML detection:

- **Feature Engineering (`ml/datasets/`, `ml/notebooks/`):**
  - Temporal call-burst patterns, rolling report velocity, reporter-graph consistency, carrier/attestation distributions, and dispute rates—all computed over anonymized identifiers without raw PII.
- **Model Training & Validation (`ml/models/`):**
  - Offline training pipelines (e.g., gradient-boosted decision trees or calibrated sequence/graph anomaly models) evaluated against precision/recall targets with strict false-positive ceilings.
- **Hybrid Scoring Architecture:**
  - Rules remain as deterministic guardrails (hard overrides, safety policies, and compliance checks) alongside ML probability scores.
  - Shadow-mode deployment will evaluate ML models on live traffic without affecting call verdicts before gradual rollout.

---

## 5. Privacy-First Design

Privacy is enforced architecturally rather than solely by policy:

- **Zero Contact-Book Harvesting:** TalkShield never uploads, hashes-in-bulk, or syncs a user's address book to backend servers. Contact matching happens strictly locally on the device.
- **Minimal Data Retention:** Only the normalized, keyed `HMAC-SHA256` identifier and non-identifying call metadata are processed for reputation lookups.
- **Fail-Open Availability:** Network or backend unavailability degrades gracefully to local screening and allows calls through rather than blocking legitimate communication.
- **User Agency:** Users control their blocking aggressiveness, can override any verdict locally, and can submit false-positive corrections.

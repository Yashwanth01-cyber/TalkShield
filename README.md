# TalkShield

**TalkShield** is a privacy-first mobile call screening and fraud-detection platform designed to protect users from spam, spoofing, and social-engineering phone calls in real time—without harvesting contact books or exposing raw phone numbers.

---

## Vision

Voice scams and automated robocalls exploit urgency and trust while traditional caller-ID solutions often monetize user address books. TalkShield takes a fundamentally different approach:

1. **Real-Time Protection at the OS Layer:** Intercepts and evaluates incoming calls before the phone rings using Android's native `CallScreeningService`.
2. **Privacy by Design:** Phone numbers are converted into keyed cryptographic identifiers (`HMAC-SHA256`) rather than stored or queried as plaintext PII, and user contact lists never leave the device.
3. **Explainable Detection First, Adaptive ML Next:** Launches with transparent, auditable rule-based risk scoring in the MVP, establishing clean telemetry and feedback loops for future machine-learning classifiers.
4. **Community Resilience Without Abuse:** Supports user-submitted scam reports with strict rate limits, trust weighting, and false-positive safeguards.

---

## Architecture Overview

TalkShield is organized as a modular monorepo separating the mobile client, backend API, machine-learning workspace, and infrastructure definitions:

```text
Talkshield/
├── docs/                  # Architecture, security, and design documentation
├── mobile/
│   ├── android/           # Native Android layer (Kotlin CallScreeningService & bridge)
│   └── app/               # React Native UI, state management, and local preferences
├── backend/
│   ├── app/               # Python FastAPI service, rule engine, and PostgreSQL integration
│   └── tests/             # Automated backend unit and integration tests
├── ml/
│   ├── datasets/          # Curated / anonymized datasets for fraud research
│   ├── notebooks/         # Exploratory analysis and model evaluation notebooks
│   └── models/            # Versioned model artifacts and inference schemas
└── infra/                 # Deployment, database, and environment orchestration definitions
```

### High-Level Data Flow

```text
Incoming Call
   │
   ▼
[Android CallScreeningService (Kotlin)]
   ├── Local checks (device contacts stay on-device, local allow/block lists)
   ├── Compute / transmit privacy-preserving call metadata & hashed identifier
   ▼
[FastAPI Backend (Python)] ──► [PostgreSQL]
   ├── Authenticate client & enforce rate limits
   ├── Evaluate deterministic fraud rules (MVP) + reputation signals
   ├── (Future) Invoke ML risk-scoring service
   ▼
Risk Verdict & Action (Allow / Silence / Reject / Warn)
   │
   ▼
[React Native App] ◄── Displays call verdict, history, and reporting controls
```

---

## Documentation

- [System Architecture](docs/ARCHITECTURE.md) — Detailed breakdown of the mobile client, native call screening layer, FastAPI backend, PostgreSQL schema concepts, MVP rule engine, ML roadmap, and privacy model.
- [Security & Privacy Model](docs/SECURITY.md) — Cryptographic phone-number hashing (`HMAC-SHA256`), zero contact-book harvesting guarantee, API authentication, input validation, rate limiting, and report abuse/false-positive controls.

---

## Repository Status

**Phase 1.3 — Repository Initialization:** Directory structure, documentation, and `.gitignore` are initialized. Application source code and runtime dependencies will be introduced in subsequent phases.

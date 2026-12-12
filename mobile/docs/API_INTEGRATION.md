# API Integration

`src/services/api.ts` provides a typed central client.

## Environment

Set `EXPO_PUBLIC_API_URL` to the backend base URL. Never embed credentials or production secrets in the app.

## Contracts

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `GET /api/v1/callers/lookup`
- `POST /api/v1/reports`
- `GET /api/v1/reports/me`
- `POST /api/v1/disputes`
- `GET /api/v1/health/ready`

JWT access tokens are read from Expo SecureStore and sent as Bearer credentials. API failures return safe user-facing messages. Unauthorized responses clear the local token.

Lookup numbers are query parameters, as required by the backend. No raw number or HMAC fingerprint is persisted or logged by the mobile implementation.

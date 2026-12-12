# Mobile Security

## Implemented

- JWT persisted in Expo SecureStore
- Password fields never persisted
- No raw caller lookup history
- Safe API error handling
- 12-second request timeout
- Bearer tokens cleared after unauthorized API responses
- No credentials, password, token, or phone-number logging in application code
- HTTPS requirement for non-local production API URLs
- Minimum permission set: no contacts, microphone, location, call log, SMS, or phone permissions
- Theme preference stored separately from authentication

## Limitations

- Production secret/configuration delivery must be handled by deployment infrastructure.
- Backend distributed rate limiting and upstream abuse controls are still required.
- Mobile secure storage is OS/biometric-dependent; device compromise remains outside application controls.
- Native call-identification code is not implemented.

# Testing

## Automated checks

```powershell
npm run typecheck
npm run lint
npm test
npx expo-doctor
npx expo export --platform android --output-dir dist/android
```

## Current evidence

- Strict TypeScript: PASS
- ESLint: PASS
- Jest: 3 suites, 7 tests
- Expo Doctor: 20/20 checks
- Expo SDK dependency check: PASS
- Android export: PASS, HBC bundle produced
- Physical/emulator Android build: NOT TESTED; no device was attached

## Live API integration

Registration, login, profile, caller lookup, report submission, report history, and dispute submission passed against the local FastAPI/PostgreSQL development backend. Synthetic accounts and caller records were cleaned up after testing.

# TalkShield Mobile

Expo SDK 58 / React Native / TypeScript Android-first client for the TalkShield FastAPI backend.

## Setup

```powershell
cd C:\Talkshield\mobile
npm install
Copy-Item .env.example .env
npm start
```

Set `EXPO_PUBLIC_API_URL` to the reachable backend base URL. Never commit `.env`.

- Android emulator: `http://10.0.2.2:8000`
- Physical Android device: `http://<LAN-IP>:8000`
- HTTPS reverse proxy: `https://<talkshield-host>`

The backend must run separately:

```powershell
cd C:\Talkshield\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Features

- Onboarding and protected Expo Router navigation
- Registration, login, logout, profile, and SecureStore session restoration
- Caller lookup with warning-only risk presentation
- Community report submission and authenticated report history
- False-positive dispute submission
- System/light/dark theme selection
- Loading, empty, validation, and network error states

## Commands

```powershell
npm run typecheck
npm run lint
npm test
npx expo-doctor
npx expo export --platform android --output-dir dist/android
npm run android
```

## Native status

Native incoming-call identification is not implemented. It requires Android call-screening research and a custom Expo development build; ordinary Expo screens cannot identify system incoming calls. The app does not request call/sms/location/contacts/microphone permissions and does not implement call blocking.

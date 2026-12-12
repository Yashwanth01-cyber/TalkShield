# Android Setup

## Emulator

The Android emulator uses `10.0.2.2` to reach the Windows host. Run the FastAPI server on `127.0.0.1:8000` or configure `HOST=0.0.0.0` for LAN access.

## Physical device

Set `EXPO_PUBLIC_API_URL=http://<computer-LAN-IP>:8000`, ensure Windows Firewall permits the port, and keep the device and computer on the same network. HTTPS is required outside a controlled local network.

## Development build

```powershell
npx expo run:android
```

No device or emulator was attached during this phase, so native device installation remains NOT TESTED.

## Native call-identification feasibility

React Native screens and Expo Go do not provide system incoming-call identification. A future implementation would require Android `CallScreeningService` or `Call.RedirectionService` integration, role/permission review, a maintainable Kotlin/Java module, and a custom Expo development build. Default dialer status must not be requested unless a specific implemented feature requires it.

No automatic blocking, fake incoming-call detection, or default-dialer role is implemented.

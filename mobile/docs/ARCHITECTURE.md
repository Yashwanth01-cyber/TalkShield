# Mobile Architecture

## Structure

- `app/` - Expo Router screens and layouts
- `src/components/` - reusable UI primitives
- `src/services/` - typed backend API client
- `src/store/` - auth and theme Zustand stores
- `src/theme/` - tokens and theme resolution
- `src/types/` - backend response models

## State

- TanStack Query handles server state, retries, and invalidation.
- Zustand stores auth/theme UI state.
- Expo SecureStore persists only the JWT and theme preference.
- Passwords are never persisted.
- Raw caller phone numbers are not retained in local lookup history.

## Navigation

Expo Router separates onboarding, authentication, and authenticated `(tabs)` routes. The root layout restores SecureStore state and redirects protected tabs when no valid session remains.

# Finova mobile

React Native app for Android and iOS on top of the Finova Django backend. Built with Expo SDK 58 (React Native 0.88, React 19.3), Expo Router and TypeScript.

Features: sign in, register, password reset, identity verification (details, document photos of a passport, NID or driving licence, a face photo and a guided 9 second face video, all captured in the app), USDT wallet overview and ledger, internal transfers, money requests, USDT receive and send on TON and Polygon (Fireblocks custody, disabled until configured on the server), the AI assistant (chats, star, rename, delete, research, save budget or plan; voice through the keyboard's dictation), Budgets, Plans, Tasks (fund, submit, verify, release, dispute), Shopping proposals, connected partner apps, activity, profile settings (name, country, timezone), signed-in devices and account deletion. All amounts are USD/USDT; choosing a country adds an approximate local-currency estimate (rates from ExchangeRate-API, with the required attribution). The non-custodial Web3 wallet is web-only for now.

API reference: [`../docs/MOBILE_API.md`](../docs/MOBILE_API.md).

## Security model

- **Tokens**: short-lived access token (15 min) and rotating refresh token, stored only in the iOS Keychain / Android Keystore through `expo-secure-store` with `WHEN_UNLOCKED_THIS_DEVICE_ONLY` (excluded from backups). Never in AsyncStorage.
- **Money confirmations**: every transfer, money request payment, withdrawal, task funding, task payment release and account deletion is a review step, then device biometrics (Face ID, fingerprint or device passcode, when enrolled), then the account password, which the server verifies. Biometrics never replace the password.
- **TLS only**: production and preview builds refuse any API URL that is not `https`, both at build time (`app.config.ts`) and at runtime (`src/config.ts`). Android cleartext traffic is disabled except in the `local` variant, which only accepts `127.0.0.1`, `localhost` or `10.0.2.2`.
- **No secrets in the bundle**: the only build-time value is the public API origin. Signing keys and store credentials stay with you or in EAS.
- **Privacy**: the device name sent to the server is the model name (for example "Pixel 8"), not the user-chosen device name. Android backups are off. Permissions are limited to biometrics and the camera (identity verification). The face video is recorded without sound, so the app requests no microphone permission.
- **Certificate pinning**: considered and not enabled in v1. The backend is expected to sit behind a managed TLS certificate (for example Railway or a CDN) that rotates its keys and intermediates automatically; pinning to those would lock users out on rotation. If you control a long-lived key, add pinning with a config plugin (Android `network_security_config` `pin-set`, iOS `NSPinnedDomains`) and ship a backup pin.
- **Version gate**: the app reads `min_app_version` from `/api/v1/meta/` and asks users of older builds to update. Raise `API_MIN_APP_VERSION` on the server after a breaking release.

## Requirements

- Node.js 22.13+, 24.3+ or 26+ (Expo 58 does not support odd releases such as Node 23).
- For local Android builds: JDK 17 and the Android SDK (platform 36, build tools, emulator). Gradle downloads the NDK and CMake it needs on first build.
- For local iOS builds: Xcode 26.4 or newer on a Mac that supports it, plus CocoaPods. Not needed for EAS cloud builds.

## Configuration

| Variable | Where | Purpose |
| --- | --- | --- |
| `APP_VARIANT` | build env | `production` (default), `preview`, or `local` |
| `EXPO_PUBLIC_API_BASE_URL` | build env | Backend origin, for example `https://finova.example.com`. Required for `production` and `preview`; the `local` variant defaults to `http://127.0.0.1:8000` |

`EXPO_PUBLIC_` values are compiled into the app and are public by design. Put nothing secret in them. For EAS builds, set `EXPO_PUBLIC_API_BASE_URL` per environment with `eas env:set` (or in the EAS dashboard).

| Variant | Application ID | Name | API |
| --- | --- | --- | --- |
| production | `com.finova.wallet` | Finova | https only |
| preview | `com.finova.wallet` | Finova | https only |
| local | `com.finova.wallet.local` | Finova Local | http to loopback or emulator host allowed |

## Develop

```bash
cd mobile
npm ci
```

Expo commands read `app.config.ts`, which refuses to load without an API URL unless the variant is `local`. For local development, export the variant first:

```bash
export APP_VARIANT=local
```

Checks (typecheck, lint, unit tests):

```bash
npm run check
```

The app uses native modules (secure store, biometrics), so it runs in a development or release build, not Expo Go.

## Run against the local Docker backend on the Android emulator

1. Start the backend from the repository root: `docker compose up -d`. It listens on `127.0.0.1:8000`.
2. Start an emulator (`emulator -avd <name>`), then forward its port 8000 to your Mac so the app can use `127.0.0.1`:

```bash
adb reverse tcp:8000 tcp:8000
```

3. Build and install the local release APK:

```bash
npm run build:android:local
```

```bash
adb install -r android/app/build/outputs/apk/release/app-release.apk
```

The local variant is signed with the debug keystore that `expo prebuild` generates. It is for testing only and cannot be uploaded to Google Play.

## Release builds with EAS

One-time setup (your Expo account):

```bash
npx eas-cli@latest login
```

```bash
npx eas-cli@latest init
```

`eas init` creates the EAS project. Because the config is `app.config.ts`, it cannot edit the file itself: copy the project ID it prints into `EAS_PROJECT_ID` in `app.config.ts`. Then set the API URL for each EAS environment (the `preview` and `production` profiles read their matching environment):

```bash
npx eas-cli@latest env:set --environment production --name EXPO_PUBLIC_API_BASE_URL --value https://YOUR-DOMAIN --visibility plaintext
```

```bash
npx eas-cli@latest env:set --environment preview --name EXPO_PUBLIC_API_BASE_URL --value https://YOUR-STAGING-DOMAIN --visibility plaintext
```

Profiles in `eas.json`:

| Profile | Output | Use |
| --- | --- | --- |
| `local` | Android APK, iOS simulator build | Testing against the local backend |
| `preview` | Android APK, internal distribution | Install directly on testers' phones |
| `production` | Android App Bundle (AAB), iOS archive | Google Play and the App Store |

Build an installable APK:

```bash
npx eas-cli@latest build --platform android --profile preview
```

Build for Google Play:

```bash
npx eas-cli@latest build --platform android --profile production
```

`appVersionSource` is `remote` and `autoIncrement` is on for production, so EAS bumps `versionCode` (and iOS `buildNumber`) for you. Bump `version` in `app.config.ts` for each user-visible release.

### Android signing

On the first production build EAS offers to generate an upload keystore and stores it in your Expo account. You can instead upload your own with `eas credentials`. Google Play App Signing then holds the app signing key. Keep a backup of the upload keystore (`eas credentials` can download it). Never commit `*.jks` files; `.gitignore` already excludes them.

To build the signed release locally instead of on EAS:

```bash
npx eas-cli@latest build --platform android --profile production --local
```

This uses your local Android SDK and the credentials stored in EAS.

### Publish to Google Play

1. Create the app in Google Play Console with package name `com.finova.wallet`.
2. Complete the store listing, content rating, data safety form (account info, financial info, and identity documents for KYC are collected; tokens are stored on device), target audience and privacy policy URL.
3. The first upload must be done by hand: download the AAB from the EAS build page and upload it to the Internal testing track in Play Console.
4. For later releases, create a Google Cloud service account with access to Play Console, download its JSON key (keep it out of git), and run:

```bash
npx eas-cli@latest submit --platform android --profile production
```

`eas.json` submits to the `internal` track as a `draft`; promote it in Play Console after testing.

### iOS (when you have an Apple Developer account)

The iOS configuration is ready: bundle ID `com.finova.wallet`, Face ID usage text, no exempt-encryption flag (`usesNonExemptEncryption: false`, since the app only uses standard HTTPS).

```bash
npx eas-cli@latest build --platform ios --profile production
```

EAS creates the distribution certificate and provisioning profile in your Apple account, then produces an archive (`.ipa`). Submit with `npx eas-cli@latest submit --platform ios`. An iOS simulator build for testing without an Apple account: `npx eas-cli@latest build --platform ios --profile local`.

## Project layout

```
app.config.ts        Variants, bundle IDs, plugins, API URL validation
eas.json             EAS build and submit profiles
assets/              Icon, adaptive icon and splash, made from static/images/finova-logo.png
src/app/             Expo Router screens: (auth) sign-in flow, (app) signed-in stack and tabs
src/api/             API client (timeouts, single-flight token refresh, typed errors) and endpoints
src/auth/            Secure token storage, biometrics, auth state
src/components/      UI kit using Finova design tokens, offline banner, password confirmation sheet
src/theme/           Light and dark tokens mirrored from static/css/app.css
__tests__/           Jest unit and component tests
```

## Known limits in v1

- No push notifications. Pull to refresh updates every screen.
- No crash-reporting service is wired in. Render errors show a recovery screen; to collect crash reports, add a provider such as Sentry (`@sentry/react-native`) with its DSN set through EAS environment variables.
- No deep links beyond the app scheme (`finova://`). Email verification and password reset links open the web app.
- The Web3 wallet is web-only for now. Task file attachments are submitted on the web; mobile submits text deliverables.

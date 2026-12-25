import type { ConfigContext, ExpoConfig } from 'expo/config';

/**
 * Build variants (APP_VARIANT):
 * - production: store build. HTTPS API only, no cleartext traffic.
 * - preview: installable APK for testers. Same rules as production.
 * - local: talks to the Docker backend over http on 127.0.0.1 (via `adb reverse`) or 10.0.2.2.
 *   Separate application ID so it never replaces a store install.
 *
 * EXPO_PUBLIC_API_BASE_URL is the backend origin, for example https://api.example.com.
 * It is read at build time and is not a secret.
 */
type Variant = 'production' | 'preview' | 'local';

const LOCAL_HOSTS = new Set(['127.0.0.1', 'localhost', '10.0.2.2']);
const BUNDLE_ID = 'com.finova.wallet';
// Paste the ID printed by `eas init` here. It identifies the EAS project and is not a secret.
const EAS_PROJECT_ID = '';

function variant(): Variant {
  const value = process.env.APP_VARIANT ?? 'production';
  if (value === 'production' || value === 'preview' || value === 'local') return value;
  throw new Error(`APP_VARIANT must be production, preview or local, not "${value}".`);
}

function apiBaseUrl(current: Variant): string {
  const raw = process.env.EXPO_PUBLIC_API_BASE_URL ?? (current === 'local' ? 'http://127.0.0.1:8000' : '');
  if (!raw) {
    throw new Error('Set EXPO_PUBLIC_API_BASE_URL to the backend origin, for example https://api.example.com.');
  }
  const url = new URL(raw);
  const insecureAllowed = current === 'local' && url.protocol === 'http:' && LOCAL_HOSTS.has(url.hostname);
  if (url.protocol !== 'https:' && !insecureAllowed) {
    throw new Error(`The ${current} build requires an https API URL. Got ${url.origin}.`);
  }
  return url.origin;
}

export default ({ config }: ConfigContext): ExpoConfig => {
  const current = variant();
  const isLocal = current === 'local';
  const id = isLocal ? `${BUNDLE_ID}.local` : BUNDLE_ID;
  return {
    ...config,
    name: isLocal ? 'Finova Local' : 'Finova',
    slug: 'finova',
    scheme: isLocal ? 'finova-local' : 'finova',
    version: '1.0.0',
    orientation: 'portrait',
    icon: './assets/icon.png',
    userInterfaceStyle: 'automatic',
    runtimeVersion: { policy: 'appVersion' },
    ios: {
      bundleIdentifier: id,
      supportsTablet: false,
      config: { usesNonExemptEncryption: false },
      infoPlist: {
        NSFaceIDUsageDescription: 'Finova uses Face ID to confirm transfers and withdrawals.',
      },
    },
    android: {
      package: id,
      allowBackup: false,
      adaptiveIcon: {
        foregroundImage: './assets/android-icon-foreground.png',
        backgroundColor: '#FFFFFF',
      },
      // Biometric prompts, and the camera for identity verification photos and the face video.
      // No microphone (the face video is silent), location or contacts.
      permissions: ['android.permission.USE_BIOMETRIC', 'android.permission.CAMERA'],
      blockedPermissions: [
        'android.permission.SYSTEM_ALERT_WINDOW',
        'android.permission.READ_EXTERNAL_STORAGE',
        'android.permission.WRITE_EXTERNAL_STORAGE',
        'android.permission.RECORD_AUDIO',
      ],
      predictiveBackGestureEnabled: false,
    },
    web: { favicon: './assets/favicon.png' },
    plugins: [
      'expo-router',
      [
        'expo-splash-screen',
        {
          image: './assets/splash-icon.png',
          imageWidth: 200,
          resizeMode: 'contain',
          backgroundColor: '#FFFFFF',
        },
      ],
      ['expo-secure-store', { faceIDPermission: 'Finova uses Face ID to confirm transfers and withdrawals.' }],
      ['expo-local-authentication', { faceIDPermission: 'Finova uses Face ID to confirm transfers and withdrawals.' }],
      [
        'expo-camera',
        {
          cameraPermission: 'Finova uses the camera to photograph your ID document and record a short face video for identity verification.',
          microphonePermission: false,
          recordAudioAndroid: false,
        },
      ],
      [
        'expo-build-properties',
        {
          android: { usesCleartextTraffic: isLocal },
        },
      ],
      'expo-font',
    ],
    experiments: { typedRoutes: true },
    extra: {
      apiBaseUrl: apiBaseUrl(current),
      variant: current,
      ...(EAS_PROJECT_ID ? { eas: { projectId: EAS_PROJECT_ID } } : {}),
    },
  };
};

import Constants from 'expo-constants';

const LOCAL_HOSTS = new Set(['127.0.0.1', 'localhost', '10.0.2.2']);

export type AppVariant = 'production' | 'preview' | 'local';

/**
 * Validate the API origin. Production and preview builds accept HTTPS only; the local
 * variant may use plain http to a loopback or emulator host. app.config.ts applies the
 * same rule at build time, so this is a second line of defence.
 */
export function resolveApiBaseUrl(raw: unknown, variant: AppVariant): string {
  if (typeof raw !== 'string' || !raw) {
    throw new Error('API base URL is not configured.');
  }
  const url = new URL(raw);
  const local = variant === 'local' && url.protocol === 'http:' && LOCAL_HOSTS.has(url.hostname);
  if (url.protocol !== 'https:' && !local) {
    throw new Error('The API base URL must use https.');
  }
  return url.origin;
}

function readVariant(value: unknown): AppVariant {
  return value === 'local' || value === 'preview' ? value : 'production';
}

const extra = (Constants.expoConfig?.extra ?? {}) as { apiBaseUrl?: string; variant?: string };

export const APP_VARIANT: AppVariant = readVariant(extra.variant);
export const API_BASE_URL = resolveApiBaseUrl(extra.apiBaseUrl, APP_VARIANT);
export const APP_VERSION = Constants.expoConfig?.version ?? '0.0.0';

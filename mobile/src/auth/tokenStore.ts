import * as SecureStore from 'expo-secure-store';

/**
 * Tokens live only in the platform keystore (iOS Keychain, Android Keystore-backed
 * storage), never in AsyncStorage or plain files. THIS_DEVICE_ONLY keeps them out of
 * device backups and migrations.
 */
const KEY = 'finova.session.v1';
const OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

export type StoredTokens = {
  accessToken: string;
  accessExpiresAt: string;
  refreshToken: string;
  refreshExpiresAt: string;
  sessionId: string;
};

function isStoredTokens(value: unknown): value is StoredTokens {
  if (!value || typeof value !== 'object') return false;
  const item = value as Record<string, unknown>;
  return ['accessToken', 'accessExpiresAt', 'refreshToken', 'refreshExpiresAt', 'sessionId'].every(
    (key) => typeof item[key] === 'string' && item[key] !== '',
  );
}

export async function loadTokens(): Promise<StoredTokens | null> {
  const raw = await SecureStore.getItemAsync(KEY, OPTIONS);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (isStoredTokens(parsed)) return parsed;
  } catch {
    // Fall through and clear a corrupt entry.
  }
  await clearTokens();
  return null;
}

export async function saveTokens(tokens: StoredTokens): Promise<void> {
  await SecureStore.setItemAsync(KEY, JSON.stringify(tokens), OPTIONS);
}

export async function clearTokens(): Promise<void> {
  await SecureStore.deleteItemAsync(KEY, OPTIONS);
}

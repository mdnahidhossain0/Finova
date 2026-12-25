import { ApiClient, ApiError, type TokenStore } from '../src/api/client';
import type { StoredTokens } from '../src/auth/tokenStore';

const NOW = Date.parse('2026-11-22T10:00:00Z');
const later = (ms: number) => new Date(NOW + ms).toISOString();

function tokens(suffix: string, accessMs = 600_000): StoredTokens {
  return {
    accessToken: `fna_${suffix}`,
    accessExpiresAt: later(accessMs),
    refreshToken: `fnr_${suffix}`,
    refreshExpiresAt: later(86_400_000),
    sessionId: 'session-1',
  };
}

function memoryStore(initial: StoredTokens | null): TokenStore & { value: StoredTokens | null } {
  const store = {
    value: initial,
    load: async () => store.value,
    save: async (next: StoredTokens) => {
      store.value = next;
    },
    clear: async () => {
      store.value = null;
    },
  };
  return store;
}

function json(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } });
}

const refreshed = {
  tokens: {
    access_token: 'fna_new',
    access_expires_at: later(900_000),
    refresh_token: 'fnr_new',
    refresh_expires_at: later(86_400_000),
    token_type: 'Bearer',
    session_id: 'session-1',
  },
  user: { email: 'a@example.test' },
};

function client(store: TokenStore, fetchImpl: jest.Mock, onSessionExpired = jest.fn()) {
  return new ApiClient({ baseUrl: 'https://api.example.test', appVersion: '1.0.0', store, fetchImpl, now: () => NOW, onSessionExpired });
}

describe('ApiClient', () => {
  it('sends the bearer token, JSON body and no cookies', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(json(200, { ok: true }));
    const api = client(memoryStore(tokens('a')), fetchImpl);
    await api.restore();

    await api.post('/api/v1/transfers/preview/', { amount: '1.00' });

    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe('https://api.example.test/api/v1/transfers/preview/');
    expect(init.headers.Authorization).toBe('Bearer fna_a');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(init.credentials).toBe('omit');
    expect(JSON.parse(init.body)).toEqual({ amount: '1.00' });
  });

  it('refreshes once on 401 and retries with the new token', async () => {
    const store = memoryStore(tokens('a'));
    const fetchImpl = jest
      .fn()
      .mockResolvedValueOnce(json(401, { error: { code: 'not_authenticated', message: 'Sign in again.' } }))
      .mockResolvedValueOnce(json(200, refreshed))
      .mockResolvedValueOnce(json(200, { user: { email: 'a@example.test' } }));
    const api = client(store, fetchImpl);
    await api.restore();

    await expect(api.get('/api/v1/me/')).resolves.toEqual({ user: { email: 'a@example.test' } });
    expect(fetchImpl.mock.calls[1][0]).toContain('/api/v1/auth/refresh/');
    expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({ refresh_token: 'fnr_a' });
    expect(fetchImpl.mock.calls[2][1].headers.Authorization).toBe('Bearer fna_new');
    expect(store.value?.refreshToken).toBe('fnr_new');
  });

  it('refreshes before the request when the access token is about to expire', async () => {
    const fetchImpl = jest.fn().mockResolvedValueOnce(json(200, refreshed)).mockResolvedValueOnce(json(200, { ok: 1 }));
    const api = client(memoryStore(tokens('a', 10_000)), fetchImpl);
    await api.restore();

    await api.get('/api/v1/wallet/');

    expect(fetchImpl.mock.calls[0][0]).toContain('/auth/refresh/');
    expect(fetchImpl.mock.calls[1][1].headers.Authorization).toBe('Bearer fna_new');
  });

  it('shares one refresh between concurrent requests', async () => {
    const fetchImpl = jest.fn(async (url: string) => (url.includes('/auth/refresh/') ? json(200, refreshed) : json(200, { ok: 1 })));
    const api = client(memoryStore(tokens('a', 10_000)), fetchImpl);
    await api.restore();

    await Promise.all([api.get('/api/v1/wallet/'), api.get('/api/v1/me/'), api.get('/api/v1/transfers/')]);

    expect(fetchImpl.mock.calls.filter(([url]) => String(url).includes('/auth/refresh/'))).toHaveLength(1);
  });

  it('clears the session and notifies when the refresh token is rejected', async () => {
    const store = memoryStore(tokens('a'));
    const expired = jest.fn();
    const fetchImpl = jest
      .fn()
      .mockResolvedValueOnce(json(401, { error: { code: 'not_authenticated', message: 'Sign in again.' } }))
      .mockResolvedValueOnce(json(401, { error: { code: 'invalid_refresh_token', message: 'Your session ended.' } }));
    const api = client(store, fetchImpl, expired);
    await api.restore();

    await expect(api.get('/api/v1/me/')).rejects.toMatchObject({ status: 401 });
    expect(store.value).toBeNull();
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it('does not retry money actions on other errors and keeps field errors', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(
      json(400, { error: { code: 'validation_error', message: 'Check the highlighted fields.', fields: { amount: ['Too much.'] } } }),
    );
    const api = client(memoryStore(tokens('a')), fetchImpl);
    await api.restore();

    const error = await api.post('/api/v1/transfers/preview/', {}).catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).fieldError('amount')).toBe('Too much.');
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it('turns network failures into a status 0 error and keeps the session', async () => {
    const store = memoryStore(tokens('a'));
    const fetchImpl = jest.fn().mockRejectedValue(new TypeError('Network request failed'));
    const api = client(store, fetchImpl);
    await api.restore();

    await expect(api.get('/api/v1/wallet/')).rejects.toMatchObject({ status: 0, code: 'network_error' });
    expect(store.value).not.toBeNull();
  });

  it('reads Retry-After on rate limits', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(json(429, { error: { code: 'rate_limited', message: 'Slow down.' } }, { 'Retry-After': '42' }));
    const api = client(memoryStore(null), fetchImpl);

    await expect(api.post('/api/v1/auth/login/', {}, false)).rejects.toMatchObject({ code: 'rate_limited', retryAfter: 42 });
  });

  it('refuses authenticated calls without a session', async () => {
    const api = client(memoryStore(null), jest.fn());
    await expect(api.get('/api/v1/me/')).rejects.toMatchObject({ status: 401 });
  });
});

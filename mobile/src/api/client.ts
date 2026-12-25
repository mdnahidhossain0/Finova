import type { SessionResponse, TokenPayload } from './types';
import type { StoredTokens } from '../auth/tokenStore';

export type FieldErrors = Record<string, string[]>;

/** Every failure surfaces as an ApiError, including network problems (status 0). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: FieldErrors;
  readonly retryAfter: number | null;

  constructor(status: number, code: string, message: string, fields: FieldErrors = {}, retryAfter: number | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfter = retryAfter;
  }

  get isNetwork() {
    return this.status === 0;
  }

  fieldError(name: string): string | undefined {
    return this.fields[name]?.[0];
  }
}

export type TokenStore = {
  load(): Promise<StoredTokens | null>;
  save(tokens: StoredTokens): Promise<void>;
  clear(): Promise<void>;
};

export type ClientOptions = {
  baseUrl: string;
  store: TokenStore;
  appVersion: string;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  now?: () => number;
  /** Called once when the refresh token is rejected, so the UI can return to sign-in. */
  onSessionExpired?: () => void;
};

type RequestOptions = {
  body?: unknown;
  auth?: boolean;
  query?: Record<string, string | number | undefined>;
  /** Overrides the default timeout, for uploads. */
  timeoutMs?: number;
};

export function toStoredTokens(tokens: TokenPayload): StoredTokens {
  return {
    accessToken: tokens.access_token,
    accessExpiresAt: tokens.access_expires_at,
    refreshToken: tokens.refresh_token,
    refreshExpiresAt: tokens.refresh_expires_at,
    sessionId: tokens.session_id,
  };
}

const REFRESH_MARGIN_MS = 30_000;

export class ApiClient {
  private tokens: StoredTokens | null = null;
  private refreshing: Promise<boolean> | null = null;
  private readonly fetchImpl: typeof fetch;
  private readonly timeoutMs: number;
  private readonly now: () => number;

  constructor(private readonly options: ClientOptions) {
    this.fetchImpl = options.fetchImpl ?? fetch;
    this.timeoutMs = options.timeoutMs ?? 20_000;
    this.now = options.now ?? Date.now;
  }

  /** Load tokens from the keystore. Returns true when a session exists. */
  async restore(): Promise<boolean> {
    this.tokens = await this.options.store.load();
    return this.tokens !== null && Date.parse(this.tokens.refreshExpiresAt) > this.now();
  }

  hasSession() {
    return this.tokens !== null;
  }

  async acceptSession(response: SessionResponse) {
    this.tokens = toStoredTokens(response.tokens);
    await this.options.store.save(this.tokens);
  }

  async forgetSession() {
    this.tokens = null;
    await this.options.store.clear();
  }

  get<T>(path: string, query?: RequestOptions['query']) {
    return this.request<T>('GET', path, { query });
  }

  post<T>(path: string, body?: unknown, auth = true) {
    return this.request<T>('POST', path, { body: body ?? {}, auth });
  }

  patch<T>(path: string, body: unknown) {
    return this.request<T>('PATCH', path, { body });
  }

  delete<T>(path: string) {
    return this.request<T>('DELETE', path, {});
  }

  /** multipart/form-data upload (identity photos and video). The runtime sets the boundary header. */
  upload<T>(path: string, form: FormData, timeoutMs = 180_000) {
    return this.request<T>('POST', path, { body: form, timeoutMs });
  }

  async request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
    const auth = options.auth ?? true;
    if (auth) {
      if (!this.tokens) throw new ApiError(401, 'not_authenticated', 'Sign in again to continue.');
      if (Date.parse(this.tokens.accessExpiresAt) - REFRESH_MARGIN_MS <= this.now()) {
        await this.refresh();
      }
    }
    try {
      return await this.send<T>(method, path, options, auth);
    } catch (error) {
      if (auth && error instanceof ApiError && error.status === 401 && (await this.refresh())) {
        return this.send<T>(method, path, options, auth);
      }
      throw error;
    }
  }

  /** Rotate the refresh token once, even when many requests ask at the same time. */
  private refresh(): Promise<boolean> {
    if (!this.refreshing) {
      this.refreshing = this.doRefresh().finally(() => {
        this.refreshing = null;
      });
    }
    return this.refreshing;
  }

  private async doRefresh(): Promise<boolean> {
    const current = this.tokens;
    if (!current) return false;
    try {
      const response = await this.send<SessionResponse>('POST', '/api/v1/auth/refresh/', { body: { refresh_token: current.refreshToken } }, false);
      await this.acceptSession(response);
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.isNetwork) {
        // Offline: keep the session and let the caller show the network error.
        throw error;
      }
      await this.forgetSession();
      this.options.onSessionExpired?.();
      return false;
    }
  }

  private async send<T>(method: string, path: string, options: RequestOptions, auth: boolean): Promise<T> {
    const url = new URL(path, this.options.baseUrl);
    for (const [key, value] of Object.entries(options.query ?? {})) {
      if (value !== undefined) url.searchParams.set(key, String(value));
    }
    const headers: Record<string, string> = {
      Accept: 'application/json',
      'X-Client': `finova-mobile/${this.options.appVersion}`,
    };
    const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
    if (options.body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
    if (auth && this.tokens) headers.Authorization = `Bearer ${this.tokens.accessToken}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? this.timeoutMs);
    let response: Response;
    try {
      response = await this.fetchImpl(url.toString(), {
        method,
        headers,
        body: options.body === undefined ? undefined : isForm ? (options.body as FormData) : JSON.stringify(options.body),
        signal: controller.signal,
        credentials: 'omit',
      });
    } catch (error) {
      const aborted = error instanceof Error && error.name === 'AbortError';
      throw new ApiError(
        0,
        aborted ? 'timeout' : 'network_error',
        aborted ? 'The server took too long to answer. Try again.' : 'No connection. Check your internet and try again.',
      );
    } finally {
      clearTimeout(timer);
    }
    return parseResponse<T>(response);
  }
}

export async function parseResponse<T>(response: Response): Promise<T> {
  let data: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (response.ok) {
    if (data === null) throw new ApiError(response.status, 'invalid_response', 'The server sent an unexpected answer.');
    return data as T;
  }
  const retryHeader = response.headers.get('Retry-After');
  const retryAfter = retryHeader ? Number.parseInt(retryHeader, 10) || null : null;
  const error = (data as { error?: { code?: string; message?: string; fields?: FieldErrors } } | null)?.error;
  if (error && typeof error.message === 'string') {
    throw new ApiError(response.status, error.code ?? 'error', error.message, error.fields ?? {}, retryAfter);
  }
  const fallback = response.status >= 500 ? 'Finova is having trouble right now. Try again shortly.' : 'The request could not be completed.';
  throw new ApiError(response.status, response.status >= 500 ? 'server_error' : 'error', fallback, {}, retryAfter);
}

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { ApiError } from '../api/client';
import { accountApi, api, authApi, onSessionExpired } from '../api/endpoints';
import type { SessionResponse, User } from '../api/types';

type Status = 'loading' | 'signedOut' | 'signedIn';

type AuthState = {
  status: Status;
  user: User | null;
  /** Set when a stored session ended (expired, revoked, or password changed). */
  notice: string | null;
  signIn(email: string, password: string): Promise<void>;
  register(body: { name: string; email: string; password: string; password_confirm: string }): Promise<boolean>;
  signOut(): Promise<void>;
  refreshUser(): Promise<User | null>;
  setUser(user: User): void;
  endSession(message?: string): Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>('loading');
  const [user, setUser] = useState<User | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const endSession = useCallback(async (message?: string) => {
    await api.forgetSession();
    setUser(null);
    setNotice(message ?? null);
    setStatus('signedOut');
  }, []);

  useEffect(() => {
    onSessionExpired(() => {
      setUser(null);
      setNotice('Your session ended. Sign in again.');
      setStatus('signedOut');
    });
    let active = true;
    (async () => {
      try {
        if (!(await api.restore())) {
          await api.forgetSession();
          if (active) setStatus('signedOut');
          return;
        }
        const { user: current } = await accountApi.me();
        if (active) {
          setUser(current);
          setStatus('signedIn');
        }
      } catch (error) {
        if (!active) return;
        if (error instanceof ApiError && error.isNetwork && api.hasSession()) {
          // Offline at launch: stay signed in; screens show the offline state and retry.
          setStatus('signedIn');
        } else {
          await api.forgetSession();
          setStatus('signedOut');
        }
      }
    })();
    return () => {
      active = false;
      onSessionExpired(null);
    };
  }, []);

  const accept = useCallback(async (response: SessionResponse) => {
    await api.acceptSession(response);
    setUser(response.user);
    setNotice(null);
    setStatus('signedIn');
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    await accept(await authApi.login(email.trim(), password));
  }, [accept]);

  const register = useCallback(async (body: { name: string; email: string; password: string; password_confirm: string }) => {
    const response = await authApi.register(body);
    await accept(response);
    return response.verification_email_sent;
  }, [accept]);

  const signOut = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // The local session is cleared either way; the server session expires on its own.
    }
    await endSession();
  }, [endSession]);

  const refreshUser = useCallback(async () => {
    const { user: current } = await accountApi.me();
    setUser(current);
    return current;
  }, []);

  const value = useMemo<AuthState>(
    () => ({ status, user, notice, signIn, register, signOut, refreshUser, setUser, endSession }),
    [status, user, notice, signIn, register, signOut, refreshUser, endSession],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}

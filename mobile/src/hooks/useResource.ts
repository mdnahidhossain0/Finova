import { useFocusEffect } from 'expo-router';
import { useCallback, useRef, useState } from 'react';

import { ApiError } from '../api/client';

type State<T> = { data: T | null; error: ApiError | null; loading: boolean; refreshing: boolean };

function asApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError(0, 'unknown', 'Something went wrong. Try again.');
}

/**
 * Load data when the screen gains focus, keep the last good copy while reloading, and
 * expose pull-to-refresh. Errors keep stale data visible so offline use stays readable.
 */
export function useResource<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: true, refreshing: false });
  const latest = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(loader, deps);

  const run = useCallback(async (mode: 'initial' | 'refresh' | 'silent') => {
    const ticket = ++latest.current;
    if (mode !== 'silent') {
      setState((current) => ({ ...current, loading: mode === 'initial' && current.data === null, refreshing: mode === 'refresh' }));
    }
    try {
      const data = await load();
      if (ticket === latest.current) setState({ data, error: null, loading: false, refreshing: false });
    } catch (error) {
      if (ticket === latest.current) setState((current) => ({ ...current, error: asApiError(error), loading: false, refreshing: false }));
    }
  }, [load]);

  useFocusEffect(
    useCallback(() => {
      run('initial');
    }, [run]),
  );

  const refresh = useCallback(() => run('refresh'), [run]);
  /** Reload without the pull-to-refresh spinner, for background polling. */
  const reload = useCallback(() => run('silent'), [run]);
  const setData = useCallback((data: T) => setState((current) => ({ ...current, data })), []);

  return { ...state, refresh, reload, setData };
}

export { asApiError };

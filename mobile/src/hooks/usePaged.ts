import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';

import { asApiError } from './useResource';
import type { ApiError } from '../api/client';
import type { Page } from '../api/types';

/** Paged list loading: first page on focus, pull to refresh, and load more on demand. */
export function usePaged<T>(loader: (page: number) => Promise<Page<T>>, key = '') {
  const [items, setItems] = useState<T[]>([]);
  const [page, setPage] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const ticket = useRef(0);
  const loaderRef = useRef(loader);
  // Keep the newest loader (it closes over filters) without re-creating fetchPage.
  useEffect(() => {
    loaderRef.current = loader;
  });

  const fetchPage = useCallback(async (number: number, mode: 'replace' | 'append' | 'refresh') => {
    const current = ++ticket.current;
    if (mode === 'refresh') setRefreshing(true);
    else setLoading(true);
    try {
      const result = await loaderRef.current(number);
      if (current !== ticket.current) return;
      setItems((previous) => (mode === 'append' ? [...previous, ...result.results] : result.results));
      setPage(result.page);
      setHasNext(result.has_next);
      setError(null);
    } catch (err) {
      if (current === ticket.current) setError(asApiError(err));
    } finally {
      if (current === ticket.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      fetchPage(1, 'replace');
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [fetchPage, key]),
  );

  return {
    items,
    loading: loading && items.length === 0,
    loadingMore: loading && items.length > 0,
    refreshing,
    error,
    hasNext,
    refresh: () => fetchPage(1, 'refresh'),
    loadMore: () => {
      if (hasNext && !loading) fetchPage(page + 1, 'append');
    },
  };
}

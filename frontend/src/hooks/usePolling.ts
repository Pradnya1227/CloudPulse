import { useCallback, useEffect, useRef, useState } from "react";

const DEFAULT_POLL_MS = 15_000;

function getDefaultInterval(): number {
  const raw = Number(import.meta.env.VITE_POLL_INTERVAL_MS);
  return Number.isFinite(raw) && raw >= 3000 ? raw : DEFAULT_POLL_MS;
}

export interface UsePollingResult<T> {
  data: T | null;
  error: string | null;
  isLoading: boolean;
  isRefreshing: boolean;
  lastUpdated: Date | null;
  refresh: () => Promise<void>;
}

export function usePolling<T>(
  fetcher: () => Promise<T>,
  deps: readonly unknown[] = [],
  intervalMs: number = getDefaultInterval(),
): UsePollingResult<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const mountedRef = useRef<boolean>(true);
  const hasDataRef = useRef<boolean>(false);

  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const load = useCallback(async () => {
    if (hasDataRef.current) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }

    try {
      const result = await fetcherRef.current();
      if (!mountedRef.current) return;
      hasDataRef.current = true;
      setData(result);
      setError(null);
      setLastUpdated(new Date());
    } catch (err) {
      if (!mountedRef.current) return;
      const message = err instanceof Error ? err.message : "Failed to load data.";
      setError(message);
    } finally {
      if (mountedRef.current) {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    hasDataRef.current = false;
    void load();

    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void load();
      }
    }, intervalMs);

    return () => {
      mountedRef.current = false;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [intervalMs, load, ...deps]);

  return {
    data,
    error,
    isLoading,
    isRefreshing,
    lastUpdated,
    refresh: load,
  };
}

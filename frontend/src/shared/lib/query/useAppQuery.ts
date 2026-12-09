"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback, useRef } from "react";

export interface AppQueryOptions<TData> {
  queryKey: readonly unknown[];
  queryFn: (context: { signal: AbortSignal }) => Promise<TData>;
  enabled?: boolean;
  initialData?: TData;
  retainPreviousData?: boolean;
  retry?: boolean | number;
  refetchOnWindowFocus?: boolean;
  refetchOnReconnect?: boolean;
}

/** React Query の useQuery をラップし、初回読込・再取得・構造化エラーを提供する。 */
export function useAppQuery<TData>({
  queryKey,
  queryFn,
  enabled,
  initialData,
  retainPreviousData,
  retry,
  refetchOnWindowFocus,
  refetchOnReconnect,
}: AppQueryOptions<TData>) {
  const { data, error, isLoading, isFetching, isPaused, refetch } = useQuery({
    queryKey,
    queryFn: ({ signal }) => queryFn({ signal }),
    enabled,
    ...(retry !== undefined ? { retry } : {}),
    ...(refetchOnWindowFocus !== undefined ? { refetchOnWindowFocus } : {}),
    ...(refetchOnReconnect !== undefined ? { refetchOnReconnect } : {}),
    ...(retainPreviousData ? { placeholderData: keepPreviousData } : {}),
    ...(initialData !== undefined ? { initialData } : {}),
  });

  const isEnabled = enabled !== false;
  const enabledRef = useRef(isEnabled);
  enabledRef.current = isEnabled;

  const normalizedError = error instanceof Error ? error : null;
  const stableRefetch = useCallback(() => {
    // enabled: false の待機中に手動 refetch() が呼ばれても通信させない。
    if (!enabledRef.current) {
      return;
    }
    void refetch();
  }, [refetch]);

  return {
    data: data ?? null,
    error: normalizedError,
    errorMessage: normalizedError ? normalizedError.message : null,
    isLoading,
    isFetching,
    isPaused,
    refetch: stableRefetch,
  };
}

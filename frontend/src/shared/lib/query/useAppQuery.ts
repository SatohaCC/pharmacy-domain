"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef } from "react";

export interface AppQueryOptions<TData> {
  queryKey: readonly unknown[];
  queryFn: (context: { signal: AbortSignal }) => Promise<TData>;
  enabled?: boolean;
  initialData?: TData;
  retainPreviousData?: boolean;
  retry?: boolean | number;
  staleTime?: number;
  refetchOnWindowFocus?: boolean;
  refetchOnReconnect?: boolean;
}

function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

/** React Query の useQuery をラップし、初回読込・再取得・構造化エラーを提供する。 */
export function useAppQuery<TData>({
  queryKey,
  queryFn,
  enabled,
  initialData,
  retainPreviousData,
  retry,
  staleTime,
  refetchOnWindowFocus,
  refetchOnReconnect,
}: AppQueryOptions<TData>) {
  const { data, error, isLoading, isFetching, isPaused, refetch } = useQuery({
    queryKey,
    queryFn: async ({ signal }) => {
      try {
        return await queryFn({ signal });
      } catch (caught) {
        if (signal.aborted && isAbortError(caught)) {
          // React 19 Strict Mode の二重マウント等で中断された場合は Error Overlay へ流さない。
          return new Promise<TData>(() => {});
        }
        throw caught;
      }
    },
    enabled,
    ...(retry !== undefined ? { retry } : {}),
    ...(staleTime !== undefined ? { staleTime } : {}),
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

/** 指定した範囲のキャッシュを無効にし、表示中のクエリを再取得する。 */
export function useInvalidateAppQueries() {
  const queryClient = useQueryClient();
  return (queryKey: readonly unknown[]) => queryClient.invalidateQueries({ queryKey });
}

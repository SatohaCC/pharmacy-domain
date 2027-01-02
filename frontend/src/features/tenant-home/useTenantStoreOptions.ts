"use client";

import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "./api";

/** テナントの認証境界で取得した利用可能店舗を選択肢へ変換する。 */
export function useTenantStoreOptions(userId: string | undefined, enabled: boolean) {
  const query = useAppQuery({
    queryKey: ["tenant", "stores", "landing", userId ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: enabled && Boolean(userId),
    retry: false,
  });

  return {
    options: (query.data?.stores ?? []).map((store) => ({
      value: store.id,
      label: store.pharmacy_name ?? store.name,
    })),
    isLoading: query.isLoading,
    errorMessage: query.errorMessage,
  };
}

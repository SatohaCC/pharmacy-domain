"use client";

import { useMemo, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import type { SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PublicProgramDesignationsWorkspace } from "./PublicProgramDesignationsWorkspace";
import {
  type PublicProgramDesignationApiMode,
  usePublicProgramDesignations,
  useRegisterPublicProgramDesignation,
  useUpdatePublicProgramDesignation,
} from "./usePublicProgramDesignations";

const VIEWER_NOTICE =
  "法人一般者（閲覧専用）のため、公費指定の参照のみ利用できます。登録・改訂操作はできません。";

/** 公費負担医療・労災・介護指定画面のコンテナ。法人一般者は閲覧専用、店舗管理者は担当店舗の範囲で店舗管理者向け API 経路で操作する。 */
export function PublicProgramDesignationsContainer() {
  const auth = useScopeAuthGuard("tenant");
  const tenantConsole = useTenantConsoleContext();
  const [storeId, setStoreId] = useState("");
  const [asOf, setAsOf] = useState("");
  const user = auth.user;
  const storesLandingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: Boolean(auth.ready && user?.tenant_id),
    retry: false,
  });
  const resolvedAdminTier =
    tenantConsole?.adminTier ??
    storesLandingQuery.data?.admin_tier ??
    (user?.roles.includes("tenant_admin")
      ? "corporation_admin"
      : user?.roles.includes("tenant_viewer")
        ? "corporation_viewer"
        : null);
  const isViewer = resolvedAdminTier === "corporation_viewer";
  const isStoreAdmin = resolvedAdminTier === "store_admin";
  const canWrite = resolvedAdminTier === "corporation_admin" || resolvedAdminTier === "store_admin";
  const readOnly = !canWrite;
  const apiMode: PublicProgramDesignationApiMode = isStoreAdmin ? "store-admin" : "admin";

  const storeOptions = useMemo<readonly SelectOption[]>(() => {
    const stores = storesLandingQuery.data?.stores ?? [];
    return stores
      .filter((store) => !isStoreAdmin || store.is_store_admin)
      .map((store) => ({
        value: store.id,
        label: store.pharmacy_name ?? store.name,
      }));
  }, [isStoreAdmin, storesLandingQuery.data?.stores]);

  const designationsQuery = usePublicProgramDesignations(storeId.trim(), asOf.trim(), auth.ready);
  const registerMutation = useRegisterPublicProgramDesignation(apiMode);
  const updateMutation = useUpdatePublicProgramDesignation(apiMode);

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : null;
  const listError =
    storesLandingQuery.error instanceof Error
      ? storesLandingQuery.error.message
      : designationsQuery.error instanceof Error
        ? designationsQuery.error.message
        : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking = registerMutation.isPending || updateMutation.isPending;

  function resetMutations() {
    registerMutation.reset();
    updateMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PublicProgramDesignationsWorkspace
      storeId={storeId}
      storeOptions={storeOptions}
      isLoadingStores={storesLandingQuery.isLoading}
      asOf={asOf}
      designations={designationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={designationsQuery.isLoading}
      readOnly={readOnly}
      viewerNotice={isViewer ? VIEWER_NOTICE : null}
      onStoreIdChange={setStoreId}
      onAsOfChange={setAsOf}
      onRegister={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              registerMutation.mutate(input);
            }
      }
      onUpdate={
        readOnly
          ? undefined
          : (input, options) => {
              resetMutations();
              updateMutation.mutate(input, { onSuccess: options?.onSuccess });
            }
      }
    />
  );
}

"use client";

import { useMemo, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import type { SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PharmacyRecognitionsWorkspace } from "./PharmacyRecognitionsWorkspace";
import {
  type PharmacyRecognitionApiMode,
  useConfirmPharmacyRecognition,
  usePharmacyRecognitions,
  useRegisterPharmacyRecognition,
  useUpdatePharmacyRecognition,
} from "./usePharmacyRecognitions";

const VIEWER_NOTICE =
  "法人一般者（閲覧専用）のため、薬局認定の参照のみ利用できます。登録・改訂・認定確認はできません。";

/** 薬局認定画面のコンテナ。法人一般者は閲覧専用、店舗管理者は担当店舗の範囲で店舗管理者向け API 経路で操作する。 */
export function PharmacyRecognitionsContainer() {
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
  const apiMode: PharmacyRecognitionApiMode = isStoreAdmin ? "store-admin" : "admin";

  const storeOptions = useMemo<readonly SelectOption[]>(() => {
    const stores = storesLandingQuery.data?.stores ?? [];
    return stores
      .filter((store) => !isStoreAdmin || store.is_store_admin)
      .map((store) => ({
        value: store.id,
        label: store.pharmacy_name ?? store.name,
      }));
  }, [isStoreAdmin, storesLandingQuery.data?.stores]);

  const recognitionsQuery = usePharmacyRecognitions(storeId.trim(), asOf.trim(), auth.ready);
  const registerMutation = useRegisterPharmacyRecognition(apiMode);
  const updateMutation = useUpdatePharmacyRecognition(apiMode);
  const confirmMutation = useConfirmPharmacyRecognition(apiMode);

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : confirmMutation.error instanceof Error
          ? confirmMutation.error.message
          : null;
  const listError =
    storesLandingQuery.error instanceof Error
      ? storesLandingQuery.error.message
      : recognitionsQuery.error instanceof Error
        ? recognitionsQuery.error.message
        : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    registerMutation.isPending || updateMutation.isPending || confirmMutation.isPending;

  function resetMutations() {
    registerMutation.reset();
    updateMutation.reset();
    confirmMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PharmacyRecognitionsWorkspace
      storeId={storeId}
      storeOptions={storeOptions}
      isLoadingStores={storesLandingQuery.isLoading}
      asOf={asOf}
      recognitions={recognitionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={recognitionsQuery.isLoading}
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
          : (input) => {
              resetMutations();
              updateMutation.mutate(input);
            }
      }
      onConfirm={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              confirmMutation.mutate(input);
            }
      }
    />
  );
}

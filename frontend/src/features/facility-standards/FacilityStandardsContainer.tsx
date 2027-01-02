"use client";

import { useMemo, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import type { SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { FacilityStandardsApiMode, FacilityStandardsScope } from "./api";
import { FacilityStandardsWorkspace } from "./FacilityStandardsWorkspace";
import {
  useAssessCompliance,
  useAssessments,
  useDraftNotification,
  useExternalSummaries,
  useNotification,
  useNotifications,
  useRegisterExternalSummary,
  useTransitionNotification,
} from "./useFacilityStandards";

const VIEWER_NOTICE =
  "法人一般者（閲覧専用）のため、外部実績・適合性評価・行政届出の参照のみ利用できます。登録・評価実行・届出操作はできません。";

/** 施設基準管理画面のコンテナ。vendor スコープおよび法人一般者は参照専用で動作し、店舗管理者は担当店舗の範囲で店舗管理者向け API を利用する。 */
export function FacilityStandardsContainer({
  scope = "tenant",
}: {
  scope?: FacilityStandardsScope;
}) {
  const auth = useScopeAuthGuard(scope);
  const tenantConsole = useTenantConsoleContext();
  const isVendor = scope === "vendor";
  const storesLandingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", auth.user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: !isVendor && auth.ready && Boolean(auth.user?.tenant_id),
    retry: false,
  });
  const resolvedAdminTier =
    tenantConsole?.adminTier ??
    storesLandingQuery.data?.admin_tier ??
    (auth.user?.roles.includes("tenant_admin")
      ? "corporation_admin"
      : auth.user?.roles.includes("tenant_viewer")
        ? "corporation_viewer"
        : null);
  const isViewer = !isVendor && resolvedAdminTier === "corporation_viewer";
  const isStoreAdmin = !isVendor && resolvedAdminTier === "store_admin";
  const canWrite =
    !isVendor && (resolvedAdminTier === "corporation_admin" || resolvedAdminTier === "store_admin");
  const readOnly = !canWrite;
  const apiMode: FacilityStandardsApiMode = isStoreAdmin ? "store-admin" : "admin";

  const [storeId, setStoreId] = useState("");
  const [selectedNotificationId, setSelectedNotificationId] = useState<string | null>(null);
  const trimmed = storeId.trim();
  const enabled = auth.ready && trimmed.length > 0;

  const storeOptions = useMemo<readonly SelectOption[] | undefined>(() => {
    if (isVendor) {
      return undefined;
    }
    const stores = storesLandingQuery.data?.stores ?? [];
    return stores
      .filter((store) => !isStoreAdmin || store.is_store_admin)
      .map((store) => ({
        value: store.id,
        label: store.pharmacy_name ?? store.name,
      }));
  }, [isStoreAdmin, isVendor, storesLandingQuery.data?.stores]);

  // 外部実績サマリーはテナント専用 API のため、ベンダー参照時のみ取得しない（法人一般者は閲覧可能）。
  const summariesQuery = useExternalSummaries(trimmed, enabled && !isVendor);
  const assessmentsQuery = useAssessments(scope, trimmed, auth.ready);
  const notificationsQuery = useNotifications(scope, trimmed, auth.ready);
  const notificationDetailQuery = useNotification(
    scope,
    selectedNotificationId ?? "",
    readOnly && selectedNotificationId !== null && auth.ready,
  );
  const registerMutation = useRegisterExternalSummary(apiMode);
  const assessMutation = useAssessCompliance(apiMode);
  const draftMutation = useDraftNotification(apiMode);
  const transitionMutation = useTransitionNotification(apiMode);

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : assessMutation.error instanceof Error
        ? assessMutation.error.message
        : draftMutation.error instanceof Error
          ? draftMutation.error.message
          : transitionMutation.error instanceof Error
            ? transitionMutation.error.message
            : null;
  const listError =
    storesLandingQuery.error instanceof Error
      ? storesLandingQuery.error.message
      : summariesQuery.error instanceof Error
        ? summariesQuery.error.message
        : assessmentsQuery.error instanceof Error
          ? assessmentsQuery.error.message
          : notificationsQuery.error instanceof Error
            ? notificationsQuery.error.message
            : notificationDetailQuery.error instanceof Error
              ? notificationDetailQuery.error.message
              : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    registerMutation.isPending ||
    assessMutation.isPending ||
    draftMutation.isPending ||
    transitionMutation.isPending;
  const isLoadingList =
    summariesQuery.isLoading || assessmentsQuery.isLoading || notificationsQuery.isLoading;

  function resetMutations() {
    registerMutation.reset();
    assessMutation.reset();
    draftMutation.reset();
    transitionMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <FacilityStandardsWorkspace
      storeId={storeId}
      storeOptions={storeOptions}
      isLoadingStores={storesLandingQuery.isLoading}
      showExternalSummaries={!isVendor}
      viewerNotice={isViewer ? VIEWER_NOTICE : null}
      summaries={summariesQuery.data ?? []}
      assessments={assessmentsQuery.data?.items ?? []}
      notifications={notificationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={isLoadingList}
      readOnly={readOnly}
      selectedNotification={notificationDetailQuery.data ?? null}
      isLoadingNotificationDetail={notificationDetailQuery.isLoading}
      onSelectNotification={readOnly ? setSelectedNotificationId : undefined}
      onStoreIdChange={(value) => {
        setStoreId(value);
        // 店舗を変更したら選択中の届出詳細を残さない（別店舗の詳細が絞り込み下に残るのを防ぐ）。
        setSelectedNotificationId(null);
      }}
      onRegisterSummary={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              registerMutation.mutate(input);
            }
      }
      onAssess={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              assessMutation.mutate(input);
            }
      }
      onDraft={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              draftMutation.mutate(input);
            }
      }
      onTransition={
        readOnly
          ? undefined
          : (notificationId, action) => {
              resetMutations();
              transitionMutation.mutate({ notificationId, action });
            }
      }
    />
  );
}

"use client";

import { useMemo, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import type { SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PeriodicReportsApiMode, PeriodicReportsScope } from "./api";
import { PeriodicReportsWorkspace } from "./PeriodicReportsWorkspace";
import {
  useDraftPeriodicReport,
  useInspections,
  usePeriodicReport,
  usePeriodicReports,
  useRecordInspection,
  useTransitionPeriodicReport,
} from "./usePeriodicReports";

const VIEWER_NOTICE =
  "法人一般者（閲覧専用）のため、定期行政報告・医療安全点検の参照のみ利用できます。登録・提出・受理・差戻し操作はできません。";

/** 定期行政報告・医療安全点検管理画面のコンテナ。vendor スコープおよび法人一般者は参照専用で動作し、店舗管理者は担当店舗の範囲で店舗管理者向け API を利用する。 */
export function PeriodicReportsContainer({ scope = "tenant" }: { scope?: PeriodicReportsScope }) {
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
  const apiMode: PeriodicReportsApiMode = isStoreAdmin ? "store-admin" : "admin";

  const [storeId, setStoreId] = useState("");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const trimmed = storeId.trim();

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

  const reportsQuery = usePeriodicReports(scope, trimmed, auth.ready);
  const inspectionsQuery = useInspections(scope, trimmed, auth.ready);
  const reportDetailQuery = usePeriodicReport(
    scope,
    selectedReportId ?? "",
    readOnly && selectedReportId !== null && auth.ready,
  );
  const draftMutation = useDraftPeriodicReport(apiMode);
  const transitionMutation = useTransitionPeriodicReport(apiMode);
  const inspectionMutation = useRecordInspection(apiMode);

  const mutationError =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : inspectionMutation.error instanceof Error
          ? inspectionMutation.error.message
          : null;
  const listError =
    storesLandingQuery.error instanceof Error
      ? storesLandingQuery.error.message
      : reportsQuery.error instanceof Error
        ? reportsQuery.error.message
        : inspectionsQuery.error instanceof Error
          ? inspectionsQuery.error.message
          : reportDetailQuery.error instanceof Error
            ? reportDetailQuery.error.message
            : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    draftMutation.isPending || transitionMutation.isPending || inspectionMutation.isPending;

  function resetMutations() {
    draftMutation.reset();
    transitionMutation.reset();
    inspectionMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PeriodicReportsWorkspace
      storeId={storeId}
      storeOptions={storeOptions}
      isLoadingStores={storesLandingQuery.isLoading}
      viewerNotice={isViewer ? VIEWER_NOTICE : null}
      reports={reportsQuery.data?.items ?? []}
      inspections={inspectionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={reportsQuery.isLoading || inspectionsQuery.isLoading}
      readOnly={readOnly}
      selectedReport={reportDetailQuery.data ?? null}
      isLoadingReportDetail={reportDetailQuery.isLoading}
      onSelectReport={readOnly ? setSelectedReportId : undefined}
      onStoreIdChange={(value) => {
        setStoreId(value);
        // 店舗を変更したら選択中の報告詳細を残さない（別店舗の詳細が絞り込み下に残るのを防ぐ）。
        setSelectedReportId(null);
      }}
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
          : (reportId, action, body) => {
              resetMutations();
              transitionMutation.mutate({ reportId, action, body });
            }
      }
      onRecordInspection={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              inspectionMutation.mutate(input);
            }
      }
    />
  );
}

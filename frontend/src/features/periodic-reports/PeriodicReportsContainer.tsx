"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PeriodicReportsScope } from "./api";
import { PeriodicReportsWorkspace } from "./PeriodicReportsWorkspace";
import {
  useDraftPeriodicReport,
  useInspections,
  usePeriodicReport,
  usePeriodicReports,
  useRecordInspection,
  useTransitionPeriodicReport,
} from "./usePeriodicReports";

/** 定期行政報告・医療安全点検管理画面のコンテナ。vendor スコープでは参照専用（GET のみ）で動作する。 */
export function PeriodicReportsContainer({ scope = "tenant" }: { scope?: PeriodicReportsScope }) {
  const auth = useScopeAuthGuard(scope);
  const readOnly = scope === "vendor";
  const [storeId, setStoreId] = useState("");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const trimmed = storeId.trim();
  const reportsQuery = usePeriodicReports(scope, trimmed, auth.ready);
  const inspectionsQuery = useInspections(scope, trimmed, auth.ready);
  const reportDetailQuery = usePeriodicReport(
    scope,
    selectedReportId ?? "",
    readOnly && selectedReportId !== null && auth.ready,
  );
  const draftMutation = useDraftPeriodicReport();
  const transitionMutation = useTransitionPeriodicReport();
  const inspectionMutation = useRecordInspection();

  const mutationError =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : inspectionMutation.error instanceof Error
          ? inspectionMutation.error.message
          : null;
  const listError =
    reportsQuery.error instanceof Error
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

"use client";

import { useState } from "react";
import { PeriodicReportsWorkspace } from "./PeriodicReportsWorkspace";
import {
  useDraftPeriodicReport,
  useInspections,
  usePeriodicReports,
  useRecordInspection,
  useTransitionPeriodicReport,
} from "./usePeriodicReports";

/** 定期行政報告・医療安全点検管理画面のコンテナ。 */
export function PeriodicReportsContainer() {
  const [storeId, setStoreId] = useState("");
  const trimmed = storeId.trim();
  const reportsQuery = usePeriodicReports(trimmed, true);
  const inspectionsQuery = useInspections(trimmed, true);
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

  return (
    <PeriodicReportsWorkspace
      storeId={storeId}
      reports={reportsQuery.data?.items ?? []}
      inspections={inspectionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={reportsQuery.isLoading || inspectionsQuery.isLoading}
      onStoreIdChange={setStoreId}
      onDraft={(input) => {
        resetMutations();
        draftMutation.mutate(input);
      }}
      onTransition={(reportId, action, body) => {
        resetMutations();
        transitionMutation.mutate({ reportId, action, body });
      }}
      onRecordInspection={(input) => {
        resetMutations();
        inspectionMutation.mutate(input);
      }}
    />
  );
}

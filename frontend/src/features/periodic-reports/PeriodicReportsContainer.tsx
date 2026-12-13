"use client";

import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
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

  const error =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : inspectionMutation.error instanceof Error
          ? inspectionMutation.error.message
          : null;
  const isWorking =
    draftMutation.isPending || transitionMutation.isPending || inspectionMutation.isPending;

  if (reportsQuery.isLoading || inspectionsQuery.isLoading) {
    return <Spinner size="lg" label="定期行政報告を読み込み中…" showLabel />;
  }

  return (
    <PeriodicReportsWorkspace
      storeId={storeId}
      reports={reportsQuery.data?.items ?? []}
      inspections={inspectionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onStoreIdChange={setStoreId}
      onDraft={(input) => draftMutation.mutate(input)}
      onTransition={(reportId, action, body) =>
        transitionMutation.mutate({ reportId, action, body })
      }
      onRecordInspection={(input) => inspectionMutation.mutate(input)}
    />
  );
}

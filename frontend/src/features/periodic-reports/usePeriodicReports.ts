"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  draftPeriodicReport,
  fetchInspections,
  fetchPeriodicReport,
  fetchPeriodicReports,
  type PeriodicReportsApiMode,
  type PeriodicReportsScope,
  recordInspection,
  transitionPeriodicReport,
} from "./api";

const periodicReportKeys = {
  all: ["periodic-reports"] as const,
  reports: (scope: PeriodicReportsScope, storeId: string) =>
    ["periodic-reports", scope, "reports", storeId] as const,
  report: (scope: PeriodicReportsScope, reportId: string) =>
    ["periodic-reports", scope, "report", reportId] as const,
  inspections: (scope: PeriodicReportsScope, storeId: string) =>
    ["periodic-reports", scope, "inspections", storeId] as const,
};

/** 定期行政報告の履歴を取得する。 */
export function usePeriodicReports(scope: PeriodicReportsScope, storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: periodicReportKeys.reports(scope, storeId),
    queryFn: ({ signal }) =>
      fetchPeriodicReports(scope, storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 定期行政報告1件の最新改訂を取得する。 */
export function usePeriodicReport(scope: PeriodicReportsScope, reportId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: periodicReportKeys.report(scope, reportId),
    queryFn: ({ signal }) => fetchPeriodicReport(scope, reportId, signal),
    enabled: enabled && reportId.trim().length > 0,
    retry: false,
  });
}

/** 定期行政報告の下書きを作成する。 */
export function useDraftPeriodicReport(apiMode: PeriodicReportsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof draftPeriodicReport>[0]) =>
      draftPeriodicReport(input, apiMode),
    invalidateKeys: [periodicReportKeys.all],
  });
}

/** 報告の状態遷移を実行する。 */
export function useTransitionPeriodicReport(apiMode: PeriodicReportsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: {
      reportId: string;
      action: "submit" | "accept" | "return";
      body?: { submission_copy_refs?: string[]; return_reason?: string };
    }) => transitionPeriodicReport(input.reportId, input.action, input.body, apiMode),
    invalidateKeys: [periodicReportKeys.all],
  });
}

/** 医療安全点検の履歴を取得する。 */
export function useInspections(scope: PeriodicReportsScope, storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: periodicReportKeys.inspections(scope, storeId),
    queryFn: ({ signal }) =>
      fetchInspections(scope, storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 医療安全点検結果を記録する。 */
export function useRecordInspection(apiMode: PeriodicReportsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof recordInspection>[0]) => recordInspection(input, apiMode),
    invalidateKeys: [periodicReportKeys.all],
  });
}

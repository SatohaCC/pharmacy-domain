"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  draftPeriodicReport,
  fetchInspections,
  fetchPeriodicReports,
  recordInspection,
  transitionPeriodicReport,
} from "./api";

const periodicReportKeys = {
  all: ["periodic-reports"] as const,
  reports: (storeId: string) => ["periodic-reports", "reports", storeId] as const,
  inspections: (storeId: string) => ["periodic-reports", "inspections", storeId] as const,
};

/** 定期行政報告の履歴を取得する。 */
export function usePeriodicReports(storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: periodicReportKeys.reports(storeId),
    queryFn: ({ signal }) =>
      fetchPeriodicReports(storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 定期行政報告の下書きを作成する。 */
export function useDraftPeriodicReport() {
  return useAppMutation({
    mutationFn: draftPeriodicReport,
    invalidateKeys: [periodicReportKeys.all],
  });
}

/** 報告の状態遷移を実行する。 */
export function useTransitionPeriodicReport() {
  return useAppMutation({
    mutationFn: (input: {
      reportId: string;
      action: "submit" | "accept" | "return";
      body?: { submission_copy_refs?: string[]; return_reason?: string };
    }) => transitionPeriodicReport(input.reportId, input.action, input.body),
    invalidateKeys: [periodicReportKeys.all],
  });
}

/** 医療安全点検の履歴を取得する。 */
export function useInspections(storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: periodicReportKeys.inspections(storeId),
    queryFn: ({ signal }) =>
      fetchInspections(storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 医療安全点検結果を記録する。 */
export function useRecordInspection() {
  return useAppMutation({
    mutationFn: recordInspection,
    invalidateKeys: [periodicReportKeys.all],
  });
}

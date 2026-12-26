"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  assessCompliance,
  draftNotification,
  type FacilityStandardsApiMode,
  type FacilityStandardsScope,
  fetchAssessments,
  fetchExternalSummaries,
  fetchNotification,
  fetchNotifications,
  registerExternalSummary,
  transitionNotification,
} from "./api";

const facilityStandardKeys = {
  all: ["facility-standards"] as const,
  summaries: (storeId: string) => ["facility-standards", "summaries", storeId] as const,
  assessments: (scope: FacilityStandardsScope, storeId: string) =>
    ["facility-standards", scope, "assessments", storeId] as const,
  notifications: (scope: FacilityStandardsScope, storeId: string) =>
    ["facility-standards", scope, "notifications", storeId] as const,
  notification: (scope: FacilityStandardsScope, notificationId: string) =>
    ["facility-standards", scope, "notification", notificationId] as const,
};

/** 対象店舗の外部実績サマリーを取得する。 */
export function useExternalSummaries(storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: facilityStandardKeys.summaries(storeId),
    queryFn: ({ signal }) => fetchExternalSummaries(storeId, signal),
    enabled: enabled && storeId.trim().length > 0,
    retry: false,
  });
}

/** 外部実績サマリーを登録する。 */
export function useRegisterExternalSummary(apiMode: FacilityStandardsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof registerExternalSummary>[0]) =>
      registerExternalSummary(input, apiMode),
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 適合性評価の履歴を取得する。 */
export function useAssessments(scope: FacilityStandardsScope, storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: facilityStandardKeys.assessments(scope, storeId),
    queryFn: ({ signal }) =>
      fetchAssessments(scope, storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 適合性評価を実行する。 */
export function useAssessCompliance(apiMode: FacilityStandardsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof assessCompliance>[0]) => assessCompliance(input, apiMode),
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 行政届出の履歴を取得する。 */
export function useNotifications(scope: FacilityStandardsScope, storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: facilityStandardKeys.notifications(scope, storeId),
    queryFn: ({ signal }) =>
      fetchNotifications(scope, storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 行政届出1件の最新改訂を取得する。 */
export function useNotification(
  scope: FacilityStandardsScope,
  notificationId: string,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: facilityStandardKeys.notification(scope, notificationId),
    queryFn: ({ signal }) => fetchNotification(scope, notificationId, signal),
    enabled: enabled && notificationId.trim().length > 0,
    retry: false,
  });
}

/** 行政届出の下書きを作成する。 */
export function useDraftNotification(apiMode: FacilityStandardsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof draftNotification>[0]) =>
      draftNotification(input, apiMode),
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 届出の状態遷移を実行する。 */
export function useTransitionNotification(apiMode: FacilityStandardsApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: {
      notificationId: string;
      action: "submit" | "confirm" | "correct" | "withdraw";
      body?: { evidence_refs?: string[]; assessment_id?: string };
    }) => transitionNotification(input.notificationId, input.action, input.body, apiMode),
    invalidateKeys: [facilityStandardKeys.all],
  });
}

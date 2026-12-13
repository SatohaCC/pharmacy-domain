"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  assessCompliance,
  draftNotification,
  fetchAssessments,
  fetchExternalSummaries,
  fetchNotifications,
  registerExternalSummary,
  transitionNotification,
} from "./api";

const facilityStandardKeys = {
  all: ["facility-standards"] as const,
  summaries: (storeId: string) => ["facility-standards", "summaries", storeId] as const,
  assessments: (storeId: string) => ["facility-standards", "assessments", storeId] as const,
  notifications: (storeId: string) => ["facility-standards", "notifications", storeId] as const,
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
export function useRegisterExternalSummary() {
  return useAppMutation({
    mutationFn: registerExternalSummary,
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 適合性評価の履歴を取得する。 */
export function useAssessments(storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: facilityStandardKeys.assessments(storeId),
    queryFn: ({ signal }) =>
      fetchAssessments(storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 適合性評価を実行する。 */
export function useAssessCompliance() {
  return useAppMutation({
    mutationFn: assessCompliance,
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 行政届出の履歴を取得する。 */
export function useNotifications(storeId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: facilityStandardKeys.notifications(storeId),
    queryFn: ({ signal }) =>
      fetchNotifications(storeId.trim().length > 0 ? { store_id: storeId } : {}, signal),
    enabled,
    retry: false,
  });
}

/** 行政届出の下書きを作成する。 */
export function useDraftNotification() {
  return useAppMutation({
    mutationFn: draftNotification,
    invalidateKeys: [facilityStandardKeys.all],
  });
}

/** 届出の状態遷移を実行する。 */
export function useTransitionNotification() {
  return useAppMutation({
    mutationFn: (input: {
      notificationId: string;
      action: "submit" | "confirm" | "correct" | "withdraw";
      body?: { evidence_refs?: string[]; assessment_id?: string };
    }) => transitionNotification(input.notificationId, input.action, input.body),
    invalidateKeys: [facilityStandardKeys.all],
  });
}

"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  fetchReimbursementMasterRollouts,
  type MarkStoreMasterApplicationAppliedInput,
  type MarkStoreMasterApplicationFailedInput,
  markStoreMasterApplicationApplied,
  markStoreMasterApplicationFailed,
  type RegisterReimbursementMasterRolloutInput,
  type RetryStoreMasterApplicationInput,
  registerReimbursementMasterRollout,
  retryStoreMasterApplication,
} from "./api";

const rolloutKeys = {
  all: ["vendor-reimbursement-master-rollouts"] as const,
  rollouts: () => ["vendor-reimbursement-master-rollouts", "rollouts"] as const,
};

/** 算定用マスタ配信版の一覧を取得する。 */
export function useReimbursementMasterRollouts(enabled: boolean) {
  return useAppQuery({
    queryKey: rolloutKeys.rollouts(),
    queryFn: ({ signal }) => fetchReimbursementMasterRollouts({}, signal),
    enabled,
    retry: false,
  });
}

/** 算定用マスタ配信版を登録し対象店舗へ配信する。 */
export function useRegisterReimbursementMasterRollout() {
  return useAppMutation({
    mutationFn: (input: RegisterReimbursementMasterRolloutInput) =>
      registerReimbursementMasterRollout(input),
    invalidateKeys: [rolloutKeys.all],
  });
}

/** 店舗への適用完了を記録する。 */
export function useMarkStoreMasterApplicationApplied() {
  return useAppMutation({
    mutationFn: (input: {
      rolloutId: string;
      applicationId: string;
      body: MarkStoreMasterApplicationAppliedInput;
    }) => markStoreMasterApplicationApplied(input.rolloutId, input.applicationId, input.body),
    invalidateKeys: [rolloutKeys.all],
  });
}

/** 店舗への配信失敗と理由を記録する。 */
export function useMarkStoreMasterApplicationFailed() {
  return useAppMutation({
    mutationFn: (input: {
      rolloutId: string;
      applicationId: string;
      body: MarkStoreMasterApplicationFailedInput;
    }) => markStoreMasterApplicationFailed(input.rolloutId, input.applicationId, input.body),
    invalidateKeys: [rolloutKeys.all],
  });
}

/** 配信失敗の店舗だけを再配信する。 */
export function useRetryStoreMasterApplication() {
  return useAppMutation({
    mutationFn: (input: {
      rolloutId: string;
      applicationId: string;
      body: RetryStoreMasterApplicationInput;
    }) => retryStoreMasterApplication(input.rolloutId, input.applicationId, input.body),
    invalidateKeys: [rolloutKeys.all],
  });
}

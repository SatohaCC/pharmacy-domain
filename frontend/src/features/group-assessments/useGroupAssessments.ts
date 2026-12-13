"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  confirmGroupAssessment,
  fetchFourPointSet,
  fetchGroupAssessments,
  type GroupAssessmentScope,
} from "./api";
import type { GroupAssessmentListFilter } from "./schemas";

const groupAssessmentKeys = {
  all: ["group-assessments"] as const,
  list: (scope: GroupAssessmentScope, filter: GroupAssessmentListFilter) =>
    [
      "group-assessments",
      scope,
      "list",
      filter.regime_version ?? "",
      filter.basis_date ?? "",
      filter.corporation_id ?? "",
    ] as const,
  fourPoint: (scope: GroupAssessmentScope, storeId: string, asOf: string) =>
    ["group-assessments", scope, "four-point", storeId, asOf] as const,
};

/** 判定履歴を取得する。 */
export function useGroupAssessments(
  scope: GroupAssessmentScope,
  filter: GroupAssessmentListFilter,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: groupAssessmentKeys.list(scope, filter),
    queryFn: ({ signal }) => fetchGroupAssessments(scope, filter, signal),
    enabled,
    retry: false,
  });
}

/** 同一グループ判定を確定する。 */
export function useConfirmGroupAssessment(scope: GroupAssessmentScope) {
  return useAppMutation({
    mutationFn: (input: {
      regime_version: string;
      basis_date: string;
      target_corporation_ids: string[];
      evidence: string;
    }) => confirmGroupAssessment(scope, input),
    invalidateKeys: [groupAssessmentKeys.all],
  });
}

/** 調剤実施日時点の4点セットを取得する。 */
export function useFourPointSet(
  scope: GroupAssessmentScope,
  storeId: string,
  asOf: string,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: groupAssessmentKeys.fourPoint(scope, storeId, asOf),
    queryFn: ({ signal }) => fetchFourPointSet(scope, storeId, { as_of: asOf }, signal),
    enabled: enabled && storeId.trim().length > 0 && asOf.trim().length > 0,
    retry: false,
  });
}

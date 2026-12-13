import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type FourPointSet,
  fourPointSetSchema,
  type GroupAssessmentItem,
  type GroupAssessmentList,
  type GroupAssessmentListFilter,
  groupAssessmentItemSchema,
  groupAssessmentListSchema,
} from "./schemas";

export type GroupAssessmentScope = "vendor" | "tenant";

function toListQuery(filter: GroupAssessmentListFilter) {
  return {
    regime_version: filter.regime_version || undefined,
    basis_date: filter.basis_date || undefined,
    corporation_id: filter.corporation_id || undefined,
  };
}

/** 判定履歴を取得する。 */
export function fetchGroupAssessments(
  scope: GroupAssessmentScope,
  filter: GroupAssessmentListFilter = {},
  signal?: AbortSignal,
): Promise<GroupAssessmentList> {
  const parse = (data: unknown) => parseZodResponse(groupAssessmentListSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/group-assessments", {
      method: "get",
      query: toListQuery(filter),
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/group-assessments", {
    method: "get",
    query: toListQuery(filter),
    signal,
    parse,
  });
}

/** 同一グループ判定を確定する。 */
export function confirmGroupAssessment(
  scope: GroupAssessmentScope,
  input: {
    regime_version: string;
    basis_date: string;
    target_corporation_ids: string[];
    evidence: string;
  },
): Promise<GroupAssessmentItem> {
  const parse = (data: unknown) => parseZodResponse(groupAssessmentItemSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/group-assessments", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/group-assessments", {
    method: "post",
    body: input,
    parse,
  });
}

/** 調剤実施日時点の4点セットを取得する。 */
export function fetchFourPointSet(
  scope: GroupAssessmentScope,
  storeId: string,
  params: { as_of: string; recorded_as_of?: string },
  signal?: AbortSignal,
): Promise<FourPointSet> {
  const parse = (data: unknown) => parseZodResponse(fourPointSetSchema, data);
  const query = {
    as_of: params.as_of,
    recorded_as_of: params.recorded_as_of || undefined,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/stores/{store_id}/dispensing-point", {
      method: "get",
      params: { store_id: storeId },
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/stores/{store_id}/dispensing-point", {
    method: "get",
    params: { store_id: storeId },
    query,
    signal,
    parse,
  });
}

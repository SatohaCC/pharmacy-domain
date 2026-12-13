"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  approveSuccession,
  checkRetroactiveModification,
  type DataSuccessionScope,
  executeSuccession,
  fetchSuccession,
  fetchSuccessions,
  type InitiateSuccessionInput,
  initiateSuccession,
  recordSuccessionCopy,
} from "./api";
import type { SuccessionListFilter } from "./schemas";

const successionKeys = {
  all: ["data-successions"] as const,
  list: (scope: DataSuccessionScope, filter: SuccessionListFilter) =>
    ["data-successions", scope, "list", filter.corporation_id ?? "", filter.status ?? ""] as const,
  item: (scope: DataSuccessionScope, successionId: string) =>
    ["data-successions", scope, "item", successionId] as const,
};

/** 承継履歴を取得する。 */
export function useSuccessions(
  scope: DataSuccessionScope,
  filter: SuccessionListFilter,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: successionKeys.list(scope, filter),
    queryFn: ({ signal }) => fetchSuccessions(scope, filter, signal),
    enabled,
    retry: false,
  });
}

/** 承継1件を取得する。 */
export function useSuccession(scope: DataSuccessionScope, successionId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: successionKeys.item(scope, successionId),
    queryFn: ({ signal }) => fetchSuccession(scope, successionId, signal),
    enabled: enabled && successionId.trim().length > 0,
    retry: false,
  });
}

/** 承継の下書きを作成する。 */
export function useInitiateSuccession(scope: DataSuccessionScope) {
  return useAppMutation({
    mutationFn: (input: InitiateSuccessionInput) => initiateSuccession(scope, input),
    invalidateKeys: [successionKeys.all],
  });
}

/** 承継を承認する。 */
export function useApproveSuccession(scope: DataSuccessionScope) {
  return useAppMutation({
    mutationFn: ({ successionId, evidence }: { successionId: string; evidence?: string }) =>
      approveSuccession(scope, successionId, { evidence }),
    invalidateKeys: [successionKeys.all],
  });
}

/** 承継を実行する。 */
export function useExecuteSuccession(scope: DataSuccessionScope) {
  return useAppMutation({
    mutationFn: ({
      successionId,
      idempotencyKey,
      evidence,
    }: {
      successionId: string;
      idempotencyKey: string;
      evidence?: string;
    }) => executeSuccession(scope, successionId, { idempotency_key: idempotencyKey, evidence }),
    invalidateKeys: [successionKeys.all],
  });
}

/** 店舗単位のコピー結果を記録する。 */
export function useRecordSuccessionCopy(scope: DataSuccessionScope) {
  return useAppMutation({
    mutationFn: ({
      successionId,
      sourceStoreId,
      targetStoreId,
    }: {
      successionId: string;
      sourceStoreId: string;
      targetStoreId: string;
    }) =>
      recordSuccessionCopy(scope, successionId, {
        source_store_id: sourceStoreId,
        target_store_id: targetStoreId,
      }),
    invalidateKeys: [successionKeys.all],
  });
}

/** 遡及修正の可否を照会する。 */
export function useRetroactiveCheck(
  scope: DataSuccessionScope,
  successionId: string,
  recordDate: string,
  confirmed: boolean,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: [
      "data-successions",
      scope,
      "retroactive-check",
      successionId,
      recordDate,
      confirmed,
    ] as const,
    queryFn: ({ signal }) =>
      checkRetroactiveModification(
        scope,
        successionId,
        { record_date: recordDate, confirmed },
        signal,
      ),
    enabled: enabled && successionId.trim().length > 0 && recordDate.trim().length > 0,
    retry: false,
  });
}

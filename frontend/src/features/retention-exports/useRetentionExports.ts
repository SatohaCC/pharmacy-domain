"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  approveRetentionExport,
  type CreateRetentionExportInput,
  confirmRetentionRestore,
  createRetentionExport,
  exportRetentionOutput,
  fetchRetentionExports,
  handOverRetentionOutput,
  type RetentionExportScope,
  receiveRetentionOutput,
} from "./api";
import type { RetentionExportListFilter } from "./schemas";

const retentionExportKeys = {
  all: ["retention-exports"] as const,
  list: (scope: RetentionExportScope, filter: RetentionExportListFilter) =>
    ["retention-exports", scope, "list", filter.corporation_id ?? "", filter.status ?? ""] as const,
  item: (scope: RetentionExportScope, exportId: string) =>
    ["retention-exports", scope, "item", exportId] as const,
};

/** 法定保存出力の履歴を取得する。 */
export function useRetentionExports(
  scope: RetentionExportScope,
  filter: RetentionExportListFilter,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: retentionExportKeys.list(scope, filter),
    queryFn: ({ signal }) => fetchRetentionExports(scope, filter, signal),
    enabled,
    retry: false,
  });
}

/** 法定保存出力の準備状態を作成する。 */
export function useCreateRetentionExport(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: (input: CreateRetentionExportInput) => createRetentionExport(scope, input),
    invalidateKeys: [retentionExportKeys.all],
  });
}

/** 法定保存出力を承認する。 */
export function useApproveRetentionExport(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: ({ exportId, evidence }: { exportId: string; evidence?: string }) =>
      approveRetentionExport(scope, exportId, { evidence }),
    invalidateKeys: [retentionExportKeys.all],
  });
}

/** 承認済みの法定保存データを出力する。 */
export function useExportRetentionOutput(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: ({
      exportId,
      idempotencyKey,
      recordCounts,
      evidence,
    }: {
      exportId: string;
      idempotencyKey: string;
      recordCounts: Array<[string, number]>;
      evidence?: string;
    }) =>
      exportRetentionOutput(scope, exportId, {
        idempotency_key: idempotencyKey,
        record_counts: recordCounts,
        evidence,
      }),
    invalidateKeys: [retentionExportKeys.all],
  });
}

/** 出力済みデータを保管担当者へ引き渡す。 */
export function useHandOverRetentionOutput(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: ({ exportId, evidence }: { exportId: string; evidence?: string }) =>
      handOverRetentionOutput(scope, exportId, { evidence }),
    invalidateKeys: [retentionExportKeys.all],
  });
}

/** 保管担当者の受領を記録する。 */
export function useReceiveRetentionOutput(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: ({ exportId, evidence }: { exportId: string; evidence?: string }) =>
      receiveRetentionOutput(scope, exportId, { evidence }),
    invalidateKeys: [retentionExportKeys.all],
  });
}

/** 復元確認を記録する。 */
export function useConfirmRetentionRestore(scope: RetentionExportScope) {
  return useAppMutation({
    mutationFn: ({ exportId, evidence }: { exportId: string; evidence?: string }) =>
      confirmRetentionRestore(scope, exportId, { evidence }),
    invalidateKeys: [retentionExportKeys.all],
  });
}

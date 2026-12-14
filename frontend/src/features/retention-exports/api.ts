import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type RetentionExportItem,
  type RetentionExportList,
  type RetentionExportListFilter,
  retentionExportItemSchema,
  retentionExportListSchema,
} from "./schemas";

export type RetentionExportScope = "vendor" | "tenant";

function basePath(scope: RetentionExportScope) {
  return scope === "vendor" ? "/api/vendor/retention-exports" : "/api/tenant/retention-exports";
}

/** 法定保存出力の履歴を取得する。 */
export function fetchRetentionExports(
  scope: RetentionExportScope,
  filter: RetentionExportListFilter = {},
  signal?: AbortSignal,
): Promise<RetentionExportList> {
  const parse = (data: unknown) => parseZodResponse(retentionExportListSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/retention-exports", {
      method: "get",
      query: {
        corporation_id: filter.corporation_id || undefined,
        status: filter.status || undefined,
      },
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/retention-exports", {
    method: "get",
    query: {
      status: filter.status || undefined,
    },
    signal,
    parse,
  });
}

export interface CreateRetentionExportInput {
  corporation_id: string;
  store_ids: string[];
  record_types: string[];
  retention_until: string;
  custodian_name: string;
  storage_contract_confirmed: boolean;
  evidence?: string;
}

/** 法定保存出力の準備状態を作成する。 */
export function createRetentionExport(
  scope: RetentionExportScope,
  input: CreateRetentionExportInput,
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(basePath(scope), {
    method: "post",
    body: input,
    parse,
  });
}

/** 法定保存出力を承認する。 */
export function approveRetentionExport(
  scope: RetentionExportScope,
  exportId: string,
  input: { evidence?: string },
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{export_id}/approve`, {
    method: "post",
    params: { export_id: exportId },
    body: input,
    parse,
  });
}

/** 承認済みの法定保存データを出力する。 */
export function exportRetentionOutput(
  scope: RetentionExportScope,
  exportId: string,
  input: { idempotency_key: string; record_counts: Array<[string, number]>; evidence?: string },
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{export_id}/export`, {
    method: "post",
    params: { export_id: exportId },
    body: input,
    parse,
  });
}

/** 出力済みデータを保管担当者へ引き渡す。 */
export function handOverRetentionOutput(
  scope: RetentionExportScope,
  exportId: string,
  input: { evidence?: string },
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{export_id}/handover`, {
    method: "post",
    params: { export_id: exportId },
    body: input,
    parse,
  });
}

/** 保管担当者の受領を記録する。 */
export function receiveRetentionOutput(
  scope: RetentionExportScope,
  exportId: string,
  input: { evidence?: string },
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{export_id}/receive`, {
    method: "post",
    params: { export_id: exportId },
    body: input,
    parse,
  });
}

/** 復元確認を記録する。 */
export function confirmRetentionRestore(
  scope: RetentionExportScope,
  exportId: string,
  input: { evidence?: string },
): Promise<RetentionExportItem> {
  const parse = (data: unknown) => parseZodResponse(retentionExportItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{export_id}/restore`, {
    method: "post",
    params: { export_id: exportId },
    body: input,
    parse,
  });
}

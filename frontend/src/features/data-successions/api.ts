import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type SuccessionItem,
  type SuccessionList,
  type SuccessionListFilter,
  type SuccessionRetroactiveCheck,
  successionItemSchema,
  successionListSchema,
  successionRetroactiveCheckSchema,
} from "./schemas";

export type DataSuccessionScope = "vendor" | "tenant";

function basePath(scope: DataSuccessionScope) {
  return scope === "vendor" ? "/api/vendor/data-successions" : "/api/tenant/data-successions";
}

/** 承継履歴を取得する。 */
export function fetchSuccessions(
  scope: DataSuccessionScope,
  filter: SuccessionListFilter = {},
  signal?: AbortSignal,
): Promise<SuccessionList> {
  const parse = (data: unknown) => parseZodResponse(successionListSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/data-successions", {
      method: "get",
      query: {
        corporation_id: filter.corporation_id || undefined,
        status: filter.status || undefined,
      },
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/data-successions", {
    method: "get",
    query: {
      status: filter.status || undefined,
    },
    signal,
    parse,
  });
}

/** 承継1件を取得する。 */
export function fetchSuccession(
  scope: DataSuccessionScope,
  successionId: string,
  signal?: AbortSignal,
): Promise<SuccessionItem> {
  const parse = (data: unknown) => parseZodResponse(successionItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{succession_id}`, {
    method: "get",
    params: { succession_id: successionId },
    signal,
    parse,
  });
}

export interface InitiateSuccessionInput {
  kind: "business_transfer" | "absorption_merger" | "incorporation";
  source_corporation_id: string;
  target_corporation_id: string;
  migration_date: string;
  store_id_continuity: "continue_existing" | "issue_new";
  store_ids: string[];
  record_types: string[];
  consent_policy: "patient_consent" | "joint_use";
  evidence?: string;
}

/** 承継の下書きを作成する。 */
export function initiateSuccession(
  scope: DataSuccessionScope,
  input: InitiateSuccessionInput,
): Promise<SuccessionItem> {
  const parse = (data: unknown) => parseZodResponse(successionItemSchema, data);
  return authApiRequest(basePath(scope), {
    method: "post",
    body: input,
    parse,
  });
}

/** 承継を承認する。 */
export function approveSuccession(
  scope: DataSuccessionScope,
  successionId: string,
  input: { evidence?: string },
): Promise<SuccessionItem> {
  const parse = (data: unknown) => parseZodResponse(successionItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{succession_id}/approve`, {
    method: "post",
    params: { succession_id: successionId },
    body: input,
    parse,
  });
}

/** 承継を実行する。 */
export function executeSuccession(
  scope: DataSuccessionScope,
  successionId: string,
  input: { idempotency_key: string; evidence?: string },
): Promise<SuccessionItem> {
  const parse = (data: unknown) => parseZodResponse(successionItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{succession_id}/execute`, {
    method: "post",
    params: { succession_id: successionId },
    body: input,
    parse,
  });
}

/** 店舗単位のコピー結果を記録する。 */
export function recordSuccessionCopy(
  scope: DataSuccessionScope,
  successionId: string,
  input: { source_store_id: string; target_store_id: string },
): Promise<SuccessionItem> {
  const parse = (data: unknown) => parseZodResponse(successionItemSchema, data);
  return authApiRequest(`${basePath(scope)}/{succession_id}/copies`, {
    method: "post",
    params: { succession_id: successionId },
    body: input,
    parse,
  });
}

/** 遡及修正の可否を照会する。拒否対象は例外を送出する。 */
export function checkRetroactiveModification(
  scope: DataSuccessionScope,
  successionId: string,
  params: { record_date: string; confirmed?: boolean },
  signal?: AbortSignal,
): Promise<SuccessionRetroactiveCheck> {
  const parse = (data: unknown) => parseZodResponse(successionRetroactiveCheckSchema, data);
  const query = {
    record_date: params.record_date,
    confirmed: params.confirmed ?? true,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/data-successions/{succession_id}/retroactive-check", {
      method: "get",
      params: { succession_id: successionId },
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/data-successions/{succession_id}/retroactive-check", {
    method: "get",
    params: { succession_id: successionId },
    query,
    signal,
    parse,
  });
}

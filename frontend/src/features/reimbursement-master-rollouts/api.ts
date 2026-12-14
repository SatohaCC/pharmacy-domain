import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type ReimbursementMasterRollout,
  type ReimbursementMasterRolloutList,
  reimbursementMasterRolloutListSchema,
  reimbursementMasterRolloutSchema,
  type StoreMasterApplication,
  storeMasterApplicationSchema,
} from "./schemas";

export interface RegisterReimbursementMasterRolloutInput {
  kind: string;
  version: string;
  region: string;
  effective_date: string;
  store_ids: string[];
  source_reference?: string | null;
  evidence?: string | null;
}

export interface MarkStoreMasterApplicationAppliedInput {
  applied_at?: string | null;
  evidence?: string | null;
}

export interface MarkStoreMasterApplicationFailedInput {
  failure_reason: string;
  evidence?: string | null;
}

export interface RetryStoreMasterApplicationInput {
  evidence?: string | null;
}

const parseRollout = (data: unknown) => parseZodResponse(reimbursementMasterRolloutSchema, data);
const parseApplication = (data: unknown) => parseZodResponse(storeMasterApplicationSchema, data);

/** 算定用マスタ配信版を登録し、対象店舗へ配信する。 */
export function registerReimbursementMasterRollout(
  input: RegisterReimbursementMasterRolloutInput,
): Promise<ReimbursementMasterRollout> {
  return authApiRequest("/api/vendor/reimbursement-master-rollouts", {
    method: "post",
    body: input,
    parse: parseRollout,
  });
}

/** 算定用マスタ配信版の一覧を取得する。 */
export function fetchReimbursementMasterRollouts(
  filter: { kind?: string; region?: string; store_id?: string } = {},
  signal?: AbortSignal,
): Promise<ReimbursementMasterRolloutList> {
  return authApiRequest("/api/vendor/reimbursement-master-rollouts", {
    method: "get",
    query: {
      kind: filter.kind || undefined,
      region: filter.region || undefined,
      store_id: filter.store_id || undefined,
    },
    signal,
    parse: (data: unknown) => parseZodResponse(reimbursementMasterRolloutListSchema, data),
  });
}

/** 店舗への適用完了を記録する。 */
export function markStoreMasterApplicationApplied(
  rolloutId: string,
  applicationId: string,
  input: MarkStoreMasterApplicationAppliedInput = {},
): Promise<StoreMasterApplication> {
  return authApiRequest(
    "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/applied",
    {
      method: "post",
      params: { rollout_id: rolloutId, application_id: applicationId },
      body: input,
      parse: parseApplication,
    },
  );
}

/** 店舗への配信失敗と理由を記録する。 */
export function markStoreMasterApplicationFailed(
  rolloutId: string,
  applicationId: string,
  input: MarkStoreMasterApplicationFailedInput,
): Promise<StoreMasterApplication> {
  return authApiRequest(
    "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/failed",
    {
      method: "post",
      params: { rollout_id: rolloutId, application_id: applicationId },
      body: input,
      parse: parseApplication,
    },
  );
}

/** 配信失敗の店舗だけを再配信する。 */
export function retryStoreMasterApplication(
  rolloutId: string,
  applicationId: string,
  input: RetryStoreMasterApplicationInput = {},
): Promise<StoreMasterApplication> {
  return authApiRequest(
    "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/retry",
    {
      method: "post",
      params: { rollout_id: rolloutId, application_id: applicationId },
      body: input,
      parse: parseApplication,
    },
  );
}

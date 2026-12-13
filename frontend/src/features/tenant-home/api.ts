import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { ApiJsonResponse } from "@/shared/lib/api/apiClient";
import {
  defineApiSchema,
  defineOpenApiSchema,
  parseZodResponse,
} from "@/shared/lib/api/zodResponse";

export const storeBusinessStatusSchema = z.enum([
  "preparing",
  "preparation_cancelled",
  "open",
  "suspended",
  "closed",
]);

const tenantOperationSchema = z.enum([
  "medication_history_read",
  "medication_history_write",
  "medication_history_confirm",
  "store_settings_manage",
  "personal_settings_manage",
]);

export const accessibleStoreSchema = z.object({
  id: z.string(),
  name: z.string(),
  business_status: storeBusinessStatusSchema,
  closed_store_view_enabled: z.boolean(),
  access_mode: z.enum(["full", "read_only"]),
  is_store_admin: z.boolean(),
  permissions: z.array(tenantOperationSchema),
  brand_name: z.string().nullish(),
  pharmacy_name: z.string().optional(),
});

export const tenantStoresLandingSchema = defineOpenApiSchema<"TenantStoresLandingView">()(
  z.object({
    admin_tier: z.enum(["corporation_admin", "corporation_viewer", "store_admin", "store_user"]),
    is_corporation_admin: z.boolean(),
    is_corporation_viewer: z.boolean().optional(),
    stores: z.array(accessibleStoreSchema),
    recommended_route: z.string(),
    empty_state_kind: z.enum(["none", "corporation_admin_empty", "store_user_no_stores"]),
  }),
);

export const tenantStoreDetailSchema = defineOpenApiSchema<"TenantStoreDetailView">()(
  z.object({
    id: z.string(),
    name: z.string(),
    business_status: storeBusinessStatusSchema,
    closed_store_view_enabled: z.boolean(),
    access_mode: z.enum(["full", "read_only"]),
    can_edit: z.boolean(),
    is_corporation_admin: z.boolean(),
    is_corporation_viewer: z.boolean().optional(),
    is_store_admin: z.boolean(),
    permissions: z.array(tenantOperationSchema),
    brand_name: z.string().nullish(),
    pharmacy_name: z.string().optional(),
  }),
);

export const tenantCorporationSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/corporation", "get">
>()(
  z.object({
    id: z.string(),
    corporation_key: z.string(),
    category: z.enum(["corporation", "individual"]),
    name: z.string(),
    corporate_number: z.string().nullable(),
    address: z.string(),
    status: z.enum(["active", "dissolved", "merged_out"]),
    created_at: z.string(),
    updated_at: z.string(),
    valid_from: z.string().nullable().optional(),
    valid_to: z.string().nullable().optional(),
    usage_status: z.enum(["not_started", "active", "suspended"]).optional(),
    representative_name: z.string(),
  }),
);

export const tenantCorporateRelationSchema =
  defineOpenApiSchema<"TenantCorporateRelationResponse">()(
    z.object({
      id: z.string(),
      source_corporation_id: z.string(),
      source_corporation_name: z.string(),
      target_corporation_id: z.string(),
      target_corporation_name: z.string(),
      relation_type: z.enum(["parent_child", "affiliate", "fc_vc"]),
      valid_from: z.string(),
      valid_to: z.string().nullable(),
      evidence: z.string(),
      recorded_at: z.string(),
    }),
  );

export const tenantCorporateRelationListSchema =
  defineOpenApiSchema<"TenantCorporateRelationListResponse">()(
    z.object({
      items: z.array(tenantCorporateRelationSchema),
      total: z.number().int(),
    }),
  );

export type StoreBusinessStatus = z.infer<typeof storeBusinessStatusSchema>;
export type AccessibleStore = z.infer<typeof accessibleStoreSchema>;
export type TenantStoresLanding = z.infer<typeof tenantStoresLandingSchema>;
export type TenantStoreDetail = z.infer<typeof tenantStoreDetailSchema>;
export type TenantCorporation = z.infer<typeof tenantCorporationSchema>;
export type TenantCorporateRelation = z.infer<typeof tenantCorporateRelationSchema>;
export type TenantCorporateRelationList = z.infer<typeof tenantCorporateRelationListSchema>;

export const STORE_STATUS_LABELS: Record<StoreBusinessStatus, string> = {
  open: "営業中",
  preparing: "開設準備",
  suspended: "休止中",
  closed: "閉店",
  preparation_cancelled: "準備中止",
};

export const STORE_OPERATION_LABELS: Record<string, string> = {
  medication_history_read: "薬歴閲覧",
  medication_history_write: "薬歴記載",
  medication_history_confirm: "薬歴確定",
  store_settings_manage: "店舗設定変更",
};

export function fetchTenantStoresLanding(signal?: AbortSignal): Promise<TenantStoresLanding> {
  return authApiRequest("/api/tenant/stores", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(tenantStoresLandingSchema, data),
  });
}

export function fetchTenantStoreDetail(
  storeId: string,
  signal?: AbortSignal,
): Promise<TenantStoreDetail> {
  return authApiRequest("/api/tenant/stores/{store_id}", {
    method: "get",
    params: { store_id: storeId },
    signal,
    parse: (data) => parseZodResponse(tenantStoreDetailSchema, data),
  });
}

export async function saveTenantStoreVisit(storeId: string): Promise<void> {
  await authApiRequest("/api/tenant/stores/{store_id}/last-visit", {
    method: "put",
    params: { store_id: storeId },
  });
}

export function fetchTenantCorporation(signal?: AbortSignal): Promise<TenantCorporation> {
  return authApiRequest("/api/tenant/corporation", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(tenantCorporationSchema, data),
  });
}

export function fetchTenantCorporationRelations(
  signal?: AbortSignal,
): Promise<TenantCorporateRelationList> {
  return authApiRequest("/api/tenant/corporation/relations", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(tenantCorporateRelationListSchema, data),
  });
}

const auditOperationTypeSchema = z.enum([
  "login",
  "logout",
  "read",
  "search",
  "create",
  "update",
  "confirm",
  "export",
  "permission_change",
  "maintenance",
]);

const auditOutcomeSchema = z.enum(["success", "denied", "failure"]);

const auditAnomalyTypeSchema = z.enum([
  "off_hours_access",
  "inactive_account_access",
  "unconfirmed_proxy_draft",
  "bulk_patient_read",
  "repeated_denied_access",
]);

const comprehensiveAuditLogSchema: z.ZodType<
  ApiJsonResponse<"/api/tenant/access/comprehensive-audit-logs", "get">[number]
> = z.object({
  id: z.string(),
  actor_user_id: z.string(),
  actor_display_name: z.string().nullable(),
  on_behalf_of_user_id: z.string().nullable(),
  on_behalf_of_display_name: z.string().nullable(),
  operation_type: auditOperationTypeSchema,
  resource_type: z.string(),
  resource_id: z.string().nullable(),
  store_id: z.string().nullable(),
  store_name: z.string().nullable(),
  patient_id: z.string().nullable(),
  outcome: auditOutcomeSchema,
  before_summary: z.record(z.string(), z.unknown()).nullable(),
  after_summary: z.record(z.string(), z.unknown()).nullable(),
  anomaly_flags: z.array(auditAnomalyTypeSchema),
  occurred_at: z.string(),
});

const suspiciousAccessItemSchema: z.ZodType<
  ApiJsonResponse<"/api/tenant/access/suspicious-access", "get">["items"][number]
> = z.object({
  anomaly_type: auditAnomalyTypeSchema,
  severity: z.enum(["high", "medium"]),
  actor_user_id: z.string(),
  actor_display_name: z.string().nullable(),
  on_behalf_of_user_id: z.string().nullable(),
  on_behalf_of_display_name: z.string().nullable(),
  store_id: z.string().nullable(),
  store_name: z.string().nullable(),
  resource_id: z.string().nullable(),
  detail: z.string(),
  occurred_at: z.string(),
});

const auditReviewRecordSchema: z.ZodType<
  ApiJsonResponse<"/api/tenant/access/audit-reviews", "post">
> = z.object({
  id: z.string(),
  reviewer_user_id: z.string(),
  reviewer_display_name: z.string().nullable(),
  period_from: z.string(),
  period_to: z.string(),
  summary_note: z.string(),
  reviewed_at: z.string(),
});

const suspiciousAccessReportSchema: z.ZodType<
  ApiJsonResponse<"/api/tenant/access/suspicious-access", "get">
> = z.object({
  summary: z.object({
    total_count: z.number().int(),
    off_hours_count: z.number().int(),
    inactive_account_count: z.number().int(),
    unconfirmed_proxy_draft_count: z.number().int(),
    bulk_patient_read_count: z.number().int(),
    repeated_denied_count: z.number().int(),
  }),
  items: z.array(suspiciousAccessItemSchema),
  reviews: z.array(auditReviewRecordSchema),
  can_record_review: z.boolean(),
});

export type AuditOperationType = z.infer<typeof auditOperationTypeSchema>;
export type AuditAnomalyType = z.infer<typeof auditAnomalyTypeSchema>;
export type ComprehensiveAuditLog = z.infer<typeof comprehensiveAuditLogSchema>;
export type SuspiciousAccessReport = z.infer<typeof suspiciousAccessReportSchema>;
export type AuditReviewRecord = z.infer<typeof auditReviewRecordSchema>;

export interface ComprehensiveAuditLogFilter {
  operation_type?: AuditOperationType;
  proxy_only?: boolean;
  only_anomalies?: boolean;
  limit?: number;
}

export function fetchComprehensiveAuditLogs(
  filter: ComprehensiveAuditLogFilter = {},
  signal?: AbortSignal,
): Promise<ComprehensiveAuditLog[]> {
  return authApiRequest("/api/tenant/access/comprehensive-audit-logs", {
    method: "get",
    query: {
      ...(filter.operation_type ? { operation_type: filter.operation_type } : {}),
      ...(filter.proxy_only ? { proxy_only: true } : {}),
      ...(filter.only_anomalies ? { only_anomalies: true } : {}),
      limit: filter.limit ?? 100,
    },
    signal,
    parse: (data) => parseZodResponse(z.array(comprehensiveAuditLogSchema), data),
  });
}

export function fetchSuspiciousAccessReport(signal?: AbortSignal): Promise<SuspiciousAccessReport> {
  return authApiRequest("/api/tenant/access/suspicious-access", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(suspiciousAccessReportSchema, data),
  });
}

export function createAuditReview(input: {
  period_from: string;
  period_to: string;
  summary_note: string;
}): Promise<AuditReviewRecord> {
  return authApiRequest("/api/tenant/access/audit-reviews", {
    method: "post",
    body: input,
    parse: (data) => parseZodResponse(auditReviewRecordSchema, data),
  });
}

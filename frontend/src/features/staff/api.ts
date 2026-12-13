import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { ApiJsonResponse } from "@/shared/lib/api/apiClient";
import type { components } from "@/shared/lib/api/schema";
import { defineApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";

const staffSchema = defineApiSchema<ApiJsonResponse<"/api/tenant/staff", "post">>()(
  z.object({
    id: z.string(),
    user_id: z.string(),
    family_name: z.string(),
    given_name: z.string(),
    contact: z.string().nullable(),
    active: z.boolean(),
    valid_until: z.string().nullable().optional(),
  }),
);
const staffListSchema = z.array(staffSchema);

export const jobTitleDefaultOperationSchema = z.enum([
  "medication_history_read",
  "medication_history_write",
  "medication_history_confirm",
  "personal_settings_manage",
]);
export type JobTitleDefaultOperation = z.infer<typeof jobTitleDefaultOperationSchema>;

export const tenantOperationSchema = z.enum([
  "medication_history_read",
  "medication_history_write",
  "medication_history_confirm",
  "store_settings_manage",
  "personal_settings_manage",
]);
export type TenantOperation = z.infer<typeof tenantOperationSchema>;

const jobTitleSchema = defineApiSchema<ApiJsonResponse<"/api/tenant/access/job-titles", "post">>()(
  z.object({
    id: z.string(),
    name: z.string(),
    system_key: z.enum(["pharmacist", "clerk", "dietitian", "dispensing_assistant"]).nullable(),
    default_operations: z.array(jobTitleDefaultOperationSchema),
    created_at: z.string(),
    updated_at: z.string(),
  }),
);
export type JobTitle = z.infer<typeof jobTitleSchema>;

const applyJobTitleDefaultsResultSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/access/job-titles/{job_title_id}/apply-defaults", "post">
>()(
  z.object({
    job_title_id: z.string(),
    updated_user_ids: z.array(z.string()),
    granted_count: z.number().int(),
    revoked_count: z.number().int(),
  }),
);

const directPermissionSchema = z.object({
  id: z.string(),
  operation: tenantOperationSchema,
  target_scope: z.enum(["corporation", "store", "self"]),
  store_id: z.string().nullable(),
  store_name: z.string().nullable(),
  conditions: z.record(z.string(), z.union([z.boolean(), z.string()])),
  valid_from: z.string().nullable().optional(),
  valid_to: z.string().nullable().optional(),
  granted_by: z.string(),
  granted_at: z.string(),
});

const managedStoreSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
});

const affiliatedStoreSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  editable: z.boolean(),
  assignment_categories: z.array(z.string()).optional(),
});

const tenantAccountAccessSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/access/accounts/{user_id}/corporation-role", "put">
>()(
  z.object({
    user_id: z.string(),
    staff_id: z.string().nullable(),
    login_id: z.string().nullable(),
    family_name: z.string().nullable(),
    given_name: z.string().nullable(),
    active: z.boolean(),
    admin_tier: z.enum(["corporation_admin", "corporation_viewer", "store_admin", "store_user"]),
    is_corporation_admin: z.boolean(),
    is_corporation_viewer: z.boolean().optional(),
    managed_store_ids: z.array(z.string()),
    managed_stores: z.array(managedStoreSummarySchema),
    job_title_id: z.string().nullable(),
    job_title_name: z.string().nullable(),
    permissions: z.array(directPermissionSchema),
    affiliated_stores: z.array(affiliatedStoreSummarySchema).optional(),
  }),
);
export type TenantAccountAccess = z.infer<typeof tenantAccountAccessSchema>;

const permissionAuditLogSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/access/audit-logs", "get">[number]
>()(
  z.object({
    id: z.string(),
    actor_user_id: z.string(),
    target_user_id: z.string(),
    action: z.enum(["grant", "revoke"]),
    permission: z.enum([
      "medication_history_read",
      "medication_history_write",
      "medication_history_confirm",
      "store_settings_manage",
      "personal_settings_manage",
      "corporation_admin",
      "corporation_viewer",
      "store_admin",
    ]),
    target_scope: z.enum(["corporation", "store", "self"]),
    store_id: z.string().nullable(),
    conditions: z.record(z.string(), z.union([z.boolean(), z.string()])),
    reason: z.string().nullable(),
    occurred_at: z.string(),
  }),
);
export type PermissionAuditLog = z.infer<typeof permissionAuditLogSchema>;

export type Staff = z.infer<typeof staffSchema>;
export type StaffProfile = components["schemas"]["StaffProfileRequest"];
export type StaffRegistration = components["schemas"]["StaffRegistrationRequest"];
export type DirectPermissionInput = components["schemas"]["DirectPermissionRequest"];
export type AppointmentStoreOption = { id: string; name: string };

export function fetchStaff(signal: AbortSignal) {
  return authApiRequest("/api/tenant/staff", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(staffListSchema, data),
  });
}

export function registerStaff(body: StaffRegistration) {
  return authApiRequest("/api/tenant/staff", {
    method: "post",
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function updateStaff(staffId: string, body: StaffProfile) {
  return authApiRequest("/api/tenant/staff/{staff_id}", {
    method: "patch",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function deactivateStaff(staffId: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/deactivate", {
    method: "post",
    params: { staff_id: staffId },
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function resetStaffPassword(staffId: string, password: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/reset-password", {
    method: "post",
    params: { staff_id: staffId },
    body: { password },
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function setCorporationRole(
  userId: string,
  role: "corporation_admin" | "corporation_viewer" | "none",
) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}/corporation-role", {
    method: "put",
    params: { user_id: userId },
    body: { role },
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function issueInitialTenantAdmin(
  corporationId: string,
  body: components["schemas"]["InitialTenantAdminRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/initial-admin", {
    method: "post",
    params: { corporation_id: corporationId },
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function registerVendorStaff(
  corporationId: string,
  body: components["schemas"]["VendorStaffRegistrationRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/staff", {
    method: "post",
    params: { corporation_id: corporationId },
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function fetchVendorStaff(corporationId: string, signal: AbortSignal) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/staff", {
    method: "get",
    params: { corporation_id: corporationId },
    signal,
    parse: (data) => parseZodResponse(staffListSchema, data),
  });
}

const assignmentSchema = z.object({
  id: z.string(),
  store_id: z.string(),
  category: z.string(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
});

const assignmentPath = "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments";
export type VendorAssignmentRequest = components["schemas"]["StaffAssignmentRequest"];

export function fetchVendorAssignments(
  corporationId: string,
  staffId: string,
  asOf: string,
  signal: AbortSignal,
) {
  return authApiRequest(assignmentPath, {
    method: "get",
    params: { corporation_id: corporationId, staff_id: staffId },
    query: { as_of: asOf },
    signal,
    parse: (data) => parseZodResponse(z.array(assignmentSchema), data),
  });
}

export function registerVendorAssignment(
  corporationId: string,
  staffId: string,
  body: VendorAssignmentRequest,
) {
  return authApiRequest(assignmentPath, {
    method: "post",
    params: { corporation_id: corporationId, staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(assignmentSchema, data),
  });
}

const appointmentStoreSchema = z.object({ id: z.string(), name: z.string() });
const appointmentWarningCodeSchema = z.enum([
  "pharmacy_experience",
  "weekly_hours",
  "continuous_tenure",
]);
const appointmentSchema = z.object({
  id: z.string(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
  data: z.object({
    store_id: z.string(),
    valid_from: z.string(),
    valid_to: z.string().nullable(),
    tenure_from: z.string(),
    tenure_to: z.string().nullable(),
    weekly_hours: z.string(),
    declaration: z.enum(["unreported", "declared", "confirmed"]).nullable(),
    grant_store_admin: z.boolean().optional(),
  }),
  requirement_warnings: z.array(appointmentWarningCodeSchema).optional(),
  requirement_warning_messages: z.array(z.string()).optional(),
  store_admin_granted: z.boolean().optional(),
});

const statutoryPostAssignmentSchema = z.object({
  id: z.string(),
  post_type: z.enum(["security_officer"]),
  scope_type: z.enum(["corporation", "store"]),
  store_id: z.string().nullable(),
  staff_id: z.string(),
  user_id: z.string(),
  family_name: z.string().nullable(),
  given_name: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  appointed_by: z.string(),
  appointed_at: z.string(),
  ended_by: z.string().nullable(),
  ended_at: z.string().nullable(),
  active: z.boolean(),
});
export type StatutoryPostAssignment = z.infer<typeof statutoryPostAssignmentSchema>;

export type StaffAppointmentRequest = components["schemas"]["StaffAppointmentRequest"];

export function fetchAppointmentStores(signal: AbortSignal) {
  return authApiRequest("/api/tenant/staff/appointment-stores", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(z.array(appointmentStoreSchema), data),
  });
}

export function registerAppointment(staffId: string, body: StaffAppointmentRequest) {
  return authApiRequest("/api/tenant/staff/{staff_id}/appointments", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(appointmentSchema, data),
  });
}

/** 既存の管理薬剤師就任を訂正・終了・他法人兼務申告確認する。 */
export function correctAppointment(
  staffId: string,
  appointmentId: string,
  body: StaffAppointmentRequest,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/appointments/{appointment_id}", {
    method: "put",
    params: { staff_id: staffId, appointment_id: appointmentId },
    body,
    parse: (data) => parseZodResponse(appointmentSchema, data),
  });
}

const managingPharmacistAssessmentSchema = z.object({
  as_of: z.string(),
  store_id: z.string(),
  status: z.enum(["not_applicable", "compliant", "non_compliant"]),
  missing: z.array(
    z.enum(["appointment", "pharmacy_experience", "weekly_hours", "continuous_tenure"]),
  ),
});
export type ManagingPharmacistAssessment = z.infer<typeof managingPharmacistAssessmentSchema>;

/** 施設基準の届出状態と指定時点の就任・資格から管理薬剤師要件を評価する。 */
export function fetchAppointmentAssessment(
  staffId: string,
  query: {
    store_id: string;
    as_of: string;
    notification_status: "notified" | "not_notified";
    recorded_as_of?: string;
  },
  signal?: AbortSignal,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/appointments/assessment", {
    method: "get",
    params: { staff_id: staffId },
    query,
    signal,
    parse: (data) => parseZodResponse(managingPharmacistAssessmentSchema, data),
  });
}

export function fetchSecurityOfficer(signal: AbortSignal) {
  return authApiRequest("/api/tenant/statutory-posts/security-officer", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(statutoryPostAssignmentSchema.nullable(), data),
  });
}

export function assignStatutoryPost(
  postType: "security_officer",
  body: components["schemas"]["AssignStatutoryPostRequest"],
) {
  return authApiRequest("/api/tenant/statutory-posts/{post_type}", {
    method: "put",
    params: { post_type: postType },
    body,
    parse: (data) => parseZodResponse(statutoryPostAssignmentSchema, data),
  });
}

export function clearStatutoryPost(postType: "security_officer", storeId?: string) {
  return authApiRequest("/api/tenant/statutory-posts/{post_type}", {
    method: "delete",
    params: { post_type: postType },
    query: storeId ? { store_id: storeId } : undefined,
  });
}

export function fetchMyAccess(signal: AbortSignal) {
  return authApiRequest("/api/tenant/access/me", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function fetchJobTitles(signal: AbortSignal) {
  return authApiRequest("/api/tenant/access/job-titles", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(z.array(jobTitleSchema), data),
  });
}

export function createJobTitle(body: components["schemas"]["CreateJobTitleRequest"]) {
  return authApiRequest("/api/tenant/access/job-titles", {
    method: "post",
    body,
    parse: (data) => parseZodResponse(jobTitleSchema, data),
  });
}

export function updateJobTitle(
  jobTitleId: string,
  body: components["schemas"]["UpdateJobTitleRequest"],
) {
  return authApiRequest("/api/tenant/access/job-titles/{job_title_id}", {
    method: "patch",
    params: { job_title_id: jobTitleId },
    body,
    parse: (data) => parseZodResponse(jobTitleSchema, data),
  });
}

export function applyJobTitleDefaults(
  jobTitleId: string,
  body: components["schemas"]["ApplyJobTitleDefaultsRequest"],
) {
  return authApiRequest("/api/tenant/access/job-titles/{job_title_id}/apply-defaults", {
    method: "post",
    params: { job_title_id: jobTitleId },
    body,
    parse: (data) => parseZodResponse(applyJobTitleDefaultsResultSchema, data),
  });
}

export function fetchAccountsAccess(signal: AbortSignal) {
  return authApiRequest("/api/tenant/access/accounts", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(z.array(tenantAccountAccessSchema), data),
  });
}

export function setAccountJobTitle(userId: string, jobTitleId: string | null) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}/job-title", {
    method: "put",
    params: { user_id: userId },
    body: { job_title_id: jobTitleId },
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function grantStoreAdmin(userId: string, storeId: string) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}/store-admins/{store_id}", {
    method: "put",
    params: { user_id: userId, store_id: storeId },
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function revokeStoreAdmin(userId: string, storeId: string) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}/store-admins/{store_id}", {
    method: "delete",
    params: { user_id: userId, store_id: storeId },
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function syncAccountPermissions(
  userId: string,
  body: components["schemas"]["SyncAccountPermissionsRequest"],
) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}/permissions/sync", {
    method: "post",
    params: { user_id: userId },
    body,
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

export function fetchAccountAccess(userId: string, signal: AbortSignal) {
  return authApiRequest("/api/tenant/access/accounts/{user_id}", {
    method: "get",
    params: { user_id: userId },
    signal,
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

const vendorTenantUserSummarySchema = defineApiSchema<
  ApiJsonResponse<"/api/vendor/tenant-users", "get">[number]
>()(
  z.object({
    staff_id: z.string(),
    user_id: z.string(),
    corporation_id: z.string(),
    corporation_name: z.string(),
    corporation_key: z.string(),
    login_id: z.string().nullable(),
    email: z.string().nullable(),
    family_name: z.string(),
    given_name: z.string(),
    active: z.boolean(),
    valid_until: z.string().nullable(),
    store_ids: z.array(z.string()),
  }),
);

export function fetchVendorTenantUsers(
  params: { corporation_id: string; q?: string; store_id?: string },
  signal?: AbortSignal,
) {
  return authApiRequest("/api/vendor/tenant-users", {
    method: "get",
    query: {
      corporation_id: params.corporation_id,
      q: params.q || undefined,
      store_id: params.store_id || undefined,
    },
    signal,
    parse: (data) => parseZodResponse(z.array(vendorTenantUserSummarySchema), data),
  });
}

export function fetchPermissionAuditLogs(signal: AbortSignal) {
  return authApiRequest("/api/tenant/access/audit-logs", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(z.array(permissionAuditLogSchema), data),
  });
}

const qualificationSchema = z.object({
  id: z.string(),
  kind: z.string(),
  identifier: z.string(),
  experience_years: z.string(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type Qualification = z.infer<typeof qualificationSchema>;

/** 職員の資格一覧を取得する。 */
export function fetchStaffQualifications(
  staffId: string,
  asOf: string,
  signal?: AbortSignal,
  recordedAsOf?: string,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/qualifications", {
    method: "get",
    params: { staff_id: staffId },
    query: { as_of: asOf, ...(recordedAsOf ? { recorded_as_of: recordedAsOf } : {}) },
    signal,
    parse: (data) => parseZodResponse(z.array(qualificationSchema), data),
  });
}

/** 職員の資格を登録する。 */
export function registerStaffQualification(
  staffId: string,
  body: components["schemas"]["QualificationRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/qualifications", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(qualificationSchema, data),
  });
}

/** 職員の資格情報を訂正する。 */
export function correctStaffQualification(
  staffId: string,
  qualificationId: string,
  body: components["schemas"]["QualificationRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/qualifications/{qualification_id}", {
    method: "put",
    params: { staff_id: staffId, qualification_id: qualificationId },
    body,
    parse: (data) => parseZodResponse(qualificationSchema, data),
  });
}

/** ベンダーが対象法人の職員資格一覧を取得する。 */
export function fetchVendorStaffQualifications(
  corporationId: string,
  staffId: string,
  asOf: string,
  signal?: AbortSignal,
  recordedAsOf?: string,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      query: { as_of: asOf, ...(recordedAsOf ? { recorded_as_of: recordedAsOf } : {}) },
      signal,
      parse: (data) => parseZodResponse(z.array(qualificationSchema), data),
    },
  );
}

/** ベンダーが対象法人の職員資格を登録する。 */
export function registerVendorStaffQualification(
  corporationId: string,
  staffId: string,
  body: components["schemas"]["QualificationRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications",
    {
      method: "post",
      params: { corporation_id: corporationId, staff_id: staffId },
      body,
      parse: (data) => parseZodResponse(qualificationSchema, data),
    },
  );
}

/** ベンダーが対象法人の職員資格を訂正する。 */
export function correctVendorStaffQualification(
  corporationId: string,
  staffId: string,
  qualificationId: string,
  body: components["schemas"]["QualificationRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications/{qualification_id}",
    {
      method: "put",
      params: {
        corporation_id: corporationId,
        staff_id: staffId,
        qualification_id: qualificationId,
      },
      body,
      parse: (data) => parseZodResponse(qualificationSchema, data),
    },
  );
}

/** ベンダーが対象法人の職種一覧を取得する。 */
export function fetchVendorJobTitles(corporationId: string, signal?: AbortSignal) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/access/job-titles", {
    method: "get",
    params: { corporation_id: corporationId },
    signal,
    parse: (data) => parseZodResponse(z.array(jobTitleSchema), data),
  });
}

/** ベンダーが対象法人の職種を作成する。 */
export function createVendorJobTitle(
  corporationId: string,
  body: components["schemas"]["CreateJobTitleRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/access/job-titles", {
    method: "post",
    params: { corporation_id: corporationId },
    body,
    parse: (data) => parseZodResponse(jobTitleSchema, data),
  });
}

/** ベンダーが対象法人の職種を更新する。 */
export function updateVendorJobTitle(
  corporationId: string,
  jobTitleId: string,
  body: components["schemas"]["UpdateJobTitleRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/access/job-titles/{job_title_id}",
    {
      method: "patch",
      params: { corporation_id: corporationId, job_title_id: jobTitleId },
      body,
      parse: (data) => parseZodResponse(jobTitleSchema, data),
    },
  );
}

/** ベンダーが対象法人の職種既定権限を既存アカウントへ反映する。 */
export function applyVendorJobTitleDefaults(
  corporationId: string,
  jobTitleId: string,
  body: components["schemas"]["ApplyJobTitleDefaultsRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/access/job-titles/{job_title_id}/apply-defaults",
    {
      method: "post",
      params: { corporation_id: corporationId, job_title_id: jobTitleId },
      body,
      parse: (data) => parseZodResponse(applyJobTitleDefaultsResultSchema, data),
    },
  );
}

/** ベンダーが対象法人アカウントのアクセス情報を取得する。 */
export function fetchVendorAccountAccess(
  corporationId: string,
  userId: string,
  signal?: AbortSignal,
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/access/accounts/{user_id}", {
    method: "get",
    params: { corporation_id: corporationId, user_id: userId },
    signal,
    parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
  });
}

/** ベンダーが対象法人アカウントの職種紐付けを更新する。 */
export function setVendorAccountJobTitle(
  corporationId: string,
  userId: string,
  jobTitleId: string | null,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/access/accounts/{user_id}/job-title",
    {
      method: "put",
      params: { corporation_id: corporationId, user_id: userId },
      body: { job_title_id: jobTitleId },
      parse: (data) => parseZodResponse(tenantAccountAccessSchema, data),
    },
  );
}

/** ベンダーが対象法人の情報セキュリティ責任者を取得する。 */
export function fetchVendorSecurityOfficer(corporationId: string, signal?: AbortSignal) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/statutory-posts/security-officer",
    {
      method: "get",
      params: { corporation_id: corporationId },
      signal,
      parse: (data) => parseZodResponse(statutoryPostAssignmentSchema.nullable(), data),
    },
  );
}

/** ベンダーが対象法人の法定・責任者ポストを任命する。 */
export function assignVendorStatutoryPost(
  corporationId: string,
  postType: "security_officer",
  body: components["schemas"]["AssignStatutoryPostRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/statutory-posts/{post_type}", {
    method: "put",
    params: { corporation_id: corporationId, post_type: postType },
    body,
    parse: (data) => parseZodResponse(statutoryPostAssignmentSchema, data),
  });
}

/** ベンダーが対象法人の法定・責任者ポストを解除する。 */
export function clearVendorStatutoryPost(
  corporationId: string,
  postType: "security_officer",
  storeId?: string,
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/statutory-posts/{post_type}", {
    method: "delete",
    params: { corporation_id: corporationId, post_type: postType },
    query: storeId ? { store_id: storeId } : undefined,
  });
}

export type StaffAppointment = z.infer<typeof appointmentSchema>;

/** 職員の管理薬剤師任命履歴を取得する。 */
export function fetchStaffAppointments(
  staffId: string,
  asOf: string,
  signal?: AbortSignal,
  recordedAsOf?: string,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/appointments", {
    method: "get",
    params: { staff_id: staffId },
    query: { as_of: asOf, ...(recordedAsOf ? { recorded_as_of: recordedAsOf } : {}) },
    signal,
    parse: (data) => parseZodResponse(z.array(appointmentSchema), data),
  });
}

const staffRelationSchema = z.object({
  id: z.string(),
  category: z.string(),
  store_id: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type StaffRelation = z.infer<typeof staffRelationSchema>;

export type StaffContractRelationInput = {
  kind: "contract";
  category: string;
  valid_from: string;
  valid_to?: string | null;
};

export type StaffAssignmentRelationInput = {
  kind: "assignment";
  store_id: string;
  category: "regular" | "support" | "intern" | "other";
  valid_from: string;
  valid_to?: string | null;
};

export type StaffRelationWriteInput = StaffContractRelationInput | StaffAssignmentRelationInput;

/** 職員の所属・応援関係一覧を取得する。 */
export function fetchStaffRelations(
  staffId: string,
  asOf: string,
  signal?: AbortSignal,
  recordedAsOf?: string,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations", {
    method: "get",
    params: { staff_id: staffId },
    query: { as_of: asOf, ...(recordedAsOf ? { recorded_as_of: recordedAsOf } : {}) },
    signal,
    parse: (data) => parseZodResponse(z.array(staffRelationSchema), data),
  });
}

/** 職員の所属契約・店舗配属を登録する。 */
export function registerStaffRelation(staffId: string, body: StaffRelationWriteInput) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(staffRelationSchema, data),
  });
}

/** 既存の所属契約・店舗配属を訂正する。 */
export function correctStaffRelation(
  staffId: string,
  relationId: string,
  body: StaffRelationWriteInput,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/{relation_id}", {
    method: "put",
    params: { staff_id: staffId, relation_id: relationId },
    body,
    parse: (data) => parseZodResponse(staffRelationSchema, data),
  });
}

/** 既存の所属契約・店舗配属を終了する。 */
export function endStaffRelation(staffId: string, relationId: string, endDate: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/{relation_id}/end", {
    method: "post",
    params: { staff_id: staffId, relation_id: relationId },
    body: { end_date: endDate },
    parse: (data) => parseZodResponse(staffRelationSchema, data),
  });
}

/** 旧期間を閉じて新しい所属契約・店舗配属へ切り替える。 */
export function changeStaffRelation(
  staffId: string,
  relationId: string,
  body: StaffRelationWriteInput,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/{relation_id}/change", {
    method: "post",
    params: { staff_id: staffId, relation_id: relationId },
    body,
    parse: (data) => parseZodResponse(staffRelationSchema, data),
  });
}

const staffRelationHistorySchema = z.object({
  id: z.string(),
  category: z.string(),
  store_id: z.string().nullable(),
  store_name: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  effective_valid_to: z.string().nullable(),
  cancelled: z.boolean(),
  revision_count: z.number().int(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type StaffRelationHistory = z.infer<typeof staffRelationHistorySchema>;

/** 全期間の所属・配属履歴を店舗名・取消状態・改訂数付きで取得する。 */
export function fetchStaffRelationHistory(
  staffId: string,
  query: {
    kind?: "assignment" | "contract";
    includeCancelled?: boolean;
    recordedAsOf?: string;
  },
  signal?: AbortSignal,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/history", {
    method: "get",
    params: { staff_id: staffId },
    query: {
      ...(query.kind ? { kind: query.kind } : {}),
      ...(query.includeCancelled !== undefined
        ? { include_cancelled: query.includeCancelled }
        : {}),
      ...(query.recordedAsOf ? { recorded_as_of: query.recordedAsOf } : {}),
    },
    signal,
    parse: (data) => parseZodResponse(z.array(staffRelationHistorySchema), data),
  });
}

const staffRelationRevisionSchema = z.object({
  id: z.string(),
  category: z.string(),
  store_id: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
  cancelled: z.boolean().optional(),
});
/** 対象配属の各改訂を記録日時・記録者とともに取得する。 */
export function fetchStaffRelationRevisions(
  staffId: string,
  relationId: string,
  signal?: AbortSignal,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/{relation_id}/revisions", {
    method: "get",
    params: { staff_id: staffId, relation_id: relationId },
    signal,
    parse: (data) => parseZodResponse(z.array(staffRelationRevisionSchema), data),
  });
}

/** 誤登録として対象配属だけを取り消す。 */
export function cancelStaffRelation(staffId: string, relationId: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/relations/{relation_id}/cancel", {
    method: "post",
    params: { staff_id: staffId, relation_id: relationId },
    parse: (data) => parseZodResponse(staffRelationRevisionSchema, data),
  });
}

const staffAppointmentHistorySchema = z.object({
  id: z.string(),
  store_id: z.string(),
  store_name: z.string().nullable(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type StaffAppointmentHistory = z.infer<typeof staffAppointmentHistorySchema>;

/** 管理薬剤師就任の全期間履歴を店舗名付きで取得する（読み取り専用）。 */
export function fetchStaffAppointmentHistory(staffId: string, signal?: AbortSignal) {
  return authApiRequest("/api/tenant/staff/{staff_id}/appointments/history", {
    method: "get",
    params: { staff_id: staffId },
    signal,
    parse: (data) => parseZodResponse(z.array(staffAppointmentHistorySchema), data),
  });
}

/** 法人を指定してベンダーが店舗配属の全期間履歴を取得する。 */
export function fetchVendorAssignmentHistory(
  corporationId: string,
  staffId: string,
  signal: AbortSignal,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/history",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      query: { kind: "assignment", include_cancelled: true },
      signal,
      parse: (data) => parseZodResponse(z.array(staffRelationHistorySchema), data),
    },
  );
}

/** ベンダーが指定法人の管理薬剤師就任履歴を取得する。 */
export function fetchVendorStaffAppointmentHistory(
  corporationId: string,
  staffId: string,
  signal: AbortSignal,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/appointments/history",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      signal,
      parse: (data) => parseZodResponse(z.array(staffAppointmentHistorySchema), data),
    },
  );
}

/** 共通の配属履歴フォームから、対象法人・スタッフの API を使う。 */
export function vendorAssignmentHistoryActions(corporationId: string, staffId: string) {
  const scope = { corporation_id: corporationId, staff_id: staffId };
  const relationPath =
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}";
  const parseRevision = (data: unknown) => parseZodResponse(staffRelationRevisionSchema, data);
  return {
    register: (body: VendorAssignmentRequest) =>
      registerVendorAssignment(corporationId, staffId, body),
    correct: (relationId: string, body: VendorAssignmentRequest) =>
      authApiRequest(relationPath, {
        method: "put",
        params: { ...scope, relation_id: relationId },
        body,
        parse: parseRevision,
      }),
    end: (relationId: string, endDate: string) =>
      authApiRequest(
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/end",
        {
          method: "post",
          params: { ...scope, relation_id: relationId },
          body: { end_date: endDate },
          parse: parseRevision,
        },
      ),
    change: (relationId: string, body: VendorAssignmentRequest) =>
      authApiRequest(
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/change",
        {
          method: "post",
          params: { ...scope, relation_id: relationId },
          body,
          parse: parseRevision,
        },
      ),
    cancel: (relationId: string) =>
      authApiRequest(
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/cancel",
        {
          method: "post",
          params: { ...scope, relation_id: relationId },
          parse: parseRevision,
        },
      ),
    fetchRevisions: (relationId: string) =>
      authApiRequest(
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/revisions",
        {
          method: "get",
          params: { ...scope, relation_id: relationId },
          parse: (data) => parseZodResponse(z.array(staffRelationRevisionSchema), data),
        },
      ),
  };
}

/** ベンダー管理のデフォルト職種・既定権限一覧を取得する。 */
export function fetchVendorDefaultJobTitles(signal: AbortSignal) {
  return authApiRequest("/api/vendor/default-job-titles", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(z.array(jobTitleSchema), data),
  });
}

/** ベンダー管理のデフォルト職種・既定権限を作成する。 */
export function createVendorDefaultJobTitle(body: {
  name: string;
  default_operations: JobTitleDefaultOperation[];
}) {
  return authApiRequest("/api/vendor/default-job-titles", {
    method: "post",
    body,
    parse: (data) => parseZodResponse(jobTitleSchema, data),
  });
}

/** ベンダー管理のデフォルト職種・既定権限を更新する。 */
export function updateVendorDefaultJobTitle(
  defaultJobTitleId: string,
  body: {
    name: string;
    default_operations: JobTitleDefaultOperation[];
  },
) {
  return authApiRequest("/api/vendor/default-job-titles/{default_job_title_id}", {
    method: "patch",
    params: { default_job_title_id: defaultJobTitleId },
    body,
    parse: (data) => parseZodResponse(jobTitleSchema, data),
  });
}

/** ベンダー管理のデフォルト職種・既定権限を削除する。 */
export function deleteVendorDefaultJobTitle(defaultJobTitleId: string) {
  return authApiRequest("/api/vendor/default-job-titles/{default_job_title_id}", {
    method: "delete",
    params: { default_job_title_id: defaultJobTitleId },
  });
}

const workSpanSchema = z.object({
  start: z.string(),
  end: z.string(),
});

const workRecordSchema = z.object({
  id: z.string(),
  data: z.object({
    store_id: z.string(),
    kind: z.enum(["planned", "actual"]),
    span: workSpanSchema,
    breaks: z.array(workSpanSchema),
    confirmed: z.boolean(),
  }),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
  correction_reason: z.string().nullable(),
});
export type WorkRecord = z.infer<typeof workRecordSchema>;

const staffFteContributionSchema = z.object({
  work_id: z.string(),
  staff_id: z.string(),
  staff_name: z.string(),
  qualification_kinds: z.array(z.string()),
  recorded_at: z.string(),
  net_work_seconds: z.string(),
});

const staffFteResultSchema = z.object({
  store_id: z.string(),
  input: z.object({
    purpose: z.string(),
    rule_version: z.string(),
    period: workSpanSchema,
    denominator_hours: z.string(),
    decimal_places: z.number().int(),
    rounding: z.enum(["down", "half_up", "up"]),
    recorded_as_of: z.string().nullable().optional(),
    qualification_kinds: z.array(z.string()).optional(),
  }),
  net_work_seconds: z.string(),
  full_time_equivalents: z.string(),
  contributions: z.array(staffFteContributionSchema),
});
export type StaffFteResult = z.infer<typeof staffFteResultSchema>;

/** 職員の勤務予定・実績一覧を取得する。 */
export function fetchStaffWorkRecords(
  staffId: string,
  signal?: AbortSignal,
  recordedAsOf?: string,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/work-records", {
    method: "get",
    params: { staff_id: staffId },
    query: recordedAsOf ? { recorded_as_of: recordedAsOf } : undefined,
    signal,
    parse: (data) => parseZodResponse(z.array(workRecordSchema), data),
  });
}

/** 職員の勤務予定または実績を登録する。 */
export function registerWorkRecord(
  staffId: string,
  body: components["schemas"]["WorkRecordRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/work-records", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(workRecordSchema, data),
  });
}

/** 職員の勤務予定・実績を訂正する。 */
export function correctWorkRecord(
  staffId: string,
  workId: string,
  body: components["schemas"]["CorrectWorkRecordRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/work-records/{work_id}", {
    method: "put",
    params: { staff_id: staffId, work_id: workId },
    body,
    parse: (data) => parseZodResponse(workRecordSchema, data),
  });
}

/** 未確認の勤務実績を訂正理由なしで単体確認済みにする。 */
export function confirmWorkRecord(staffId: string, workId: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/work-records/{work_id}/confirm", {
    method: "post",
    params: { staff_id: staffId, work_id: workId },
    parse: (data) => parseZodResponse(workRecordSchema, data),
  });
}

/** 未確認の勤務実績を訂正理由なしで一括確認済みにする。 */
export function confirmWorkRecords(staffId: string, workIds: string[]) {
  return authApiRequest("/api/tenant/staff/{staff_id}/work-records/confirm", {
    method: "post",
    params: { staff_id: staffId },
    body: { work_ids: workIds },
    parse: (data) => parseZodResponse(z.array(workRecordSchema), data),
  });
}

/** 店舗別の常勤換算（FTE）とスタッフ別内訳を算出する。 */
export function calculateStoreFte(storeId: string, body: components["schemas"]["StaffFteRequest"]) {
  return authApiRequest("/api/tenant/stores/{store_id}/full-time-equivalents", {
    method: "post",
    params: { store_id: storeId },
    body,
    parse: (data) => parseZodResponse(staffFteResultSchema, data),
  });
}

export const professionalDevelopmentRecordSchema = z.object({
  id: z.string(),
  staff_id: z.string(),
  category: z.enum(["certification_renewal", "training", "community_activity"]),
  title: z.string(),
  organizer: z.string(),
  occurred_on: z.string(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  evaluation_framework: z.string(),
  evidence_reference: z.string().nullable(),
  verification_status: z.enum(["unverified", "verified", "rejected"]),
  verified_by: z.string().nullable(),
  verified_at: z.string().nullable(),
  verification_note: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type ProfessionalDevelopmentRecord = z.infer<typeof professionalDevelopmentRecordSchema>;

export type ProfessionalDevelopmentFilters = {
  category?: "certification_renewal" | "training" | "community_activity";
  verification_status?: "unverified" | "verified" | "rejected";
  as_of?: string;
  verified_only?: boolean;
};

/** スタッフの資格更新・研修・地域活動実績一覧を取得する。 */
export function fetchStaffProfessionalDevelopment(
  staffId: string,
  filters: ProfessionalDevelopmentFilters = {},
  signal?: AbortSignal,
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/professional-development", {
    method: "get",
    params: { staff_id: staffId },
    query: filters,
    signal,
    parse: (data) => parseZodResponse(z.array(professionalDevelopmentRecordSchema), data),
  });
}

/** スタッフの資格更新・研修・地域活動実績を登録する。 */
export function registerStaffProfessionalDevelopment(
  staffId: string,
  body: components["schemas"]["ProfessionalDevelopmentRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/professional-development", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(professionalDevelopmentRecordSchema, data),
  });
}

/** 管理者がスタッフの資格更新・研修・地域活動実績の根拠確認状態を更新する。 */
export function verifyStaffProfessionalDevelopment(
  staffId: string,
  recordId: string,
  body: components["schemas"]["VerifyProfessionalDevelopmentRequest"],
) {
  return authApiRequest(
    "/api/tenant/staff/{staff_id}/professional-development/{record_id}/verify",
    {
      method: "post",
      params: { staff_id: staffId, record_id: recordId },
      body,
      parse: (data) => parseZodResponse(professionalDevelopmentRecordSchema, data),
    },
  );
}

/** アカウント本人の資格更新・研修・地域活動実績一覧を取得する。 */
export function fetchMyProfessionalDevelopment(
  filters: ProfessionalDevelopmentFilters = {},
  signal?: AbortSignal,
) {
  return authApiRequest("/api/tenant/me/professional-development", {
    method: "get",
    query: filters,
    signal,
    parse: (data) => parseZodResponse(z.array(professionalDevelopmentRecordSchema), data),
  });
}

/** アカウント本人が自身の資格更新・研修・地域活動実績を登録する。 */
export function registerMyProfessionalDevelopment(
  body: components["schemas"]["ProfessionalDevelopmentRequest"],
) {
  return authApiRequest("/api/tenant/me/professional-development", {
    method: "post",
    body,
    parse: (data) => parseZodResponse(professionalDevelopmentRecordSchema, data),
  });
}

/** ベンダーが対象法人のスタッフ実績一覧を取得する。 */
export function fetchVendorStaffProfessionalDevelopment(
  corporationId: string,
  staffId: string,
  filters: ProfessionalDevelopmentFilters = {},
  signal?: AbortSignal,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      query: filters,
      signal,
      parse: (data) => parseZodResponse(z.array(professionalDevelopmentRecordSchema), data),
    },
  );
}

/** ベンダーが対象法人のスタッフ実績を登録する。 */
export function registerVendorStaffProfessionalDevelopment(
  corporationId: string,
  staffId: string,
  body: components["schemas"]["ProfessionalDevelopmentRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development",
    {
      method: "post",
      params: { corporation_id: corporationId, staff_id: staffId },
      body,
      parse: (data) => parseZodResponse(professionalDevelopmentRecordSchema, data),
    },
  );
}

/** ベンダーが対象法人のスタッフ実績の根拠確認状態を更新する。 */
export function verifyVendorStaffProfessionalDevelopment(
  corporationId: string,
  staffId: string,
  recordId: string,
  body: components["schemas"]["VerifyProfessionalDevelopmentRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development/{record_id}/verify",
    {
      method: "post",
      params: { corporation_id: corporationId, staff_id: staffId, record_id: recordId },
      body,
      parse: (data) => parseZodResponse(professionalDevelopmentRecordSchema, data),
    },
  );
}

export const staffLeaveRecordSchema = z.object({
  id: z.string(),
  staff_id: z.string(),
  category: z.enum(["maternity", "childcare", "caregiving"]),
  store_id: z.string(),
  start_date: z.string(),
  end_date: z.string().nullable(),
  return_date: z.string().nullable(),
  return_store_id: z.string().nullable(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type StaffLeaveRecord = z.infer<typeof staffLeaveRecordSchema>;

export const tenureBasisSchema = z.object({
  store_id: z.string(),
  pre_leave_days: z.number(),
  post_return_days: z.number(),
  combined_days: z.number(),
  carried_over: z.boolean(),
  basis: z.string(),
});
export type TenureBasis = z.infer<typeof tenureBasisSchema>;

/** スタッフの休業・復職記録一覧を取得する。 */
export function fetchStaffLeave(staffId: string, signal?: AbortSignal) {
  return authApiRequest("/api/tenant/staff/{staff_id}/leave", {
    method: "get",
    params: { staff_id: staffId },
    signal,
    parse: (data) => parseZodResponse(z.array(staffLeaveRecordSchema), data),
  });
}

/** スタッフの休業を登録する。 */
export function registerStaffLeave(
  staffId: string,
  body: components["schemas"]["StaffLeaveRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/leave", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(staffLeaveRecordSchema, data),
  });
}

/** スタッフの復職を記録する。 */
export function recordStaffReturn(
  staffId: string,
  recordId: string,
  body: components["schemas"]["RecordStaffReturnRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/leave/{record_id}/return", {
    method: "post",
    params: { staff_id: staffId, record_id: recordId },
    body,
    parse: (data) => parseZodResponse(staffLeaveRecordSchema, data),
  });
}

/** 店舗別の合算在籍期間と算定根拠を参照する。 */
export function fetchStaffTenureBasis(staffId: string, storeId: string, signal?: AbortSignal) {
  return authApiRequest("/api/tenant/staff/{staff_id}/leave/tenure-basis", {
    method: "get",
    params: { staff_id: staffId },
    query: { store_id: storeId },
    signal,
    parse: (data) => parseZodResponse(tenureBasisSchema, data),
  });
}

/** ベンダーが対象法人の休業・復職記録一覧を取得する。 */
export function fetchVendorStaffLeave(
  corporationId: string,
  staffId: string,
  signal?: AbortSignal,
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave", {
    method: "get",
    params: { corporation_id: corporationId, staff_id: staffId },
    signal,
    parse: (data) => parseZodResponse(z.array(staffLeaveRecordSchema), data),
  });
}

/** ベンダーが対象法人の休業を登録する。 */
export function registerVendorStaffLeave(
  corporationId: string,
  staffId: string,
  body: components["schemas"]["StaffLeaveRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave", {
    method: "post",
    params: { corporation_id: corporationId, staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(staffLeaveRecordSchema, data),
  });
}

/** ベンダーが対象法人の復職を記録する。 */
export function recordVendorStaffReturn(
  corporationId: string,
  staffId: string,
  recordId: string,
  body: components["schemas"]["RecordStaffReturnRequest"],
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave/{record_id}/return",
    {
      method: "post",
      params: { corporation_id: corporationId, staff_id: staffId, record_id: recordId },
      body,
      parse: (data) => parseZodResponse(staffLeaveRecordSchema, data),
    },
  );
}

/** ベンダーが対象法人の店舗別合算在籍期間と算定根拠を参照する。 */
export function fetchVendorStaffTenureBasis(
  corporationId: string,
  staffId: string,
  storeId: string,
  signal?: AbortSignal,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave/tenure-basis",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      query: { store_id: storeId },
      signal,
      parse: (data) => parseZodResponse(tenureBasisSchema, data),
    },
  );
}

export const familyPharmacistAssessmentSchema = z.object({
  id: z.string(),
  staff_id: z.string(),
  store_id: z.string(),
  as_of: z.string(),
  weekly_hours: z.string(),
  store_tenure_start: z.string(),
  experience_years: z.string(),
  certified_pharmacist_verified: z.boolean(),
  community_activity_verified: z.boolean(),
  full_time_average_tenure_years: z.string(),
  managing_pharmacist_tenure_years: z.string(),
  person_missing: z.array(
    z.enum([
      "weekly_hours",
      "store_tenure",
      "pharmacy_experience",
      "certified_pharmacist",
      "community_activity",
    ]),
  ),
  store_missing: z.array(z.enum(["full_time_average_tenure", "managing_pharmacist_tenure"])),
  unverified_evidence_ids: z.array(z.string()),
  tenure_basis: z.string(),
  finalized: z.boolean(),
  recorded_at: z.string(),
  recorded_by: z.string().nullable(),
});
export type FamilyPharmacistAssessment = z.infer<typeof familyPharmacistAssessmentSchema>;

/** 要件評価の一覧を取得する。 */
export function fetchFamilyPharmacistAssessments(staffId: string, signal?: AbortSignal) {
  return authApiRequest("/api/tenant/staff/{staff_id}/family-pharmacist-assessments", {
    method: "get",
    params: { staff_id: staffId },
    signal,
    parse: (data) => parseZodResponse(z.array(familyPharmacistAssessmentSchema), data),
  });
}

/** 要件を自動評価する。 */
export function assessFamilyPharmacist(
  staffId: string,
  body: components["schemas"]["FamilyPharmacistAssessRequest"],
) {
  return authApiRequest("/api/tenant/staff/{staff_id}/family-pharmacist-assessments", {
    method: "post",
    params: { staff_id: staffId },
    body,
    parse: (data) => parseZodResponse(familyPharmacistAssessmentSchema, data),
  });
}

/** 要件評価を確定する。 */
export function finalizeFamilyPharmacistAssessment(staffId: string, assessmentId: string) {
  return authApiRequest(
    "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/{assessment_id}/finalize",
    {
      method: "post",
      params: { staff_id: staffId, assessment_id: assessmentId },
      parse: (data) => parseZodResponse(familyPharmacistAssessmentSchema, data),
    },
  );
}

/** 担当店舗の店舗管理者が要件を自動評価する。 */
export function assessFamilyPharmacistAsStoreAdmin(
  staffId: string,
  body: components["schemas"]["FamilyPharmacistAssessRequest"],
) {
  return authApiRequest(
    "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/store-admin/assess",
    {
      method: "post",
      params: { staff_id: staffId },
      body,
      parse: (data) => parseZodResponse(familyPharmacistAssessmentSchema, data),
    },
  );
}

/** 担当店舗の店舗管理者が要件評価を確定する。 */
export function finalizeFamilyPharmacistAssessmentAsStoreAdmin(
  staffId: string,
  assessmentId: string,
) {
  return authApiRequest(
    "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/store-admin/{assessment_id}/finalize",
    {
      method: "post",
      params: { staff_id: staffId, assessment_id: assessmentId },
      parse: (data) => parseZodResponse(familyPharmacistAssessmentSchema, data),
    },
  );
}

/** ベンダーが対象法人の要件評価の一覧を取得する。 */
export function fetchVendorFamilyPharmacistAssessments(
  corporationId: string,
  staffId: string,
  signal?: AbortSignal,
) {
  return authApiRequest(
    "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/family-pharmacist-assessments",
    {
      method: "get",
      params: { corporation_id: corporationId, staff_id: staffId },
      signal,
      parse: (data) => parseZodResponse(z.array(familyPharmacistAssessmentSchema), data),
    },
  );
}

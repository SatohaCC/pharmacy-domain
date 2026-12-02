import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { components } from "@/shared/lib/api/schema";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";

const staffSchema = z.object({
  id: z.string(),
  user_id: z.string(),
  family_name: z.string(),
  given_name: z.string(),
  contact: z.string().nullable(),
  active: z.boolean(),
});
const staffListSchema = z.array(staffSchema);
const csrf = { "X-Requested-With": "XMLHttpRequest" };

export type Staff = z.infer<typeof staffSchema>;
export type StaffProfile = components["schemas"]["StaffProfileRequest"];
export type StaffRegistration = components["schemas"]["StaffRegistrationRequest"];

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
    headers: csrf,
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function updateStaff(staffId: string, body: StaffProfile) {
  return authApiRequest("/api/tenant/staff/{staff_id}", {
    method: "patch",
    params: { staff_id: staffId },
    headers: csrf,
    body,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function deactivateStaff(staffId: string) {
  return authApiRequest("/api/tenant/staff/{staff_id}/deactivate", {
    method: "post",
    params: { staff_id: staffId },
    headers: csrf,
    parse: (data) => parseZodResponse(staffSchema, data),
  });
}

export function issueInitialTenantAdmin(
  corporationId: string,
  body: components["schemas"]["InitialTenantAdminRequest"],
) {
  return authApiRequest("/api/vendor/corporations/{corporation_id}/initial-admin", {
    method: "post",
    params: { corporation_id: corporationId },
    headers: csrf,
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
    headers: csrf,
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
  role: z.string(),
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
    headers: csrf,
    body,
    parse: (data) => parseZodResponse(assignmentSchema, data),
  });
}

const appointmentStoreSchema = z.object({ id: z.string(), name: z.string() });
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
  }),
});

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
    headers: csrf,
    body,
    parse: (data) => parseZodResponse(appointmentSchema, data),
  });
}

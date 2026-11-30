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

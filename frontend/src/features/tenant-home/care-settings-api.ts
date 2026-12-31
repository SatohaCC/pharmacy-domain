import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { ApiJsonResponse } from "@/shared/lib/api/apiClient";
import { defineApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";

export const nsipsChangePolicy = z.enum(["reopen", "keep_completed"]);
const footerItemSchema = z.object({
  key: z.enum([
    "timeline",
    "summary",
    "inquiry",
    "prescription_matrix",
    "medication_usage_history",
    "lab_result",
    "prescription_audit",
    "remaining_medication",
  ]),
  visible: z.boolean(),
});
const mastersSchema = z.object({
  lab_items: z.array(
    z.object({
      name: z.string(),
      unit: z.string().default(""),
      low: z.string().default(""),
      high: z.string().default(""),
    }),
  ),
  questionnaire_items: z.array(z.string()).default([]),
  current_entry_fields: z.array(z.string()).default([]),
});
const settingsSchema = z.object({
  version: z.string().nullable(),
  checklists: z.record(z.string(), z.array(z.string())),
  nsips_change_policy: nsipsChangePolicy.nullable(),
  masters: mastersSchema.nullable().optional(),
  footer_display: z.array(footerItemSchema).nullable().optional(),
});
const eventTypeSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/medication-history/settings/event-types", "post">
>()(
  z.object({
    id: z.string(),
    name: z.string(),
    custom: z.boolean(),
    active: z.boolean(),
  }),
);
const careSettingsSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/medication-history/settings/corporation", "get">
>()(
  z.object({
    local: settingsSchema,
    inherited: settingsSchema.nullable(),
    event_types: z.array(eventTypeSchema),
  }),
);
const personalSettingsSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/medication-history/settings/personal", "get">
>()(
  z.object({
    history_order: z.enum(["newest_first", "oldest_first"]),
    footer_display: z.array(footerItemSchema).nullable().optional(),
  }),
);

export type CareSettingsInput = z.infer<typeof settingsSchema>;
export type CareSettings = z.infer<typeof careSettingsSchema>;
export type PersonalSettings = z.infer<typeof personalSettingsSchema>;

export const careSettingsKey = ["auth", "care-settings"] as const;

export function fetchCareSettings(storeId: string | null, signal: AbortSignal) {
  const options = {
    method: "get",
    signal,
    parse: (data: unknown) => parseZodResponse(careSettingsSchema, data),
  } as const;
  return storeId === null
    ? authApiRequest("/api/tenant/medication-history/settings/corporation", options)
    : authApiRequest("/api/tenant/medication-history/settings/stores/{store_id}", {
        ...options,
        params: { store_id: storeId },
      });
}

export function saveCareSettings(storeId: string | null, body: CareSettingsInput) {
  const options = {
    method: "put",
    body,
    parse: (data: unknown) => parseZodResponse(careSettingsSchema, data),
  } as const;
  return storeId === null
    ? authApiRequest("/api/tenant/medication-history/settings/corporation", options)
    : authApiRequest("/api/tenant/medication-history/settings/stores/{store_id}", {
        ...options,
        params: { store_id: storeId },
      });
}

export function addCareEventType(name: string) {
  return authApiRequest("/api/tenant/medication-history/settings/event-types", {
    method: "post",
    body: { name },
    parse: (data) => parseZodResponse(eventTypeSchema, data),
  });
}

export function stopCareEventType(id: string) {
  return authApiRequest(
    "/api/tenant/medication-history/settings/event-types/{event_type_id}/stop",
    {
      method: "post",
      params: { event_type_id: id },
    },
  );
}

export function fetchCarePersonalSettings(signal: AbortSignal) {
  return authApiRequest("/api/tenant/medication-history/settings/personal", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(personalSettingsSchema, data),
  });
}

export function saveCarePersonalSettings(body: PersonalSettings) {
  return authApiRequest("/api/tenant/medication-history/settings/personal", {
    method: "put",
    body,
    parse: (data) => parseZodResponse(personalSettingsSchema, data),
  });
}

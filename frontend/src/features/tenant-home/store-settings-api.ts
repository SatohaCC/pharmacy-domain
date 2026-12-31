import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { ApiJsonResponse } from "@/shared/lib/api/apiClient";
import { defineApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";

export const footerKey = z.enum([
  "timeline",
  "summary",
  "inquiry",
  "prescription_matrix",
  "medication_usage_history",
  "lab_result",
  "prescription_audit",
  "remaining_medication",
]);
export type FooterKey = z.infer<typeof footerKey>;
export const FOOTER_LABELS: Record<FooterKey, string> = {
  timeline: "タイムライン",
  summary: "サマリー",
  inquiry: "問診・薬歴入力",
  prescription_matrix: "過去処方マトリクス",
  medication_usage_history: "使用薬剤履歴",
  lab_result: "検査値",
  prescription_audit: "処方監査",
  remaining_medication: "残薬確認",
};

const footerItemSchema = z.object({ key: footerKey, visible: z.boolean() });
const labItemSchema = z.object({
  name: z.string(),
  unit: z.string().default(""),
  low: z.string().default(""),
  high: z.string().default(""),
});
const mastersSchema = z.object({
  lab_items: z.array(labItemSchema).default([]),
  questionnaire_items: z.array(z.string()).default([]),
  current_entry_fields: z.array(z.string()).default([]),
});
const settingsInputSchema = z.object({
  version: z.string().nullable(),
  checklists: z.record(z.string(), z.array(z.string())),
  nsips_change_policy: z.enum(["reopen", "keep_completed"]).nullable(),
  masters: mastersSchema.nullable().optional(),
  footer_display: z.array(footerItemSchema).nullable().optional(),
});
const storeSettingsSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/medication-history/settings/stores/{store_id}/store-settings", "get">
>()(
  z.object({
    local: settingsInputSchema,
    inherited: settingsInputSchema.nullable(),
    event_types: z.array(
      z.object({
        id: z.string(),
        name: z.string(),
        custom: z.boolean(),
        active: z.boolean(),
      }),
    ),
  }),
);
const displaySettingsSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/medication-history/stores/{store_id}/display-settings", "get">
>()(
  z.object({
    footer_display: z.array(footerItemSchema),
    footer_source: z.enum(["personal", "store", "corporation", "default"]),
    masters: mastersSchema,
  }),
);
const managingPharmacistSchema = defineApiSchema<
  ApiJsonResponse<"/api/tenant/stores/{store_id}/managing-pharmacist", "get">
>()(
  z.object({
    candidates: z.array(z.object({ staff_id: z.string(), name: z.string() })),
    history: z.array(
      z.object({
        id: z.string(),
        staff_id: z.string(),
        name: z.string(),
        valid_from: z.string(),
        valid_to: z.string().nullable(),
        recorded_at: z.string(),
      }),
    ),
  }),
);

export type StoreSettings = z.infer<typeof storeSettingsSchema>;
export type StoreMasters = z.infer<typeof mastersSchema>;
export type FooterItem = z.infer<typeof footerItemSchema>;

/** 現行のフッター項目キー（既定フッターの並び順）。 */
const ALL_FOOTER_KEYS: FooterKey[] = [
  "timeline",
  "summary",
  "inquiry",
  "prescription_matrix",
  "medication_usage_history",
  "lab_result",
  "prescription_audit",
  "remaining_medication",
];

/** 保存済みフッター設定に欠落した現行キーを表示ONで末尾補完する。既存項目の順序と表示可否は保持する。 */
export function completeFooterItems(footer: FooterItem[]): FooterItem[] {
  const present = new Set(footer.map((item) => item.key));
  return [
    ...footer,
    ...ALL_FOOTER_KEYS.filter((key) => !present.has(key)).map((key) => ({
      key,
      visible: true,
    })),
  ];
}

export const storeSettingsKey = ["auth", "store-settings"] as const;
export const displaySettingsKey = ["auth", "display-settings"] as const;

export function fetchStoreSettings(storeId: string, signal: AbortSignal) {
  return authApiRequest(
    "/api/tenant/medication-history/settings/stores/{store_id}/store-settings",
    {
      method: "get",
      signal,
      params: { store_id: storeId },
      parse: (data: unknown) => parseZodResponse(storeSettingsSchema, data),
    },
  );
}

export function saveStoreSettings(
  storeId: string,
  body: StoreSettings["local"] & {
    masters: StoreMasters | null;
    footer_display: FooterItem[] | null;
  },
) {
  return authApiRequest(
    "/api/tenant/medication-history/settings/stores/{store_id}/store-settings",
    {
      method: "put",
      params: { store_id: storeId },
      body,
      parse: (data: unknown) => parseZodResponse(storeSettingsSchema, data),
    },
  );
}

export function fetchDisplaySettings(storeId: string, signal: AbortSignal) {
  return authApiRequest("/api/tenant/medication-history/stores/{store_id}/display-settings", {
    method: "get",
    signal,
    params: { store_id: storeId },
    parse: (data: unknown) => parseZodResponse(displaySettingsSchema, data),
  });
}

export function fetchManagingPharmacist(storeId: string, signal: AbortSignal) {
  return authApiRequest("/api/tenant/stores/{store_id}/managing-pharmacist", {
    method: "get",
    signal,
    params: { store_id: storeId },
    parse: (data: unknown) => parseZodResponse(managingPharmacistSchema, data),
  });
}

const appointmentSchema = z.object({
  id: z.string(),
  staff_id: z.string(),
  name: z.string(),
  valid_from: z.string(),
  valid_to: z.string().nullable(),
  recorded_at: z.string(),
});
const personalFooterSchema = z.object({
  history_order: z.enum(["newest_first", "oldest_first"]),
  footer_display: z.array(footerItemSchema).nullable().optional(),
});

export function appointManagingPharmacist(
  storeId: string,
  body: {
    staff_id: string;
    valid_from: string;
    valid_to: string | null;
    tenure_from: string;
    weekly_hours: string;
  },
) {
  return authApiRequest("/api/tenant/stores/{store_id}/managing-pharmacist", {
    method: "post",
    params: { store_id: storeId },
    body,
    parse: (data: unknown) => parseZodResponse(appointmentSchema, data),
  });
}

export function savePersonalFooter(footer: FooterItem[] | null) {
  return authApiRequest("/api/tenant/medication-history/settings/personal/footer", {
    method: "put",
    body: { footer_display: footer },
    parse: (data: unknown) => parseZodResponse(personalFooterSchema, data),
  });
}

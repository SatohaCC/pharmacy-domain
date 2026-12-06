import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";

export const storeBusinessStatusSchema = z.enum([
  "preparing",
  "preparation_cancelled",
  "open",
  "suspended",
  "closed",
]);

export const tenantOperationSchema = z.enum([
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

export const tenantStoresLandingSchema = z.object({
  admin_tier: z.enum(["corporation_admin", "corporation_viewer", "store_admin", "store_user"]),
  is_corporation_admin: z.boolean(),
  is_corporation_viewer: z.boolean().optional(),
  stores: z.array(accessibleStoreSchema),
  recommended_route: z.string(),
  empty_state_kind: z.enum(["none", "corporation_admin_empty", "store_user_no_stores"]),
});

export const tenantStoreDetailSchema = z.object({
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
});

export type StoreBusinessStatus = z.infer<typeof storeBusinessStatusSchema>;
export type AccessibleStore = z.infer<typeof accessibleStoreSchema>;
export type TenantStoresLanding = z.infer<typeof tenantStoresLandingSchema>;
export type TenantStoreDetail = z.infer<typeof tenantStoreDetailSchema>;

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

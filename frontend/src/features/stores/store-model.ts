import { z } from "zod";
import type { components } from "@/shared/lib/api/schema";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const businessStatusSchema = z.enum([
  "preparing",
  "preparation_cancelled",
  "open",
  "suspended",
  "closed",
]);

export const storeSchema = defineOpenApiSchema<"StoreResponse">()(
  z.object({
    id: z.string(),
    name: z.string(),
    corporation_id: z.string(),
    business_status: businessStatusSchema,
    system_input_status: z.enum(["enabled", "read_only"]),
    created_at: z.string(),
    updated_at: z.string(),
    valid_from: z.string().nullish(),
    valid_to: z.string().nullish(),
    brand_name: z.string().nullish(),
    pharmacy_name: z.string().optional(),
  }),
);
export const storeListSchema = defineOpenApiSchema<"StoreListResponse">()(
  z.object({ items: z.array(storeSchema), total: z.number() }),
);
export type Store = z.infer<typeof storeSchema>;
export type BusinessStatus = Store["business_status"];

export const businessStatusLabels: Record<BusinessStatus, string> = {
  preparing: "開設準備",
  preparation_cancelled: "準備中止",
  open: "営業中",
  suspended: "休止中",
  closed: "閉店",
};

export const permittedStatusChanges: Record<BusinessStatus, readonly BusinessStatus[]> = {
  preparing: ["open", "preparation_cancelled"],
  preparation_cancelled: [],
  open: ["suspended", "closed"],
  suspended: ["open", "closed"],
  closed: ["open", "preparing"],
};

export const initialBusinessStatuses = ["preparing", "open", "closed"] as const;
export type StoreLocation = components["schemas"]["StoreLocationResponse"];
export type StoreBrand = components["schemas"]["StoreBrandAssignmentResponse"];
export type StoreHistoryItem = components["schemas"]["StoreHistoryResponse"];
export type StoreCorporationPeriod = components["schemas"]["StoreCorporationPeriodResponse"];
export type StoreClosedViewOption = components["schemas"]["StoreClosedViewOptionView"];
export type StoreCreateInput = components["schemas"]["StoreCreateRequest"];
export type StoreEditAction =
  | { kind: "settings"; body: components["schemas"]["StoreSettingsRequest"] }
  | { kind: "corporation"; body: components["schemas"]["StoreCorporationTransferRequest"] }
  | { kind: "register-location"; body: components["schemas"]["StoreLocationCreateRequest"] }
  | { kind: "relocate"; body: components["schemas"]["StoreLocationRelocateRequest"] }
  | {
      kind: "update-location";
      locationId: string;
      body: components["schemas"]["StoreLocationUpdateRequest"];
    }
  | { kind: "register-brand"; body: components["schemas"]["StoreBrandCreateRequest"] }
  | { kind: "switch-brand"; body: components["schemas"]["StoreBrandSwitchRequest"] }
  | {
      kind: "end-brand";
      assignmentId: string;
      body: components["schemas"]["StoreBrandEndRequest"];
    };

import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import { defineOpenApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  businessStatusSchema,
  type StoreCreateInput,
  type StoreEditAction,
  storeListSchema,
  storeSchema,
} from "./store-model";

const recordSchema = z.object({
  id: z.string(),
  store_id: z.string(),
  valid_from: z.string(),
  valid_to: z.string().nullish(),
  recorded_at: z.string(),
  evidence: z.string().nullish(),
  recorded_by: z.string().nullish(),
});
const locationSchema = defineOpenApiSchema<"StoreLocationResponse">()(
  recordSchema.extend({
    address: z.string(),
    section: z.string().nullish(),
    latitude: z.number().nullish(),
    longitude: z.number().nullish(),
    has_privacy_counter: z.boolean(),
    is_smoke_free_premises: z.boolean(),
    is_independent_from_medical_institution: z.boolean(),
  }),
);
const brandSchema = defineOpenApiSchema<"StoreBrandAssignmentResponse">()(
  recordSchema.extend({
    brand_name: z.string(),
    catalog_brand_id: z.string().nullish(),
  }),
);
const locationsSchema = z.array(locationSchema);
const brandsSchema = z.array(brandSchema);
const storeHistoryItemSchema = defineOpenApiSchema<"StoreHistoryResponse">()(
  z.object({
    store: storeSchema,
    valid_from: z.string(),
    valid_to: z.string().nullable(),
    recorded_at: z.string(),
    kind: z.string(),
    evidence: z.string().nullish(),
    recorded_by: z.string().nullish(),
  }),
);
const storeCorporationPeriodSchema = defineOpenApiSchema<"StoreCorporationPeriodResponse">()(
  z.object({
    store_id: z.string(),
    corporation_id: z.string(),
    valid_from: z.string(),
    valid_to: z.string().nullable(),
    evidence: z.string().nullish(),
    recorded_at: z.string(),
    recorded_by: z.string().nullish(),
  }),
);
const closedViewOptionSchema = defineOpenApiSchema<"StoreClosedViewOptionView">()(
  z.object({
    store_id: z.string(),
    business_status: businessStatusSchema,
    closed_store_view_enabled: z.boolean(),
    access_mode: z.enum(["full", "read_only", "denied"]),
    updated_at: z.string().nullable(),
    updated_by: z.string().nullable(),
  }),
);
const parseStore = (data: unknown) => parseZodResponse(storeSchema, data);
const parseLocation = (data: unknown) => parseZodResponse(locationSchema, data);
const parseBrand = (data: unknown) => parseZodResponse(brandSchema, data);

export function fetchStores(q: string, signal: AbortSignal, corporationId?: string) {
  return authApiRequest("/api/stores", {
    method: "get",
    query: { corporation_id: corporationId, q: q || undefined },
    signal,
    parse: (data) => parseZodResponse(storeListSchema, data),
  });
}

export function createStore(body: StoreCreateInput) {
  return authApiRequest("/api/stores", {
    method: "post",
    body,
    parse: (data) => parseZodResponse(storeSchema, data),
  });
}

export function fetchStore(store_id: string, signal: AbortSignal, as_of?: string) {
  return authApiRequest("/api/stores/{store_id}", {
    method: "get",
    params: { store_id },
    query: { as_of },
    signal,
    parse: parseStore,
  });
}

export function fetchStoreBrandHistory(
  store_id: string,
  assignment_id: string,
  signal?: AbortSignal,
) {
  return authApiRequest("/api/stores/{store_id}/brands/{assignment_id}/history", {
    method: "get",
    params: { store_id, assignment_id },
    signal,
    parse: (data) => parseZodResponse(brandsSchema, data),
  });
}

export function fetchStoreBrands(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/brands", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(brandsSchema, data),
  });
}

export function fetchStoreHistory(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/history", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(z.array(storeHistoryItemSchema), data),
  });
}

export function fetchStoreCorporations(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/corporations", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(z.array(storeCorporationPeriodSchema), data),
  });
}

export function fetchStoreClosedViewOption(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/closed-view-option", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(closedViewOptionSchema, data),
  });
}

export function updateStoreClosedViewOption(store_id: string, enabled: boolean) {
  return authApiRequest("/api/stores/{store_id}/closed-view-option", {
    method: "put",
    params: { store_id },
    body: { enabled },
    parse: (data) => parseZodResponse(closedViewOptionSchema, data),
  });
}

export async function fetchStoreBrandAt(store_id: string, as_of: string, signal: AbortSignal) {
  const brands = await authApiRequest("/api/stores/{store_id}/brands", {
    method: "get",
    params: { store_id },
    query: { as_of },
    signal,
    parse: (data) => parseZodResponse(brandsSchema, data),
  });
  return brands[0] ?? null;
}

export function fetchStoreLocations(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/locations", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(locationsSchema, data),
  });
}

export function fetchStoreLocationHistory(
  store_id: string,
  location_id: string,
  signal?: AbortSignal,
) {
  return authApiRequest("/api/stores/{store_id}/locations/{location_id}/history", {
    method: "get",
    params: { store_id, location_id },
    signal,
    parse: (data) => parseZodResponse(locationsSchema, data),
  });
}

export async function fetchStoreForEdit(store_id: string, as_of: string, signal: AbortSignal) {
  const params = { store_id };
  const [store, locations, brand] = await Promise.all([
    fetchStore(store_id, signal),
    authApiRequest("/api/stores/{store_id}/locations", {
      method: "get",
      params,
      query: { as_of },
      signal,
      parse: (data) => parseZodResponse(locationsSchema, data),
    }),
    fetchStoreBrandAt(store_id, as_of, signal),
  ]);
  return { store, location: locations[0] ?? null, brand };
}

export function saveStoreEdit(store_id: string, action: StoreEditAction) {
  const params = { store_id };
  switch (action.kind) {
    case "settings":
      return authApiRequest("/api/stores/{store_id}/settings", {
        method: "patch",
        params,
        body: action.body,
        parse: parseStore,
      });
    case "corporation":
      return authApiRequest("/api/stores/{store_id}/corporation", {
        method: "patch",
        params,
        body: action.body,
        parse: parseStore,
      });
    case "register-location":
      return authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { kind: "location_record", data: action.body },
        parse: parseLocation,
      });
    case "relocate":
      return authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { kind: "location_relocate", data: action.body },
        parse: parseLocation,
      });
    case "update-location":
      return authApiRequest("/api/stores/{store_id}/locations/{location_id}", {
        method: "patch",
        params: { store_id, location_id: action.locationId },
        body: action.body,
        parse: parseLocation,
      });
    case "register-brand":
      return authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { kind: "brand_record", data: action.body },
        parse: parseBrand,
      });
    case "switch-brand":
      return authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { kind: "brand_switch", data: action.body },
        parse: parseBrand,
      });
    case "end-brand":
      return authApiRequest("/api/stores/{store_id}/brands/{assignment_id}/end", {
        method: "post",
        params: { store_id, assignment_id: action.assignmentId },
        body: action.body,
        parse: parseBrand,
      });
  }
}

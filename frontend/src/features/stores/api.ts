import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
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
const locationSchema = recordSchema.extend({
  address: z.string(),
  section: z.string().nullish(),
  latitude: z.number().nullish(),
  longitude: z.number().nullish(),
  has_privacy_counter: z.boolean(),
  is_smoke_free_premises: z.boolean(),
  is_independent_from_medical_institution: z.boolean(),
});
const brandSchema = recordSchema.extend({ brand_name: z.string() });
const locationsSchema = z.array(locationSchema);
const brandsSchema = z.array(brandSchema);
const parseStore = (data: unknown) => parseZodResponse(storeSchema, data);
const parseLocation = (data: unknown) => parseZodResponse(locationSchema, data);
const parseBrand = (data: unknown) => parseZodResponse(brandSchema, data);

export function fetchStores(q: string, signal: AbortSignal) {
  return authApiRequest("/api/stores", {
    method: "get",
    query: { q: q || undefined },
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

export async function fetchStoreForEdit(store_id: string, as_of: string, signal: AbortSignal) {
  const params = { store_id };
  const [store, locations, brands] = await Promise.all([
    authApiRequest("/api/stores/{store_id}", {
      method: "get",
      params,
      signal,
      parse: (data) => parseZodResponse(storeSchema, data),
    }),
    authApiRequest("/api/stores/{store_id}/locations", {
      method: "get",
      params,
      query: { as_of },
      signal,
      parse: (data) => parseZodResponse(locationsSchema, data),
    }),
    authApiRequest("/api/stores/{store_id}/brands", {
      method: "get",
      params,
      query: { as_of },
      signal,
      parse: (data) => parseZodResponse(brandsSchema, data),
    }),
  ]);
  return { store, location: locations[0] ?? null, brand: brands[0] ?? null };
}

export function saveStoreEdit(store_id: string, action: StoreEditAction) {
  const params = { store_id };
  switch (action.kind) {
    case "name":
      return authApiRequest("/api/stores/{store_id}/name", {
        method: "patch",
        params,
        body: action.body,
        parse: parseStore,
      });
    case "business-status":
      return authApiRequest("/api/stores/{store_id}/business-status", {
        method: "patch",
        params,
        body: action.body,
        parse: parseStore,
      });
    case "system-input-status":
      return authApiRequest("/api/stores/{store_id}/system-input-status", {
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
      return authApiRequest("/api/stores/{store_id}/locations", {
        method: "post",
        params,
        body: action.body,
        parse: parseLocation,
      });
    case "relocate":
      return authApiRequest("/api/stores/{store_id}/locations/relocate", {
        method: "post",
        params,
        body: action.body,
        parse: parseLocation,
      });
    case "register-brand":
      return authApiRequest("/api/stores/{store_id}/brands", {
        method: "post",
        params,
        body: action.body,
        parse: parseBrand,
      });
    case "switch-brand":
      return authApiRequest("/api/stores/{store_id}/brands/switch", {
        method: "post",
        params,
        body: action.body,
        parse: parseBrand,
      });
  }
}

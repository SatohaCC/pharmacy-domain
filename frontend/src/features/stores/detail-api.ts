import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import type { components } from "@/shared/lib/api/schema";
import { defineOpenApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";
import { storeSchema } from "./store-model";

type Schema = components["schemas"];
export type StoreOperations = Schema["StoreOperationsResponse"];
export type StoreSnapshot = Schema["StoreOperationalSnapshot"];
export type FacilityLicense = Schema["FacilityLicenseItem"];
export type InsuranceDesignation = Schema["InsuranceDesignationItem"];
export type LicenseKind = Schema["FacilityLicenseKindValue"];
export type PostingTopic = Schema["PostingTopicValue"];
export type ExceptionKind = Schema["DayExceptionKindValue"];
export type Schedule = Schema["StoreScheduleRequestData"];

const nullableText = z.string().nullable();
const revision = z.object({
  valid_from: z.string(),
  recorded_at: z.string(),
  evidence: nullableText,
  recorded_by: nullableText,
});
export const licenseKind = z.enum(["pharmacy_opening", "narcotics_retail", "store_sales", "other"]);
const exceptionKind = z.enum(["special_opening", "temporary_closure", "holiday"]);
const postingTopic = z.enum([
  "opening_hours",
  "night_holiday_surcharge_hours",
  "dispensing_fee_schedule",
  "notified_facility_standards",
  "free_itemized_statement_including_zero_payment",
  "itemized_statement_opt_out",
  "online_eligibility_verification",
  "selected_medical_care",
  "combined_insurance_medical_expenses",
]);
const interval = z.object({ start: z.string(), end: z.string() });
const intervals = z.array(interval);
const operations = defineOpenApiSchema<"StoreOperationsResponse">()(
  z.object({
    as_of: z.string(),
    contact: z
      .object({
        revision,
        data: z.object({
          phone: nullableText.optional(),
          fax: nullableText.optional(),
          email: nullableText.optional(),
        }),
      })
      .nullable(),
    schedule: z
      .object({
        revision,
        data: z.object({
          weekly: z.array(z.object({ weekday: z.number(), intervals })),
          exceptions: z
            .array(
              z.object({ on: z.string(), kind: exceptionKind, intervals: intervals.optional() }),
            )
            .optional(),
          rotations: z.array(z.object({ on: z.string(), intervals })).optional(),
        }),
      })
      .nullable(),
    postings: z
      .object({
        revision,
        data: z.object({
          confirmations: z.array(
            z.object({
              topic: postingTopic,
              premises_confirmed: z.boolean(),
              website_confirmed: z.boolean(),
            }),
          ),
        }),
      })
      .nullable(),
  }),
);
const license = defineOpenApiSchema<"FacilityLicenseItem">()(
  revision.extend({
    id: z.string(),
    store_id: z.string(),
    kind: licenseKind,
    holder: z.string(),
    issuer: z.string(),
    number: z.string(),
    valid_to: nullableText,
    expires_on: nullableText,
    confirmed: z.boolean(),
    predecessor_id: nullableText,
  }),
);
const designation = defineOpenApiSchema<"InsuranceDesignationItem">()(
  revision.extend({
    id: z.string(),
    store_id: z.string(),
    corporation_id: z.string(),
    code: z.string(),
    prefecture: z.string(),
    fee_schedule: z.string(),
    institution: z.string(),
    designated_on: z.string(),
    valid_to: nullableText,
    predecessor_id: nullableText,
    electronic_certificate_installed_at: nullableText,
    activated_at: nullableText,
  }),
);
const narcotics = z.object({
  as_of: z.string(),
  allowed: z.boolean(),
  license_number: nullableText,
});
const snapshot = defineOpenApiSchema<"StoreOperationalSnapshot">()(
  z.object({
    as_of: z.string(),
    recorded_as_of: nullableText,
    store: storeSchema.extend({
      business_status: z.string(),
      system_input_status: z.string(),
    }),
    brand_name: nullableText.optional(),
    pharmacy_name: z.string().optional(),
    location: revision
      .extend({
        id: z.string(),
        store_id: z.string(),
        address: z.string(),
        section: nullableText,
        latitude: z.number().nullable(),
        longitude: z.number().nullable(),
        valid_to: nullableText,
        recorded_by: nullableText.optional(),
        has_privacy_counter: z.boolean(),
        is_smoke_free_premises: z.boolean(),
        is_independent_from_medical_institution: z.boolean(),
      })
      .nullable(),
    opening_hours: z
      .object({
        on: z.string(),
        regular_intervals: intervals,
        opening_intervals: intervals,
        rotation_intervals: intervals,
        exception_kind: exceptionKind.nullable(),
        status: z
          .enum(["within_business_hours", "outside_hours", "temporary_closure", "holiday_rotation"])
          .nullable(),
      })
      .nullable(),
    facility_licenses: z.array(license),
    narcotics_retail_license: narcotics,
    insurance_designation: designation.nullable(),
  }),
);
const parseRevision = (data: unknown) => parseZodResponse(revision, data);
const parseLicense = (data: unknown) => parseZodResponse(license, data);
const parseDesignation = (data: unknown) => parseZodResponse(designation, data);

export function fetchStoreOperations(store_id: string, as_of: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/operations", {
    method: "get",
    params: { store_id },
    query: { as_of },
    signal,
    parse: (data) => parseZodResponse(operations, data),
  });
}

export async function fetchFacilityLicenses(store_id: string, as_of: string, signal: AbortSignal) {
  const params = { store_id };
  const [items, guard] = await Promise.all([
    authApiRequest("/api/stores/{store_id}/licenses", {
      method: "get",
      params,
      signal,
      parse: (data) => parseZodResponse(z.array(license), data),
    }),
    authApiRequest("/api/stores/{store_id}/licenses/narcotics-retail/status", {
      method: "get",
      params,
      query: { as_of },
      signal,
      parse: (data) => parseZodResponse(narcotics, data),
    }),
  ]);
  return { items, guard };
}

export function fetchInsuranceDesignations(store_id: string, signal: AbortSignal) {
  return authApiRequest("/api/stores/{store_id}/insurance-designations", {
    method: "get",
    params: { store_id },
    signal,
    parse: (data) => parseZodResponse(z.array(designation), data),
  });
}

export function fetchStoreSnapshot(
  store_id: string,
  query: { as_of: string; recorded_as_of?: string },
  signal: AbortSignal,
) {
  return authApiRequest("/api/stores/{store_id}/snapshot", {
    method: "get",
    params: { store_id },
    query,
    signal,
    parse: (data) => parseZodResponse(snapshot, data),
  });
}

export type DetailMutation =
  | { kind: "basic-operations"; body: Schema["StoreBasicOperationsRequest"] }
  | { kind: "postings"; body: Schema["StoreOperationRequest_StorePostingsRequestData_"] }
  | { kind: "license"; body: Schema["FacilityLicenseRequest"] }
  | { kind: "license-confirmation"; body: Omit<Schema["ConfirmFacilityLicense"], "kind"> }
  | { kind: "designation"; body: Schema["InsuranceDesignationRequest"] }
  | { kind: "designation-ready"; body: Omit<Schema["CompletePendingDesignation"], "kind"> };

export async function saveStoreDetail(store_id: string, action: DetailMutation): Promise<void> {
  const params = { store_id };
  switch (action.kind) {
    case "basic-operations":
      await authApiRequest("/api/stores/{store_id}/operations/basic", {
        method: "post",
        params,
        body: action.body,
        parse: (data) => parseZodResponse(z.array(revision), data),
      });
      break;
    case "postings":
      await authApiRequest("/api/stores/{store_id}/operations/postings", {
        method: "post",
        params,
        body: action.body,
        parse: parseRevision,
      });
      break;
    case "license":
      await authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { kind: "license_record", data: action.body },
        parse: parseLicense,
      });
      break;
    case "license-confirmation":
      await authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { ...action.body, kind: "license_confirm" },
        parse: parseLicense,
      });
      break;
    case "designation":
      await authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { ...action.body, kind: "insurance_designation_pending" },
        parse: parseDesignation,
      });
      break;
    case "designation-ready":
      await authApiRequest("/api/stores/{store_id}/history/updates", {
        method: "post",
        params,
        body: { ...action.body, kind: "insurance_designation_ready" },
        parse: parseDesignation,
      });
      break;
  }
}

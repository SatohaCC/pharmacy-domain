import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const groupAssessmentItemSchema = defineOpenApiSchema<"GroupAssessmentResponse">()(
  z.object({
    id: z.string().min(1),
    regime_version: z.string().min(1),
    basis_date: z.string(),
    target_corporation_ids: z.array(z.string().min(1)),
    member_corporation_ids: z.array(z.string().min(1)),
    status: z.string(),
    created_at: z.string(),
    confirmed_at: z.string().nullable().optional(),
    confirmed_by: z.string().nullable().optional(),
    evidence: z.string().nullable().optional(),
    recorded_by: z.string().nullable().optional(),
  }),
);
export type GroupAssessmentItem = z.infer<typeof groupAssessmentItemSchema>;

export const groupAssessmentListSchema = defineOpenApiSchema<"GroupAssessmentListResponse">()(
  z.object({
    items: z.array(groupAssessmentItemSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type GroupAssessmentList = z.infer<typeof groupAssessmentListSchema>;

export const fourPointSetSchema = defineOpenApiSchema<"FourPointSetResponse">()(
  z.object({
    store_id: z.string().min(1),
    as_of: z.string(),
    recorded_as_of: z.string().nullable().optional(),
    opener_corporation_id: z.string().min(1),
    opener_corporation_name: z.string(),
    managing_pharmacist_staff_id: z.string().nullable().optional(),
    managing_pharmacist_name: z.string().nullable().optional(),
    insurance_pharmacy_code: z.string().nullable().optional(),
    confirmed_facility_standards: z.array(z.string()),
  }),
);
export type FourPointSet = z.infer<typeof fourPointSetSchema>;

export interface GroupAssessmentListFilter {
  regime_version?: string;
  basis_date?: string;
  corporation_id?: string;
}

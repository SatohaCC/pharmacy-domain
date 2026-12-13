import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const periodicReportSchema = defineOpenApiSchema<"PeriodicReportResponse">()(
  z.object({
    id: z.string().min(1),
    kind: z.string(),
    status: z.string(),
    store_id: z.string().min(1),
    target_period_start: z.string(),
    target_period_end: z.string(),
    submission_deadline: z.string(),
    recipient: z.string(),
    submission_copy_refs: z.array(z.string()),
    submitted_at: z.string().nullable().optional(),
    accepted_at: z.string().nullable().optional(),
    returned_at: z.string().nullable().optional(),
    return_reason: z.string().nullable().optional(),
    history: z.array(z.string()),
    is_accepted: z.boolean(),
  }),
);
export type PeriodicReport = z.infer<typeof periodicReportSchema>;

export const periodicReportListSchema = defineOpenApiSchema<"PeriodicReportListResponse">()(
  z.object({
    items: z.array(periodicReportSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type PeriodicReportList = z.infer<typeof periodicReportListSchema>;

const inspectionItemSchema = z.object({
  item_code: z.string(),
  item_name: z.string(),
  result: z.string(),
  note: z.string().nullable().optional(),
});

export const medicalSafetyInspectionSchema =
  defineOpenApiSchema<"MedicalSafetyInspectionResponse">()(
    z.object({
      id: z.string().min(1),
      store_id: z.string().min(1),
      target_period_start: z.string(),
      target_period_end: z.string(),
      inspected_at: z.string(),
      inspected_by: z.string(),
      guideline_ref: z.string(),
      procedure_refs: z.array(z.string()),
      findings: z.array(z.string()),
      items: z.array(inspectionItemSchema),
      has_non_compliance: z.boolean(),
    }),
  );
export type MedicalSafetyInspection = z.infer<typeof medicalSafetyInspectionSchema>;

export const medicalSafetyInspectionListSchema =
  defineOpenApiSchema<"MedicalSafetyInspectionListResponse">()(
    z.object({
      items: z.array(medicalSafetyInspectionSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type MedicalSafetyInspectionList = z.infer<typeof medicalSafetyInspectionListSchema>;

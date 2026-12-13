import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const externalSummarySchema = defineOpenApiSchema<"ExternalSummaryResponse">()(
  z.object({
    id: z.string().min(1),
    store_id: z.string().min(1),
    target_period_start: z.string(),
    target_period_end: z.string(),
    source_note: z.string(),
    confirmed_at: z.string(),
    summary_values: z.array(z.tuple([z.string(), z.string()])),
  }),
);
export type ExternalSummary = z.infer<typeof externalSummarySchema>;

export const complianceAssessmentSchema = defineOpenApiSchema<"ComplianceAssessmentResponse">()(
  z.object({
    id: z.string().min(1),
    store_id: z.string().min(1),
    requirement_version_id: z.string().min(1),
    result: z.string(),
    assessed_at: z.string(),
    assessed_by: z.string(),
    reasons: z.array(z.string()),
    evidence_refs: z.array(z.string()),
    external_summary_id: z.string().nullable().optional(),
    group_assessment_id: z.string().nullable().optional(),
    verified_evidence_ids: z.array(z.string()),
    effective_for_billing: z.boolean(),
  }),
);
export type ComplianceAssessment = z.infer<typeof complianceAssessmentSchema>;

export const complianceAssessmentListSchema =
  defineOpenApiSchema<"ComplianceAssessmentListResponse">()(
    z.object({
      items: z.array(complianceAssessmentSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type ComplianceAssessmentList = z.infer<typeof complianceAssessmentListSchema>;

export const notificationSchema = defineOpenApiSchema<"NotificationResponse">()(
  z.object({
    id: z.string().min(1),
    kind: z.string(),
    status: z.string(),
    store_id: z.string().min(1),
    requirement_version_id: z.string().min(1),
    assessment_id: z.string().nullable().optional(),
    evidence_refs: z.array(z.string()),
    applicable_from: z.string().nullable().optional(),
    applicable_to: z.string().nullable().optional(),
    submitted_at: z.string().nullable().optional(),
    confirmed_at: z.string().nullable().optional(),
    withdrawn_at: z.string().nullable().optional(),
    history: z.array(z.string()),
    effective_for_billing: z.boolean(),
  }),
);
export type FacilityNotification = z.infer<typeof notificationSchema>;

export const notificationListSchema = defineOpenApiSchema<"NotificationListResponse">()(
  z.object({
    items: z.array(notificationSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type FacilityNotificationList = z.infer<typeof notificationListSchema>;

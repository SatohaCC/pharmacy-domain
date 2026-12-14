import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const storeMasterApplicationSchema = defineOpenApiSchema<"StoreMasterApplicationResponse">()(
  z.object({
    id: z.string().min(1),
    rollout_id: z.string().min(1),
    store_id: z.string().min(1),
    corporation_id: z.string().min(1),
    status: z.string(),
    failure_reason: z.string().nullable().optional(),
    applied_at: z.string().nullable().optional(),
    recorded_at: z.string().nullable().optional(),
    recorded_by: z.string().nullable().optional(),
  }),
);
export type StoreMasterApplication = z.infer<typeof storeMasterApplicationSchema>;

export const reimbursementMasterRolloutSchema =
  defineOpenApiSchema<"ReimbursementMasterRolloutResponse">()(
    z.object({
      id: z.string().min(1),
      kind: z.string(),
      version: z.string(),
      region: z.string(),
      effective_date: z.string(),
      source_reference: z.string().nullable().optional(),
      recorded_at: z.string().nullable().optional(),
      recorded_by: z.string().nullable().optional(),
      evidence: z.string().nullable().optional(),
      store_applications: z.array(storeMasterApplicationSchema).optional(),
    }),
  );
export type ReimbursementMasterRollout = z.infer<typeof reimbursementMasterRolloutSchema>;

export const reimbursementMasterRolloutListSchema =
  defineOpenApiSchema<"ReimbursementMasterRolloutListResponse">()(
    z.object({
      items: z.array(reimbursementMasterRolloutSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type ReimbursementMasterRolloutList = z.infer<typeof reimbursementMasterRolloutListSchema>;

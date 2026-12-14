import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const retentionExportItemSchema = defineOpenApiSchema<"RetentionExportResponse">()(
  z.object({
    id: z.string().min(1),
    corporation_id: z.string().min(1),
    store_ids: z.array(z.string().min(1)),
    record_types: z.array(z.string()),
    retention_until: z.string(),
    custodian_name: z.string().min(1),
    status: z.string(),
    storage_contract_confirmed: z.boolean().optional(),
    record_counts: z.array(z.array(z.union([z.string(), z.number()]))).optional(),
    approved_by: z.string().nullable().optional(),
    approved_at: z.string().nullable().optional(),
    exported_at: z.string().nullable().optional(),
    idempotency_key: z.string().nullable().optional(),
    handed_over_at: z.string().nullable().optional(),
    received_by: z.string().nullable().optional(),
    received_at: z.string().nullable().optional(),
    restore_verified_by: z.string().nullable().optional(),
    restore_verified_at: z.string().nullable().optional(),
    evidence: z.string().nullable().optional(),
    recorded_by: z.string().nullable().optional(),
  }),
);
export type RetentionExportItem = z.infer<typeof retentionExportItemSchema>;

export const retentionExportListSchema = defineOpenApiSchema<"RetentionExportListResponse">()(
  z.object({
    items: z.array(retentionExportItemSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type RetentionExportList = z.infer<typeof retentionExportListSchema>;

export interface RetentionExportListFilter {
  corporation_id?: string;
  status?: string;
}

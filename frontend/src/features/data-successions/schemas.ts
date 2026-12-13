import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const successionItemSchema = defineOpenApiSchema<"SuccessionResponse">()(
  z.object({
    id: z.string().min(1),
    kind: z.string(),
    source_corporation_id: z.string().min(1),
    target_corporation_id: z.string().min(1),
    migration_date: z.string(),
    store_id_continuity: z.string(),
    store_ids: z.array(z.string().min(1)),
    record_types: z.array(z.string()),
    consent_policy: z.string(),
    status: z.string(),
    approved_by: z.string().nullable().optional(),
    approved_at: z.string().nullable().optional(),
    executed_at: z.string().nullable().optional(),
    idempotency_key: z.string().nullable().optional(),
    copied_store_ids: z.array(z.string()).optional(),
    pending_store_ids: z.array(z.string()).optional(),
    id_mapping: z.array(z.array(z.string())).optional(),
    evidence: z.string().nullable().optional(),
    recorded_by: z.string().nullable().optional(),
  }),
);
export type SuccessionItem = z.infer<typeof successionItemSchema>;

export const successionListSchema = defineOpenApiSchema<"SuccessionListResponse">()(
  z.object({
    items: z.array(successionItemSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type SuccessionList = z.infer<typeof successionListSchema>;

export const successionRetroactiveCheckSchema =
  defineOpenApiSchema<"SuccessionRetroactiveCheckResponse">()(
    z.object({
      allowed: z.boolean(),
    }),
  );
export type SuccessionRetroactiveCheck = z.infer<typeof successionRetroactiveCheckSchema>;

export interface SuccessionListFilter {
  corporation_id?: string;
  status?: string;
}

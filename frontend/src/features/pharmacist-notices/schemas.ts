import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const pharmacistNoticeSchema = defineOpenApiSchema<"PharmacistNoticeResponse">()(
  z.object({
    id: z.string().min(1),
    staff_id: z.string().min(1),
    store_id: z.string().min(1),
    movement_kind: z.string(),
    recipient_kind: z.string(),
    recipient: z.string(),
    effective_date: z.string(),
    submission_deadline: z.string(),
    status: z.string(),
    submission_copy_refs: z.array(z.string()),
    submitted_at: z.string().nullable().optional(),
    accepted_at: z.string().nullable().optional(),
    returned_at: z.string().nullable().optional(),
    return_reason: z.string().nullable().optional(),
    history: z.array(z.string()),
    is_accepted: z.boolean(),
  }),
);
export type PharmacistNotice = z.infer<typeof pharmacistNoticeSchema>;

export const pharmacistNoticeListSchema = defineOpenApiSchema<"PharmacistNoticeListResponse">()(
  z.object({
    items: z.array(pharmacistNoticeSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type PharmacistNoticeList = z.infer<typeof pharmacistNoticeListSchema>;

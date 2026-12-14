import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const pharmacyRecognitionSchema = defineOpenApiSchema<"PharmacyRecognitionResponse">()(
  z.object({
    id: z.string().min(1),
    store_id: z.string().min(1),
    corporation_id: z.string().min(1),
    kind: z.string(),
    authority: z.string(),
    valid_from: z.string(),
    valid_to: z.string().nullable().optional(),
    status: z.string(),
    predecessor_id: z.string().nullable().optional(),
    recorded_at: z.string(),
    evidence: z.string().nullable().optional(),
    recorded_by: z.string().nullable().optional(),
  }),
);
export type PharmacyRecognition = z.infer<typeof pharmacyRecognitionSchema>;

export const pharmacyRecognitionListSchema =
  defineOpenApiSchema<"PharmacyRecognitionListResponse">()(
    z.object({
      items: z.array(pharmacyRecognitionSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type PharmacyRecognitionList = z.infer<typeof pharmacyRecognitionListSchema>;

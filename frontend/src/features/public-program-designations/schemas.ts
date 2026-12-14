import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const publicProgramDesignationSchema =
  defineOpenApiSchema<"PublicProgramDesignationResponse">()(
    z.object({
      id: z.string().min(1),
      store_id: z.string().min(1),
      corporation_id: z.string().min(1),
      kind: z.string(),
      number: z.string(),
      authority: z.string(),
      valid_from: z.string(),
      valid_to: z.string().nullable().optional(),
      confirmed: z.boolean(),
      predecessor_id: z.string().nullable().optional(),
      recorded_at: z.string(),
      evidence: z.string().nullable().optional(),
      recorded_by: z.string().nullable().optional(),
    }),
  );
export type PublicProgramDesignation = z.infer<typeof publicProgramDesignationSchema>;

export const publicProgramDesignationListSchema =
  defineOpenApiSchema<"PublicProgramDesignationListResponse">()(
    z.object({
      items: z.array(publicProgramDesignationSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type PublicProgramDesignationList = z.infer<typeof publicProgramDesignationListSchema>;

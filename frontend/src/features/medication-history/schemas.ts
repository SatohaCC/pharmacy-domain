import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

const entriesSchema = z.record(z.string(), z.string());

const resolvedSettingsSchema = z.object({
  corporation_version: z.string().nullable(),
  store_version: z.string().nullable(),
  checklist: z.array(z.string()),
  nsips_change_policy: z.enum(["reopen", "keep_completed"]),
});

export const careEventSchema = defineOpenApiSchema<"EventView">()(
  z.object({
    id: z.string().min(1),
    store_id: z.string().min(1),
    event_type_id: z.string().min(1),
    event_type_name: z.string(),
    occurred_at: z.string(),
    version: z.number().int().nonnegative(),
    settings: resolvedSettingsSchema,
    draft: entriesSchema.nullable(),
    author_id: z.string().nullable(),
    confirmed_by: z.string().nullable(),
    confirmed_at: z.string().nullable(),
    draft_on_behalf_of_user_id: z.string().nullable().optional(),
    nsips_receipt_version: z.number().int().nullable().optional(),
    reopen_pending: z.boolean().optional(),
    nsips_change_visible: z.boolean().optional(),
  }),
);
export type CareEvent = z.infer<typeof careEventSchema>;

export const patientHistorySchema = defineOpenApiSchema<"PatientHistoryView">()(
  z.object({
    allergies: z.array(z.string()),
    adverse_reactions: z.array(z.string()),
    events: z.array(careEventSchema),
  }),
);
export type PatientHistory = z.infer<typeof patientHistorySchema>;

export const eventVersionSchema = defineOpenApiSchema<"EventVersion">()(
  z.object({
    id: z.string().min(1),
    version: z.number().int().nonnegative(),
  }),
);
export type EventVersion = z.infer<typeof eventVersionSchema>;

export const revisionSchema = defineOpenApiSchema<"RevisionView">()(
  z.object({
    id: z.string().min(1),
    event_id: z.string().min(1),
    store_id: z.string().min(1),
    author_id: z.string(),
    kind: z.enum(["addendum", "correction"]),
    reason: z.string(),
    before_entries: entriesSchema,
    entries: entriesSchema,
    recorded_at: z.string(),
    base_event_version: z.number().int().nonnegative().optional(),
    confirmed_by: z.string().nullable().optional(),
    confirmed_at: z.string().nullable().optional(),
  }),
);
export type MedicationRevision = z.infer<typeof revisionSchema>;

export const nsipsStateSchema = defineOpenApiSchema<"NsipsStateView">()(
  z.object({
    receipt_version: z.number().int().nullable(),
    reopen_pending: z.boolean(),
    change_visible: z.boolean(),
    version: z.number().int().nonnegative(),
  }),
);
export type NsipsState = z.infer<typeof nsipsStateSchema>;

export const eventLinkSchema = defineOpenApiSchema<"EventLinkView">()(
  z.object({
    id: z.string().min(1),
    source_event_id: z.string().min(1),
    target_event_id: z.string().min(1),
    relation_type: z.enum(["related", "follow_up_source"]),
    registered_by: z.string(),
    registered_at: z.string(),
  }),
);
export type CareEventLink = z.infer<typeof eventLinkSchema>;

export const handoverSchema = defineOpenApiSchema<"FollowUpHandoverView">()(
  z.object({
    record_id: z.string().min(1),
    source_event_id: z.string().min(1),
    source_store_id: z.string().min(1),
    receiving_store_id: z.string().min(1),
    receiving_event_id: z.string().min(1),
  }),
);
export type FollowUpHandover = z.infer<typeof handoverSchema>;

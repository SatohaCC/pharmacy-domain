import { z } from "zod";
import type { components } from "@/shared/lib/api/schema";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

const entriesSchema = z.record(z.string(), z.string());

const resolvedSettingsSchema = z.object({
  corporation_version: z.string().nullable(),
  store_version: z.string().nullable(),
  checklist: z.array(z.string()),
  nsips_change_policy: z.enum(["reopen", "keep_completed"]),
});

export const patientSexSchema = z.enum(["male", "female", "unknown"]);
export type PatientSex = z.infer<typeof patientSexSchema>;

export const dailyProgressStatusSchema = z.enum([
  "unstarted",
  "draft",
  "confirmed",
  "reopen_pending",
]);
export type DailyProgressStatus = z.infer<typeof dailyProgressStatusSchema>;
export type DailyProgressFilter = "all" | DailyProgressStatus;

export const patientIdentitySchema = defineOpenApiSchema<"PatientIdentityView">()(
  z.object({
    full_name: z.string(),
    full_name_kana: z.string(),
    birth_date: z.string().nullable(),
    age: z.number().int().nullable(),
    sex: patientSexSchema,
    last_visit_date: z.string().nullable(),
    public_ref: z.string().optional(),
  }),
);
export type PatientIdentity = z.infer<typeof patientIdentitySchema>;

export type PatientListInput = components["schemas"]["PatientListRequest"];
export type RegisterPatientInput = components["schemas"]["RegisterPatientRequest"];
export type NsipsIngestInput = components["schemas"]["NsipsIngestRequest"];

export const nsipsIngestResponseSchema = defineOpenApiSchema<"NsipsIngestResponse">()(
  z.object({
    file_id: z.string(),
    operation: z.enum(["create", "update", "delete"]),
    status: z.enum(["pending", "applied", "failed"]),
    reception_id: z.string().nullable().optional(),
    patient_id: z.string().nullable().optional(),
    medication_history_entry_id: z.string().nullable().optional(),
    already_applied: z.boolean().optional(),
    error_text: z.string().optional(),
  }),
);
export type NsipsIngestResponse = z.infer<typeof nsipsIngestResponseSchema>;

const patientListItemSchema = defineOpenApiSchema<"PatientListItemView">()(
  z.object({
    patient_id: z.string().min(1),
    patient: patientIdentitySchema,
    last_event_at: z.string().nullable(),
    previous_event_at: z.string().nullable(),
    own_store_record_count: z.number().int().nonnegative(),
    has_unfinalized_entry: z.boolean(),
    has_allergy_info: z.boolean(),
    has_remaining_medication_note: z.boolean(),
    has_ongoing_precaution: z.boolean(),
  }),
);

export const patientListResultSchema = defineOpenApiSchema<"PatientListResultView">()(
  z.object({
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().min(1).max(50),
    has_next: z.boolean(),
    max_limit_reached: z.boolean(),
    items: z.array(patientListItemSchema),
  }),
);

const medicationEntrySchema = defineOpenApiSchema<"MedicationEntryView">()(
  z.object({
    brand_name: z.string(),
    generic_name: z.string(),
    ingredient_name: z.string(),
  }),
);

const historyOrderSchema = z.enum(["newest_first", "oldest_first"]);
export type HistoryOrder = z.infer<typeof historyOrderSchema>;

export const personalSettingsSchema = defineOpenApiSchema<"PersonalSettingsView">()(
  z.object({ history_order: historyOrderSchema }),
);

const clinicalProfileSnapshotSchema = defineOpenApiSchema<"ClinicalProfileSnapshotView">()(
  z.object({
    allergies: z.array(z.string()),
    adverse_reactions: z.array(z.string()),
    concomitant_medications: z.array(medicationEntrySchema),
    has_ongoing_precaution: z.boolean(),
    captured_at: z.string(),
  }),
);

export const drugMatchCategorySchema = z.enum([
  "dispensed",
  "note_concomitant_otc",
  "profile_concomitant",
]);
export type DrugMatchCategory = z.infer<typeof drugMatchCategorySchema>;

const eventLinkSummarySchema = defineOpenApiSchema<"EventLinkSummaryView">()(
  z.object({
    event_ref: z.string(),
    occurred_at: z.string(),
    event_type_name: z.string(),
    relation_type: z.string(),
  }),
);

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
    public_ref: z.string().optional(),
    store_name: z.string().optional(),
    scheduled_at: z.string().nullable().optional(),
    progress_status: dailyProgressStatusSchema.optional(),
    is_future_scheduled: z.boolean().optional(),
    dispensed_medications: z.array(medicationEntrySchema).optional(),
    clinical_profile_snapshot: clinicalProfileSnapshotSchema.nullable().optional(),
    effective_entries: entriesSchema.nullable().optional(),
    has_confirmed_revisions: z.boolean().optional(),
    linked_sources: z.array(eventLinkSummarySchema).optional(),
  }),
);
export type CareEvent = z.infer<typeof careEventSchema>;

export const patientHistorySchema = defineOpenApiSchema<"PatientHistoryView">()(
  z.object({
    allergies: z.array(z.string()),
    adverse_reactions: z.array(z.string()),
    events: z.array(careEventSchema),
    patient: patientIdentitySchema.nullable().optional(),
    concomitant_medications: z.array(medicationEntrySchema).optional(),
    history_order: historyOrderSchema.optional(),
    has_ongoing_precaution: z.boolean().optional(),
  }),
);
export type PatientHistory = z.infer<typeof patientHistorySchema>;

export const dailyCareEventItemSchema = defineOpenApiSchema<"DailyCareEventItemView">()(
  z.object({
    event_id: z.string().min(1),
    patient_id: z.string().min(1),
    store_id: z.string().min(1),
    store_name: z.string(),
    event_type_id: z.string().min(1),
    event_type_name: z.string(),
    reference_at: z.string(),
    reference_time_kind: z.enum(["occurred", "scheduled"]),
    created_at: z.string(),
    progress_status: dailyProgressStatusSchema,
    is_future_scheduled: z.boolean(),
    has_previous_precaution: z.boolean(),
    patient: patientIdentitySchema,
  }),
);
export type DailyCareEventItem = z.infer<typeof dailyCareEventItemSchema>;

export const dailyCareEventsSchema = defineOpenApiSchema<"DailyCareEventsView">()(
  z.object({
    target_date: z.string(),
    is_future_date: z.boolean(),
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().positive(),
    has_next: z.boolean(),
    items: z.array(dailyCareEventItemSchema),
  }),
);
export type DailyCareEvents = z.infer<typeof dailyCareEventsSchema>;

export const patientSearchItemSchema = defineOpenApiSchema<"PatientSearchItemView">()(
  z.object({
    patient_id: z.string().min(1),
    patient: patientIdentitySchema,
    latest_event_at: z.string().nullable().optional(),
    latest_store_name: z.string().optional(),
  }),
);
export type PatientSearchItem = z.infer<typeof patientSearchItemSchema>;

export const patientSearchResultSchema = defineOpenApiSchema<"PatientSearchResultView">()(
  z.object({
    total_count: z.number().int().nonnegative(),
    has_more: z.boolean(),
    items: z.array(patientSearchItemSchema),
  }),
);
export type PatientSearchResult = z.infer<typeof patientSearchResultSchema>;
export type PatientSearchSexFilter = "all" | PatientSex;

export const drugSearchItemSchema = defineOpenApiSchema<"DrugSearchItemView">()(
  z.object({
    patient_id: z.string().min(1),
    event_id: z.string().nullable(),
    store_id: z.string().nullable(),
    store_name: z.string(),
    match_category: drugMatchCategorySchema,
    matched_medication_name: z.string(),
    recorded_date: z.string().nullable(),
    recorded_at: z.string().nullable(),
    patient: patientIdentitySchema,
  }),
);
export type DrugSearchItem = z.infer<typeof drugSearchItemSchema>;

export const drugSearchResultSchema = defineOpenApiSchema<"DrugSearchResultView">()(
  z.object({
    start_date: z.string(),
    end_date: z.string(),
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().positive(),
    has_next: z.boolean(),
    items: z.array(drugSearchItemSchema),
  }),
);
export type DrugSearchResult = z.infer<typeof drugSearchResultSchema>;

const careStatusFilterSchema = z.enum([
  "unconfirmed_today",
  "ongoing_precaution",
  "follow_up_today",
  "primary_pharmacist_consent",
  "specific_management_target",
]);

const careStatusFilterItemSchema = defineOpenApiSchema<"CareStatusFilterItemView">()(
  z.object({
    patient_id: z.string().min(1),
    patient: patientIdentitySchema,
    matched_statuses: z.array(careStatusFilterSchema).min(1),
    representative_event_id: z.string().min(1).nullable(),
    latest_event_at: z.string().nullable(),
    latest_store_name: z.string(),
  }),
);

export const careStatusFilterResultSchema = defineOpenApiSchema<"CareStatusFilterResultView">()(
  z.object({
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().min(1).max(50),
    has_next: z.boolean(),
    items: z.array(careStatusFilterItemSchema),
  }),
);

export type CareStatusFilter = z.infer<typeof careStatusFilterSchema>;
export type CareStatusFilterItem = z.infer<typeof careStatusFilterItemSchema>;
export type CareStatusFilterResult = z.infer<typeof careStatusFilterResultSchema>;
export type CareStatusFilterCriteria = {
  statuses: CareStatusFilter[];
  scopeStoreId: string;
  page: number;
  submitSeq: number;
};

const textSearchItemSchema = defineOpenApiSchema<"TextSearchItemView">()(
  z.object({
    patient_id: z.string().min(1),
    event_id: z.string().min(1),
    store_id: z.string().min(1),
    store_name: z.string(),
    event_type_id: z.string().min(1),
    event_type_name: z.string(),
    record_status: z.enum(["draft", "confirmed", "reopen_pending"]),
    recorded_at: z.string(),
    recorded_date: z.string(),
    matched_item: z.string(),
    excerpt: z.string().refine((value) => Array.from(value).length <= 120),
    patient: patientIdentitySchema,
  }),
);

export const textSearchResultSchema = defineOpenApiSchema<"TextSearchResultView">()(
  z.object({
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().min(1).max(50),
    has_next: z.boolean(),
    items: z.array(textSearchItemSchema),
  }),
);

export type TextSearchItem = z.infer<typeof textSearchItemSchema>;
export type TextSearchResult = z.infer<typeof textSearchResultSchema>;
export type TextSearchFilters = {
  query: string;
  startDate: string;
  endDate: string;
  scopeStoreId: string;
  eventTypeId: string;
};
export type TextSearchCriteria = TextSearchFilters & { page: number; submitSeq: number };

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

export const eventTypeSchema = defineOpenApiSchema<"EventTypeView">()(
  z.object({
    id: z.string().min(1),
    name: z.string(),
    custom: z.boolean(),
    active: z.boolean(),
  }),
);
export type EventType = z.infer<typeof eventTypeSchema>;

export const patientDetailProfileSchema = defineOpenApiSchema<"PatientDetailProfileView">()(
  z.object({
    public_ref: z.string(),
    full_name: z.string(),
    full_name_kana: z.string(),
    birth_date: z.string().nullable(),
    age: z.number().int().nullable(),
    sex: patientSexSchema,
    last_visit_date: z.string().nullable(),
    height_cm: z.string().nullable().optional(),
    weight_kg: z.string().nullable().optional(),
    address: z.string().optional(),
    phone: z.string().optional(),
    allergies: z.array(z.string()).optional(),
    adverse_reactions: z.array(z.string()).optional(),
    concomitant_medications: z.array(medicationEntrySchema).optional(),
    has_ongoing_precaution: z.boolean().optional(),
    version: z.number().int().positive().optional(),
  }),
);
export type PatientDetailProfile = z.infer<typeof patientDetailProfileSchema>;

export const patientDetailSchema = defineOpenApiSchema<"PatientDetailView">()(
  z.object({
    profile: patientDetailProfileSchema,
    latest_event_ref: z.string().nullable(),
    selected_event: careEventSchema.nullable(),
    is_viewing_past_reception: z.boolean(),
    events: z.array(careEventSchema),
    total_count: z.number().int().nonnegative().optional(),
    page: z.number().int().positive().optional(),
    page_size: z.number().int().positive().optional(),
    has_next: z.boolean().optional(),
    history_order: historyOrderSchema.optional(),
  }),
);
export type PatientDetail = z.infer<typeof patientDetailSchema>;

const prescriptionMatrixColumnSchema = defineOpenApiSchema<"PrescriptionMatrixColumnView">()(
  z.object({
    event_ref: z.string(),
    prescription_date: z.string(),
    occurred_at: z.string(),
    store_id: z.string(),
    store_name: z.string(),
    event_type_name: z.string(),
    is_latest: z.boolean(),
  }),
);

const prescriptionMatrixCellValueSchema = defineOpenApiSchema<"PrescriptionMatrixCellValueView">()(
  z.object({
    dosage: z.string(),
    dose_per_time: z.string(),
    frequency_per_day: z.string(),
    days: z.string(),
  }),
);
const prescriptionMatrixCellSchema = defineOpenApiSchema<"PrescriptionMatrixCellView">()(
  z.object({
    dosage: z.string(),
    dose_per_time: z.string(),
    frequency_per_day: z.string(),
    days: z.string(),
    previous: prescriptionMatrixCellValueSchema.nullable().optional(),
  }),
);
export type PrescriptionMatrixCell = z.infer<typeof prescriptionMatrixCellSchema>;

const prescriptionMatrixRowSchema = defineOpenApiSchema<"PrescriptionMatrixRowView">()(
  z.object({
    medication_name: z.string(),
    cells: z.array(prescriptionMatrixCellSchema.nullable()),
  }),
);

const prescriptionMatrixGroupSchema = defineOpenApiSchema<"PrescriptionMatrixGroupView">()(
  z.object({
    usage_label: z.string(),
    rows: z.array(prescriptionMatrixRowSchema),
  }),
);
export const prescriptionMatrixSchema = defineOpenApiSchema<"PrescriptionMatrixView">()(
  z.object({
    patient_ref: z.string(),
    columns: z.array(prescriptionMatrixColumnSchema),
    groups: z.array(prescriptionMatrixGroupSchema),
    total_confirmed_count: z.number().int().nonnegative(),
    offset: z.number().int().nonnegative(),
    has_older: z.boolean(),
    has_newer: z.boolean(),
  }),
);
export type PrescriptionMatrix = z.infer<typeof prescriptionMatrixSchema>;

const medicationUsageCategorySchema = z.enum(["dispensed", "concomitant", "otc"]);
export type MedicationUsageCategory = z.infer<typeof medicationUsageCategorySchema>;

const medicationUsageSourceSchema = z.enum(["dispensed", "profile_snapshot", "note"]);

const medicationUsageHistoryItemSchema = defineOpenApiSchema<"MedicationUsageHistoryItemView">()(
  z.object({
    event_ref: z.string(),
    recorded_date: z.string(),
    occurred_at: z.string(),
    store_id: z.string(),
    store_name: z.string(),
    event_type_name: z.string(),
    category: medicationUsageCategorySchema,
    source: medicationUsageSourceSchema,
    medication_name: z.string(),
    note_field_name: z.string().optional(),
    dosage: z.string().optional(),
    dose_per_time: z.string().optional(),
    frequency_per_day: z.string().optional(),
    days: z.string().optional(),
  }),
);
export type MedicationUsageHistoryItem = z.infer<typeof medicationUsageHistoryItemSchema>;

const medicationUsageSummarySchema = defineOpenApiSchema<"MedicationUsageSummaryView">()(
  z.object({
    medication_name: z.string(),
    category: medicationUsageCategorySchema,
    prescription_count: z.number().int().nonnegative(),
    first_prescribed_date: z.string(),
    last_prescribed_date: z.string(),
  }),
);

export const medicationUsageHistorySchema = defineOpenApiSchema<"MedicationUsageHistoryView">()(
  z.object({
    patient_ref: z.string(),
    items: z.array(medicationUsageHistoryItemSchema),
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().min(1).max(50),
    has_next: z.boolean(),
    summaries: z.array(medicationUsageSummarySchema).optional(),
  }),
);
export type MedicationUsageHistory = z.infer<typeof medicationUsageHistorySchema>;

export const labResultItemSchema = defineOpenApiSchema<"LabResultItemView">()(
  z.object({
    id: z.string().min(1),
    series_id: z.string().min(1),
    revision: z.number().int().positive(),
    store_id: z.string().min(1),
    store_name: z.string(),
    item_name: z.string(),
    lab_item_name: z.string().nullable(),
    measured_value: z.string(),
    unit: z.string(),
    measured_on: z.string(),
    source: z.string(),
    correction_reason: z.string().nullable(),
    created_at: z.string(),
    recorded_at: z.string(),
  }),
);
export type LabResultItem = z.infer<typeof labResultItemSchema>;

export const labResultListSchema = defineOpenApiSchema<"LabResultListView">()(
  z.object({
    patient_ref: z.string(),
    items: z.array(labResultItemSchema),
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().min(1).max(50),
    has_next: z.boolean(),
  }),
);
export type LabResultList = z.infer<typeof labResultListSchema>;

export type RegisterLabResultInput = components["schemas"]["RegisterLabResultRequest"];
export type CorrectLabResultInput = components["schemas"]["CorrectLabResultRequest"];

export const auditCheckStatusSchema = z.enum(["no_issue", "needs_caution", "concern"]);
export type AuditCheckStatus = z.infer<typeof auditCheckStatusSchema>;

export const prescriptionInquiryItemSchema = defineOpenApiSchema<"PrescriptionInquiryItemView">()(
  z.object({
    id: z.string().min(1),
    audit_id: z.string().min(1),
    inquired_at: z.string(),
    inquiry_content: z.string(),
    response_content: z.string().nullable(),
    prescription_changed: z.boolean(),
    recorded_at: z.string(),
  }),
);
export type PrescriptionInquiryItem = z.infer<typeof prescriptionInquiryItemSchema>;

export const prescriptionAuditItemSchema = defineOpenApiSchema<"PrescriptionAuditItemView">()(
  z.object({
    id: z.string().min(1),
    reception_ref: z.string().min(1),
    store_id: z.string().min(1),
    store_name: z.string(),
    audited_at: z.string(),
    interaction_status: auditCheckStatusSchema,
    duplication_status: auditCheckStatusSchema,
    contraindication_status: auditCheckStatusSchema,
    confirmation_summary: z.string(),
    recorded_at: z.string(),
    inquiries: z.array(prescriptionInquiryItemSchema).optional(),
  }),
);
export type PrescriptionAuditItem = z.infer<typeof prescriptionAuditItemSchema>;

export const prescriptionAuditListSchema = defineOpenApiSchema<"PrescriptionAuditListView">()(
  z.object({
    patient_ref: z.string(),
    items: z.array(prescriptionAuditItemSchema),
    total_count: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    // 安全整数範囲は数値、安全整数を超える上限なし件数は十進文字列で正確に受け取る（数値丸め回避）。
    page_size: z.union([
      z.number().int().positive(),
      z.string().regex(/^[1-9][0-9]*$/, "表示件数は正の整数で指定してください。"),
    ]),
    has_next: z.boolean(),
  }),
);
export type PrescriptionAuditList = z.infer<typeof prescriptionAuditListSchema>;

export type RegisterPrescriptionAuditInput =
  components["schemas"]["RegisterPrescriptionAuditRequest"];
export type RecordPrescriptionInquiryInput = components["schemas"]["PrescriptionInquiryRequest"];
export type UpdatePatientProfileInput = components["schemas"]["PatientProfileUpdateRequest"];
export type CreatePatientEventInput = components["schemas"]["PatientEventRequest"];

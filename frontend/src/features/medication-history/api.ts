import { authApiRequest } from "@/features/auth/api";
import type { components } from "@/shared/lib/api/schema";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type CareEvent,
  type CareEventLink,
  type CareStatusFilterResult,
  type CorrectLabResultInput,
  type CreatePatientEventInput,
  careEventSchema,
  careStatusFilterResultSchema,
  type DailyCareEvents,
  type DailyProgressFilter,
  type DrugSearchResult,
  dailyCareEventsSchema,
  drugSearchResultSchema,
  type EventType,
  type EventVersion,
  eventLinkSchema,
  eventTypeSchema,
  eventVersionSchema,
  type FollowUpHandover,
  type HistoryOrder,
  handoverSchema,
  type LabResultItem,
  type LabResultList,
  labResultItemSchema,
  labResultListSchema,
  type MedicationRevision,
  type MedicationUsageHistory,
  medicationUsageHistorySchema,
  type NsipsState,
  nsipsStateSchema,
  type PatientDetail,
  type PatientDetailProfile,
  type PatientHistory,
  type PatientListInput,
  type PatientSearchResult,
  type PatientSex,
  type PrescriptionAuditItem,
  type PrescriptionAuditList,
  type PrescriptionInquiryItem,
  type PrescriptionMatrix,
  patientDetailProfileSchema,
  patientDetailSchema,
  patientHistorySchema,
  patientIdentitySchema,
  patientListResultSchema,
  patientSearchResultSchema,
  personalSettingsSchema,
  prescriptionAuditItemSchema,
  prescriptionAuditListSchema,
  prescriptionInquiryItemSchema,
  prescriptionMatrixSchema,
  type RecordPrescriptionInquiryInput,
  type RegisterLabResultInput,
  type RegisterPatientInput,
  type RegisterPrescriptionAuditInput,
  type RegisterRemainingMedicationInput,
  type RemainingMedicationItem,
  type RemainingMedicationList,
  remainingMedicationItemSchema,
  remainingMedicationListSchema,
  revisionSchema,
  type TextSearchResult,
  textSearchResultSchema,
  type UpdatePatientProfileInput,
} from "./schemas";

const BASE = "/api/tenant/medication-history";

export function fetchPatientList(input: PatientListInput, signal: AbortSignal) {
  return authApiRequest(`${BASE}/patients/list`, {
    method: "post",
    body: input,
    signal,
    parse: (data: unknown) => parseZodResponse(patientListResultSchema, data),
  });
}

export function registerPatient(storeId: string, input: RegisterPatientInput) {
  return authApiRequest(`${BASE}/stores/{store_id}/patients`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: (data: unknown) => parseZodResponse(patientIdentitySchema, data),
  });
}

export function fetchPersonalSettings(signal: AbortSignal) {
  return authApiRequest(`${BASE}/settings/personal`, {
    method: "get",
    signal,
    parse: (data: unknown) => parseZodResponse(personalSettingsSchema, data),
  });
}

export function updatePersonalSettings(historyOrder: HistoryOrder) {
  return authApiRequest(`${BASE}/settings/personal`, {
    method: "put",
    body: { history_order: historyOrder },
    parse: (data: unknown) => parseZodResponse(personalSettingsSchema, data),
  });
}

export function importReception(
  storeId: string,
  patientId: string,
  payload: string,
): Promise<EventVersion> {
  return authApiRequest(`${BASE}/stores/{store_id}/nsips-import`, {
    method: "post",
    params: { store_id: storeId },
    body: { patient_id: patientId, payload },
    parse: (data: unknown) => parseZodResponse(eventVersionSchema, data),
  });
}

/** 選択店舗の対象日（既定 JST 当日）のイベント一覧を 1 行 1 イベントで取得する。 */
export function fetchDailyCareEvents(
  storeId: string,
  params: {
    target_date?: string;
    progress?: DailyProgressFilter;
    page?: number;
    page_size?: number;
  },
  signal?: AbortSignal,
): Promise<DailyCareEvents> {
  return authApiRequest(`${BASE}/stores/{store_id}/daily-events`, {
    method: "get",
    params: { store_id: storeId },
    query: params,
    signal,
    parse: (data: unknown) => parseZodResponse(dailyCareEventsSchema, data),
  });
}

/** 患者氏名（漢字・カナ）と補助条件で自法人の閲覧可能範囲の患者を検索する。 */
export function searchPatients(
  storeId: string,
  input: {
    query: string;
    birth_date?: string | null;
    sex?: PatientSex | null;
    scope_store_id?: string | null;
  },
  signal?: AbortSignal,
): Promise<PatientSearchResult> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/search`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    signal,
    parse: (data: unknown) => parseZodResponse(patientSearchResultSchema, data),
  });
}

/** 薬品名（販売名・一般名・成分名）で処方・調剤／頭書き併用薬／薬歴内併用薬・OTC を横断検索する。 */
export function searchMedicationHistoryByDrug(
  storeId: string,
  input: {
    query: string;
    start_date?: string | null;
    end_date?: string | null;
    scope_store_id?: string | null;
    page?: number;
    page_size?: number;
  },
  signal?: AbortSignal,
): Promise<DrugSearchResult> {
  return authApiRequest(`${BASE}/stores/{store_id}/search/by-drug`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    signal,
    parse: (data: unknown) => parseZodResponse(drugSearchResultSchema, data),
  });
}

/** 閲覧可能な店舗の患者を業務条件・患者区分で絞り込む。 */
export function filterPatientsByCareStatus(
  storeId: string,
  input: components["schemas"]["CareStatusFilterRequest"],
  signal?: AbortSignal,
): Promise<CareStatusFilterResult> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/filter-by-status`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    signal,
    parse: (data: unknown) => parseZodResponse(careStatusFilterResultSchema, data),
  });
}

/** 閲覧可能な薬歴の有効本文をキーワードで検索する。 */
export function searchMedicationHistoryByText(
  storeId: string,
  input: components["schemas"]["TextSearchRequest"],
  signal?: AbortSignal,
): Promise<TextSearchResult> {
  return authApiRequest(`${BASE}/stores/{store_id}/search/by-text`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    signal,
    parse: (data: unknown) => parseZodResponse(textSearchResultSchema, data),
  });
}

/** 患者の薬歴（頭書きとイベント一覧）を取得する。 */
export function fetchPatientHistory(
  storeId: string,
  patientId: string,
  signal?: AbortSignal,
): Promise<PatientHistory> {
  return authApiRequest(`${BASE}/stores/{store_id}/patient-history`, {
    method: "post",
    params: { store_id: storeId },
    body: { patient_id: patientId },
    signal,
    parse: (data: unknown) => parseZodResponse(patientHistorySchema, data),
  });
}

/** 下書きを記録する。 */
export function recordDraft(
  storeId: string,
  eventId: string,
  input: { version: number; entries: Record<string, string>; on_behalf_of_user_id?: string },
): Promise<EventVersion> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/draft`, {
    method: "put",
    params: { store_id: storeId, event_id: eventId },
    body: input,
    parse: (data: unknown) => parseZodResponse(eventVersionSchema, data),
  });
}

/** イベントを確定する。 */
export function confirmCareEvent(
  storeId: string,
  eventId: string,
  input: { version: number; acknowledge_missing?: boolean },
): Promise<EventVersion> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/confirm`, {
    method: "post",
    params: { store_id: storeId, event_id: eventId },
    body: input,
    parse: (data: unknown) => parseZodResponse(eventVersionSchema, data),
  });
}

/** 確定済み薬歴への追記・訂正を作成する（原記載は変更しない）。 */
export function createRevision(
  storeId: string,
  eventId: string,
  input: {
    kind: "addendum" | "correction";
    entries: Record<string, string>;
    reason: string;
    base_version: number;
  },
): Promise<MedicationRevision> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/revisions`, {
    method: "post",
    params: { store_id: storeId, event_id: eventId },
    body: input,
    parse: (data: unknown) => parseZodResponse(revisionSchema, data),
  });
}

/** 追記・訂正を実施薬剤師本人が確定する。 */
export function confirmRevision(
  storeId: string,
  eventId: string,
  revisionId: string,
): Promise<MedicationRevision> {
  return authApiRequest(
    `${BASE}/stores/{store_id}/events/{event_id}/revisions/{revision_id}/confirm`,
    {
      method: "post",
      params: { store_id: storeId, event_id: eventId, revision_id: revisionId },
      parse: (data: unknown) => parseZodResponse(revisionSchema, data),
    },
  );
}

/** 追記・訂正履歴を一覧する。 */
export function fetchRevisions(
  storeId: string,
  eventId: string,
  signal?: AbortSignal,
): Promise<MedicationRevision[]> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/revisions`, {
    method: "get",
    params: { store_id: storeId, event_id: eventId },
    signal,
    parse: (data: unknown) => parseZodResponse(revisionSchema.array(), data),
  });
}

/** NSIPS 再受信を反映する。 */
export function recordNsipsChange(
  storeId: string,
  eventId: string,
  input: { receipt_version: number; base_version: number },
): Promise<NsipsState> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/nsips-change`, {
    method: "post",
    params: { store_id: storeId, event_id: eventId },
    body: input,
    parse: (data: unknown) => parseZodResponse(nsipsStateSchema, data),
  });
}

/** 差分確認のみで再完了する。 */
export function reconfirmNsipsDifference(
  storeId: string,
  eventId: string,
  input: { receipt_version: number; base_version: number },
): Promise<NsipsState> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/nsips-recomplete`, {
    method: "post",
    params: { store_id: storeId, event_id: eventId },
    body: input,
    parse: (data: unknown) => parseZodResponse(nsipsStateSchema, data),
  });
}

/** イベント間に関連を登録する。 */
export function registerEventLink(
  storeId: string,
  input: {
    source_event_id: string;
    target_event_id: string;
    relation_type: "related" | "follow_up_source";
  },
): Promise<CareEventLink> {
  return authApiRequest(`${BASE}/stores/{store_id}/event-links`, {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: (data: unknown) => parseZodResponse(eventLinkSchema, data),
  });
}

/** イベントの関連を一覧する。 */
export function fetchEventLinks(
  storeId: string,
  eventId: string,
  signal?: AbortSignal,
): Promise<CareEventLink[]> {
  return authApiRequest(`${BASE}/stores/{store_id}/events/{event_id}/event-links`, {
    method: "get",
    params: { store_id: storeId, event_id: eventId },
    signal,
    parse: (data: unknown) => parseZodResponse(eventLinkSchema.array(), data),
  });
}

/** 選択店舗で参照可能な共通・法人独自イベント種別（停止済み含む）を取得する。 */
export function fetchStoreEventTypes(storeId: string, signal?: AbortSignal): Promise<EventType[]> {
  return authApiRequest(`${BASE}/stores/{store_id}/event-types`, {
    method: "get",
    params: { store_id: storeId },
    signal,
    parse: (data: unknown) => parseZodResponse(eventTypeSchema.array(), data),
  });
}

/** 患者詳細（公開参照キー指定）を取得する。 */
export function fetchPatientDetail(
  storeId: string,
  patientRef: string,
  params: { reception_ref?: string; page?: number; page_size?: number },
  signal?: AbortSignal,
): Promise<PatientDetail> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}`, {
    method: "get",
    params: { store_id: storeId, patient_ref: patientRef },
    query: params,
    signal,
    parse: (data: unknown) => parseZodResponse(patientDetailSchema, data),
  });
}

/** 過去処方マトリクス（閲覧権限のある店舗の確定済み実績・最大3列・遡行位置指定）を取得する。 */
export function fetchPatientPrescriptionMatrix(
  storeId: string,
  patientRef: string,
  params: { offset?: number } = {},
  signal?: AbortSignal,
): Promise<PrescriptionMatrix> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/prescription-matrix`, {
    method: "get",
    params: { store_id: storeId, patient_ref: patientRef },
    query: params,
    signal,
    parse: (data: unknown) => parseZodResponse(prescriptionMatrixSchema, data),
  });
}

/** 使用薬剤履歴（閲覧権限のある店舗の確定済み実績・項目単位ページング）を取得する。 */
export function fetchPatientMedicationUsageHistory(
  storeId: string,
  patientRef: string,
  params: { page?: number; page_size?: number },
  signal?: AbortSignal,
): Promise<MedicationUsageHistory> {
  return authApiRequest(
    `${BASE}/stores/{store_id}/patients/{patient_ref}/medication-usage-history`,
    {
      method: "get",
      params: { store_id: storeId, patient_ref: patientRef },
      query: params,
      signal,
      parse: (data: unknown) => parseZodResponse(medicationUsageHistorySchema, data),
    },
  );
}

/** 検査値履歴（閲覧権限のある店舗横断・有効値のみ・ページング）を取得する。 */
export function fetchPatientLabResults(
  storeId: string,
  patientRef: string,
  params: { page?: number; page_size?: number },
  signal?: AbortSignal,
): Promise<LabResultList> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/lab-results`, {
    method: "get",
    params: { store_id: storeId, patient_ref: patientRef },
    query: params,
    signal,
    parse: (data: unknown) => parseZodResponse(labResultListSchema, data),
  });
}

/** 検査値を新規登録する（記載権限必須・未来検査日422・重複409）。 */
export function registerPatientLabResult(
  storeId: string,
  patientRef: string,
  input: RegisterLabResultInput,
): Promise<LabResultItem> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/lab-results`, {
    method: "post",
    params: { store_id: storeId, patient_ref: patientRef },
    body: input,
    parse: (data: unknown) => parseZodResponse(labResultItemSchema, data),
  });
}

/** 検査値を追記型で訂正する（物理上書き禁止・記録元店舗のみ）。 */
export function correctPatientLabResult(
  storeId: string,
  patientRef: string,
  seriesId: string,
  input: CorrectLabResultInput,
): Promise<LabResultItem> {
  return authApiRequest(
    `${BASE}/stores/{store_id}/patients/{patient_ref}/lab-results/{series_id}/corrections`,
    {
      method: "post",
      params: { store_id: storeId, patient_ref: patientRef, series_id: seriesId },
      body: input,
      parse: (data: unknown) => parseZodResponse(labResultItemSchema, data),
    },
  );
}

/** 処方監査履歴（閲覧権限のある店舗横断・上限なしページング）を取得する。 */
export function fetchPatientPrescriptionAudits(
  storeId: string,
  patientRef: string,
  params: { page?: number; page_size?: number | string },
  signal?: AbortSignal,
): Promise<PrescriptionAuditList> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/prescription-audits`, {
    method: "get",
    params: { store_id: storeId, patient_ref: patientRef },
    // 生成型の page_size は文字列型。数値で渡された場合も十進文字列へそろえて上限なし件数を保持する。
    query: {
      page: params.page,
      page_size: params.page_size === undefined ? undefined : String(params.page_size),
    },
    signal,
    parse: (data: unknown) => parseZodResponse(prescriptionAuditListSchema, data),
  });
}

/** 処方監査を新規登録する（記載権限必須・未来日時422・同一受付重複409）。 */
export function registerPatientPrescriptionAudit(
  storeId: string,
  patientRef: string,
  input: RegisterPrescriptionAuditInput,
): Promise<PrescriptionAuditItem> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/prescription-audits`, {
    method: "post",
    params: { store_id: storeId, patient_ref: patientRef },
    body: input,
    parse: (data: unknown) => parseZodResponse(prescriptionAuditItemSchema, data),
  });
}

/** 残薬確認履歴（閲覧権限のある店舗横断・1ページ最大50件）を取得する。 */
export function fetchPatientRemainingMedications(
  storeId: string,
  patientRef: string,
  params: { page?: number; page_size?: number },
  signal?: AbortSignal,
): Promise<RemainingMedicationList> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/remaining-medications`, {
    method: "get",
    params: { store_id: storeId, patient_ref: patientRef },
    query: { page: params.page, page_size: params.page_size },
    signal,
    parse: (data: unknown) => parseZodResponse(remainingMedicationListSchema, data),
  });
}

/** 受付に対する残薬確認を新規登録する（記載権限必須・未来受付422・同一受付重複409）。 */
export function registerPatientRemainingMedication(
  storeId: string,
  patientRef: string,
  input: RegisterRemainingMedicationInput,
): Promise<RemainingMedicationItem> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/remaining-medications`, {
    method: "post",
    params: { store_id: storeId, patient_ref: patientRef },
    body: input,
    parse: (data: unknown) => parseZodResponse(remainingMedicationItemSchema, data),
  });
}

/** 処方監査に連動する疑義照会を記録する（記載権限必須・記録元店舗のみ）。 */
export function recordPatientPrescriptionInquiry(
  storeId: string,
  patientRef: string,
  auditId: string,
  input: RecordPrescriptionInquiryInput,
): Promise<PrescriptionInquiryItem> {
  return authApiRequest(
    `${BASE}/stores/{store_id}/patients/{patient_ref}/prescription-audits/{audit_id}/inquiries`,
    {
      method: "post",
      params: { store_id: storeId, patient_ref: patientRef, audit_id: auditId },
      body: input,
      parse: (data: unknown) => parseZodResponse(prescriptionInquiryItemSchema, data),
    },
  );
}

/** 患者詳細の頭書きを更新する。 */
export function updatePatientProfile(
  storeId: string,
  patientRef: string,
  input: UpdatePatientProfileInput,
): Promise<PatientDetailProfile> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/profile`, {
    method: "put",
    params: { store_id: storeId, patient_ref: patientRef },
    body: input,
    parse: (data: unknown) => parseZodResponse(patientDetailProfileSchema, data),
  });
}

/** 患者詳細から新規受付を記録する。 */
export function createPatientEvent(
  storeId: string,
  patientRef: string,
  input: CreatePatientEventInput,
): Promise<CareEvent> {
  return authApiRequest(`${BASE}/stores/{store_id}/patients/{patient_ref}/events`, {
    method: "post",
    params: { store_id: storeId, patient_ref: patientRef },
    body: input,
    parse: (data: unknown) => parseZodResponse(careEventSchema, data),
  });
}

/** フォローアップを引継ぎ先店舗へ引き継ぐ。 */
export function handoverFollowUp(
  receivingStoreId: string,
  input: { source_event_id: string; event_type_id: string; occurred_at: string },
): Promise<FollowUpHandover> {
  return authApiRequest(`${BASE}/stores/{store_id}/follow-up-handovers`, {
    method: "post",
    params: { store_id: receivingStoreId },
    body: input,
    parse: (data: unknown) => parseZodResponse(handoverSchema, data),
  });
}

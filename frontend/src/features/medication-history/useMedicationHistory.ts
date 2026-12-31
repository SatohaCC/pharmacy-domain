"use client";

import { useId } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  confirmCareEvent,
  confirmRevision,
  correctPatientLabResult,
  createPatientEvent,
  createRevision,
  fetchDailyCareEvents,
  fetchEventLinks,
  fetchPatientDetail,
  fetchPatientHistory,
  fetchPatientLabResults,
  fetchPatientList,
  fetchPatientMedicationUsageHistory,
  fetchPatientPrescriptionAudits,
  fetchPatientPrescriptionMatrix,
  fetchPatientRemainingMedications,
  fetchPersonalSettings,
  fetchRevisions,
  fetchStoreEventTypes,
  filterPatientsByCareStatus,
  handoverFollowUp,
  importReception,
  reconfirmNsipsDifference,
  recordDraft,
  recordNsipsChange,
  recordPatientPrescriptionInquiry,
  registerEventLink,
  registerPatient,
  registerPatientLabResult,
  registerPatientPrescriptionAudit,
  registerPatientRemainingMedication,
  searchMedicationHistoryByDrug,
  searchMedicationHistoryByText,
  searchPatients,
  updatePatientProfile,
  updatePersonalSettings,
} from "./api";
import type {
  CareStatusFilterCriteria,
  CorrectLabResultInput,
  CreatePatientEventInput,
  DailyProgressFilter,
  PatientListInput,
  PatientSearchSexFilter,
  RecordPrescriptionInquiryInput,
  RegisterLabResultInput,
  RegisterPatientInput,
  RegisterPrescriptionAuditInput,
  RegisterRemainingMedicationInput,
  TextSearchCriteria,
  UpdatePatientProfileInput,
} from "./schemas";

const historyKeys = {
  all: ["medication-history"] as const,
  personal: ["medication-history", "personal-settings"] as const,
  dailyEvents: (storeId: string, targetDate: string, progress: DailyProgressFilter, page: number) =>
    ["medication-history", "daily-events", storeId, targetDate, progress, page] as const,
  patientSearch: (
    storeId: string,
    params: {
      query: string;
      birthDate: string;
      sex: PatientSearchSexFilter;
      scopeStoreId: string;
      submitSeq: number;
    },
  ) =>
    [
      "medication-history",
      "patient-search",
      storeId,
      params.query,
      params.birthDate,
      params.sex,
      params.scopeStoreId,
      params.submitSeq,
    ] as const,
  drugSearch: (
    storeId: string,
    params: {
      query: string;
      startDate: string;
      endDate: string;
      scopeStoreId: string;
      page: number;
      submitSeq: number;
    },
  ) =>
    [
      "medication-history",
      "drug-search",
      storeId,
      params.query,
      params.startDate,
      params.endDate,
      params.scopeStoreId,
      params.page,
      params.submitSeq,
    ] as const,
  careStatusFilter: (storeId: string, instanceId: string, page: number, submitSeq: number) =>
    ["medication-history", "care-status-filter", storeId, instanceId, page, submitSeq] as const,
  textSearch: (storeId: string, instanceId: string, page: number, submitSeq: number) =>
    ["medication-history", "text-search", storeId, instanceId, page, submitSeq] as const,
  eventTypes: (storeId: string) => ["medication-history", "event-types", storeId] as const,
  patient: (storeId: string, patientId: string) =>
    ["medication-history", "patient", storeId, patientId] as const,
  patientDetail: (
    storeId: string,
    patientRef: string,
    receptionRef: string | null,
    page: number,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "patient-detail",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      receptionRef ?? "",
      page,
    ] as const,
  prescriptionMatrix: (
    storeId: string,
    patientRef: string,
    offset: number,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "prescription-matrix",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      offset,
    ] as const,
  medicationUsageHistory: (
    storeId: string,
    patientRef: string,
    page: number,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "medication-usage-history",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      page,
    ] as const,
  labResults: (
    storeId: string,
    patientRef: string,
    page: number,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "lab-results",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      page,
    ] as const,
  prescriptionAudits: (
    storeId: string,
    patientRef: string,
    page: number,
    pageSize: string,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "prescription-audits",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      page,
      pageSize,
    ] as const,
  remainingMedications: (
    storeId: string,
    patientRef: string,
    page: number,
    userId: string,
    sessionRevision: string,
  ) =>
    [
      "medication-history",
      "remaining-medications",
      userId,
      sessionRevision,
      storeId,
      patientRef,
      page,
    ] as const,
  revisions: (storeId: string, eventId: string) =>
    ["medication-history", "revisions", storeId, eventId] as const,
  links: (storeId: string, eventId: string) =>
    ["medication-history", "links", storeId, eventId] as const,
};

export function usePatientList(input: PatientListInput, revision: number, enabled: boolean) {
  const instanceId = useId();
  return useAppQuery({
    queryKey: [
      "medication-history",
      "patient-list",
      instanceId,
      input.store_id,
      revision,
      input.page,
    ],
    queryFn: ({ signal }) => fetchPatientList(input, signal),
    enabled,
    retry: false,
  });
}

export function useRegisterPatient(storeId: string) {
  return useAppMutation({
    mutationFn: (input: RegisterPatientInput) => registerPatient(storeId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 選択店舗の対象日（既定 JST 当日）のイベント一覧を取得する。 */
export function useDailyCareEvents(
  storeId: string,
  params: { targetDate: string; progress: DailyProgressFilter; page: number; pageSize?: number },
  enabled: boolean,
) {
  const pageSize = params.pageSize ?? 50;
  return useAppQuery({
    queryKey: historyKeys.dailyEvents(storeId, params.targetDate, params.progress, params.page),
    queryFn: ({ signal }) =>
      fetchDailyCareEvents(
        storeId,
        {
          target_date: params.targetDate,
          progress: params.progress,
          page: params.page,
          page_size: pageSize,
        },
        signal,
      ),
    enabled: enabled && storeId.trim().length > 0 && params.targetDate.trim().length > 0,
    retry: false,
  });
}

/** 患者氏名（漢字・カナ）と補助条件で患者候補を検索する。 */
export function usePatientSearch(
  storeId: string,
  params: {
    query: string;
    birthDate: string;
    sex: PatientSearchSexFilter;
    scopeStoreId: string;
    submitSeq: number;
  } | null,
) {
  return useAppQuery({
    queryKey: historyKeys.patientSearch(
      storeId,
      params ?? { query: "", birthDate: "", sex: "all", scopeStoreId: "all", submitSeq: 0 },
    ),
    queryFn: ({ signal }) =>
      searchPatients(
        storeId,
        {
          query: params?.query ?? "",
          birth_date: params?.birthDate ? params.birthDate : null,
          sex: params && params.sex !== "all" ? params.sex : null,
          scope_store_id:
            params && params.scopeStoreId !== "all" && params.scopeStoreId
              ? params.scopeStoreId
              : null,
        },
        signal,
      ),
    enabled: params !== null && storeId.trim().length > 0,
    retry: false,
  });
}

/** 薬品名（販売名・一般名・成分名）で患者・薬歴を横断検索する。 */
export function useDrugSearch(
  storeId: string,
  params: {
    query: string;
    startDate: string;
    endDate: string;
    scopeStoreId: string;
    page: number;
    submitSeq: number;
  } | null,
) {
  return useAppQuery({
    queryKey: historyKeys.drugSearch(
      storeId,
      params ?? {
        query: "",
        startDate: "",
        endDate: "",
        scopeStoreId: "all",
        page: 1,
        submitSeq: 0,
      },
    ),
    queryFn: ({ signal }) =>
      searchMedicationHistoryByDrug(
        storeId,
        {
          query: params?.query ?? "",
          start_date: params?.startDate ? params.startDate : null,
          end_date: params?.endDate ? params.endDate : null,
          scope_store_id:
            params && params.scopeStoreId !== "all" && params.scopeStoreId
              ? params.scopeStoreId
              : null,
          page: params?.page ?? 1,
          page_size: 50,
        },
        signal,
      ),
    enabled: params !== null && storeId.trim().length > 0,
    retry: false,
  });
}

export function useImportReception(onSuccess: (eventId: string, patientId: string) => void) {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientId,
      payload,
    }: {
      storeId: string;
      patientId: string;
      payload: string;
    }) => importReception(storeId, patientId, payload),
    invalidateKeys: [historyKeys.all],
    onSuccess: ({ id }, { patientId }) => onSuccess(id, patientId),
  });
}

/** 選択店舗で利用・参照可能なイベント種別一覧（停止済み独自種別を含む）を取得する。 */
export function useStoreEventTypes(storeId: string, enabled = true) {
  return useAppQuery({
    queryKey: historyKeys.eventTypes(storeId),
    queryFn: ({ signal }) => fetchStoreEventTypes(storeId, signal),
    enabled: enabled && storeId.trim().length > 0,
    retry: false,
  });
}

/** 患者詳細（公開参照キー・選択中受付・履歴ページ）を取得する。 */
export function usePatientDetail(
  storeId: string,
  patientRef: string,
  receptionRef: string | null,
  page: number,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
) {
  return useAppQuery({
    queryKey: historyKeys.patientDetail(
      storeId,
      patientRef,
      receptionRef,
      page,
      userId,
      sessionRevision,
    ),
    queryFn: ({ signal }) =>
      fetchPatientDetail(
        storeId,
        patientRef,
        {
          reception_ref: receptionRef ?? undefined,
          page,
          page_size: 50,
        },
        signal,
      ),
    enabled: enabled && storeId.trim().length > 0 && patientRef.trim().length > 0,
    // 前データ保持は同一患者・同一受付の再取得時のちらつき防止用。対象が違う前データは呼び出し側で表示しない。
    // 認証主体の切替時はクエリキーの userId・sessionRevision が変わり、認証確認中は上位シェルが内容を隠す。
    retainPreviousData: true,
    retry: false,
  });
}

/** 過去処方マトリクス（閲覧権限のある店舗の確定済み実績・最大3列・遡行位置指定）を取得する。 */
export function usePatientPrescriptionMatrix(
  storeId: string,
  patientRef: string,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
  offset = 0,
) {
  return useAppQuery({
    queryKey: historyKeys.prescriptionMatrix(storeId, patientRef, offset, userId, sessionRevision),
    queryFn: ({ signal }) =>
      fetchPatientPrescriptionMatrix(storeId, patientRef, { offset }, signal),
    enabled: enabled && storeId.trim().length > 0 && patientRef.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

/** 使用薬剤履歴（閲覧権限のある店舗の確定済み実績）を取得する。 */
export function usePatientMedicationUsageHistory(
  storeId: string,
  patientRef: string,
  page: number,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
) {
  const query = useAppQuery({
    queryKey: historyKeys.medicationUsageHistory(
      storeId,
      patientRef,
      page,
      userId,
      sessionRevision,
    ),
    queryFn: ({ signal }) =>
      fetchPatientMedicationUsageHistory(storeId, patientRef, { page, page_size: 50 }, signal),
    enabled:
      enabled && userId.length > 0 && storeId.trim().length > 0 && patientRef.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  return {
    ...query,
    data: query.data,
  };
}

/** 検査値履歴（閲覧権限のある店舗横断・有効値のみ）を取得する。 */
export function usePatientLabResults(
  storeId: string,
  patientRef: string,
  page: number,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
) {
  return useAppQuery({
    queryKey: historyKeys.labResults(storeId, patientRef, page, userId, sessionRevision),
    queryFn: ({ signal }) =>
      fetchPatientLabResults(storeId, patientRef, { page, page_size: 50 }, signal),
    enabled:
      enabled && userId.length > 0 && storeId.trim().length > 0 && patientRef.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

/** 検査値を新規登録する。 */
export function useRegisterPatientLabResult() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      input,
    }: {
      storeId: string;
      patientRef: string;
      input: RegisterLabResultInput;
    }) => registerPatientLabResult(storeId, patientRef, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 検査値を追記型で訂正する。 */
export function useCorrectPatientLabResult() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      seriesId,
      input,
    }: {
      storeId: string;
      patientRef: string;
      seriesId: string;
      input: CorrectLabResultInput;
    }) => correctPatientLabResult(storeId, patientRef, seriesId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 処方監査履歴（閲覧権限のある店舗横断・上限なしページング）を取得する。 */
export function usePatientPrescriptionAudits(
  storeId: string,
  patientRef: string,
  page: number,
  pageSize: string,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
) {
  return useAppQuery({
    queryKey: historyKeys.prescriptionAudits(
      storeId,
      patientRef,
      page,
      pageSize,
      userId,
      sessionRevision,
    ),
    queryFn: ({ signal }) =>
      fetchPatientPrescriptionAudits(storeId, patientRef, { page, page_size: pageSize }, signal),
    enabled:
      enabled && userId.length > 0 && storeId.trim().length > 0 && patientRef.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

/** 処方監査を新規登録する。 */
export function useRegisterPatientPrescriptionAudit() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      input,
    }: {
      storeId: string;
      patientRef: string;
      input: RegisterPrescriptionAuditInput;
    }) => registerPatientPrescriptionAudit(storeId, patientRef, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 残薬確認履歴（閲覧権限のある店舗横断・1ページ最大50件）を取得する。 */
export function usePatientRemainingMedications(
  storeId: string,
  patientRef: string,
  page: number,
  enabled: boolean,
  userId: string,
  sessionRevision: string,
) {
  return useAppQuery({
    queryKey: historyKeys.remainingMedications(storeId, patientRef, page, userId, sessionRevision),
    queryFn: ({ signal }) =>
      fetchPatientRemainingMedications(storeId, patientRef, { page, page_size: 50 }, signal),
    enabled:
      enabled && userId.length > 0 && storeId.trim().length > 0 && patientRef.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

/** 受付に対する残薬確認を新規登録する。 */
export function useRegisterPatientRemainingMedication() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      input,
    }: {
      storeId: string;
      patientRef: string;
      input: RegisterRemainingMedicationInput;
    }) => registerPatientRemainingMedication(storeId, patientRef, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 処方監査に連動する疑義照会を記録する。 */
export function useRecordPatientPrescriptionInquiry() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      auditId,
      input,
    }: {
      storeId: string;
      patientRef: string;
      auditId: string;
      input: RecordPrescriptionInquiryInput;
    }) => recordPatientPrescriptionInquiry(storeId, patientRef, auditId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 患者詳細の頭書きを更新する。 */
export function useUpdatePatientProfile() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      input,
    }: {
      storeId: string;
      patientRef: string;
      input: UpdatePatientProfileInput;
    }) => updatePatientProfile(storeId, patientRef, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 患者詳細から新規受付を記録する。 */
export function useCreatePatientEvent() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      patientRef,
      input,
    }: {
      storeId: string;
      patientRef: string;
      input: CreatePatientEventInput;
    }) => createPatientEvent(storeId, patientRef, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 患者の薬歴を取得する。 */
export function usePatientHistory(storeId: string, patientId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: historyKeys.patient(storeId, patientId),
    queryFn: ({ signal }) => fetchPatientHistory(storeId, patientId, signal),
    enabled: enabled && storeId.trim().length > 0 && patientId.trim().length > 0,
    retry: false,
  });
}

export function usePersonalSettings(enabled: boolean) {
  return useAppQuery({
    queryKey: historyKeys.personal,
    queryFn: ({ signal }) => fetchPersonalSettings(signal),
    enabled,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export function useUpdatePersonalSettings() {
  return useAppMutation({
    mutationFn: updatePersonalSettings,
    invalidateKeys: [["medication-history", "patient"], historyKeys.personal],
  });
}
/** 追記・訂正履歴を取得する。 */
export function useRevisions(storeId: string, eventId: string | null) {
  return useAppQuery({
    queryKey: historyKeys.revisions(storeId, eventId ?? ""),
    queryFn: ({ signal }) => fetchRevisions(storeId, eventId ?? "", signal),
    enabled: eventId !== null && eventId.length > 0,
    retry: false,
  });
}

/** イベントの関連を取得する。 */
export function useEventLinks(storeId: string, eventId: string | null) {
  return useAppQuery({
    queryKey: historyKeys.links(storeId, eventId ?? ""),
    queryFn: ({ signal }) => fetchEventLinks(storeId, eventId ?? "", signal),
    enabled: eventId !== null && eventId.length > 0,
    retry: false,
  });
}

/** 下書きを記録する。 */
export function useRecordDraft() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      input,
    }: {
      storeId: string;
      eventId: string;
      input: { version: number; entries: Record<string, string> };
    }) => recordDraft(storeId, eventId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** イベントを確定する。 */
export function useConfirmCareEvent() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      input,
    }: {
      storeId: string;
      eventId: string;
      input: { version: number; acknowledge_missing?: boolean };
    }) => confirmCareEvent(storeId, eventId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 追記・訂正を作成する。 */
export function useCreateRevision() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      input,
    }: {
      storeId: string;
      eventId: string;
      input: {
        kind: "addendum" | "correction";
        entries: Record<string, string>;
        reason: string;
        base_version: number;
      };
    }) => createRevision(storeId, eventId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 追記・訂正を確定する。 */
export function useConfirmRevision() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      revisionId,
    }: {
      storeId: string;
      eventId: string;
      revisionId: string;
    }) => confirmRevision(storeId, eventId, revisionId),
    invalidateKeys: [historyKeys.all],
  });
}

/** NSIPS 再受信を反映する。 */
export function useRecordNsipsChange() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      input,
    }: {
      storeId: string;
      eventId: string;
      input: { receipt_version: number; base_version: number };
    }) => recordNsipsChange(storeId, eventId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 差分確認のみで再完了する。 */
export function useReconfirmNsipsDifference() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      eventId,
      input,
    }: {
      storeId: string;
      eventId: string;
      input: { receipt_version: number; base_version: number };
    }) => reconfirmNsipsDifference(storeId, eventId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** イベント間に関連を登録する。 */
export function useRegisterEventLink() {
  return useAppMutation({
    mutationFn: ({
      storeId,
      input,
    }: {
      storeId: string;
      input: {
        source_event_id: string;
        target_event_id: string;
        relation_type: "related" | "follow_up_source";
      };
    }) => registerEventLink(storeId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** フォローアップを引き継ぐ。 */
export function useHandoverFollowUp() {
  return useAppMutation({
    mutationFn: ({
      receivingStoreId,
      input,
    }: {
      receivingStoreId: string;
      input: { source_event_id: string; event_type_id: string; occurred_at: string };
    }) => handoverFollowUp(receivingStoreId, input),
    invalidateKeys: [historyKeys.all],
  });
}

/** 設定済みの業務条件・患者区分で患者を抽出する。 */
export function useCareStatusFilter(storeId: string, criteria: CareStatusFilterCriteria | null) {
  const instanceId = useId();
  return useAppQuery({
    queryKey: historyKeys.careStatusFilter(
      storeId,
      instanceId,
      criteria?.page ?? 1,
      criteria?.submitSeq ?? 0,
    ),
    queryFn: ({ signal }) => {
      if (!criteria?.statuses.length) throw new Error("条件を1つ以上選択してください。");
      return filterPatientsByCareStatus(
        storeId,
        {
          statuses: criteria.statuses,
          scope_store_id: criteria.scopeStoreId || null,
          page: criteria.page,
          page_size: 50,
        },
        signal,
      );
    },
    enabled: Boolean(criteria?.statuses.length) && storeId.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

/** 薬歴の有効本文をキーワードで検索する。 */
export function useTextSearch(storeId: string, criteria: TextSearchCriteria | null) {
  const instanceId = useId();
  return useAppQuery({
    queryKey: historyKeys.textSearch(
      storeId,
      instanceId,
      criteria?.page ?? 1,
      criteria?.submitSeq ?? 0,
    ),
    queryFn: ({ signal }) =>
      searchMedicationHistoryByText(
        storeId,
        {
          query: criteria?.query ?? "",
          start_date: criteria?.startDate || null,
          end_date: criteria?.endDate || null,
          scope_store_id: criteria?.scopeStoreId || null,
          event_type_id: criteria?.eventTypeId || null,
          page: criteria?.page ?? 1,
          page_size: 50,
        },
        signal,
      ),
    enabled: criteria !== null && storeId.trim().length > 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

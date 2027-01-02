"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import {
  type AccessibleStore,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
} from "@/features/tenant-home/api";
import { ApiError } from "@/shared/lib/api/apiClient";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Tabs } from "@/shared/ui/tabs/Tabs";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import { CareStatusFilterPanel } from "./CareStatusFilterPanel";
import { DrugSearchPanel } from "./DrugSearchPanel";
import { MedicationHistoryWorkspace } from "./MedicationHistoryWorkspace";
import { normalizePatientNameQuery, PatientSearchPanel } from "./PatientSearchPanel";
import { consumePatientSelection } from "./patientSelection";
import type {
  CareStatusFilter,
  CareStatusFilterCriteria,
  DailyProgressFilter,
  PatientIdentity,
  PatientSearchSexFilter,
  TextSearchCriteria,
  TextSearchFilters,
} from "./schemas";
import { TextSearchPanel } from "./TextSearchPanel";
import { getTodayJstDateString, TodaysPatientsPanel } from "./TodaysPatientsPanel";
import {
  useCareStatusFilter,
  useConfirmCareEvent,
  useConfirmRevision,
  useCreateRevision,
  useDailyCareEvents,
  useDrugSearch,
  useEventLinks,
  useHandoverFollowUp,
  useImportReception,
  usePatientHistory,
  usePatientSearch,
  usePersonalSettings,
  useReconfirmNsipsDifference,
  useRecordDraft,
  useRecordNsipsChange,
  useRegisterEventLink,
  useRevisions,
  useStoreEventTypes,
  useTextSearch,
  useUpdatePersonalSettings,
} from "./useMedicationHistory";

function oneYearAgoDateString(jstDate: string): string {
  const [yStr, mStr, dStr] = jstDate.split("-");
  const year = Number(yStr) - 1;
  const month = Number(mStr);
  const day = Number(dStr);
  const candidate = new Date(Date.UTC(year, month - 1, day));
  if (candidate.getUTCMonth() !== month - 1) {
    return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-28`;
  }
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function validateTextSearch({ query, startDate, endDate }: TextSearchFilters): string | null {
  if (!query.trim()) return "本文キーワードを入力してください。";
  if (Array.from(query).length > 200) return "本文キーワードは200文字以内で入力してください。";
  if (startDate && endDate && startDate > endDate) {
    return "開始日は終了日以前の日付を指定してください。";
  }
  return null;
}

function errorMessage(error: unknown): string | null {
  return error instanceof Error ? error.message : null;
}

/** 薬歴業務画面のコンテナ。店舗と患者を指定して閲覧・記載・確定を行う。 */
export function MedicationHistoryContainer() {
  const auth = useScopeAuthGuard("tenant");
  const searchParams = useSearchParams();
  const requestedStores = searchParams.getAll("storeId");
  const landing = useAppQuery({
    queryKey: ["tenant", "stores", "landing", auth.user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: auth.ready && Boolean(auth.user?.id),
    retry: false,
  });

  if (!auth.ready || landing.isLoading) {
    return <Spinner size="lg" label="利用可能な店舗を確認中…" showLabel />;
  }
  if (landing.error || !landing.data) {
    return (
      <Alert tone="error" role="alert">
        {landing.errorMessage ?? "店舗情報を取得できませんでした。"}
      </Alert>
    );
  }

  const stores = landing.data.stores;
  const readableStores = stores.filter((candidate) =>
    candidate.permissions.includes("medication_history_read"),
  );
  const store =
    requestedStores.length === 1
      ? readableStores.find((candidate) => candidate.id === requestedStores[0])
      : undefined;

  return (
    <div>
      <Select
        label="店舗"
        placeholder="利用可能な店舗を選択"
        items={readableStores.map((candidate) => ({
          value: candidate.id,
          label: candidate.pharmacy_name ?? candidate.name,
        }))}
        value={store?.id ?? null}
        disabled={readableStores.length === 0}
        onValueChange={(value) => {
          if (!value || value === store?.id) return;
          const params = new URLSearchParams(window.location.search);
          params.set("storeId", value);
          window.history.pushState(null, "", `?${params.toString()}${window.location.hash}`);
        }}
      />
      {requestedStores.length > 0 && !store ? (
        <Alert tone="error" role="alert">
          指定された店舗の薬歴を閲覧できません。利用可能な店舗を選択してください。
        </Alert>
      ) : readableStores.length === 0 ? (
        <Alert tone="info">薬歴を閲覧できる店舗がありません。</Alert>
      ) : null}
      {store?.access_mode === "read_only" && (
        <Alert tone="info">この店舗の薬歴は閲覧専用です。</Alert>
      )}
      {store && auth.user && (
        <StoreMedicationHistory
          key={`${auth.user.id}:${store.id}`}
          userId={auth.user.id}
          store={store}
          availableStores={stores}
        />
      )}
    </div>
  );
}

function StoreMedicationHistory({
  userId,
  store,
  availableStores,
}: {
  userId: string;
  store: AccessibleStore;
  availableStores: readonly AccessibleStore[];
}) {
  const todayJst = getTodayJstDateString();
  const [activeTab, setActiveTab] = useState<
    "today" | "patient-search" | "drug-search" | "text-search" | "care-status-filter"
  >("today");
  const [targetDate, setTargetDate] = useState(todayJst);
  const [progressFilter, setProgressFilter] = useState<DailyProgressFilter>("all");
  const [dailyPage, setDailyPage] = useState(1);
  // タブ切替時の再マウントで入力条件と検索結果が不整合にならないよう親で保持する。
  const [searchQueryText, setSearchQueryText] = useState("");
  const [searchBirthDate, setSearchBirthDate] = useState("");
  const [searchSex, setSearchSex] = useState<PatientSearchSexFilter>("all");
  const [searchScopeStoreId, setSearchScopeStoreId] = useState("all");
  const [searchValidationError, setSearchValidationError] = useState<string | null>(null);
  const [searchCriteria, setSearchCriteria] = useState<{
    query: string;
    birthDate: string;
    sex: PatientSearchSexFilter;
    scopeStoreId: string;
    submitSeq: number;
  } | null>(null);
  const [drugQueryText, setDrugQueryText] = useState("");
  const [drugStartDate, setDrugStartDate] = useState(() => oneYearAgoDateString(todayJst));
  const [drugEndDate, setDrugEndDate] = useState(todayJst);
  const [drugScopeStoreId, setDrugScopeStoreId] = useState("all");
  const [drugPage, setDrugPage] = useState(1);
  const [drugValidationError, setDrugValidationError] = useState<string | null>(null);
  const [drugCriteria, setDrugCriteria] = useState<{
    query: string;
    startDate: string;
    endDate: string;
    scopeStoreId: string;
    page: number;
    submitSeq: number;
  } | null>(null);
  const [textFilters, setTextFilters] = useState<TextSearchFilters>({
    query: "",
    startDate: "",
    endDate: "",
    scopeStoreId: "",
    eventTypeId: "",
  });
  const [textValidationError, setTextValidationError] = useState<string | null>(null);
  const [textCriteria, setTextCriteria] = useState<TextSearchCriteria | null>(null);
  const [selectedStatuses, setSelectedStatuses] = useState<CareStatusFilter[]>([]);
  const [statusScopeStoreId, setStatusScopeStoreId] = useState("");
  const [statusValidationError, setStatusValidationError] = useState<string | null>(null);
  const [statusFilterCriteria, setStatusFilterCriteria] = useState<CareStatusFilterCriteria | null>(
    null,
  );
  const [searchedPatientId, setSearchedPatientId] = useState<string | null>(null);
  const [selectedPatientIdentity, setSelectedPatientIdentity] = useState<PatientIdentity | null>(
    null,
  );
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [receptionPayload, setReceptionPayload] = useState("");
  const [receptionError, setReceptionError] = useState<string | null>(null);
  // 患者・イベント切替時の競合（進行中mutationの遅延失敗）によるエラー再表示を防ぐ世代カウンタ。
  const [contextEpoch, setContextEpoch] = useState(0);
  const [mutationEpoch, setMutationEpoch] = useState(0);
  const [missingConfirmationTarget, setMissingConfirmationTarget] = useState<{
    storeId: string;
    eventId: string;
    version: number;
  } | null>(null);

  useEffect(() => {
    const patientId = consumePatientSelection(userId, store.id);
    if (patientId !== null) setSearchedPatientId(patientId);
  }, [userId, store.id]);

  const dailyQuery = useDailyCareEvents(
    store.id,
    { targetDate, progress: progressFilter, page: dailyPage, pageSize: 50 },
    /^\d{4}-\d{2}-\d{2}$/.test(targetDate),
  );
  const searchQuery = usePatientSearch(store.id, searchCriteria);
  const drugQuery = useDrugSearch(store.id, drugCriteria);
  const textQuery = useTextSearch(store.id, textCriteria);
  const statusQuery = useCareStatusFilter(store.id, statusFilterCriteria);
  const eventTypesQuery = useStoreEventTypes(store.id, activeTab === "text-search");
  const historyQuery = usePatientHistory(
    store.id,
    searchedPatientId ?? "",
    searchedPatientId !== null,
  );
  const personalSettings = usePersonalSettings(searchedPatientId !== null);
  const personalOrderMutation = useUpdatePersonalSettings();
  const personalOrderDenied =
    personalSettings.error instanceof ApiError && personalSettings.error.status === 403;
  const draftMutation = useRecordDraft();
  const confirmMutation = useConfirmCareEvent();
  const revisionMutation = useCreateRevision();
  const revisionConfirmMutation = useConfirmRevision();
  const nsipsMutation = useRecordNsipsChange();
  const nsipsRecompleteMutation = useReconfirmNsipsDifference();
  const linkMutation = useRegisterEventLink();
  const handoverMutation = useHandoverFollowUp();
  const importMutation = useImportReception((response) => {
    if (response.status === "failed") {
      setReceptionError(response.error_text || "受付データの取込に失敗しました。");
      return;
    }
    setReceptionError(null);
    if (response.patient_id) {
      setSearchedPatientId(response.patient_id);
    }
    if (response.reception_id) {
      setSelectedEventId(response.reception_id);
    }
    setReceptionPayload("");
  });
  const events = historyQuery.error ? [] : (historyQuery.data?.events ?? []);
  const selected = events.find((event) => event.id === selectedEventId);
  const revisionsQuery = useRevisions(store.id, selected?.id ?? null);
  const linksQuery = useEventLinks(store.id, selected?.id ?? null);

  const mutations = [
    draftMutation,
    confirmMutation,
    revisionMutation,
    revisionConfirmMutation,
    nsipsMutation,
    nsipsRecompleteMutation,
    linkMutation,
    handoverMutation,
    importMutation,
    personalOrderMutation,
  ];
  const firstError =
    mutationEpoch === contextEpoch
      ? mutations.find(
          (mutation) =>
            mutation.error instanceof Error &&
            !(
              mutation === confirmMutation &&
              mutation.error instanceof ApiError &&
              mutation.error.status === 409 &&
              mutation.error.errorCode === "CARE_CHECK_ITEMS_MISSING"
            ),
        )
      : undefined;
  const missingItemsConfirmation =
    confirmMutation.error instanceof ApiError &&
    confirmMutation.error.status === 409 &&
    confirmMutation.error.errorCode === "CARE_CHECK_ITEMS_MISSING";
  const queryError = historyQuery.error ?? revisionsQuery.error ?? linksQuery.error;
  const operationError = errorMessage(firstError?.error) ?? errorMessage(queryError);
  const isWorking = mutations.some((mutation) => mutation.isPending);

  function resetAllMutations() {
    for (const mutation of mutations) {
      mutation.reset();
    }
  }

  function startMutation() {
    resetAllMutations();
    setMutationEpoch(contextEpoch);
  }

  const isFullAccess = store.access_mode === "full";
  const isRecordStore = selected?.store_id === store.id;
  const isFutureScheduled = Boolean(selected?.is_future_scheduled);
  const canLink = isFullAccess && store.permissions.includes("medication_history_write");
  const canWrite = canLink && isRecordStore && !isFutureScheduled;
  const canConfirm =
    isFullAccess &&
    isRecordStore &&
    !isFutureScheduled &&
    store.permissions.includes("medication_history_confirm");
  const handoverStores = selected?.confirmed_at
    ? availableStores
        .filter(
          (candidate) =>
            candidate.id !== selected.store_id &&
            candidate.access_mode === "full" &&
            candidate.permissions.includes("medication_history_write"),
        )
        .map((candidate) => ({
          value: candidate.id,
          label: candidate.pharmacy_name ?? candidate.name,
        }))
    : [];

  const searchableStores = availableStores
    .filter((candidate) => candidate.permissions.includes("medication_history_read"))
    .map((candidate) => ({
      id: candidate.id,
      label: candidate.pharmacy_name ?? candidate.name,
    }));
  const activePatientIdentity =
    (historyQuery.error ? null : (historyQuery.data?.patient ?? null)) ?? selectedPatientIdentity;
  const activePatientKana = activePatientIdentity?.full_name_kana
    ? `（${activePatientIdentity.full_name_kana}）`
    : "";
  const activePatientBirth = activePatientIdentity?.birth_date
    ? ` / ${activePatientIdentity.birth_date}`
    : "";
  const activePatientLabel = `${activePatientIdentity?.full_name || "氏名未登録"}${activePatientKana}${activePatientBirth}`;

  return (
    <div>
      <Tabs
        aria-label="薬歴業務メニュー"
        value={activeTab}
        onValueChange={(nextValue) => {
          if (
            nextValue === "today" ||
            nextValue === "patient-search" ||
            nextValue === "drug-search" ||
            nextValue === "text-search" ||
            nextValue === "care-status-filter"
          ) {
            setActiveTab(nextValue);
          }
        }}
        items={[
          {
            value: "today",
            label: "本日の患者一覧",
            content: (
              <TodaysPatientsPanel
                todayJst={todayJst}
                targetDate={targetDate}
                progress={progressFilter}
                page={dailyPage}
                data={dailyQuery.error ? undefined : (dailyQuery.data ?? undefined)}
                isLoading={dailyQuery.isLoading}
                errorMessage={errorMessage(dailyQuery.error)}
                selectedEventId={selectedEventId}
                disabled={isWorking}
                onTargetDateChange={(nextDate) => {
                  setTargetDate(nextDate);
                  setDailyPage(1);
                }}
                onProgressChange={(nextProgress) => {
                  setProgressFilter(nextProgress);
                  setDailyPage(1);
                }}
                onPageChange={(nextPage) => setDailyPage(nextPage)}
                onSelectItem={(item) => {
                  if (isWorking) return;
                  resetAllMutations();
                  setContextEpoch((current) => current + 1);
                  // 内部患者IDは画面入力欄に露出せず、内部状態のみで詳細を取得する。
                  setSearchedPatientId(item.patient_id);
                  setSelectedPatientIdentity(item.patient);
                  setSelectedEventId(item.event_id);
                }}
              />
            ),
          },
          {
            value: "patient-search",
            label: "患者氏名検索",
            content: (
              <PatientSearchPanel
                stores={searchableStores}
                query={searchQueryText}
                birthDate={searchBirthDate}
                sex={searchSex}
                scopeStoreId={searchScopeStoreId}
                validationError={searchValidationError}
                data={searchQuery.error ? undefined : (searchQuery.data ?? undefined)}
                hasSearched={searchCriteria !== null}
                isLoading={searchQuery.isLoading}
                errorMessage={errorMessage(searchQuery.error)}
                selectedPatientId={searchedPatientId}
                disabled={isWorking}
                onQueryChange={(value) => {
                  setSearchQueryText(value);
                  if (searchValidationError && normalizePatientNameQuery(value).length >= 2) {
                    setSearchValidationError(null);
                  }
                }}
                onBirthDateChange={setSearchBirthDate}
                onSexChange={setSearchSex}
                onScopeStoreIdChange={setSearchScopeStoreId}
                onSubmitSearch={() => {
                  if (isWorking) return;
                  if (normalizePatientNameQuery(searchQueryText).length < 2) {
                    setSearchValidationError("患者氏名は空白を除いて2文字以上で入力してください。");
                    return;
                  }
                  setSearchValidationError(null);
                  setSearchCriteria((current) => ({
                    query: searchQueryText,
                    birthDate: searchBirthDate,
                    sex: searchSex,
                    scopeStoreId: searchScopeStoreId,
                    submitSeq: (current?.submitSeq ?? 0) + 1,
                  }));
                }}
                onSelectPatient={(item) => {
                  if (isWorking) return;
                  resetAllMutations();
                  setContextEpoch((current) => current + 1);
                  setSearchedPatientId(item.patient_id);
                  setSelectedPatientIdentity(item.patient);
                  setSelectedEventId(null);
                }}
              />
            ),
          },
          {
            value: "drug-search",
            label: "薬品名検索",
            content: (
              <DrugSearchPanel
                stores={searchableStores}
                query={drugQueryText}
                startDate={drugStartDate}
                endDate={drugEndDate}
                scopeStoreId={drugScopeStoreId}
                page={drugPage}
                validationError={drugValidationError}
                data={drugQuery.error ? undefined : (drugQuery.data ?? undefined)}
                hasSearched={drugCriteria !== null}
                isLoading={drugQuery.isLoading}
                errorMessage={errorMessage(drugQuery.error)}
                selectedEventId={selectedEventId}
                selectedPatientId={searchedPatientId}
                disabled={isWorking}
                onQueryChange={(value) => {
                  setDrugQueryText(value);
                  if (
                    drugValidationError &&
                    normalizePatientNameQuery(value).length >= 2 &&
                    (!drugStartDate || !drugEndDate || drugStartDate <= drugEndDate)
                  ) {
                    setDrugValidationError(null);
                  }
                }}
                onStartDateChange={(value) => {
                  setDrugStartDate(value);
                  if (
                    drugValidationError &&
                    normalizePatientNameQuery(drugQueryText).length >= 2 &&
                    (!value || !drugEndDate || value <= drugEndDate)
                  ) {
                    setDrugValidationError(null);
                  }
                }}
                onEndDateChange={(value) => {
                  setDrugEndDate(value);
                  if (
                    drugValidationError &&
                    normalizePatientNameQuery(drugQueryText).length >= 2 &&
                    (!drugStartDate || !value || drugStartDate <= value)
                  ) {
                    setDrugValidationError(null);
                  }
                }}
                onScopeStoreIdChange={setDrugScopeStoreId}
                onPageChange={(nextPage) => {
                  if (isWorking || !drugCriteria) return;
                  setDrugPage(nextPage);
                  setDrugCriteria((current) => (current ? { ...current, page: nextPage } : null));
                }}
                onSubmitSearch={() => {
                  if (isWorking) return;
                  if (normalizePatientNameQuery(drugQueryText).length < 2) {
                    setDrugValidationError("薬品名は空白を除いて2文字以上で入力してください。");
                    return;
                  }
                  if (drugStartDate && drugEndDate && drugStartDate > drugEndDate) {
                    setDrugValidationError("開始日は終了日以前の日付を指定してください。");
                    return;
                  }
                  setDrugValidationError(null);
                  setDrugPage(1);
                  setDrugCriteria((current) => ({
                    query: drugQueryText,
                    startDate: drugStartDate,
                    endDate: drugEndDate,
                    scopeStoreId: drugScopeStoreId,
                    page: 1,
                    submitSeq: (current?.submitSeq ?? 0) + 1,
                  }));
                }}
                onSelectItem={(item) => {
                  if (isWorking) return;
                  resetAllMutations();
                  setContextEpoch((current) => current + 1);
                  setSearchedPatientId(item.patient_id);
                  setSelectedPatientIdentity(item.patient);
                  setSelectedEventId(item.event_id);
                }}
              />
            ),
          },
          {
            value: "text-search",
            label: "本文キーワード検索",
            content: (
              <TextSearchPanel
                stores={searchableStores}
                eventTypes={eventTypesQuery.error ? undefined : (eventTypesQuery.data ?? undefined)}
                filters={textFilters}
                validationError={textValidationError}
                data={textQuery.data}
                isLoading={textQuery.isLoading}
                errorMessage={textQuery.errorMessage}
                selectedEventId={selectedEventId}
                disabled={isWorking}
                onFilterChange={(change) => {
                  const next = { ...textFilters, ...change };
                  setTextFilters(next);
                  if (textValidationError) setTextValidationError(validateTextSearch(next));
                }}
                onPageChange={(page) => {
                  if (isWorking) return;
                  setTextCriteria((current) => (current ? { ...current, page } : null));
                }}
                onSubmitSearch={() => {
                  if (isWorking) return;
                  const validation = validateTextSearch(textFilters);
                  setTextValidationError(validation);
                  if (validation) return;
                  setTextCriteria((current) => ({
                    ...textFilters,
                    page: 1,
                    submitSeq: (current?.submitSeq ?? 0) + 1,
                  }));
                }}
                onSelectItem={(item) => {
                  if (isWorking) return;
                  resetAllMutations();
                  setContextEpoch((current) => current + 1);
                  setSearchedPatientId(item.patient_id);
                  setSelectedPatientIdentity(item.patient);
                  setSelectedEventId(item.event_id);
                }}
              />
            ),
          },
          {
            value: "care-status-filter",
            label: "業務条件・患者区分抽出",
            content: (
              <CareStatusFilterPanel
                stores={searchableStores}
                selectedStatuses={selectedStatuses}
                scopeStoreId={statusScopeStoreId}
                validationError={statusValidationError}
                data={statusQuery.data}
                isLoading={statusQuery.isLoading}
                errorMessage={statusQuery.errorMessage}
                selectedPatientId={searchedPatientId}
                disabled={isWorking}
                onStatusesChange={(statuses) => {
                  setSelectedStatuses(statuses);
                  if (statuses.length > 0) setStatusValidationError(null);
                }}
                onScopeStoreIdChange={setStatusScopeStoreId}
                onPageChange={(page) => {
                  if (isWorking) return;
                  setStatusFilterCriteria((current) => (current ? { ...current, page } : null));
                }}
                onSubmit={() => {
                  if (isWorking) return;
                  if (selectedStatuses.length === 0) {
                    setStatusValidationError("条件を1つ以上選択してください。");
                    return;
                  }
                  setStatusValidationError(null);
                  setStatusFilterCriteria((current) => ({
                    statuses: selectedStatuses,
                    scopeStoreId: statusScopeStoreId,
                    page: 1,
                    submitSeq: (current?.submitSeq ?? 0) + 1,
                  }));
                }}
                onSelectPatient={(item) => {
                  if (isWorking) return;
                  resetAllMutations();
                  setContextEpoch((current) => current + 1);
                  setSearchedPatientId(item.patient_id);
                  setSelectedPatientIdentity(item.patient);
                  setSelectedEventId(item.representative_event_id);
                }}
              />
            ),
          },
        ]}
      />

      {canLink && (
        <form
          aria-label="架空のNSIPS受付の取込"
          onSubmit={(event) => {
            event.preventDefault();
            if (isWorking || !receptionPayload.trim()) return;
            let parsedInput: Parameters<typeof importMutation.mutate>[0]["input"];
            try {
              parsedInput = JSON.parse(receptionPayload) as Parameters<
                typeof importMutation.mutate
              >[0]["input"];
            } catch {
              setReceptionError("JSONの形式が正しくありません。");
              return;
            }
            setReceptionError(null);
            startMutation();
            importMutation.mutate({
              storeId: store.id,
              input: parsedInput,
            });
          }}
        >
          <p>
            {searchedPatientId
              ? `取込対象患者: ${activePatientLabel}`
              : "一覧・検索タブから対象患者を選択してください。"}
          </p>
          <Textarea
            label="架空のNSIPS受付データ"
            description="新構造のNSIPS JSON（file_name, patient, prescription, billing）を貼り付けてください。"
            value={receptionPayload}
            onValueChange={setReceptionPayload}
            maxLength={65536}
            disabled={isWorking}
            required
          />
          {receptionError && <p role="alert">{receptionError}</p>}
          <Button type="submit" disabled={isWorking || !receptionPayload.trim()}>
            架空の受付を取り込む
          </Button>
        </form>
      )}

      {historyQuery.isLoading ? (
        <Spinner size="lg" label="薬歴を読み込み中…" showLabel />
      ) : (
        <MedicationHistoryWorkspace
          key={searchedPatientId}
          selectionContextKey={searchedPatientId ?? ""}
          patient={historyQuery.error ? null : (historyQuery.data?.patient ?? null)}
          history={historyQuery.error ? null : historyQuery.data}
          canChangePersonalOrder={
            isFullAccess && !personalSettings.error && personalSettings.data !== null
          }
          personalOrderDenied={personalOrderDenied}
          onChangePersonalOrder={(order) => {
            startMutation();
            personalOrderMutation.mutate(order);
          }}
          isFutureScheduled={isFutureScheduled}
          canWrite={canWrite}
          canConfirm={canConfirm}
          canLink={canLink}
          handoverStores={handoverStores}
          events={events}
          selectedEventId={selectedEventId}
          revisions={revisionsQuery.error ? [] : (revisionsQuery.data ?? [])}
          links={linksQuery.error ? [] : (linksQuery.data ?? [])}
          isLoading={false}
          operationError={operationError}
          missingItemsConfirmation={missingItemsConfirmation}
          isWorking={isWorking}
          onSelectEvent={(eventId) => {
            if (isWorking) {
              return;
            }
            setMissingConfirmationTarget(null);
            resetAllMutations();
            setContextEpoch((current) => current + 1);
            setSelectedEventId(eventId);
          }}
          onRecordDraft={(eventId, version, text) => {
            if (!canWrite || isWorking) return;
            startMutation();
            draftMutation.mutate({
              storeId: store.id,
              eventId,
              input: { version, entries: { ...selected?.draft, SOAP: text } },
            });
          }}
          onConfirm={(eventId, version) => {
            if (!canConfirm || isWorking) return;
            const target = { storeId: store.id, eventId, version };
            setMissingConfirmationTarget(target);
            startMutation();
            confirmMutation.mutate({
              storeId: target.storeId,
              eventId: target.eventId,
              input: { version, acknowledge_missing: false },
            });
          }}
          onCancelMissingConfirm={() => {
            setMissingConfirmationTarget(null);
            confirmMutation.reset();
          }}
          onConfirmMissing={() => {
            if (!canConfirm || !missingConfirmationTarget || isWorking) return;
            const target = missingConfirmationTarget;
            setMissingConfirmationTarget(null);
            startMutation();
            confirmMutation.mutate({
              storeId: target.storeId,
              eventId: target.eventId,
              input: { version: target.version, acknowledge_missing: true },
            });
          }}
          onCreateRevision={(eventId, version, kind, text, reason) => {
            if (!canWrite || isWorking) return;
            startMutation();
            revisionMutation.mutate({
              storeId: store.id,
              eventId,
              input: { kind, entries: { SOAP: text }, reason, base_version: version },
            });
          }}
          onConfirmRevision={(eventId, revisionId) => {
            if (!canConfirm || isWorking) return;
            startMutation();
            revisionConfirmMutation.mutate({
              storeId: store.id,
              eventId,
              revisionId,
            });
          }}
          onRecordNsipsChange={(eventId, receiptVersion, baseVersion) => {
            if (!canWrite || isWorking) return;
            startMutation();
            nsipsMutation.mutate({
              storeId: store.id,
              eventId,
              input: { receipt_version: receiptVersion, base_version: baseVersion },
            });
          }}
          onReconfirmNsips={(eventId, receiptVersion, baseVersion) => {
            if (!canWrite || isWorking) return;
            startMutation();
            nsipsRecompleteMutation.mutate({
              storeId: store.id,
              eventId,
              input: { receipt_version: receiptVersion, base_version: baseVersion },
            });
          }}
          onRegisterLink={(sourceEventId, targetEventId) => {
            if (!canLink || isWorking) return;
            startMutation();
            linkMutation.mutate({
              storeId: store.id,
              input: {
                source_event_id: sourceEventId,
                target_event_id: targetEventId,
                relation_type: "related",
              },
            });
          }}
          onHandover={(sourceEventId, receivingStoreId) => {
            if (
              !handoverStores.some((candidate) => candidate.value === receivingStoreId) ||
              isWorking
            )
              return;
            startMutation();
            const occurred = new Date().toISOString();
            handoverMutation.mutate({
              receivingStoreId,
              input: {
                source_event_id: sourceEventId,
                event_type_id: "follow_up",
                occurred_at: occurred,
              },
            });
          }}
        />
      )}
    </div>
  );
}

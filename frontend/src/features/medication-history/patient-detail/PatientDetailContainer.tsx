"use client";

import * as stylex from "@stylexjs/stylex";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthSessionRevision } from "@/features/auth/useAuth";
import {
  type AccessibleStore,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
} from "@/features/tenant-home/api";
import { usePatientTabsContext } from "@/features/tenant-home/PatientTabsContext";
import {
  extractPatientRefFromPathname,
  hasDraftChanges,
  MAX_PATIENT_DETAIL_TABS,
} from "@/features/tenant-home/patientTabs";
import {
  displaySettingsKey,
  fetchDisplaySettings,
} from "@/features/tenant-home/store-settings-api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  useConfirmCareEvent,
  useCreatePatientEvent,
  usePatientDetail,
  useRecordDraft,
  useRegisterEventLink,
  useStoreEventTypes,
  useUpdatePatientProfile,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";
import {
  checklistItems,
  eventEntries,
  type PatientDetailTab,
  PatientHistoryPanel,
} from "./PatientHistoryPanel";
import { PatientLabResultsPanel } from "./PatientLabResultsPanel";
import { PatientMedicationUsageHistoryPanel } from "./PatientMedicationUsageHistoryPanel";
import { PatientPrescriptionAuditsPanel } from "./PatientPrescriptionAuditsPanel";
import { PatientPrescriptionMatrixPanel } from "./PatientPrescriptionMatrixPanel";
import { PatientProfilePanel } from "./PatientProfilePanel";
import { PatientReceptionPanel } from "./PatientReceptionPanel";

const TABS: { value: PatientDetailTab; label: string }[] = [
  { value: "timeline", label: "タイムライン" },
  { value: "summary", label: "サマリー" },
  { value: "inquiry", label: "問診・薬歴入力" },
  { value: "prescription_matrix", label: "過去処方マトリクス" },
  { value: "medication_usage_history", label: "使用薬剤履歴" },
  { value: "lab_result", label: "検査値" },
  { value: "prescription_audit", label: "処方監査" },
];

function isPatientDetailTab(value: string | undefined): value is PatientDetailTab {
  return value !== undefined && TABS.some((tab) => tab.value === value);
}

function canWriteStore(store: AccessibleStore): boolean {
  return store.access_mode === "full" && store.permissions.includes("medication_history_write");
}

function buildDetailUrl(patientRef: string, storeId: string, receptionId: string | null): string {
  const params = new URLSearchParams({ storeId });
  if (receptionId) params.set("receptionId", receptionId);
  return `/tenant/patients/${encodeURIComponent(patientRef)}?${params.toString()}`;
}

/** 患者詳細画面。URL の店舗・受付指定を単一の真実として3カラムを連動させ、タブセッションと同期する。 */
export function PatientDetailContainer({ patientRef }: { patientRef: string }) {
  const patientTabs = usePatientTabsContext();

  // 直接 URL アクセスであっても、既存タブ以外で上限5人を超えている場合は開かない。
  const isBlockedByTabLimit = Boolean(
    patientTabs &&
      !patientTabs.hasTab(patientRef) &&
      patientTabs.tabs.length >= MAX_PATIENT_DETAIL_TABS,
  );
  if (isBlockedByTabLimit) {
    // Shell 側の tabLimitError Alert と二重の role="alert" にならないよう、表示中の場合は補助テキストで案内する。
    if (patientTabs?.tabLimitError) {
      return <p>不要なタブを閉じてからもう一度開いてください。</p>;
    }
    return (
      <Alert tone="warning" role="alert">
        患者詳細タブは同時に{MAX_PATIENT_DETAIL_TABS}
        人までしか開けません。不要なタブを閉じてからもう一度開いてください。
      </Alert>
    );
  }

  // 店舗切替時は既存の各パネルの key と prevContextKey で状態をリセットするため、患者単位でマウントを保つ。
  return <PatientDetailInner key={patientRef} patientRef={patientRef} />;
}

function PatientDetailInner({ patientRef }: { patientRef: string }) {
  const tenantConsole = useTenantConsoleContext();
  const patientTabs = usePatientTabsContext();
  const searchParams = useSearchParams();
  const searchString = searchParams.toString();
  const initialTabSession = patientTabs?.getTab(patientRef);

  const [receptionId, setReceptionId] = useState<string | null>(() =>
    searchParams.get("receptionId"),
  );
  const [requestedStoreId, setRequestedStoreId] = useState<string | null>(() =>
    searchParams.get("storeId"),
  );
  const [activeTab, setActiveTab] = useState<PatientDetailTab>(() =>
    isPatientDetailTab(initialTabSession?.activeDetailTab)
      ? initialTabSession.activeDetailTab
      : "timeline",
  );
  const [page, setPage] = useState(1);
  const [draftState, setDraftState] = useState<{ key: string; entries: Record<string, string> }>({
    key: "",
    entries: {},
  });
  const latestSyncedRef = useRef(false);
  const hasRegisteredOnMountRef = useRef(false);
  const userId = tenantConsole?.currentUser.id ?? "";
  const sessionRevision = useAuthSessionRevision();

  // URL を単一の真実とし、リンク遷移で検索文字列が変わったら描画前に状態へ反映する。
  // receptionId 省略遷移では最新受付への再同期を解除する。
  const [prevSearchString, setPrevSearchString] = useState(searchString);
  let effectiveStoreId = requestedStoreId;
  if (prevSearchString !== searchString) {
    setPrevSearchString(searchString);
    const params = new URLSearchParams(searchString);
    const nextStoreId = params.get("storeId");
    const nextReceptionId = params.get("receptionId");
    effectiveStoreId = nextStoreId;
    if (nextStoreId !== requestedStoreId) setRequestedStoreId(nextStoreId);
    if (nextReceptionId !== receptionId) setReceptionId(nextReceptionId);
    if (!nextReceptionId) latestSyncedRef.current = false;
  }

  // 対象患者・店舗が切り替わったら履歴ページ番号を1ページ目へリセットする。
  const contextKey = `${patientRef}:${effectiveStoreId ?? ""}`;
  const [prevContextKey, setPrevContextKey] = useState(contextKey);
  if (prevContextKey !== contextKey) {
    setPrevContextKey(contextKey);
    if (page !== 1) setPage(1);
  }

  // ブラウザー履歴移動（戻る・進む）でも対象受付と店舗を画面へ反映する。
  useEffect(() => {
    function handlePopState() {
      const params = new URLSearchParams(window.location.search);
      setRequestedStoreId(params.get("storeId"));
      setReceptionId(params.get("receptionId"));
      if (!params.get("receptionId")) latestSyncedRef.current = false;
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const landing = useAppQuery({
    queryKey: ["tenant", "stores", "landing", userId],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    retry: false,
  });
  const stores = (landing.data?.stores ?? []).filter((candidate) =>
    candidate.permissions.includes("medication_history_read"),
  );
  const recommended = stores.find(
    (candidate) =>
      landing.data?.recommended_route === `/tenant/stores/${encodeURIComponent(candidate.id)}`,
  );
  const invalidRequestedStore =
    Boolean(requestedStoreId) && !stores.some((candidate) => candidate.id === requestedStoreId);
  const store =
    stores.find((candidate) => candidate.id === requestedStoreId) ?? recommended ?? stores[0];

  const displaySettings = useAppQuery({
    queryKey: [...displaySettingsKey, store?.id ?? ""],
    queryFn: ({ signal }) => fetchDisplaySettings(store?.id ?? "", signal),
    enabled: Boolean(store),
    retry: false,
  });
  const visibleTabs = (() => {
    const footer = displaySettings.data?.footer_display;
    if (!footer) return TABS;
    const ordered = footer
      .filter((item) => item.visible)
      .map((item) => TABS.find((tab) => tab.value === item.key))
      .filter((tab) => tab !== undefined);
    return ordered.length > 0 ? ordered : TABS;
  })();
  const effectiveTab = visibleTabs.some((tab) => tab.value === activeTab)
    ? activeTab
    : (visibleTabs[0]?.value ?? "timeline");
  const detail = usePatientDetail(
    store?.id ?? "",
    patientRef,
    receptionId,
    page,
    Boolean(store),
    userId,
    sessionRevision,
  );
  const eventTypes = useStoreEventTypes(store?.id ?? "", Boolean(store));
  const recordDraft = useRecordDraft();
  const confirmEvent = useConfirmCareEvent();
  const createEvent = useCreatePatientEvent();
  const registerEventLink = useRegisterEventLink();
  const updateProfile = useUpdatePatientProfile();

  const selectedEvent = detail.data?.selected_event ?? null;
  const latestEventRef = detail.data?.latest_event_ref ?? null;
  const savedEntries = selectedEvent ? eventEntries(selectedEvent) : {};
  // 選択中受付が変わったときだけ項目単位の記載欄を初期化する。
  // タブセッションに同一受付の未保存下書きがある場合は、サーバー版が進んでいても下書きを保護する（versionは自動更新しない）。
  const selectedKey = selectedEvent ? `${selectedEvent.id}:${selectedEvent.version}` : "";
  if (draftState.key !== selectedKey) {
    const storedDraft = patientTabs?.getTab(patientRef)?.draft ?? null;
    const canRestoreStoredDraft = Boolean(
      selectedEvent &&
        storedDraft &&
        storedDraft.eventId === selectedEvent.id &&
        hasDraftChanges(storedDraft),
    );
    const initialEntries: Record<string, string> =
      canRestoreStoredDraft && storedDraft
        ? { ...savedEntries, ...storedDraft.draftEntries }
        : selectedEvent
          ? { ...savedEntries }
          : {};
    if (selectedEvent) {
      for (const itemKey of checklistItems(selectedEvent)) {
        initialEntries[itemKey] ??= "";
      }
    }
    setDraftState({ key: selectedKey, entries: initialEntries });
  }
  const draftEntries = draftState.entries;
  const isSavingAnyDraft = recordDraft.isPending || Boolean(patientTabs?.isSavingTabs);
  function handleDraftEntryChange(itemKey: string, value: string) {
    if (patientTabs?.isSavingTabs) return;
    const nextEntries = { ...draftEntries, [itemKey]: value };
    setDraftState({ key: selectedKey, entries: nextEntries });
    if (patientTabs && selectedEvent) {
      patientTabs.setTabDraft(patientRef, {
        eventId: selectedEvent.id,
        eventStoreId: selectedEvent.store_id,
        version: selectedEvent.version,
        savedEntries: { ...savedEntries },
        draftEntries: nextEntries,
      });
    }
  }
  function handleSelectDetailTab(nextTab: PatientDetailTab) {
    setActiveTab(nextTab);
    patientTabs?.setTabActiveDetailTab(patientRef, nextTab);
  }
  // 未保存変更の有無と、確定プレビューに使う保存済み本文（チェック項目順）を求める。
  const hasUnsavedDraft = selectedEvent
    ? Object.keys({ ...savedEntries, ...draftEntries }).some(
        (itemKey) => (draftEntries[itemKey] ?? "") !== (savedEntries[itemKey] ?? ""),
      )
    : false;
  const missingChecklistItems = selectedEvent
    ? checklistItems(selectedEvent).filter(
        (itemKey) => (savedEntries[itemKey] ?? "").trim().length === 0,
      )
    : [];
  const previewText = selectedEvent
    ? [
        ...checklistItems(selectedEvent).map((itemKey) => savedEntries[itemKey] ?? ""),
        ...Object.keys(savedEntries)
          .filter((itemKey) => !checklistItems(selectedEvent).includes(itemKey))
          .map((itemKey) => savedEntries[itemKey] ?? ""),
      ].join("\n")
    : "";

  // 対象患者・受付が切り替わった直後は前データ（保持された応答）を表示せず、URL同期もしない。
  const detailData = detail.data;
  const isStaleDetail =
    detailData !== null &&
    (detailData.profile.public_ref !== patientRef ||
      (receptionId !== null && detailData.selected_event?.public_ref !== receptionId) ||
      (receptionId === null &&
        detailData.latest_event_ref !== null &&
        detailData.selected_event?.public_ref !== detailData.latest_event_ref));

  // 初回マウント時のみタブを登録し、以降の詳細再取得では既存タブのメタ情報同期だけを行って閉じたタブの復活を防ぐ。
  const registerOrSyncTab = patientTabs?.registerOrSyncTab;
  const syncTabMeta = patientTabs?.syncTabMeta;
  const setTabReceptionId = patientTabs?.setTabReceptionId;
  useEffect(() => {
    if (!store || !detailData || isStaleDetail) {
      return;
    }
    const tabInput = {
      patientRef,
      storeId: store.id,
      label: detailData.profile.full_name || "氏名未登録",
      receptionId: detailData.selected_event?.public_ref ?? null,
    };
    if (!hasRegisteredOnMountRef.current) {
      hasRegisteredOnMountRef.current = true;
      registerOrSyncTab?.(tabInput);
      return;
    }
    syncTabMeta?.(tabInput);
  }, [detailData, isStaleDetail, patientRef, registerOrSyncTab, store, syncTabMeta]);

  // receptionId 未指定時は最新の実績受付へ URL を同期する（実績0件なら付与しない）。
  const getIntendedPathname = patientTabs?.getIntendedPathname;
  useEffect(() => {
    if (
      !store ||
      receptionId !== null ||
      !detailData ||
      isStaleDetail ||
      !latestEventRef ||
      latestSyncedRef.current
    ) {
      return;
    }
    // 別画面・別患者へのクライアント遷移が進行中の場合は replaceState による遷移キャンセルを防ぐ。
    if (extractPatientRefFromPathname(window.location.pathname) !== patientRef) {
      return;
    }
    const intendedPathname = getIntendedPathname?.() ?? null;
    if (
      intendedPathname !== null &&
      extractPatientRefFromPathname(intendedPathname) !== patientRef
    ) {
      return;
    }
    latestSyncedRef.current = true;
    const url = buildDetailUrl(patientRef, store.id, latestEventRef);
    window.history.replaceState(null, "", url);
    setReceptionId(latestEventRef);
    setTabReceptionId?.(patientRef, latestEventRef);
  }, [
    detailData,
    getIntendedPathname,
    isStaleDetail,
    latestEventRef,
    patientRef,
    receptionId,
    setTabReceptionId,
    store,
  ]);

  function selectReception(nextRef: string) {
    if (!store || isSavingAnyDraft) return;
    if (nextRef !== receptionId) {
      patientTabs?.setTabDraft(patientRef, null);
    }
    latestSyncedRef.current = true;
    window.history.pushState(null, "", buildDetailUrl(patientRef, store.id, nextRef));
    setReceptionId(nextRef);
    setTabReceptionId?.(patientRef, nextRef);
  }

  if (landing.isLoading) {
    return <Spinner size="lg" label="利用可能な店舗を確認中…" showLabel />;
  }
  if (landing.error || !landing.data) {
    return (
      <Alert tone="error" role="alert">
        {landing.errorMessage ?? "店舗情報を取得できませんでした。"}
      </Alert>
    );
  }
  if (invalidRequestedStore || !store) {
    return (
      <Alert tone="error" role="alert">
        指定された店舗の患者情報を利用する権限がありません。
      </Alert>
    );
  }
  if (isStaleDetail) {
    return <Spinner size="lg" label="患者詳細を読み込み中…" showLabel />;
  }
  if (detail.isLoading) {
    return <Spinner size="lg" label="患者詳細を読み込み中…" showLabel />;
  }
  if (detail.error || !detail.data) {
    return (
      <Alert tone="error" role="alert">
        {detail.errorMessage ?? "患者詳細を取得できませんでした。"}
      </Alert>
    );
  }

  const patientDetail = detail.data;
  const tabSaveError = patientTabs?.getTab(patientRef)?.saveError ?? null;
  const storedTabDraft = patientTabs?.getTab(patientRef)?.draft ?? null;
  const hasDraftVersionConflict = Boolean(
    selectedEvent &&
      storedTabDraft &&
      storedTabDraft.eventId === selectedEvent.id &&
      storedTabDraft.version !== selectedEvent.version &&
      hasDraftChanges(storedTabDraft),
  );
  const hasOtherAlert = Boolean(patientTabs?.tabActionError || tabSaveError);
  const canWrite = canWriteStore(store);
  const isReadOnly = store.access_mode === "read_only";
  // 記載・確定は表示対象店舗の利用モードと、対象受付の記録元店舗の権限・状態で判定する。
  const recordStore = selectedEvent
    ? landing.data.stores.find((candidate) => candidate.id === selectedEvent.store_id)
    : undefined;
  const isFutureScheduled = Boolean(selectedEvent?.is_future_scheduled);
  const canWriteDraft = Boolean(
    selectedEvent &&
      store.access_mode === "full" &&
      recordStore &&
      recordStore.access_mode === "full" &&
      recordStore.permissions.includes("medication_history_write") &&
      selectedEvent.confirmed_at === null &&
      !isFutureScheduled,
  );
  const canConfirm = Boolean(
    selectedEvent &&
      store.access_mode === "full" &&
      recordStore &&
      recordStore.access_mode === "full" &&
      recordStore.permissions.includes("medication_history_confirm") &&
      selectedEvent.confirmed_at === null &&
      !isFutureScheduled,
  );

  const pageTitle = patientDetail.profile.full_name || "氏名未登録";
  const sexLabel =
    patientDetail.profile.sex === "male"
      ? "男性"
      : patientDetail.profile.sex === "female"
        ? "女性"
        : "不明";
  const ageSuffix =
    patientDetail.profile.age !== null && patientDetail.profile.age !== undefined
      ? `（${patientDetail.profile.age}歳）`
      : "";

  return (
    <div {...stylex.props(styles.root)}>
      <div {...stylex.props(styles.patientHeader)}>
        <h1 {...stylex.props(styles.patientTitle)}>{pageTitle}</h1>
        <div {...stylex.props(styles.patientMeta)}>
          {patientDetail.profile.full_name_kana && (
            <span>{patientDetail.profile.full_name_kana}</span>
          )}
          <span>
            {patientDetail.profile.birth_date ?? "生年月日未設定"}
            {ageSuffix}
          </span>
          <span>{sexLabel}</span>
          <span>
            身長:{" "}
            {patientDetail.profile.height_cm ? `${patientDetail.profile.height_cm}cm` : "未設定"}
          </span>
          <span>
            体重:{" "}
            {patientDetail.profile.weight_kg ? `${patientDetail.profile.weight_kg}kg` : "未設定"}
          </span>
        </div>
      </div>
      {tabSaveError &&
        (patientTabs?.tabActionError ? (
          <p {...stylex.props(styles.mutedText)}>
            この患者の下書き保存に失敗しました: {tabSaveError}
          </p>
        ) : (
          <Alert tone="error" role="alert">
            この患者の下書き保存に失敗しました: {tabSaveError}
          </Alert>
        ))}
      {hasDraftVersionConflict &&
        (hasOtherAlert ? (
          <p {...stylex.props(styles.mutedText)}>
            他の画面または担当者によりサーバー側の薬歴が更新されています。未保存の下書きは保持していますので、内容を確認してから保存し直してください。
          </p>
        ) : (
          <Alert tone="warning" role="alert">
            他の画面または担当者によりサーバー側の薬歴が更新されています。未保存の下書きは保持していますので、内容を確認してから保存し直してください。
          </Alert>
        ))}
      <div {...stylex.props(styles.columns)}>
        <section {...stylex.props(styles.panel)} aria-label="患者プロフィール">
          <PatientProfilePanel
            profile={patientDetail.profile}
            canWrite={canWrite}
            isReadOnly={isReadOnly}
            isSaving={updateProfile.isPending}
            saveError={updateProfile.errorMessage}
            onSave={(input, onSuccess) =>
              updateProfile.mutate({ storeId: store.id, patientRef, input }, { onSuccess })
            }
            onEditStart={() => updateProfile.reset()}
          />
        </section>
        <section {...stylex.props(styles.panel)} aria-label="履歴表示">
          <div
            role="tabpanel"
            id="patient-detail-center-panel"
            aria-labelledby={`patient-detail-tab-${effectiveTab}`}
          >
            {effectiveTab === "inquiry" && displaySettings.data && (
              <section aria-label="店舗マスタ">
                {displaySettings.data.masters.lab_items.length > 0 && (
                  <p>
                    検査値:{" "}
                    {displaySettings.data.masters.lab_items
                      .map((item) => {
                        const unit = item.unit ? `（${item.unit}）` : "";
                        const range = item.low || item.high ? ` ${item.low}〜${item.high}` : "";
                        return `${item.name}${unit}${range}`;
                      })
                      .join("、")}
                  </p>
                )}
                {displaySettings.data.masters.questionnaire_items.length > 0 && (
                  <p>問診票: {displaySettings.data.masters.questionnaire_items.join("、")}</p>
                )}
                {displaySettings.data.masters.current_entry_fields.length > 0 && (
                  <p>今回記載欄: {displaySettings.data.masters.current_entry_fields.join("、")}</p>
                )}
              </section>
            )}
            {effectiveTab === "prescription_audit" ? (
              <PatientPrescriptionAuditsPanel
                key={`${userId}:${sessionRevision}:${store.id}:${patientRef}`}
                storeId={store.id}
                patientRef={patientRef}
                userId={userId}
                sessionRevision={sessionRevision}
                canWrite={canWrite}
                isReadOnly={isReadOnly}
                selectedReceptionRef={selectedEvent?.public_ref ?? null}
                selectedReceptionStoreId={selectedEvent?.store_id ?? null}
                enabled
              />
            ) : effectiveTab === "lab_result" ? (
              <PatientLabResultsPanel
                key={`${userId}:${sessionRevision}:${store.id}:${patientRef}`}
                storeId={store.id}
                patientRef={patientRef}
                userId={userId}
                sessionRevision={sessionRevision}
                canWrite={canWrite}
                isReadOnly={isReadOnly}
                labItems={displaySettings.data?.masters.lab_items ?? []}
                enabled
              />
            ) : effectiveTab === "medication_usage_history" ? (
              <PatientMedicationUsageHistoryPanel
                key={`${userId}:${sessionRevision}:${store.id}:${patientRef}`}
                storeId={store.id}
                patientRef={patientRef}
                userId={userId}
                sessionRevision={sessionRevision}
                enabled
              />
            ) : effectiveTab === "prescription_matrix" ? (
              <PatientPrescriptionMatrixPanel
                key={`${userId}:${sessionRevision}:${store.id}:${patientRef}`}
                storeId={store.id}
                patientRef={patientRef}
                userId={userId}
                sessionRevision={sessionRevision}
                enabled
              />
            ) : (
              <PatientHistoryPanel
                detail={patientDetail}
                storeId={store.id}
                tab={effectiveTab}
                canWrite={canWriteDraft}
                draftEntries={draftEntries}
                onDraftEntryChange={handleDraftEntryChange}
                onSelectReception={selectReception}
                onSaveDraft={() => {
                  if (!selectedEvent || !canWriteDraft || isSavingAnyDraft) return;
                  const submittedEntries = { ...savedEntries, ...draftEntries };
                  recordDraft.mutate(
                    {
                      storeId: selectedEvent.store_id,
                      eventId: selectedEvent.id,
                      input: {
                        version: selectedEvent.version,
                        entries: submittedEntries,
                      },
                    },
                    {
                      onSuccess: (updated) => {
                        patientTabs?.markTabDraftSaved(
                          patientRef,
                          selectedEvent.id,
                          updated.version,
                          submittedEntries,
                        );
                      },
                    },
                  );
                }}
                isSavingDraft={isSavingAnyDraft}
                draftError={recordDraft.errorMessage}
              />
            )}
            {effectiveTab !== "prescription_matrix" &&
              effectiveTab !== "medication_usage_history" &&
              effectiveTab !== "lab_result" &&
              effectiveTab !== "prescription_audit" &&
              patientDetail.has_next && (
                <div {...stylex.props(styles.actions)}>
                  <Button variant="text" onClick={() => setPage((current) => current + 1)}>
                    次のページへ
                  </Button>
                </div>
              )}
            {effectiveTab !== "prescription_matrix" &&
              effectiveTab !== "medication_usage_history" &&
              effectiveTab !== "lab_result" &&
              effectiveTab !== "prescription_audit" &&
              page > 1 && (
                <div {...stylex.props(styles.actions)}>
                  <Button
                    variant="text"
                    onClick={() => setPage((current) => Math.max(1, current - 1))}
                  >
                    前のページへ
                  </Button>
                </div>
              )}
          </div>
        </section>
        <section {...stylex.props(styles.panel)} aria-label="今回処方・薬歴確認">
          <PatientReceptionPanel
            detail={patientDetail}
            canWrite={canWrite}
            canConfirm={canConfirm}
            previewText={previewText}
            hasUnsavedDraft={hasUnsavedDraft}
            missingChecklistItems={missingChecklistItems}
            eventTypes={eventTypes.data ?? []}
            onBackToLatest={() => {
              if (patientDetail.latest_event_ref) selectReception(patientDetail.latest_event_ref);
            }}
            onConfirm={(acknowledgeMissing) => {
              if (!selectedEvent || !canConfirm || hasUnsavedDraft) return;
              confirmEvent.mutate({
                storeId: selectedEvent.store_id,
                eventId: selectedEvent.id,
                input: {
                  version: selectedEvent.version,
                  acknowledge_missing: acknowledgeMissing,
                },
              });
            }}
            isConfirming={confirmEvent.isPending}
            confirmError={confirmEvent.errorMessage}
            onCreateEvent={(input, onSuccess) =>
              createEvent.mutate(
                { storeId: store.id, patientRef, input },
                {
                  onSuccess: (created) => {
                    if (created.public_ref && !created.is_future_scheduled) {
                      selectReception(created.public_ref);
                    }
                    onSuccess?.();
                  },
                },
              )
            }
            isCreating={createEvent.isPending}
            createError={createEvent.errorMessage}
            onLinkEvent={(input, onSuccess) =>
              registerEventLink.mutate({ storeId: store.id, input }, { onSuccess })
            }
            isLinking={registerEventLink.isPending}
            linkError={registerEventLink.errorMessage}
          />
        </section>
      </div>
      <footer {...stylex.props(styles.footer)}>
        <div
          {...stylex.props(styles.footerBar)}
          role="tablist"
          aria-label="患者詳細機能バー"
          onKeyDown={(event) => {
            if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) return;
            const tabElements = Array.from(
              event.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]'),
            );
            if (tabElements.length === 0) return;
            const focusedIndex = tabElements.indexOf(document.activeElement as HTMLElement);
            const currentIndex =
              focusedIndex !== -1
                ? focusedIndex
                : visibleTabs.findIndex((tab) => tab.value === effectiveTab);
            let nextIndex = currentIndex;
            if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % visibleTabs.length;
            else if (event.key === "ArrowLeft")
              nextIndex = (currentIndex - 1 + visibleTabs.length) % visibleTabs.length;
            else if (event.key === "Home") nextIndex = 0;
            else nextIndex = tabElements.length - 1;
            const nextTab = visibleTabs[nextIndex];
            if (!nextTab) return;
            event.preventDefault();
            handleSelectDetailTab(nextTab.value);
            tabElements[nextIndex]?.focus();
          }}
        >
          {visibleTabs.map((tab) => (
            <Button
              key={tab.value}
              id={`patient-detail-tab-${tab.value}`}
              role="tab"
              aria-selected={effectiveTab === tab.value}
              aria-controls="patient-detail-center-panel"
              variant={effectiveTab === tab.value ? "filled" : "text"}
              style={styles.tab}
              onClick={() => handleSelectDetailTab(tab.value)}
            >
              {tab.label}
            </Button>
          ))}
        </div>
      </footer>
    </div>
  );
}

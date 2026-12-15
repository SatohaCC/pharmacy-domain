"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { MedicationHistoryWorkspace } from "./MedicationHistoryWorkspace";
import {
  useConfirmCareEvent,
  useConfirmRevision,
  useCreateCareEvent,
  useCreateRevision,
  useEventLinks,
  useHandoverFollowUp,
  usePatientHistory,
  useReconfirmNsipsDifference,
  useRecordDraft,
  useRecordNsipsChange,
  useRegisterEventLink,
  useRevisions,
} from "./useMedicationHistory";

const styles = stylex.create({
  field: { display: "flex", flexDirection: "column", gap: 4, marginBottom: 12, maxWidth: 480 },
});

function errorMessage(error: unknown): string | null {
  return error instanceof Error ? error.message : null;
}

/** 薬歴業務画面のコンテナ。店舗と患者を指定して閲覧・記載・確定を行う。 */
export function MedicationHistoryContainer() {
  const auth = useScopeAuthGuard("tenant");
  const [storeId, setStoreId] = useState("");
  const [patientId, setPatientId] = useState("");
  const [searched, setSearched] = useState<{ storeId: string; patientId: string } | null>(null);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  // 患者・イベント切替時の競合（進行中mutationの遅延失敗）によるエラー再表示を防ぐ世代カウンタ。
  const [contextEpoch, setContextEpoch] = useState(0);
  const [mutationEpoch, setMutationEpoch] = useState(0);

  const historyQuery = usePatientHistory(
    searched?.storeId ?? "",
    searched?.patientId ?? "",
    auth.ready && searched !== null,
  );
  const createMutation = useCreateCareEvent();
  const draftMutation = useRecordDraft();
  const confirmMutation = useConfirmCareEvent();
  const revisionMutation = useCreateRevision();
  const revisionConfirmMutation = useConfirmRevision();
  const nsipsMutation = useRecordNsipsChange();
  const nsipsRecompleteMutation = useReconfirmNsipsDifference();
  const linkMutation = useRegisterEventLink();
  const handoverMutation = useHandoverFollowUp();
  const revisionsQuery = useRevisions(searched?.storeId ?? "", auth.ready ? selectedEventId : null);
  const linksQuery = useEventLinks(searched?.storeId ?? "", auth.ready ? selectedEventId : null);

  const mutations = [
    createMutation,
    draftMutation,
    confirmMutation,
    revisionMutation,
    revisionConfirmMutation,
    nsipsMutation,
    nsipsRecompleteMutation,
    linkMutation,
    handoverMutation,
  ];
  const firstError =
    mutationEpoch === contextEpoch
      ? mutations.find((mutation) => mutation.error instanceof Error)
      : undefined;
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

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <div>
      <form
        aria-label="薬歴の検索"
        onSubmit={(event) => {
          event.preventDefault();
          if (isWorking) {
            return;
          }
          resetAllMutations();
          setContextEpoch((current) => current + 1);
          setSelectedEventId(null);
          setSearched({ storeId: storeId.trim(), patientId: patientId.trim() });
        }}
      >
        <label {...stylex.props(styles.field)}>
          店舗ID
          <input
            aria-label="店舗ID"
            value={storeId}
            onChange={(event) => setStoreId(event.target.value)}
          />
        </label>
        <label {...stylex.props(styles.field)}>
          患者ID
          <input
            aria-label="患者ID"
            value={patientId}
            onChange={(event) => setPatientId(event.target.value)}
          />
        </label>
        <button type="submit" disabled={isWorking}>
          薬歴を検索
        </button>
      </form>

      {historyQuery.isLoading ? (
        <Spinner size="lg" label="薬歴を読み込み中…" showLabel />
      ) : (
        <MedicationHistoryWorkspace
          selectionContextKey={searched ? `${searched.storeId}:${searched.patientId}` : ""}
          events={historyQuery.data?.events ?? []}
          selectedEventId={selectedEventId}
          revisions={revisionsQuery.data ?? []}
          links={linksQuery.data ?? []}
          isLoading={false}
          operationError={operationError}
          isWorking={isWorking}
          onSelectEvent={(eventId) => {
            if (isWorking) {
              return;
            }
            resetAllMutations();
            setContextEpoch((current) => current + 1);
            setSelectedEventId(eventId);
          }}
          onRecordDraft={(eventId, version, text) => {
            startMutation();
            draftMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              input: { version, entries: { SOAP: text } },
            });
          }}
          onConfirm={(eventId, version) => {
            startMutation();
            confirmMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              input: { version, acknowledge_missing: true },
            });
          }}
          onCreateRevision={(eventId, version, kind, text, reason) => {
            startMutation();
            revisionMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              input: { kind, entries: { SOAP: text }, reason, base_version: version },
            });
          }}
          onConfirmRevision={(eventId, revisionId) => {
            startMutation();
            revisionConfirmMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              revisionId,
            });
          }}
          onRecordNsipsChange={(eventId, receiptVersion, baseVersion) => {
            startMutation();
            nsipsMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              input: { receipt_version: receiptVersion, base_version: baseVersion },
            });
          }}
          onReconfirmNsips={(eventId, receiptVersion, baseVersion) => {
            startMutation();
            nsipsRecompleteMutation.mutate({
              storeId: searched?.storeId ?? "",
              eventId,
              input: { receipt_version: receiptVersion, base_version: baseVersion },
            });
          }}
          onRegisterLink={(sourceEventId, targetEventId) => {
            startMutation();
            linkMutation.mutate({
              storeId: searched?.storeId ?? "",
              input: {
                source_event_id: sourceEventId,
                target_event_id: targetEventId,
                relation_type: "related",
              },
            });
          }}
          onHandover={(sourceEventId, receivingStoreId) => {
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

"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import type { CreatePatientEventInput, EventType, PatientDetail } from "../schemas";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";
import { datetimeLocalToJstIso, eventEntries, formatJstDate } from "./PatientHistoryPanel";

/** 患者詳細の右カラム（今回処方・薬歴確認と確定・新規受付の入口）。 */
export function PatientReceptionPanel({
  detail,
  canWrite,
  canConfirm,
  previewText,
  hasUnsavedDraft,
  missingChecklistItems,
  eventTypes,
  onBackToLatest,
  onConfirm,
  isConfirming,
  confirmError,
  onCreateEvent,
  isCreating,
  createError,
}: {
  detail: PatientDetail;
  canWrite: boolean;
  canConfirm: boolean;
  previewText: string;
  hasUnsavedDraft: boolean;
  missingChecklistItems: string[];
  eventTypes: EventType[];
  onBackToLatest: () => void;
  onConfirm: (acknowledgeMissing: boolean) => void;
  isConfirming: boolean;
  confirmError: string | null;
  onCreateEvent: (input: CreatePatientEventInput, onSuccess?: () => void) => void;
  isCreating: boolean;
  createError: string | null;
}) {
  const selected = detail.selected_event;
  const [previewOpen, setPreviewOpen] = useState(false);
  const [acknowledgeMissing, setAcknowledgeMissing] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const hasMissingItems = missingChecklistItems.length > 0;
  const [newEventTypeId, setNewEventTypeId] = useState("");
  const [newOccurredAt, setNewOccurredAt] = useState("");
  const activeEventTypes = eventTypes.filter((item) => item.active);
  const resolvedEventTypeId =
    newEventTypeId || activeEventTypes.find((item) => item.id === "prescription")?.id || "";

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>今回確認</h2>
      {detail.is_viewing_past_reception && (
        <>
          <Alert tone="warning" role="alert">
            過去の受付を閲覧しています。
          </Alert>
          <div {...stylex.props(styles.actions)}>
            <Button variant="tonal" onClick={onBackToLatest}>
              最新の受付に戻る
            </Button>
          </div>
        </>
      )}
      {selected === null ? (
        <p {...stylex.props(styles.mutedText)}>選択中の受付がありません。</p>
      ) : (
        <>
          <dl {...stylex.props(styles.definitionList)}>
            <div {...stylex.props(styles.definitionRow)}>
              <dt {...stylex.props(styles.term)}>受付</dt>
              <dd {...stylex.props(styles.detail)}>
                {`${formatJstDate(selected.occurred_at)} ${selected.event_type_name}`}
              </dd>
            </div>
            <div {...stylex.props(styles.definitionRow)}>
              <dt {...stylex.props(styles.term)}>調剤薬</dt>
              <dd {...stylex.props(styles.detail)}>
                {(selected.dispensed_medications ?? []).length > 0
                  ? (selected.dispensed_medications ?? [])
                      .map((entry) => entry.brand_name)
                      .join("、")
                  : "なし"}
              </dd>
            </div>
          </dl>
          {Object.entries(eventEntries(selected)).map(([entryKey, value]) => (
            <p key={entryKey} {...stylex.props(styles.plainText)}>
              {value}
            </p>
          ))}
        </>
      )}
      {confirmError && canConfirm && (
        <Alert tone="error" role="alert">
          {confirmError}
        </Alert>
      )}
      {(canWrite || canConfirm) && (
        <div {...stylex.props(styles.actions)}>
          {canWrite && (
            <Button variant="tonal" onClick={() => setCreateOpen(true)}>
              ＋新規受付を記録
            </Button>
          )}
          {canWrite && (
            <Dialog
              title="新規受付を記録"
              open={createOpen}
              onOpenChange={setCreateOpen}
              closeLabel="ダイアログを閉じる"
              actions={
                <>
                  <DialogCloseButton variant="text">キャンセル</DialogCloseButton>
                  <Button
                    disabled={isCreating || !resolvedEventTypeId}
                    onClick={() =>
                      onCreateEvent(
                        {
                          event_type_id: resolvedEventTypeId,
                          occurred_at: newOccurredAt
                            ? datetimeLocalToJstIso(newOccurredAt)
                            : new Date().toISOString(),
                          dispensed_medications: [],
                        },
                        () => setCreateOpen(false),
                      )
                    }
                  >
                    受付を登録
                  </Button>
                </>
              }
            >
              <div {...stylex.props(styles.dialogBody)}>
                {createError && (
                  <Alert tone="error" role="alert">
                    {createError}
                  </Alert>
                )}
                <Select
                  label="イベント種別"
                  items={activeEventTypes.map((item) => ({ value: item.id, label: item.name }))}
                  value={resolvedEventTypeId || null}
                  onValueChange={(value) => setNewEventTypeId(value ?? "")}
                />
                <TextField
                  label="発生日時"
                  type="datetime-local"
                  value={newOccurredAt}
                  onValueChange={setNewOccurredAt}
                />
                {isCreating && <Spinner size="sm" label="登録中…" showLabel />}
              </div>
            </Dialog>
          )}
          {canConfirm && selected !== null && selected.confirmed_at === null && (
            <>
              <Button
                variant="tonal"
                onClick={() => {
                  setAcknowledgeMissing(false);
                  setPreviewOpen(true);
                }}
              >
                確定プレビュー
              </Button>
              <Dialog
                title="薬歴確定プレビュー"
                open={previewOpen}
                onOpenChange={(open) => {
                  setPreviewOpen(open);
                  if (!open) setAcknowledgeMissing(false);
                }}
                closeLabel="ダイアログを閉じる"
                actions={
                  <>
                    <DialogCloseButton variant="text">キャンセル</DialogCloseButton>
                    <Button
                      disabled={
                        isConfirming || hasUnsavedDraft || (hasMissingItems && !acknowledgeMissing)
                      }
                      onClick={() => {
                        onConfirm(hasMissingItems && acknowledgeMissing);
                        setPreviewOpen(false);
                        setAcknowledgeMissing(false);
                      }}
                    >
                      確定を実行
                    </Button>
                  </>
                }
              >
                <div {...stylex.props(styles.dialogBody)}>
                  {hasUnsavedDraft && (
                    <Alert tone="warning" role="alert">
                      未保存の変更があります。下書きを保存してから確定してください。
                    </Alert>
                  )}
                  {hasMissingItems && (
                    <>
                      <Alert tone="warning" role="alert">
                        未入力の確認項目があります: {missingChecklistItems.join("、")}
                      </Alert>
                      <Checkbox
                        label="未入力項目があることを確認して確定する"
                        checked={acknowledgeMissing}
                        onCheckedChange={(checked) => setAcknowledgeMissing(checked === true)}
                      />
                    </>
                  )}
                  <p {...stylex.props(styles.plainText)}>{previewText || "記載がありません。"}</p>
                  {isConfirming && <Spinner size="sm" label="確定中…" showLabel />}
                </div>
              </Dialog>
            </>
          )}
        </div>
      )}
    </>
  );
}

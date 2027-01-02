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
  onLinkEvent,
  isLinking = false,
  linkError = null,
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
  onLinkEvent?: (
    input: {
      source_event_id: string;
      target_event_id: string;
      relation_type: "related" | "follow_up_source";
    },
    onSuccess?: () => void,
  ) => void;
  isLinking?: boolean;
  linkError?: string | null;
}) {
  const selected = detail.selected_event;
  const [previewOpen, setPreviewOpen] = useState(false);
  const [acknowledgeMissing, setAcknowledgeMissing] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [linkOpen, setLinkOpen] = useState(false);
  const [linkSourceId, setLinkSourceId] = useState("");
  const [linkRelationType, setLinkRelationType] = useState<"related" | "follow_up_source">(
    "follow_up_source",
  );
  const hasMissingItems = missingChecklistItems.length > 0;
  const [newEventTypeId, setNewEventTypeId] = useState("");
  const [newOccurredAt, setNewOccurredAt] = useState("");
  const activeEventTypes = eventTypes.filter((item) => item.active);
  const resolvedEventTypeId =
    newEventTypeId || activeEventTypes.find((item) => item.id === "prescription")?.id || "";
  const linkCandidates = selected
    ? detail.events.filter((candidate) => candidate.id !== selected.id)
    : [];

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
            {(selected.linked_sources ?? []).length > 0 && (
              <div {...stylex.props(styles.definitionRow)}>
                <dt {...stylex.props(styles.term)}>対象イベント</dt>
                <dd {...stylex.props(styles.detail)}>
                  {(selected.linked_sources ?? [])
                    .map((src) => `${formatJstDate(src.occurred_at)} ${src.event_type_name}`)
                    .join("、")}
                </dd>
              </div>
            )}
            <div {...stylex.props(styles.definitionRow)}>
              <dt {...stylex.props(styles.term)}>調剤薬</dt>
              <dd {...stylex.props(styles.detail)}>
                {(selected.dispensed_medications ?? []).length > 0 ? (
                  <ul {...stylex.props(styles.list)}>
                    {(() => {
                      const counts = new Map<string, number>();
                      return (selected.dispensed_medications ?? []).map((entry) => {
                        const name =
                          entry.brand_name ||
                          entry.generic_name ||
                          entry.ingredient_name ||
                          "名称未登録";
                        const occurrence = (counts.get(name) ?? 0) + 1;
                        counts.set(name, occurrence);
                        return <li key={`${name}:${occurrence}`}>{name}</li>;
                      });
                    })()}
                  </ul>
                ) : (
                  "なし"
                )}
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
          {canWrite && onLinkEvent && selected !== null && linkCandidates.length > 0 && (
            <>
              <Button
                variant="outlined"
                onClick={() => {
                  setLinkSourceId("");
                  setLinkRelationType("follow_up_source");
                  setLinkOpen(true);
                }}
              >
                イベントを紐付ける
              </Button>
              <Dialog
                title="イベントを紐付ける"
                open={linkOpen}
                onOpenChange={setLinkOpen}
                closeLabel="ダイアログを閉じる"
                actions={
                  <>
                    <DialogCloseButton variant="text" disabled={isLinking}>
                      キャンセル
                    </DialogCloseButton>
                    <Button
                      disabled={isLinking || !linkSourceId}
                      onClick={() => {
                        if (!linkSourceId || !selected) return;
                        onLinkEvent(
                          {
                            source_event_id: linkSourceId,
                            target_event_id: selected.id,
                            relation_type: linkRelationType,
                          },
                          () => {
                            setLinkOpen(false);
                            setLinkSourceId("");
                          },
                        );
                      }}
                    >
                      紐付ける
                    </Button>
                  </>
                }
              >
                <div {...stylex.props(styles.dialogBody)}>
                  {linkError && (
                    <Alert tone="error" role="alert">
                      {linkError}
                    </Alert>
                  )}
                  <Select
                    label="紐付け元のイベント"
                    items={linkCandidates.map((candidate) => ({
                      value: candidate.id,
                      label: `${formatJstDate(candidate.occurred_at)} ${candidate.event_type_name}`,
                    }))}
                    value={linkSourceId || null}
                    onValueChange={(value) => setLinkSourceId(value ?? "")}
                  />
                  <Select
                    label="関係種別"
                    items={[
                      { value: "follow_up_source", label: "フォローアップ元" },
                      { value: "related", label: "関連イベント" },
                    ]}
                    value={linkRelationType}
                    onValueChange={(value) => {
                      if (value === "follow_up_source" || value === "related") {
                        setLinkRelationType(value);
                      }
                    }}
                  />
                  {isLinking && <Spinner size="sm" label="紐付け中…" showLabel />}
                </div>
              </Dialog>
            </>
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

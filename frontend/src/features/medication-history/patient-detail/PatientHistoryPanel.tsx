"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import type { CareEvent, PatientDetail } from "../schemas";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

export type PatientDetailTab =
  | "timeline"
  | "summary"
  | "inquiry"
  | "prescription_matrix"
  | "medication_usage_history"
  | "lab_result"
  | "prescription_audit"
  | "remaining_medication";

/** イベントの有効記載テキスト（確定反映済みを優先）を取得する。 */
export function eventEntries(event: CareEvent): Record<string, string> {
  return event.effective_entries ?? event.draft ?? {};
}

/** イベント記載の先頭テキストを一覧表示用に取得する。 */
function eventSnippet(event: CareEvent): string {
  const values = Object.values(eventEntries(event)).filter((value) => value.trim());
  return values[0] ?? "記載なし";
}

/** チェック項目の一覧を取得する。設定が空なら保存済み項目、最後に既定の SOAP へ寄せる。 */
export function checklistItems(event: CareEvent): string[] {
  if (event.settings.checklist.length > 0) return event.settings.checklist;
  const keys = Object.keys(eventEntries(event));
  return keys.length > 0 ? keys : ["SOAP"];
}

/** ISO 日時を JST 暦日（YYYY-MM-DD）で表示する。 */
export function formatJstDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso.slice(0, 10);
  const parts = new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const part = (type: string) => parts.find((entry) => entry.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

/** datetime-local の入力値を JST として解釈し、RFC 3339 形式へ変換する。 */
export function datetimeLocalToJstIso(value: string): string {
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return `${value}:00+09:00`;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/.test(value)) return `${value}+09:00`;
  return value;
}

/** 患者詳細の中央カラム（履歴表示切替領域）。 */
export function PatientHistoryPanel({
  detail,
  tab,
  canWrite,
  draftEntries,
  onDraftEntryChange,
  onSelectReception,
  onSaveDraft,
  isSavingDraft,
  draftError,
}: {
  detail: PatientDetail;
  tab: PatientDetailTab;
  canWrite: boolean;
  draftEntries: Record<string, string>;
  onDraftEntryChange: (itemKey: string, value: string) => void;
  onSelectReception: (receptionRef: string) => void;
  onSaveDraft: () => void;
  isSavingDraft: boolean;
  draftError: string | null;
}) {
  if (tab === "summary") {
    const profile = detail.profile;
    return (
      <>
        <h2 {...stylex.props(styles.panelTitle)}>サマリー</h2>
        <dl {...stylex.props(styles.definitionList)}>
          <div {...stylex.props(styles.definitionRow)}>
            <dt {...stylex.props(styles.term)}>アレルギー</dt>
            <dd {...stylex.props(styles.detail)}>
              {(profile.allergies ?? []).length > 0 ? (profile.allergies ?? []).join("、") : "なし"}
            </dd>
          </div>
          <div {...stylex.props(styles.definitionRow)}>
            <dt {...stylex.props(styles.term)}>副作用歴</dt>
            <dd {...stylex.props(styles.detail)}>
              {(profile.adverse_reactions ?? []).length > 0
                ? (profile.adverse_reactions ?? []).join("、")
                : "なし"}
            </dd>
          </div>
          <div {...stylex.props(styles.definitionRow)}>
            <dt {...stylex.props(styles.term)}>併用薬</dt>
            <dd {...stylex.props(styles.detail)}>
              {(profile.concomitant_medications ?? []).length > 0
                ? (profile.concomitant_medications ?? [])
                    .map((entry) => entry.brand_name)
                    .join("、")
                : "なし"}
            </dd>
          </div>
          <div {...stylex.props(styles.definitionRow)}>
            <dt {...stylex.props(styles.term)}>継続的留意点</dt>
            <dd {...stylex.props(styles.detail)}>
              {profile.has_ongoing_precaution ? "あり" : "なし"}
            </dd>
          </div>
        </dl>
      </>
    );
  }

  if (tab === "inquiry") {
    const items = detail.selected_event ? checklistItems(detail.selected_event) : ["SOAP"];
    return (
      <>
        <h2 {...stylex.props(styles.panelTitle)}>問診・薬歴入力</h2>
        {draftError && (
          <Alert tone="error" role="alert">
            {draftError}
          </Alert>
        )}
        {items.map((itemKey) => (
          <Textarea
            key={itemKey}
            label={items.length > 1 ? `記載内容（${itemKey}）` : "記載内容"}
            value={draftEntries[itemKey] ?? ""}
            onValueChange={(value) => onDraftEntryChange(itemKey, value)}
            disabled={!canWrite || detail.selected_event === null || isSavingDraft}
            rows={8}
          />
        ))}
        {canWrite && detail.selected_event !== null && (
          <div {...stylex.props(styles.actions)}>
            <Button onClick={onSaveDraft} disabled={isSavingDraft}>
              下書きを保存
            </Button>
            {isSavingDraft && <Spinner size="sm" label="保存中…" showLabel />}
          </div>
        )}
      </>
    );
  }

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>タイムライン</h2>
      {detail.events.length === 0 ? (
        <p {...stylex.props(styles.mutedText)}>表示できる受付履歴がありません。</p>
      ) : (
        <div {...stylex.props(styles.eventList)}>
          {detail.events.map((event) => (
            <Button
              key={event.id}
              variant="tonal"
              style={styles.eventButton}
              onClick={() => {
                if (event.public_ref) onSelectReception(event.public_ref);
              }}
            >
              <span>{`${formatJstDate(event.occurred_at)} ${event.event_type_name}`}</span>{" "}
              <span>{eventSnippet(event)}</span>
            </Button>
          ))}
        </div>
      )}
      <p {...stylex.props(styles.mutedText)}>
        全 {detail.total_count ?? detail.events.length} 件中 {detail.events.length} 件を表示
      </p>
    </>
  );
}

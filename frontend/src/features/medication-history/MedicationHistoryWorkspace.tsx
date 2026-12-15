"use client";

import * as stylex from "@stylexjs/stylex";
import { useId, useState } from "react";
import type { CareEvent, CareEventLink, MedicationRevision } from "./schemas";

export interface MedicationHistoryWorkspaceProps {
  selectionContextKey: string;
  events: CareEvent[];
  selectedEventId: string | null;
  revisions: MedicationRevision[];
  links: CareEventLink[];
  isLoading: boolean;
  operationError: string | null;
  isWorking: boolean;
  onSelectEvent: (eventId: string) => void;
  onRecordDraft: (eventId: string, version: number, text: string) => void;
  onConfirm: (eventId: string, version: number) => void;
  onCreateRevision: (
    eventId: string,
    version: number,
    kind: "addendum" | "correction",
    text: string,
    reason: string,
  ) => void;
  onConfirmRevision: (eventId: string, revisionId: string) => void;
  onRecordNsipsChange: (eventId: string, receiptVersion: number, baseVersion: number) => void;
  onReconfirmNsips: (eventId: string, receiptVersion: number, baseVersion: number) => void;
  onRegisterLink: (sourceEventId: string, targetEventId: string) => void;
  onHandover: (sourceEventId: string, receivingStoreId: string) => void;
}

const styles = stylex.create({
  section: { marginBottom: 24 },
  field: { display: "flex", flexDirection: "column", gap: 4, marginBottom: 12, maxWidth: 480 },
  list: {
    listStyle: "none",
    padding: 0,
    margin: 0,
    display: "flex",
    flexDirection: "column",
    gap: 8,
  },
  card: { borderWidth: 1, borderStyle: "solid", padding: 12, borderRadius: 8 },
  error: { color: "var(--destructive)" },
  struck: { textDecoration: "line-through" },
});

function parsePositiveReceiptVersion(raw: string): number | null {
  const trimmed = raw.trim();
  if (!/^\d+$/.test(trimmed)) {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

interface SelectedEventEditorProps {
  selected: CareEvent;
  revisions: MedicationRevision[];
  links: CareEventLink[];
  isWorking: boolean;
  onRecordDraft: (eventId: string, version: number, text: string) => void;
  onConfirm: (eventId: string, version: number) => void;
  onCreateRevision: (
    eventId: string,
    version: number,
    kind: "addendum" | "correction",
    text: string,
    reason: string,
  ) => void;
  onConfirmRevision: (eventId: string, revisionId: string) => void;
  onRecordNsipsChange: (eventId: string, receiptVersion: number, baseVersion: number) => void;
  onReconfirmNsips: (eventId: string, receiptVersion: number, baseVersion: number) => void;
  onRegisterLink: (sourceEventId: string, targetEventId: string) => void;
  onHandover: (sourceEventId: string, receivingStoreId: string) => void;
}

/** 選択中イベントの編集領域。患者・イベント切替時に key で再マウントし入力状態を初期化する。 */
function SelectedEventEditor({
  selected,
  revisions,
  links,
  isWorking,
  onRecordDraft,
  onConfirm,
  onCreateRevision,
  onConfirmRevision,
  onRecordNsipsChange,
  onReconfirmNsips,
  onRegisterLink,
  onHandover,
}: SelectedEventEditorProps) {
  const [draftText, setDraftText] = useState("");
  const [revisionKind, setRevisionKind] = useState<"addendum" | "correction">("correction");
  const [revisionText, setRevisionText] = useState("");
  const [revisionReason, setRevisionReason] = useState("");
  const [receiptVersion, setReceiptVersion] = useState(
    selected.nsips_receipt_version !== null && selected.nsips_receipt_version !== undefined
      ? String(selected.nsips_receipt_version)
      : "",
  );
  const [receiptVersionError, setReceiptVersionError] = useState<string | null>(null);
  const receiptVersionErrorId = useId();
  const [linkTarget, setLinkTarget] = useState("");
  const [handoverStore, setHandoverStore] = useState("");

  const draftEntries = selected.draft ? Object.values(selected.draft).join("\n") : "";

  function submitNsips(handler: (eventId: string, version: number, baseVersion: number) => void) {
    const parsedVersion = parsePositiveReceiptVersion(receiptVersion);
    if (parsedVersion === null) {
      setReceiptVersionError("確認するNSIPS受信版は1以上の整数で入力してください。");
      return;
    }
    setReceiptVersionError(null);
    handler(selected.id, parsedVersion, selected.version);
  }

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="薬歴の記載と確定">
        <h2>薬歴の記載と確定</h2>
        <p>
          選択中: {selected.event_type_name}（版{selected.version}）
        </p>
        {selected.draft_on_behalf_of_user_id ? (
          <p>代行入力あり: {selected.draft_on_behalf_of_user_id}</p>
        ) : null}
        <label {...stylex.props(styles.field)}>
          記載内容
          <textarea
            aria-label="記載内容"
            value={draftText}
            placeholder={draftEntries}
            onChange={(event) => setDraftText(event.target.value)}
            rows={4}
          />
        </label>
        <button
          type="button"
          disabled={isWorking}
          onClick={() => onRecordDraft(selected.id, selected.version, draftText)}
        >
          下書きを保存
        </button>{" "}
        <button
          type="button"
          disabled={isWorking}
          onClick={() => onConfirm(selected.id, selected.version)}
        >
          確定する
        </button>
      </section>

      <section {...stylex.props(styles.section)} aria-label="確定後の追記と訂正">
        <h2>確定後の追記と訂正</h2>
        <ul {...stylex.props(styles.list)}>
          {revisions.map((revision) => (
            <li key={revision.id} {...stylex.props(styles.card)}>
              <p>
                {revision.kind === "correction" ? "訂正" : "追記"}・理由: {revision.reason}・
                {revision.confirmed_at ? "確定済み" : "未確定"}
              </p>
              <p {...stylex.props(styles.struck)}>
                訂正前: {Object.values(revision.before_entries).join("\n")}
              </p>
              <p>訂正後: {Object.values(revision.entries).join("\n")}</p>
              {!revision.confirmed_at ? (
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => onConfirmRevision(selected.id, revision.id)}
                >
                  追記・訂正を確定
                </button>
              ) : null}
            </li>
          ))}
        </ul>
        {selected.confirmed_at ? (
          <form
            aria-label="追記・訂正の作成"
            onSubmit={(event) => {
              event.preventDefault();
              onCreateRevision(
                selected.id,
                selected.version,
                revisionKind,
                revisionText,
                revisionReason,
              );
            }}
          >
            <label {...stylex.props(styles.field)}>
              追記・訂正の種別
              <select
                aria-label="追記・訂正の種別"
                value={revisionKind}
                onChange={(event) =>
                  setRevisionKind(event.target.value as "addendum" | "correction")
                }
              >
                <option value="correction">訂正</option>
                <option value="addendum">追記</option>
              </select>
            </label>
            <label {...stylex.props(styles.field)}>
              追記・訂正の内容
              <textarea
                aria-label="追記・訂正の内容"
                value={revisionText}
                onChange={(event) => setRevisionText(event.target.value)}
                rows={3}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              追記・訂正の理由
              <input
                aria-label="追記・訂正の理由"
                value={revisionReason}
                onChange={(event) => setRevisionReason(event.target.value)}
              />
            </label>
            <button type="submit" disabled={isWorking}>
              追記・訂正を作成
            </button>
          </form>
        ) : null}
      </section>

      <section {...stylex.props(styles.section)} aria-label="NSIPS差分確認と再完了">
        <h2>NSIPS差分確認と再完了</h2>
        <p>
          受信版: {selected.nsips_receipt_version ?? "未受信"}・
          {selected.reopen_pending ? "差分確認待ち" : "完了中"}
          {selected.nsips_change_visible ? "・変更表示あり" : ""}
        </p>
        <form
          aria-label="NSIPS差分確認と再完了"
          onSubmit={(event) => {
            event.preventDefault();
          }}
        >
          <label {...stylex.props(styles.field)}>
            確認するNSIPS受信版
            <input
              aria-label="確認するNSIPS受信版"
              aria-invalid={Boolean(receiptVersionError)}
              aria-describedby={receiptVersionError ? receiptVersionErrorId : undefined}
              inputMode="numeric"
              value={receiptVersion}
              onChange={(event) => {
                setReceiptVersion(event.target.value);
                if (receiptVersionError) {
                  setReceiptVersionError(null);
                }
              }}
            />
          </label>
          {receiptVersionError ? (
            <p id={receiptVersionErrorId} role="alert" {...stylex.props(styles.error)}>
              {receiptVersionError}
            </p>
          ) : null}
          <button
            type="button"
            disabled={isWorking}
            onClick={() => submitNsips(onRecordNsipsChange)}
          >
            NSIPS変更を反映
          </button>{" "}
          <button
            type="button"
            disabled={isWorking || !selected.reopen_pending}
            onClick={() => submitNsips(onReconfirmNsips)}
          >
            差分確認で再完了
          </button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="イベントの関連付け">
        <h2>イベントの関連付け</h2>
        <ul {...stylex.props(styles.list)}>
          {links.map((link) => (
            <li key={link.id}>
              {link.source_event_id} → {link.target_event_id}（{link.relation_type}）
            </li>
          ))}
        </ul>
        <form
          aria-label="イベントの関連付け"
          onSubmit={(event) => {
            event.preventDefault();
            onRegisterLink(selected.id, linkTarget.trim());
          }}
        >
          <label {...stylex.props(styles.field)}>
            関連先イベントID
            <input
              aria-label="関連先イベントID"
              value={linkTarget}
              onChange={(event) => setLinkTarget(event.target.value)}
            />
          </label>
          <button type="submit" disabled={isWorking}>
            関連を登録
          </button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="店舗間引継ぎ">
        <h2>店舗間引継ぎ</h2>
        <form
          aria-label="店舗間引継ぎ"
          onSubmit={(event) => {
            event.preventDefault();
            onHandover(selected.id, handoverStore.trim());
          }}
        >
          <label {...stylex.props(styles.field)}>
            引継ぎ先店舗ID
            <input
              aria-label="引継ぎ先店舗ID"
              value={handoverStore}
              onChange={(event) => setHandoverStore(event.target.value)}
            />
          </label>
          <button type="submit" disabled={isWorking}>
            引継ぐ
          </button>
        </form>
      </section>
    </div>
  );
}

/** 薬歴の閲覧・記載・確定・確定後追記訂正・NSIPS再完了・関連・引継ぎの作業画面。 */
export function MedicationHistoryWorkspace({
  selectionContextKey,
  events,
  selectedEventId,
  revisions,
  links,
  isLoading,
  operationError,
  isWorking,
  onSelectEvent,
  onRecordDraft,
  onConfirm,
  onCreateRevision,
  onConfirmRevision,
  onRecordNsipsChange,
  onReconfirmNsips,
  onRegisterLink,
  onHandover,
}: MedicationHistoryWorkspaceProps) {
  const selected = events.find((event) => event.id === selectedEventId) ?? null;

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="薬歴イベントの一覧">
        <h2>薬歴イベントの一覧</h2>
        {isLoading ? <p>薬歴を読み込み中です。</p> : null}
        <ul {...stylex.props(styles.list)}>
          {events.map((event) => (
            <li key={event.id} {...stylex.props(styles.card)}>
              <button
                type="button"
                disabled={isWorking}
                onClick={() => onSelectEvent(event.id)}
                aria-pressed={event.id === selectedEventId}
              >
                {event.event_type_name}（{event.occurred_at}）
                {event.confirmed_at ? "・確定済み" : "・下書き中"}
                {event.reopen_pending ? "・差分確認待ち" : ""}
              </button>
            </li>
          ))}
        </ul>
        {events.length === 0 && !isLoading ? <p>表示できる薬歴がありません。</p> : null}
      </section>

      {selected ? (
        <SelectedEventEditor
          key={`${selectionContextKey}:${selected.id}`}
          selected={selected}
          revisions={revisions}
          links={links}
          isWorking={isWorking}
          onRecordDraft={onRecordDraft}
          onConfirm={onConfirm}
          onCreateRevision={onCreateRevision}
          onConfirmRevision={onConfirmRevision}
          onRecordNsipsChange={onRecordNsipsChange}
          onReconfirmNsips={onReconfirmNsips}
          onRegisterLink={onRegisterLink}
          onHandover={onHandover}
        />
      ) : null}

      {operationError ? (
        <p role="alert" {...stylex.props(styles.error)}>
          {operationError}
        </p>
      ) : null}
    </div>
  );
}

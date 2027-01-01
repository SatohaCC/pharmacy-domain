"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import { tokens } from "../../shared/styles/tokens.stylex";
import { ClinicalProfileDifference, CurrentClinicalProfile } from "./ClinicalProfileComparison";
import { HistoryComparison, useHistoryComparison } from "./HistoryComparison";
import type {
  CareEvent,
  CareEventLink,
  HistoryOrder,
  MedicationRevision,
  PatientHistory,
  PatientIdentity,
} from "./schemas";
import { formatPatientSex } from "./TodaysPatientsPanel";

export interface MedicationHistoryWorkspaceProps {
  selectionContextKey: string;
  patient?: PatientIdentity | null;
  history?: PatientHistory | null;
  canChangePersonalOrder?: boolean;
  personalOrderDenied?: boolean;
  onChangePersonalOrder?: (order: HistoryOrder) => void;
  isFutureScheduled?: boolean;
  canWrite: boolean;
  canConfirm: boolean;
  canLink: boolean;
  handoverStores: readonly SelectOption[];
  events: CareEvent[];
  selectedEventId: string | null;
  revisions: MedicationRevision[];
  links: CareEventLink[];
  isLoading: boolean;
  operationError: string | null;
  missingItemsConfirmation?: boolean;
  isWorking: boolean;
  onSelectEvent: (eventId: string) => void;
  onRecordDraft: (eventId: string, version: number, text: string) => void;
  onConfirm: (eventId: string, version: number) => void;
  onCancelMissingConfirm?: () => void;
  onConfirmMissing?: () => void;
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
  form: { display: "grid", gap: 12, maxWidth: 480 },
  list: {
    listStyle: "none",
    padding: 0,
    margin: 0,
    display: "flex",
    flexDirection: "column",
    gap: 8,
  },
  card: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLow,
    padding: 12,
    borderRadius: 8,
  },
  struck: { textDecoration: "line-through" },
  order: {
    display: "flex",
    flexWrap: "wrap",
    gap: 8,
    marginBottom: 12,
    border: 0,
    padding: 0,
  },
});

const orderOptions = [
  { value: "newest_first", label: "新しい順" },
  { value: "oldest_first", label: "古い順" },
] as const;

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
  isFutureScheduled: boolean;
  canWrite: boolean;
  canConfirm: boolean;
  canLink: boolean;
  handoverStores: readonly SelectOption[];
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
  isFutureScheduled,
  canWrite,
  canConfirm,
  canLink,
  handoverStores,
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
  const draftEntries = selected.draft ? Object.values(selected.draft).join("\n") : "";
  const draftSoap = selected.draft?.SOAP ?? "";
  const [draftText, setDraftText] = useState(
    selected.confirmed_at ? "" : (selected.draft?.SOAP ?? ""),
  );
  const [revisionKind, setRevisionKind] = useState<"addendum" | "correction">("correction");
  const [revisionText, setRevisionText] = useState("");
  const [revisionReason, setRevisionReason] = useState("");
  const [receiptVersion, setReceiptVersion] = useState(
    selected.nsips_receipt_version !== null && selected.nsips_receipt_version !== undefined
      ? String(selected.nsips_receipt_version)
      : "",
  );
  const [receiptVersionError, setReceiptVersionError] = useState<string | null>(null);
  const [linkTarget, setLinkTarget] = useState("");
  const [handoverStore, setHandoverStore] = useState("");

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
          {selected.store_name ? `・${selected.store_name}` : ""}
        </p>
        {isFutureScheduled ? (
          <Alert tone="info">未来予定のイベントです。未来日時の実績・確定登録はできません。</Alert>
        ) : null}
        {selected.draft_on_behalf_of_user_id ? <p>代行入力あり</p> : null}
        {canWrite ? (
          <>
            <Textarea
              label="記載内容"
              value={draftText}
              placeholder={draftSoap}
              onValueChange={(value) => setDraftText(value)}
              disabled={isWorking}
              rows={4}
            />
            <Button
              type="button"
              disabled={isWorking}
              onClick={() => onRecordDraft(selected.id, selected.version, draftText)}
            >
              下書きを保存
            </Button>
          </>
        ) : (
          <p>{draftEntries || "記載内容はありません。"}</p>
        )}
        {canConfirm && (
          <Button
            type="button"
            disabled={isWorking}
            onClick={() => onConfirm(selected.id, selected.version)}
          >
            確定する
          </Button>
        )}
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
              {canConfirm && !revision.confirmed_at ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() => onConfirmRevision(selected.id, revision.id)}
                >
                  追記・訂正を確定
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
        {canWrite && selected.confirmed_at ? (
          <form
            {...stylex.props(styles.form)}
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
            <Select
              label="追記・訂正の種別"
              value={revisionKind}
              items={[
                { value: "correction", label: "訂正" },
                { value: "addendum", label: "追記" },
              ]}
              onValueChange={(value) =>
                setRevisionKind(value === "addendum" ? "addendum" : "correction")
              }
            />
            <Textarea
              label="追記・訂正の内容"
              value={revisionText}
              onValueChange={(value) => setRevisionText(value)}
              rows={3}
            />
            <TextField
              label="追記・訂正の理由"
              value={revisionReason}
              onValueChange={(value) => setRevisionReason(value)}
            />
            <Button type="submit" disabled={isWorking}>
              追記・訂正を作成
            </Button>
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
        {canWrite && (
          <form
            {...stylex.props(styles.form)}
            aria-label="NSIPS差分確認と再完了"
            onSubmit={(event) => {
              event.preventDefault();
            }}
          >
            <TextField
              label="確認するNSIPS受信版"
              errorMessage={receiptVersionError ?? undefined}
              inputMode="numeric"
              value={receiptVersion}
              onValueChange={(value) => {
                setReceiptVersion(value);
                if (receiptVersionError) {
                  setReceiptVersionError(null);
                }
              }}
            />
            <Button
              type="button"
              disabled={isWorking}
              onClick={() => submitNsips(onRecordNsipsChange)}
            >
              NSIPS変更を反映
            </Button>{" "}
            <Button
              type="button"
              disabled={isWorking || !selected.reopen_pending}
              onClick={() => submitNsips(onReconfirmNsips)}
            >
              差分確認で再完了
            </Button>
          </form>
        )}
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
        {canLink && (
          <form
            {...stylex.props(styles.form)}
            aria-label="イベントの関連付け"
            onSubmit={(event) => {
              event.preventDefault();
              onRegisterLink(selected.id, linkTarget.trim());
            }}
          >
            <TextField
              label="関連先イベントID"
              value={linkTarget}
              onValueChange={(value) => setLinkTarget(value)}
            />
            <Button type="submit" disabled={isWorking}>
              関連を登録
            </Button>
          </form>
        )}
      </section>

      {handoverStores.length > 0 && (
        <section {...stylex.props(styles.section)} aria-label="店舗間引継ぎ">
          <h2>店舗間引継ぎ</h2>
          <form
            {...stylex.props(styles.form)}
            aria-label="店舗間引継ぎ"
            onSubmit={(event) => {
              event.preventDefault();
              if (handoverStores.some((store) => store.value === handoverStore)) {
                onHandover(selected.id, handoverStore);
              }
            }}
          >
            <Select
              label="引継ぎ先店舗"
              items={handoverStores}
              value={handoverStore || null}
              onValueChange={(value) => setHandoverStore(value ?? "")}
              required
            />
            <Button
              type="submit"
              disabled={isWorking || !handoverStores.some((store) => store.value === handoverStore)}
            >
              引継ぐ
            </Button>
          </form>
        </section>
      )}
    </div>
  );
}

/** 薬歴の閲覧・記載・確定・確定後追記訂正・NSIPS再完了・関連・引継ぎの作業画面。 */
export function MedicationHistoryWorkspace({
  selectionContextKey,
  patient = null,
  history = null,
  canChangePersonalOrder = false,
  personalOrderDenied = false,
  onChangePersonalOrder,
  isFutureScheduled = false,
  canWrite,
  canConfirm,
  canLink,
  handoverStores,
  events,
  selectedEventId,
  revisions,
  links,
  isLoading,
  operationError,
  missingItemsConfirmation = false,
  isWorking,
  onSelectEvent,
  onRecordDraft,
  onConfirm,
  onCancelMissingConfirm,
  onConfirmMissing,
  onCreateRevision,
  onConfirmRevision,
  onRecordNsipsChange,
  onReconfirmNsips,
  onRegisterLink,
  onHandover,
}: MedicationHistoryWorkspaceProps) {
  const selected = events.find((event) => event.id === selectedEventId) ?? null;
  const comparison = useHistoryComparison(events);
  const historyOrder = history?.history_order ?? "newest_first";

  return (
    <div>
      {patient ? (
        <section {...stylex.props(styles.section)} aria-label="患者識別情報">
          <div {...stylex.props(styles.card)}>
            <strong>{patient.full_name || "氏名未登録"}</strong>
            {patient.full_name_kana ? `（${patient.full_name_kana}）` : ""}
            <span>
              {" "}
              / 生年月日: {patient.birth_date ?? "—"} / 年齢:{" "}
              {patient.age !== null ? `${patient.age}歳` : "—"} / 性別:{" "}
              {formatPatientSex(patient.sex)} / 最終来局日: {patient.last_visit_date ?? "—"}
            </span>
          </div>
        </section>
      ) : null}
      {history ? <CurrentClinicalProfile profile={history} /> : null}
      <section {...stylex.props(styles.section)} aria-label="薬歴イベントの一覧">
        <h2>薬歴イベントの一覧</h2>
        {history ? (
          <>
            <fieldset aria-label="履歴の表示順" {...stylex.props(styles.order)}>
              {orderOptions.map(({ value, label }) => (
                <Button
                  key={value}
                  type="button"
                  aria-pressed={historyOrder === value}
                  disabled={!canChangePersonalOrder || isWorking || historyOrder === value}
                  onClick={() => onChangePersonalOrder?.(value)}
                >
                  {label}
                </Button>
              ))}
            </fieldset>
            {personalOrderDenied ? <p>表示順を変更する権限がありません。</p> : null}
          </>
        ) : null}
        {isLoading ? <p>薬歴を読み込み中です。</p> : null}
        <ul {...stylex.props(styles.list)}>
          {events.map((event) => (
            <li key={event.id} {...stylex.props(styles.card)}>
              <Button
                type="button"
                disabled={isWorking}
                onClick={() => onSelectEvent(event.id)}
                aria-pressed={event.id === selectedEventId}
              >
                {event.event_type_name}（{event.occurred_at}）
                {event.store_name ? `・${event.store_name}` : ""}
                {event.confirmed_at ? "・確定済み" : "・下書き中"}
                {event.reopen_pending ? "・差分確認待ち" : ""}
              </Button>
              <Button
                type="button"
                variant="text"
                disabled={comparison.atLimit && !comparison.ids.includes(event.id)}
                onClick={() => comparison.toggle(event.id)}
              >
                {comparison.ids.includes(event.id) ? "比較から外す" : "比較に追加"}
              </Button>
            </li>
          ))}
        </ul>
        {comparison.atLimit ? (
          <p role="status">並列比較は最大3件までです（スマートフォン幅では最大2件まで）。</p>
        ) : null}
        {comparison.adjusted ? (
          <p role="status">画面幅に合わせ、直近に選択した2件を表示しています。</p>
        ) : null}
        {events.length === 0 && !isLoading ? <p>表示できる薬歴がありません。</p> : null}
      </section>
      <HistoryComparison records={comparison.records} />
      {selected && history ? (
        <ClinicalProfileDifference event={selected} current={history} />
      ) : null}

      {selected ? (
        <SelectedEventEditor
          key={`${selectionContextKey}:${selected.id}`}
          selected={selected}
          isFutureScheduled={isFutureScheduled}
          canWrite={canWrite}
          canConfirm={canConfirm}
          canLink={canLink}
          handoverStores={handoverStores}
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
        <Alert role="alert" tone="error">
          {operationError}
        </Alert>
      ) : null}
      <Dialog
        title="記載不足の確認"
        open={missingItemsConfirmation}
        onOpenChange={(open) => {
          if (!open) onCancelMissingConfirm?.();
        }}
        closeLabel="ダイアログを閉じる"
        actions={
          <>
            <DialogCloseButton variant="text" disabled={isWorking}>
              記載に戻る
            </DialogCloseButton>
            <Button disabled={isWorking} onClick={onConfirmMissing}>
              不足を確認して確定する
            </Button>
          </>
        }
      >
        <p>必須の記載項目に不足があります。内容を確認してください。</p>
      </Dialog>
    </div>
  );
}

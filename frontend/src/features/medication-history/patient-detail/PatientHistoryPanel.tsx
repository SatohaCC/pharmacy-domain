"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import type { CareEvent, PatientDetail } from "../schemas";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

type MedicationEntry = NonNullable<CareEvent["dispensed_medications"]>[number];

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

function medicationDisplayName(entry: MedicationEntry): string {
  return entry.brand_name || entry.generic_name || entry.ingredient_name || "";
}

function normalizeDrugKey(name: string): string {
  return name.normalize("NFKC").replace(/\s+/g, "").toLowerCase();
}

type PrescriptionDiffSummary =
  | { kind: "none" }
  | { kind: "initial"; count: number }
  | { kind: "do" }
  | { kind: "diff"; added: string[]; removed: string[] };

/** 処方イベントと直前の過去処方イベントを比較し、Do または薬剤の追加・中止差分を算出する。 */
function summarizePrescriptionDiff(
  event: CareEvent,
  previousEvent: CareEvent | null,
): PrescriptionDiffSummary {
  const currentMeds = (event.dispensed_medications ?? []).filter(
    (entry) => medicationDisplayName(entry).trim().length > 0,
  );
  if (currentMeds.length === 0) return { kind: "none" };
  if (!previousEvent) return { kind: "initial", count: currentMeds.length };

  const previousMeds = (previousEvent.dispensed_medications ?? []).filter(
    (entry) => medicationDisplayName(entry).trim().length > 0,
  );
  const currentMap = new Map<string, string>();
  for (const entry of currentMeds) {
    const name = medicationDisplayName(entry);
    const key = normalizeDrugKey(name);
    if (!currentMap.has(key)) currentMap.set(key, name);
  }
  const previousMap = new Map<string, string>();
  for (const entry of previousMeds) {
    const name = medicationDisplayName(entry);
    const key = normalizeDrugKey(name);
    if (!previousMap.has(key)) previousMap.set(key, name);
  }

  const added: string[] = [];
  const removed: string[] = [];
  for (const [key, name] of currentMap) {
    if (!previousMap.has(key)) added.push(name);
  }
  for (const [key, name] of previousMap) {
    if (!currentMap.has(key)) removed.push(name);
  }
  if (added.length === 0 && removed.length === 0) {
    return { kind: "do" };
  }
  return { kind: "diff", added, removed };
}

function isFollowUpEvent(event: CareEvent): boolean {
  return event.event_type_id.includes("follow_up") || event.event_type_name.includes("フォロー");
}

/** 患者詳細の中央カラム（履歴表示切替領域）。 */
export function PatientHistoryPanel({
  detail,
  storeId,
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
  storeId?: string;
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

  const selectedRef = detail.selected_event?.public_ref ?? null;
  const relatedEventRefs = new Set<string>();
  if (selectedRef !== null) {
    // 紐付け関係を無向グラフとして構築し、A→B→C 等の推移的な連結イベントを BFS で収集する。
    const adjacency = new Map<string, Set<string>>();
    const addEdge = (a: string, b: string) => {
      if (!a || !b || a === b) return;
      let neighborsA = adjacency.get(a);
      if (!neighborsA) {
        neighborsA = new Set<string>();
        adjacency.set(a, neighborsA);
      }
      neighborsA.add(b);
      let neighborsB = adjacency.get(b);
      if (!neighborsB) {
        neighborsB = new Set<string>();
        adjacency.set(b, neighborsB);
      }
      neighborsB.add(a);
    };
    if (detail.selected_event) {
      for (const src of detail.selected_event.linked_sources ?? []) {
        addEdge(selectedRef, src.event_ref);
      }
    }
    for (const candidate of detail.events) {
      if (!candidate.public_ref) continue;
      for (const src of candidate.linked_sources ?? []) {
        addEdge(candidate.public_ref, src.event_ref);
      }
    }
    const queue: string[] = [selectedRef];
    const visited = new Set<string>([selectedRef]);
    while (queue.length > 0) {
      const current = queue.shift();
      if (!current) continue;
      for (const next of adjacency.get(current) ?? []) {
        if (visited.has(next)) continue;
        visited.add(next);
        relatedEventRefs.add(next);
        queue.push(next);
      }
    }
  }
  const rxEvents = detail.events.filter((event) =>
    (event.dispensed_medications ?? []).some(
      (entry) => medicationDisplayName(entry).trim().length > 0,
    ),
  );

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>タイムライン</h2>
      {detail.events.length === 0 ? (
        <p {...stylex.props(styles.mutedText)}>表示できる受付履歴がありません。</p>
      ) : (
        <ol {...stylex.props(styles.eventList)}>
          {detail.events.map((event, index) => {
            const isSelected = selectedRef !== null && event.public_ref === selectedRef;
            const isRelated =
              !isSelected && Boolean(event.public_ref && relatedEventRefs.has(event.public_ref));
            const isLast = index === detail.events.length - 1;
            const rxIndex = rxEvents.findIndex((candidate) => candidate.id === event.id);
            const prevRx =
              rxIndex !== -1 && rxIndex + 1 < rxEvents.length
                ? (rxEvents[rxIndex + 1] ?? null)
                : null;
            const diff =
              rxIndex !== -1 ? summarizePrescriptionDiff(event, prevRx) : { kind: "none" as const };
            const followUp = isFollowUpEvent(event);

            return (
              <li key={event.id} {...stylex.props(styles.timelineItem)}>
                <time dateTime={event.occurred_at} {...stylex.props(styles.timelineDate)}>
                  {formatJstDate(event.occurred_at)}
                </time>
                <div aria-hidden="true" {...stylex.props(styles.timelineAxis)}>
                  <span
                    {...stylex.props(
                      styles.timelineNode,
                      isRelated && styles.timelineNodeRelated,
                      isSelected && styles.timelineNodeActive,
                    )}
                  />
                  {!isLast && <span {...stylex.props(styles.timelineLine)} />}
                </div>
                <button
                  type="button"
                  aria-current={isSelected ? "true" : undefined}
                  {...stylex.props(
                    styles.timelineCard,
                    isRelated && styles.timelineCardRelated,
                    isSelected && styles.timelineCardActive,
                  )}
                  onClick={() => {
                    if (event.public_ref) onSelectReception(event.public_ref);
                  }}
                >
                  <div {...stylex.props(styles.timelineCardHeader)}>
                    <span {...stylex.props(styles.timelineTypeName)}>{event.event_type_name}</span>
                    <Badge tone={event.confirmed_at ? "success" : "neutral"}>
                      {event.confirmed_at ? "確定" : event.is_future_scheduled ? "予定" : "下書き"}
                    </Badge>
                    {isRelated && <Badge tone="neutral">紐付き</Badge>}
                    {diff.kind === "do" && <Badge tone="neutral">Do</Badge>}
                    {diff.kind === "initial" && <Badge tone="neutral">処方 {diff.count}剤</Badge>}
                    {event.store_name && (!storeId || event.store_id !== storeId) && (
                      <span {...stylex.props(styles.timelineMeta)}>{event.store_name}</span>
                    )}
                  </div>
                  {(event.linked_sources ?? []).length > 0 ? (
                    <span {...stylex.props(styles.timelineMeta)}>
                      対象:{" "}
                      {(event.linked_sources ?? [])
                        .map((src) => `${formatJstDate(src.occurred_at)} ${src.event_type_name}`)
                        .join("、")}
                    </span>
                  ) : (
                    followUp && (
                      <span {...stylex.props(styles.timelineMeta)}>
                        フォローアップ
                        {event.store_name && (!storeId || event.store_id !== storeId)
                          ? `（${event.store_name}）`
                          : ""}
                      </span>
                    )
                  )}
                  {diff.kind === "diff" && (
                    <div {...stylex.props(styles.timelineDiffList)}>
                      {diff.added.map((name) => (
                        <Badge key={`add-${name}`} tone="success">
                          +{name}
                        </Badge>
                      ))}
                      {diff.removed.map((name) => (
                        <Badge key={`rem-${name}`} tone="danger">
                          -{name}
                        </Badge>
                      ))}
                    </div>
                  )}
                </button>
              </li>
            );
          })}
        </ol>
      )}
      <p {...stylex.props(styles.mutedText)}>
        全 {detail.total_count ?? detail.events.length} 件中 {detail.events.length} 件を表示
      </p>
    </>
  );
}

"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PharmacistNotice } from "./schemas";

export interface PharmacistNoticesWorkspaceProps {
  storeId: string;
  staffId: string;
  notices: PharmacistNotice[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList?: boolean;
  readOnly?: boolean;
  selectedNotice?: PharmacistNotice | null;
  isLoadingNoticeDetail?: boolean;
  onSelectNotice?: (noticeId: string) => void;
  onStoreIdChange: (storeId: string) => void;
  onStaffIdChange: (staffId: string) => void;
  onDraft?: (input: {
    staff_id: string;
    store_id: string;
    movement_kind: string;
    recipient_kind: string;
    recipient: string;
    effective_date: string;
    submission_deadline: string;
    submission_copy_refs: string[];
  }) => void;
  onTransition?: (
    noticeId: string,
    action: "submit" | "accept" | "return",
    body?: { submission_copy_refs?: string[]; return_reason?: string },
  ) => void;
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
  badge: { fontWeight: "bold" },
  row: { display: "flex", gap: 8, flexWrap: "wrap" },
});

function splitRefs(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

/** 同一異動（対象者・種別・発生日）に属する届出をまとめる。 */
export function groupNoticesByMovement(
  notices: PharmacistNotice[],
): Array<{ key: string; heading: string; notices: PharmacistNotice[] }> {
  const groups = new Map<string, PharmacistNotice[]>();
  for (const notice of notices) {
    const key = `${notice.staff_id}|${notice.movement_kind}|${notice.effective_date}`;
    const existing = groups.get(key) ?? [];
    existing.push(notice);
    groups.set(key, existing);
  }
  return [...groups.entries()].map(([key, items]) => ({
    key,
    heading: `対象者: ${items[0]?.staff_id ?? ""} 異動: ${items[0]?.movement_kind ?? ""} 発生日: ${items[0]?.effective_date ?? ""}`,
    notices: items,
  }));
}

/** 薬剤師異動届出の追跡画面。一つの異動に対する複数提出先を宛先ごとに管理する。readOnly 時は登録・遷移操作を表示しない。 */
export function PharmacistNoticesWorkspace({
  storeId,
  staffId,
  notices,
  actionError,
  isWorking,
  isLoadingList = false,
  readOnly = false,
  selectedNotice = null,
  isLoadingNoticeDetail = false,
  onSelectNotice,
  onStoreIdChange,
  onStaffIdChange,
  onDraft,
  onTransition,
}: PharmacistNoticesWorkspaceProps) {
  const [movementKind, setMovementKind] = useState("transfer");
  const [recipientKind, setRecipientKind] = useState("regional_bureau");
  const [recipient, setRecipient] = useState("地方厚生局");
  const [effectiveDate, setEffectiveDate] = useState("2026-04-01");
  const [deadline, setDeadline] = useState("2026-04-30");
  const [copyRefs, setCopyRefs] = useState("");
  const [returnReason, setReturnReason] = useState("");

  const groups = useMemo(() => groupNoticesByMovement(notices), [notices]);

  return (
    <div>
      {readOnly && actionError ? (
        <p role="alert" {...stylex.props(styles.error)}>
          {actionError}
        </p>
      ) : null}

      <section {...stylex.props(styles.section)} aria-label="対象店舗とスタッフ">
        <h2>対象店舗とスタッフ</h2>
        <label {...stylex.props(styles.field)}>
          店舗ID
          <input
            aria-label="店舗ID"
            value={storeId}
            onChange={(event) => onStoreIdChange(event.target.value)}
            placeholder="store-1"
          />
        </label>
        <label {...stylex.props(styles.field)}>
          スタッフID
          <input
            aria-label="スタッフID"
            value={staffId}
            onChange={(event) => onStaffIdChange(event.target.value)}
            placeholder="staff-1"
          />
        </label>
        {isLoadingList ? <Spinner size="sm" label="薬剤師異動届出を読み込み中…" showLabel /> : null}
      </section>

      <section
        {...stylex.props(styles.section)}
        aria-label={readOnly ? "薬剤師異動届出の履歴" : "薬剤師異動届出の管理"}
      >
        <h2>{readOnly ? "薬剤師異動届出の履歴" : "薬剤師異動届出の管理"}</h2>
        {!readOnly ? (
          <form
            aria-label="薬剤師異動届出の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              onDraft?.({
                staff_id: staffId.trim(),
                store_id: storeId.trim(),
                movement_kind: movementKind.trim(),
                recipient_kind: recipientKind.trim(),
                recipient: recipient.trim(),
                effective_date: effectiveDate,
                submission_deadline: deadline,
                submission_copy_refs: splitRefs(copyRefs),
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              異動種別
              <input
                aria-label="異動種別"
                value={movementKind}
                onChange={(event) => setMovementKind(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出先種別
              <input
                aria-label="提出先種別"
                value={recipientKind}
                onChange={(event) => setRecipientKind(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出先
              <input
                aria-label="提出先"
                value={recipient}
                onChange={(event) => setRecipient(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              異動発生日
              <input
                aria-label="異動発生日"
                type="date"
                value={effectiveDate}
                onChange={(event) => setEffectiveDate(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出期限
              <input
                aria-label="提出期限"
                type="date"
                value={deadline}
                onChange={(event) => setDeadline(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出控え参照（カンマ区切り）
              <input
                aria-label="提出控え参照"
                value={copyRefs}
                onChange={(event) => setCopyRefs(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              差戻し理由
              <input
                aria-label="差戻し理由"
                value={returnReason}
                onChange={(event) => setReturnReason(event.target.value)}
              />
            </label>
            {actionError ? (
              <p role="alert" {...stylex.props(styles.error)}>
                {actionError}
              </p>
            ) : null}
            <button type="submit" disabled={isWorking}>
              届出の下書きを作成する
            </button>
          </form>
        ) : null}

        {groups.map((group) => (
          <div key={group.key}>
            <h3>{group.heading}</h3>
            <ul
              {...stylex.props(styles.list)}
              aria-label={readOnly ? "薬剤師異動届出の履歴一覧" : "薬剤師異動届出の履歴"}
            >
              {group.notices.map((notice) => (
                <li key={notice.id} {...stylex.props(styles.card)}>
                  <span {...stylex.props(styles.badge)}>
                    提出先: {notice.recipient}（{notice.recipient_kind}） 状態: {notice.status}
                  </span>{" "}
                  提出控え: {notice.submission_copy_refs.join("、") || "なし"} 履歴:{" "}
                  {notice.history.join("→") || "なし"}
                  {notice.return_reason ? <span> 差戻し理由: {notice.return_reason}</span> : null}
                  {!readOnly ? (
                    <div {...stylex.props(styles.row)}>
                      <button
                        type="button"
                        disabled={isWorking}
                        onClick={() => {
                          const refs = splitRefs(copyRefs);
                          onTransition?.(notice.id, "submit", {
                            submission_copy_refs: refs.length > 0 ? refs : undefined,
                          });
                        }}
                      >
                        提出する
                      </button>
                      <button
                        type="button"
                        disabled={isWorking}
                        onClick={() => onTransition?.(notice.id, "accept")}
                      >
                        受理を確認する
                      </button>
                      <button
                        type="button"
                        disabled={isWorking}
                        onClick={() =>
                          onTransition?.(notice.id, "return", {
                            return_reason: returnReason.trim() || "差戻し",
                          })
                        }
                      >
                        差戻す
                      </button>
                    </div>
                  ) : null}
                  {readOnly && onSelectNotice ? (
                    <div {...stylex.props(styles.row)}>
                      <button type="button" onClick={() => onSelectNotice(notice.id)}>
                        詳細を表示する
                      </button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ))}

        {isLoadingNoticeDetail ? (
          <Spinner size="sm" label="薬剤師異動届出の詳細を読み込み中…" showLabel />
        ) : null}
        {selectedNotice ? (
          <section aria-label="薬剤師異動届出の詳細" {...stylex.props(styles.section)}>
            <h3>薬剤師異動届出の詳細</h3>
            <ul {...stylex.props(styles.list)}>
              <li>異動種別: {selectedNotice.movement_kind}</li>
              <li>状態: {selectedNotice.status}</li>
              <li>スタッフID: {selectedNotice.staff_id}</li>
              <li>店舗ID: {selectedNotice.store_id}</li>
              <li>
                提出先: {selectedNotice.recipient}（{selectedNotice.recipient_kind}）
              </li>
              <li>異動発生日: {selectedNotice.effective_date}</li>
              <li>提出期限: {selectedNotice.submission_deadline}</li>
              <li>提出控え: {selectedNotice.submission_copy_refs.join("、") || "なし"}</li>
              <li>提出日時: {selectedNotice.submitted_at ?? "—"}</li>
              <li>受理日時: {selectedNotice.accepted_at ?? "—"}</li>
              <li>差戻し日時: {selectedNotice.returned_at ?? "—"}</li>
              <li>差戻し理由: {selectedNotice.return_reason ?? "—"}</li>
              <li>履歴: {selectedNotice.history.join("→") || "なし"}</li>
              <li>受理済み: {selectedNotice.is_accepted ? "はい" : "いいえ"}</li>
            </ul>
          </section>
        ) : null}
      </section>
    </div>
  );
}

"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { pharmacistNoticesWorkspaceStyles as s } from "./PharmacistNoticesWorkspace.styles";
import type { PharmacistNotice } from "./schemas";

const ALL_STORES_VALUE = "__all__";
const ALL_STAFF_VALUE = "__all__";

const MOVEMENT_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "hire", label: "入職" },
  { value: "resignation", label: "退職" },
  { value: "transfer", label: "異動" },
  { value: "managing_pharmacist_change", label: "管理薬剤師変更" },
];

const RECIPIENT_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "regional_bureau", label: "地方厚生局" },
  { value: "health_center", label: "保健所" },
  { value: "public_assistance", label: "生活保護指定機関" },
  { value: "independence_support", label: "自立支援指定機関" },
  { value: "other", label: "その他" },
];

export interface PharmacistNoticesWorkspaceProps {
  storeId: string;
  staffId: string;
  storeOptions?: readonly SelectOption[];
  staffOptions?: readonly SelectOption[];
  staffLabels?: Readonly<Record<string, string>>;
  isLoadingOptions?: boolean;
  viewerNotice?: string | null;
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

function splitRefs(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

function noticeBadgeTone(status: string): "success" | "danger" | "neutral" {
  if (status === "accepted") return "success";
  if (status === "returned") return "danger";
  return "neutral";
}

/** 同一異動（対象者・種別・発生日）に属する届出をまとめる。 */
export function groupNoticesByMovement(
  notices: PharmacistNotice[],
  staffLabels?: Readonly<Record<string, string>>,
): Array<{ key: string; heading: string; notices: PharmacistNotice[] }> {
  const groups = new Map<string, PharmacistNotice[]>();
  for (const notice of notices) {
    const key = `${notice.staff_id}|${notice.movement_kind}|${notice.effective_date}`;
    const existing = groups.get(key) ?? [];
    existing.push(notice);
    groups.set(key, existing);
  }
  return [...groups.entries()].map(([key, items]) => {
    const firstStaffId = items[0]?.staff_id ?? "";
    const staffDisplay = staffLabels?.[firstStaffId] ?? firstStaffId;
    return {
      key,
      heading: `対象者: ${staffDisplay} 異動: ${items[0]?.movement_kind ?? ""} 発生日: ${items[0]?.effective_date ?? ""}`,
      notices: items,
    };
  });
}

/** 薬剤師異動届出の追跡画面。一つの異動に対する複数提出先を宛先ごとに管理する。readOnly 時は登録・遷移操作を表示しない。 */
export function PharmacistNoticesWorkspace({
  storeId,
  staffId,
  storeOptions,
  staffOptions,
  staffLabels,
  isLoadingOptions = false,
  viewerNotice = null,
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
  const [storeError, setStoreError] = useState<string | null>(null);
  const [staffError, setStaffError] = useState<string | null>(null);

  const isStoreSelectMode = storeOptions !== undefined;
  const isStaffSelectMode = staffOptions !== undefined;
  const filterStoreItems = useMemo<readonly SelectOption[]>(() => {
    if (!storeOptions) return [];
    return [{ value: ALL_STORES_VALUE, label: "すべての店舗" }, ...storeOptions];
  }, [storeOptions]);
  const filterStaffItems = useMemo<readonly SelectOption[]>(() => {
    if (!staffOptions) return [];
    return [{ value: ALL_STAFF_VALUE, label: "すべてのスタッフ" }, ...staffOptions];
  }, [staffOptions]);

  const groups = useMemo(
    () => groupNoticesByMovement(notices, staffLabels),
    [notices, staffLabels],
  );

  return (
    <div {...stylex.props(s.root)}>
      {viewerNotice ? (
        <Alert tone="info" title="閲覧専用モード">
          {viewerNotice}
        </Alert>
      ) : null}

      {actionError ? <Alert tone="error">{actionError}</Alert> : null}

      <section {...stylex.props(s.section)} aria-label="対象店舗とスタッフ">
        <h2 {...stylex.props(s.sectionTitle)}>対象店舗とスタッフ</h2>
        <div {...stylex.props(s.fieldGrid)}>
          {isStoreSelectMode ? (
            <Select
              label="対象店舗"
              items={filterStoreItems}
              value={storeId || ALL_STORES_VALUE}
              disabled={isLoadingOptions}
              errorMessage={storeError ?? undefined}
              description={isLoadingOptions ? "候補を読み込み中…" : undefined}
              onValueChange={(value) => {
                const next = !value || value === ALL_STORES_VALUE ? "" : value;
                setStoreError(null);
                onStoreIdChange(next);
              }}
              style={s.fieldMedium}
            />
          ) : (
            <TextField
              label="店舗ID"
              value={storeId}
              onValueChange={onStoreIdChange}
              placeholder="store-1"
              style={s.fieldMedium}
            />
          )}
          {isStaffSelectMode ? (
            <Select
              label="対象スタッフ"
              items={filterStaffItems}
              value={staffId || ALL_STAFF_VALUE}
              disabled={isLoadingOptions}
              errorMessage={staffError ?? undefined}
              description={isLoadingOptions ? "候補を読み込み中…" : undefined}
              onValueChange={(value) => {
                const next = !value || value === ALL_STAFF_VALUE ? "" : value;
                setStaffError(null);
                onStaffIdChange(next);
              }}
              style={s.fieldMedium}
            />
          ) : (
            <TextField
              label="スタッフID"
              value={staffId}
              onValueChange={onStaffIdChange}
              placeholder="staff-1"
              style={s.fieldMedium}
            />
          )}
        </div>
        {isLoadingList ? <Spinner size="sm" label="薬剤師異動届出を読み込み中…" showLabel /> : null}
      </section>

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "薬剤師異動届出の履歴" : "薬剤師異動届出の管理"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly ? "薬剤師異動届出の履歴" : "薬剤師異動届出の管理"}
        </h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="薬剤師異動届出の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              const nextStoreId = storeId.trim();
              const nextStaffId = staffId.trim();
              let valid = true;
              if (isStoreSelectMode && nextStoreId.length === 0) {
                setStoreError("対象店舗を選択してください。");
                valid = false;
              } else {
                setStoreError(null);
              }
              if (isStaffSelectMode && nextStaffId.length === 0) {
                setStaffError("対象スタッフを選択してください。");
                valid = false;
              } else {
                setStaffError(null);
              }
              if (!valid) return;
              onDraft?.({
                staff_id: nextStaffId,
                store_id: nextStoreId,
                movement_kind: movementKind,
                recipient_kind: recipientKind,
                recipient: recipient.trim(),
                effective_date: effectiveDate,
                submission_deadline: deadline,
                submission_copy_refs: splitRefs(copyRefs),
              });
            }}
          >
            <div {...stylex.props(s.fieldGrid)}>
              <Select
                label="異動種別"
                items={MOVEMENT_KIND_OPTIONS}
                value={movementKind}
                onValueChange={(value) => {
                  if (value) setMovementKind(value);
                }}
                style={s.fieldMedium}
              />
              <Select
                label="提出先種別"
                items={RECIPIENT_KIND_OPTIONS}
                value={recipientKind}
                onValueChange={(value) => {
                  if (value) setRecipientKind(value);
                }}
                style={s.fieldMedium}
              />
            </div>
            <TextField
              label="提出先"
              value={recipient}
              onValueChange={setRecipient}
              style={s.fieldMedium}
            />
            <div {...stylex.props(s.fieldGrid)}>
              <TextField
                label="異動発生日"
                type="date"
                value={effectiveDate}
                onValueChange={setEffectiveDate}
                style={s.fieldCompact}
              />
              <TextField
                label="提出期限"
                type="date"
                value={deadline}
                onValueChange={setDeadline}
                style={s.fieldCompact}
              />
            </div>
            <TextField
              label="提出控え参照"
              description="カンマ区切り"
              value={copyRefs}
              onValueChange={setCopyRefs}
              style={s.fieldWide}
            />
            <TextField
              label="差戻し理由"
              value={returnReason}
              onValueChange={setReturnReason}
              style={s.fieldWide}
            />
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                届出の下書きを作成する
              </Button>
            </div>
          </form>
        ) : null}

        {groups.map((group) => (
          <div key={group.key} {...stylex.props(s.group)}>
            <h3 {...stylex.props(s.subTitle)}>{group.heading}</h3>
            <ul
              {...stylex.props(s.list)}
              aria-label={readOnly ? "薬剤師異動届出の履歴一覧" : "薬剤師異動届出の履歴"}
            >
              {group.notices.map((notice) => (
                <li key={notice.id} {...stylex.props(s.card)}>
                  <div {...stylex.props(s.cardHeader)}>
                    <Badge tone={noticeBadgeTone(notice.status)}>
                      提出先: {notice.recipient}（{notice.recipient_kind}） 状態: {notice.status}
                    </Badge>
                  </div>
                  <p {...stylex.props(s.metaText)}>
                    提出控え: {notice.submission_copy_refs.join("、") || "なし"} 履歴:{" "}
                    {notice.history.join("→") || "なし"}
                    {notice.return_reason ? ` 差戻し理由: ${notice.return_reason}` : ""}
                  </p>
                  {!readOnly ? (
                    <div {...stylex.props(s.actions)}>
                      <Button
                        size="sm"
                        variant="tonal"
                        disabled={isWorking}
                        onClick={() => {
                          const refs = splitRefs(copyRefs);
                          onTransition?.(notice.id, "submit", {
                            submission_copy_refs: refs.length > 0 ? refs : undefined,
                          });
                        }}
                      >
                        提出する
                      </Button>
                      <Button
                        size="sm"
                        variant="filled"
                        disabled={isWorking}
                        onClick={() => onTransition?.(notice.id, "accept")}
                      >
                        受理を確認する
                      </Button>
                      <Button
                        size="sm"
                        variant="outlined"
                        disabled={isWorking}
                        onClick={() =>
                          onTransition?.(notice.id, "return", {
                            return_reason: returnReason.trim() || "差戻し",
                          })
                        }
                      >
                        差戻す
                      </Button>
                    </div>
                  ) : null}
                  {readOnly && onSelectNotice ? (
                    <div {...stylex.props(s.actions)}>
                      <Button
                        size="sm"
                        variant="outlined"
                        onClick={() => onSelectNotice(notice.id)}
                      >
                        詳細を表示する
                      </Button>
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
          <section aria-label="薬剤師異動届出の詳細" {...stylex.props(s.detailPanel)}>
            <h3 {...stylex.props(s.subTitle)}>薬剤師異動届出の詳細</h3>
            <ul {...stylex.props(s.detailList)}>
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

"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Switch } from "@/shared/ui/switch/Switch";
import { Tabs } from "@/shared/ui/tabs/Tabs";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import {
  appointManagingPharmacist,
  completeFooterItems,
  FOOTER_LABELS,
  type FooterItem,
  type FooterKey,
  fetchManagingPharmacist,
  fetchStoreSettings,
  type StoreMasters,
  type StoreSettings,
  saveStoreSettings,
  storeSettingsKey,
} from "./store-settings-api";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantWorkShell } from "./TenantWorkShell";

const DEFAULT_FOOTER: FooterItem[] = [
  { key: "timeline", visible: true },
  { key: "summary", visible: true },
  { key: "inquiry", visible: true },
  { key: "prescription_matrix", visible: true },
  { key: "medication_usage_history", visible: true },
  { key: "lab_result", visible: true },
  { key: "prescription_audit", visible: true },
  { key: "remaining_medication", visible: true },
];
const EMPTY_MASTERS: StoreMasters = {
  lab_items: [],
  questionnaire_items: [],
  current_entry_fields: [],
};

function linesToItems(text: string): string[] {
  return text
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** 店舗設定パネル（マスタ系・表示設定系）。権限がなければ警告のみ表示する（#824 AC-01）。 */
export function StoreSettingsPanel({ storeId }: { storeId: string }) {
  const query = useAppQuery({
    queryKey: [...storeSettingsKey, storeId],
    queryFn: ({ signal }) => fetchStoreSettings(storeId, signal),
    retry: false,
  });
  if (query.errorMessage) {
    return (
      <Alert tone="warning">
        店舗設定を変更する権限がありません。店舗管理者で、設定変更権限を持つ職員のみ利用できます。
      </Alert>
    );
  }
  if (!query.data) {
    return <Spinner size="lg" label="店舗設定を確認中…" showLabel />;
  }
  return <StoreSettingsEditor key={storeId} storeId={storeId} data={query.data} />;
}

/** 店舗設定画面（マスタ系・表示設定系）。互換維持用の単独ルート。 */
export function StoreSettingsContainer({ storeId }: { storeId: string }) {
  return (
    <TenantWorkShell
      title="店舗設定"
      showStoreSwitch
      showLogout={false}
      isLoggingOut={false}
      onLogout={() => {}}
    >
      <StoreSettingsPanel storeId={storeId} />
      <p>
        <Link href={`/tenant/stores/${encodeURIComponent(storeId)}`} {...stylex.props(s.navLink)}>
          店舗画面へ戻る
        </Link>
      </p>
    </TenantWorkShell>
  );
}

function StoreSettingsEditor({ storeId, data }: { storeId: string; data: StoreSettings }) {
  const initialMasters = data.local.masters ?? data.inherited?.masters ?? EMPTY_MASTERS;
  const [labText, setLabText] = useState(
    initialMasters.lab_items
      .map((item) => [item.name, item.unit, item.low, item.high].join(","))
      .join("\n"),
  );
  const [questionnaireText, setQuestionnaireText] = useState(
    initialMasters.questionnaire_items.join("\n"),
  );
  const [currentEntryText, setCurrentEntryText] = useState(
    initialMasters.current_entry_fields.join("\n"),
  );
  const masters: StoreMasters = {
    lab_items: linesToItems(labText).map((line) => {
      const [name = "", unit = "", low = "", high = ""] = line
        .split(",")
        .map((part) => part.trim());
      return { name, unit, low, high };
    }),
    questionnaire_items: linesToItems(questionnaireText),
    current_entry_fields: linesToItems(currentEntryText),
  };
  // 既存の店舗設定に欠落した現行フッター項目（過去処方マトリクス等）を表示ONで補完する。
  // 店舗側に保存済み設定がある場合のみ補完分を保存対象とし、法人継承そのものは壊さない。
  const localFooter = data.local.footer_display ?? null;
  const [footer, setFooter] = useState<FooterItem[]>(
    localFooter !== null
      ? completeFooterItems(localFooter)
      : completeFooterItems(data.inherited?.footer_display ?? DEFAULT_FOOTER),
  );
  const [mastersDirty, setMastersDirty] = useState(false);
  const [footerDirty, setFooterDirty] = useState(false);
  const [checklists, setChecklists] = useState<Record<string, string>>(
    Object.fromEntries(
      Object.entries(data.local.checklists).map(([id, items]) => [id, items.join("\n")]),
    ),
  );
  const [eventTypeId, setEventTypeId] = useState(data.event_types[0]?.id ?? "");
  const [version, setVersion] = useState(data.local.version);
  const save = useAppMutation({
    mutationFn: () =>
      saveStoreSettings(storeId, {
        ...data.local,
        version,
        checklists: Object.fromEntries(
          Object.entries(checklists).map(([id, text]) => [id, linesToItems(text)]),
        ),
        // 未編集のマスタ・フッターは法人継承を壊さないよう現行値をそのまま送る。
        masters: mastersDirty ? masters : (data.local.masters ?? null),
        footer_display: footerDirty ? footer : (data.local.footer_display ?? null),
      }),
    invalidateKeys: [storeSettingsKey],
    onSuccess: (result) => setVersion(result.local.version),
  });

  const saveButton = (
    <div {...stylex.props(s.headerActions)}>
      <Button type="button" disabled={save.isPending} onClick={() => save.mutate(undefined)}>
        店舗設定を保存
      </Button>
      {save.data && <p role="status">店舗設定を保存しました。</p>}
      {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
    </div>
  );

  function moveFooter(index: number, direction: -1 | 1) {
    const next = [...footer];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    const current = next[index];
    const other = next[target];
    if (!current || !other) return;
    next[index] = other;
    next[target] = current;
    setFooterDirty(true);
    setFooter(next);
  }

  return (
    <Tabs
      aria-label="店舗設定"
      items={[
        {
          value: "basic",
          label: "薬局店舗基本設定",
          content: (
            <section {...stylex.props(s.section)}>
              <p>
                基本情報・保険薬局指定・行政許可・掲示は既存の店舗詳細タブに残し、この画面では移設しません。
              </p>
              <Link
                href={`/tenant/stores/${encodeURIComponent(storeId)}`}
                {...stylex.props(s.navLink)}
              >
                店舗画面を開く
              </Link>
              <ManagingPharmacistPanel storeId={storeId} />
            </section>
          ),
        },
        {
          value: "staff",
          label: "スタッフ管理・権限",
          content: (
            <section {...stylex.props(s.section)}>
              <p>スタッフと権限は既存の「この店舗のユーザー」で管理します。</p>
              <Link
                href={`/tenant/manage/stores/${encodeURIComponent(storeId)}`}
                {...stylex.props(s.navLink)}
              >
                この店舗のユーザーを開く
              </Link>
            </section>
          ),
        },
        {
          value: "categories",
          label: "薬歴記載区分マスタ",
          content: (
            <section {...stylex.props(s.section)}>
              <Select
                label="イベント種別"
                items={data.event_types.map(({ id, name, active }) => ({
                  value: id,
                  label: active ? name : `${name}（利用停止）`,
                }))}
                value={eventTypeId}
                onValueChange={(value) => value && setEventTypeId(value)}
              />
              <Textarea
                label="記載チェック項目"
                description="1行に1項目を入力してください。保存すると薬歴記載画面に反映されます。"
                rows={6}
                value={checklists[eventTypeId] ?? ""}
                onValueChange={(text) =>
                  setChecklists((current) => ({ ...current, [eventTypeId]: text }))
                }
              />
              {saveButton}
            </section>
          ),
        },
        {
          value: "lab",
          label: "検査値設定",
          content: (
            <section {...stylex.props(s.section)}>
              <Textarea
                label="検査値項目"
                description="1行に「項目名,単位,下限,上限」の形式で入力してください（単位・基準値は省略可）。"
                rows={6}
                value={labText}
                onValueChange={(text) => {
                  setMastersDirty(true);
                  setLabText(text);
                }}
              />
              {saveButton}
            </section>
          ),
        },
        {
          value: "questionnaire",
          label: "問診票マスタ設定",
          content: (
            <section {...stylex.props(s.section)}>
              <Textarea
                label="問診票項目"
                description="1行に1項目を入力してください。"
                rows={6}
                value={questionnaireText}
                onValueChange={(text) => {
                  setMastersDirty(true);
                  setQuestionnaireText(text);
                }}
              />
              {saveButton}
            </section>
          ),
        },
        {
          value: "current-entry",
          label: "今回記載欄",
          content: (
            <section {...stylex.props(s.section)}>
              <Textarea
                label="今回記載欄の項目"
                description="1行に1項目を入力してください。"
                rows={6}
                value={currentEntryText}
                onValueChange={(text) => {
                  setMastersDirty(true);
                  setCurrentEntryText(text);
                }}
              />
              {saveButton}
            </section>
          ),
        },
        {
          value: "display",
          label: "画面表示設定",
          content: (
            <section {...stylex.props(s.section)}>
              <p>患者詳細フッターの店舗既定です。個人設定がある職員は個人設定が優先されます。</p>
              <ul {...stylex.props(s.list)}>
                {footer.map((item, index) => (
                  <li key={item.key} {...stylex.props(s.card)}>
                    <span>{FOOTER_LABELS[item.key]}</span>
                    <Switch
                      label={`${FOOTER_LABELS[item.key]}を表示`}
                      checked={item.visible}
                      onCheckedChange={(checked) => {
                        setFooterDirty(true);
                        setFooter((current) =>
                          current.map((entry) =>
                            entry.key === item.key
                              ? { ...entry, visible: checked === true }
                              : entry,
                          ),
                        );
                      }}
                    />
                    <Button
                      type="button"
                      variant="outlined"
                      disabled={index === 0}
                      onClick={() => moveFooter(index, -1)}
                    >
                      {FOOTER_LABELS[item.key]}を上へ
                    </Button>
                    <Button
                      type="button"
                      variant="outlined"
                      disabled={index === footer.length - 1}
                      onClick={() => moveFooter(index, 1)}
                    >
                      {FOOTER_LABELS[item.key]}を下へ
                    </Button>
                  </li>
                ))}
              </ul>
              <p>
                プレビュー:{" "}
                {footer
                  .filter((item) => item.visible)
                  .map((item) => FOOTER_LABELS[item.key as FooterKey])
                  .join(" / ") || "表示項目なし"}
              </p>
              {saveButton}
            </section>
          ),
        },
      ]}
    />
  );
}

function ManagingPharmacistPanel({ storeId }: { storeId: string }) {
  const query = useAppQuery({
    queryKey: [...storeSettingsKey, storeId, "managing-pharmacist"],
    queryFn: ({ signal }) => fetchManagingPharmacist(storeId, signal),
    retry: false,
  });
  const [staffId, setStaffId] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [validTo, setValidTo] = useState("");
  const [tenureFrom, setTenureFrom] = useState("");
  const [weeklyHours, setWeeklyHours] = useState("");
  const appoint = useAppMutation({
    mutationFn: () =>
      appointManagingPharmacist(storeId, {
        staff_id: staffId,
        valid_from: validFrom,
        valid_to: validTo || null,
        tenure_from: tenureFrom,
        weekly_hours: weeklyHours,
      }),
    invalidateKeys: [storeSettingsKey],
  });
  if (query.errorMessage) return <Alert tone="error">{query.errorMessage}</Alert>;
  if (!query.data) return <Spinner label="管理薬剤師を確認中…" showLabel />;
  return (
    <section {...stylex.props(s.section)} aria-labelledby="managing-pharmacist-heading">
      <h3 id="managing-pharmacist-heading">管理薬剤師の任命</h3>
      <Select
        label="候補（店舗所属薬剤師）"
        items={query.data.candidates.map((candidate) => ({
          value: candidate.staff_id,
          label: candidate.name,
        }))}
        value={staffId}
        onValueChange={(value) => value && setStaffId(value)}
      />
      <TextField
        label="就任日"
        type="date"
        required
        value={validFrom}
        onValueChange={setValidFrom}
      />
      <TextField label="退任日（任意）" type="date" value={validTo} onValueChange={setValidTo} />
      <TextField
        label="在籍開始日"
        type="date"
        required
        value={tenureFrom}
        onValueChange={setTenureFrom}
      />
      <TextField
        label="週勤務時間"
        type="number"
        required
        value={weeklyHours}
        onValueChange={setWeeklyHours}
      />
      <div>
        <Button
          type="button"
          disabled={!staffId || !validFrom || !tenureFrom || !weeklyHours || appoint.isPending}
          onClick={() => appoint.mutate(undefined)}
        >
          管理薬剤師に任命
        </Button>
      </div>
      {appoint.data && <p role="status">管理薬剤師を任命しました。</p>}
      {appoint.errorMessage && <Alert tone="error">{appoint.errorMessage}</Alert>}
      <h4>任命履歴</h4>
      {query.data.history.length === 0 ? (
        <p>任命履歴はありません。</p>
      ) : (
        <ul {...stylex.props(s.list)}>
          {query.data.history.map((item) => (
            <li key={item.id} {...stylex.props(s.card)}>
              <span>
                {item.name}: {item.valid_from} 〜 {item.valid_to ?? "現在"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

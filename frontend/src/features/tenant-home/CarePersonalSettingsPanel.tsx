"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Switch } from "@/shared/ui/switch/Switch";
import {
  careSettingsKey,
  fetchCarePersonalSettings,
  type PersonalSettings,
  saveCarePersonalSettings,
} from "./care-settings-api";
import {
  completeFooterItems,
  FOOTER_LABELS,
  type FooterItem,
  savePersonalFooter,
} from "./store-settings-api";
import { tenantHomeStyles as s } from "./TenantHome.styles";

const key = [...careSettingsKey, "personal"] as const;

export function CarePersonalSettingsPanel() {
  const [open, setOpen] = useState(false);
  return (
    <details
      {...stylex.props(s.settingsPanel)}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>薬歴の個人設定</summary>
      {open && <CarePersonalSettingsForm />}
    </details>
  );
}

function CarePersonalSettingsForm() {
  const query = useAppQuery({
    queryKey: key,
    queryFn: ({ signal }) => fetchCarePersonalSettings(signal),
    retry: false,
  });
  const [draft, setDraft] = useState<PersonalSettings["history_order"] | null>(null);
  const [saved, setSaved] = useState(false);
  const save = useAppMutation({
    mutationFn: saveCarePersonalSettings,
    invalidateKeys: [key],
    onSuccess: () => {
      setDraft(null);
      setSaved(true);
    },
  });
  if (query.errorMessage) return <Alert tone="error">{query.errorMessage}</Alert>;
  if (!query.data) return <Spinner label="個人設定を確認中…" showLabel />;

  return (
    <form
      {...stylex.props(s.section)}
      onSubmit={(event) => {
        event.preventDefault();
        if (draft !== null) save.mutate({ history_order: draft });
      }}
    >
      <Select
        label="薬歴一覧の表示順"
        items={[
          { value: "newest_first", label: "新しい順" },
          { value: "oldest_first", label: "古い順" },
        ]}
        value={draft ?? query.data.history_order}
        onValueChange={(value) => {
          if (value === "newest_first" || value === "oldest_first") {
            setSaved(false);
            setDraft(value);
          }
        }}
        disabled={save.isPending}
      />
      <div>
        <Button type="submit" disabled={draft === null || save.isPending}>
          個人設定を保存
        </Button>
      </div>
      {saved && <p role="status">個人設定を保存しました。</p>}
      {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
      <PersonalFooterEditor initial={query.data.footer_display ?? null} />
    </form>
  );
}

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

/** 患者詳細フッターの個人設定。未設定時は店舗既定が使われる（#824 決定7）。 */
function PersonalFooterEditor({ initial }: { initial: FooterItem[] | null }) {
  // 既存の個人設定に欠落した現行フッター項目（過去処方マトリクス等）を表示ONで補完する。
  const [footer, setFooter] = useState<FooterItem[]>(() =>
    completeFooterItems(initial ?? DEFAULT_FOOTER),
  );
  const save = useAppMutation({
    mutationFn: (value: FooterItem[] | null) => savePersonalFooter(value),
    invalidateKeys: [key],
  });
  function move(index: number, direction: -1 | 1) {
    const next = [...footer];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    const current = next[index];
    const other = next[target];
    if (!current || !other) return;
    next[index] = other;
    next[target] = current;
    setFooter(next);
  }
  return (
    <section {...stylex.props(s.section)} aria-labelledby="personal-footer-heading">
      <h3 id="personal-footer-heading">患者詳細フッター（個人設定）</h3>
      <p>個人設定を保存すると店舗既定より優先されます。</p>
      <ul {...stylex.props(s.list)}>
        {footer.map((item, index) => (
          <li key={item.key} {...stylex.props(s.card)}>
            <span>{FOOTER_LABELS[item.key]}</span>
            <Switch
              label={`${FOOTER_LABELS[item.key]}を表示`}
              checked={item.visible}
              onCheckedChange={(checked) =>
                setFooter((current) =>
                  current.map((entry) =>
                    entry.key === item.key ? { ...entry, visible: checked === true } : entry,
                  ),
                )
              }
            />
            <Button
              type="button"
              variant="outlined"
              disabled={index === 0}
              onClick={() => move(index, -1)}
            >
              {FOOTER_LABELS[item.key]}を上へ
            </Button>
            <Button
              type="button"
              variant="outlined"
              disabled={index === footer.length - 1}
              onClick={() => move(index, 1)}
            >
              {FOOTER_LABELS[item.key]}を下へ
            </Button>
          </li>
        ))}
      </ul>
      <div {...stylex.props(s.headerActions)}>
        <Button type="button" disabled={save.isPending} onClick={() => save.mutate(footer)}>
          フッター個人設定を保存
        </Button>
        <Button
          type="button"
          variant="outlined"
          disabled={save.isPending}
          onClick={() => save.mutate(null)}
        >
          個人設定を解除して店舗既定を使う
        </Button>
      </div>
      {save.data && <p role="status">フッター個人設定を保存しました。</p>}
      {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
    </section>
  );
}

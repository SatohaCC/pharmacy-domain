"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  careSettingsKey,
  fetchCarePersonalSettings,
  type PersonalSettings,
  saveCarePersonalSettings,
} from "./care-settings-api";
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
    </form>
  );
}

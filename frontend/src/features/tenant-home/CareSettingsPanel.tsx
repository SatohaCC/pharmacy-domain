"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import {
  addCareEventType,
  type CareSettings,
  type CareSettingsInput,
  careSettingsKey,
  fetchCareSettings,
  nsipsChangePolicy,
  saveCareSettings,
  stopCareEventType,
} from "./care-settings-api";
import { tenantHomeStyles as s } from "./TenantHome.styles";

const nsipsOptions = [
  { value: "reopen", label: "未完了へ戻す" },
  { value: "keep_completed", label: "完了を維持して変更を表示" },
];

export function CareSettingsPanel({
  storeId,
  readOnly = false,
}: {
  storeId: string | null;
  readOnly?: boolean;
}) {
  const [opened, setOpened] = useState(false);
  return (
    <details
      {...stylex.props(s.settingsPanel)}
      onToggle={(event) => {
        if (event.currentTarget.open) setOpened(true);
      }}
    >
      <summary>{storeId === null ? "法人の薬歴設定" : "店舗の薬歴設定"}</summary>
      {opened && <CareSettingsEditor key={storeId} storeId={storeId} readOnly={readOnly} />}
    </details>
  );
}

function CareSettingsEditor({ storeId, readOnly }: { storeId: string | null; readOnly: boolean }) {
  const query = useAppQuery({
    queryKey: [...careSettingsKey, storeId],
    queryFn: ({ signal }) => fetchCareSettings(storeId, signal),
    retry: false,
  });
  if (query.errorMessage) {
    return <Alert tone="error">{query.errorMessage}</Alert>;
  }
  if (!query.data) {
    return <Spinner label="設定を確認中…" showLabel />;
  }

  return (
    <div {...stylex.props(s.section)}>
      <CareSettingsForm
        data={query.data}
        storeId={storeId}
        readOnly={readOnly}
        onReload={query.refetch}
      />
      {storeId === null && <EventTypesEditor types={query.data.event_types} readOnly={readOnly} />}
    </div>
  );
}

function CareSettingsForm({
  data,
  storeId,
  readOnly,
  onReload,
}: {
  data: CareSettings;
  storeId: string | null;
  readOnly: boolean;
  onReload: () => void;
}) {
  const [eventTypeId, setEventTypeId] = useState(data.event_types[0]?.id ?? "");
  const [changes, setChanges] = useState<{
    version: CareSettingsInput["version"];
    checklists: Record<string, string>;
    policy: CareSettingsInput["nsips_change_policy"];
  } | null>(null);
  const current = changes ?? {
    version: data.local.version,
    checklists: Object.fromEntries(
      Object.entries(data.local.checklists).map(([id, items]) => [id, items.join("\n")]),
    ),
    policy: data.local.nsips_change_policy,
  };
  const { checklists, policy } = current;
  const stale = current.version !== data.local.version;
  const save = useAppMutation({
    mutationFn: (input: CareSettingsInput) => saveCareSettings(storeId, input),
    invalidateKeys: [careSettingsKey],
    onSuccess: () => setChanges(null),
  });

  function setChecklist(text: string | null) {
    const updated = { ...checklists };
    if (text === null) {
      delete updated[eventTypeId];
    } else {
      updated[eventTypeId] = text;
    }
    save.reset();
    setChanges({ ...current, checklists: updated });
  }

  const localChecklist = Object.hasOwn(checklists, eventTypeId);
  const inheritedChecklist = data.inherited?.checklists[eventTypeId] ?? [];
  const inheritedPolicy = data.inherited?.nsips_change_policy ?? "reopen";
  const fallbackLabel = nsipsOptions.find((item) => item.value === inheritedPolicy)?.label;
  const policyOptions =
    storeId === null
      ? nsipsOptions
      : [{ value: "inherit", label: `法人設定を継承（${fallbackLabel}）` }, ...nsipsOptions];

  return (
    <form
      {...stylex.props(s.section)}
      onSubmit={(event) => {
        event.preventDefault();
        if (readOnly || !changes || stale) return;
        save.mutate({
          version: current.version,
          checklists: Object.fromEntries(
            Object.entries(checklists).map(([id, items]) => [
              id,
              items
                .split("\n")
                .map((item) => item.trim())
                .filter(Boolean),
            ]),
          ),
          nsips_change_policy: policy,
        });
      }}
    >
      <fieldset disabled={save.isPending} {...stylex.props(s.settingsFields)}>
        <legend>記載チェック項目</legend>
        <Select
          label="イベント種別"
          items={data.event_types.map(({ id, name, active }) => ({
            value: id,
            label: active ? name : `${name}（利用停止）`,
          }))}
          value={eventTypeId}
          onValueChange={(value) => value && setEventTypeId(value)}
        />
        {storeId !== null && (
          <Select
            label="記載チェック項目の適用"
            items={[
              { value: "inherit", label: "法人設定を継承" },
              { value: "override", label: "店舗独自の項目を設定" },
            ]}
            value={localChecklist ? "override" : "inherit"}
            disabled={readOnly || save.isPending}
            onValueChange={(value) => {
              if (value === "override") {
                setChecklist(inheritedChecklist.join("\n"));
              } else if (value === "inherit") {
                setChecklist(null);
              }
            }}
          />
        )}
        {storeId === null || localChecklist ? (
          <Textarea
            label="チェック項目"
            description="1行に1項目を入力してください。"
            rows={4}
            value={checklists[eventTypeId] ?? ""}
            disabled={readOnly || save.isPending}
            onValueChange={setChecklist}
          />
        ) : (
          <p>法人の設定 {inheritedChecklist.join("、") || "項目なし"}</p>
        )}
      </fieldset>

      <Select
        label="完了後にNSIPSが変更されたとき"
        items={policyOptions}
        value={policy ?? (storeId === null ? "reopen" : "inherit")}
        onValueChange={(value) => {
          save.reset();
          setChanges({ ...current, policy: nsipsChangePolicy.safeParse(value).data ?? null });
        }}
        disabled={readOnly || save.isPending}
      />
      {!readOnly && (
        <div {...stylex.props(s.headerActions)}>
          <Button type="submit" disabled={!changes || stale || save.isPending}>
            薬歴設定を保存
          </Button>
          {(stale || save.errorMessage) && (
            <Button
              type="button"
              variant="outlined"
              onClick={() => {
                setChanges(null);
                save.reset();
                onReload();
              }}
            >
              編集を破棄して再読込
            </Button>
          )}
        </div>
      )}
      {stale && !save.isPending && (
        <Alert tone="error">設定が更新されています。再読込してください。</Alert>
      )}
      {save.data && !changes && <p role="status">薬歴設定を保存しました。</p>}
      {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
    </form>
  );
}

function EventTypesEditor({
  types,
  readOnly,
}: {
  types: CareSettings["event_types"];
  readOnly: boolean;
}) {
  const [name, setName] = useState("");
  const add = useAppMutation({
    mutationFn: addCareEventType,
    invalidateKeys: [careSettingsKey],
    onSuccess: () => setName(""),
  });
  const stop = useAppMutation({ mutationFn: stopCareEventType, invalidateKeys: [careSettingsKey] });
  const customTypes = types.filter((type) => type.custom);
  const pending = add.isPending || stop.isPending;
  return (
    <section {...stylex.props(s.section)}>
      <h3>法人独自のイベント種別</h3>
      {!readOnly && (
        <form
          {...stylex.props(s.headerActions)}
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim()) add.mutate(name.trim());
          }}
        >
          <TextField
            label="イベント種別名"
            value={name}
            onValueChange={setName}
            maxLength={60}
            required
          />
          <Button type="submit" disabled={!name.trim() || pending}>
            追加
          </Button>
        </form>
      )}
      {customTypes.length > 0 && (
        <ul {...stylex.props(s.list)}>
          {customTypes.map((type) => (
            <li key={type.id} {...stylex.props(s.card)}>
              <span>{type.name}</span>
              {type.active ? (
                !readOnly && (
                  <Button
                    type="button"
                    variant="outlined"
                    disabled={pending}
                    onClick={() => stop.mutate(type.id)}
                  >
                    {type.name}を利用停止
                  </Button>
                )
              ) : (
                <span>利用停止</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {(add.errorMessage || stop.errorMessage) && (
        <Alert tone="error">{add.errorMessage ?? stop.errorMessage}</Alert>
      )}
    </section>
  );
}

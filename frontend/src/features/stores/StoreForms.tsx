"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { type ReactNode, useId, useState } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { storesStyles as s } from "./Stores.styles";
import {
  type BusinessStatus,
  businessStatusLabels,
  businessStatusSchema,
  initialBusinessStatuses,
  permittedStatusChanges,
  type Store,
  type StoreBrand,
  type StoreCreateInput,
  type StoreEditAction,
  type StoreLocation,
} from "./store-model";

function value(data: FormData, key: string): string {
  return String(data.get(key) ?? "").trim();
}

function effectiveDate(data: FormData): string | undefined {
  return value(data, "effective_date") || undefined;
}

function statusOptions(statuses: readonly BusinessStatus[]): SelectOption[] {
  return statuses.map((status) => ({ value: status, label: businessStatusLabels[status] }));
}

function SettingsForm({
  title,
  button,
  disabled,
  children,
  onSubmit,
}: {
  title: string;
  button: string;
  disabled: boolean;
  children: ReactNode;
  onSubmit: (data: FormData) => void;
}) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} {...stylex.props(layout.panel)}>
      <h2 id={headingId} {...stylex.props(s.heading)}>
        {title}
      </h2>
      <form
        aria-labelledby={headingId}
        onSubmit={(event) => {
          event.preventDefault();
          if (!disabled) onSubmit(new FormData(event.currentTarget));
        }}
      >
        <fieldset disabled={disabled} {...stylex.props(s.form, s.fields)}>
          {children}
          <Button type="submit" disabled={disabled} style={s.button}>
            {button}
          </Button>
        </fieldset>
      </form>
    </section>
  );
}

export function StoreCreateForm({
  corporations,
  pending,
  error,
  onCreate,
}: {
  corporations: readonly SelectOption[];
  pending: boolean;
  error: string | null;
  onCreate: (input: StoreCreateInput) => void;
}) {
  const [initialStatus, setInitialStatus] = useState<BusinessStatus>("preparing");
  const [preferredOperator, setPreferredOperator] = useState<string | null>(null);
  const operators =
    initialStatus === "preparing"
      ? corporations
      : corporations.map((item) => ({ ...item, disabled: false }));
  const selectedOperator = operators.some(
    (operator) => operator.value === preferredOperator && !operator.disabled,
  )
    ? preferredOperator
    : null;
  return (
    <div {...stylex.props(s.form)}>
      <Link href="/vendor/stores" {...stylex.props(s.link)}>
        店舗一覧に戻る
      </Link>
      {error && <Alert tone="error">{error}</Alert>}
      <SettingsForm
        title="新規店舗登録"
        button="店舗を登録"
        disabled={pending || corporations.length === 0}
        onSubmit={(data) => {
          const status = businessStatusSchema.safeParse(value(data, "business_status"));
          const corporation_id = value(data, "corporation_id");
          if (status.success && corporation_id) {
            onCreate({
              name: value(data, "name"),
              corporation_id,
              business_status: status.data,
              effective_from: effectiveDate(data),
            });
          }
        }}
      >
        <TextField name="name" label="店舗名" maxLength={120} required />
        <Select
          name="corporation_id"
          label="開設者"
          items={operators}
          value={selectedOperator}
          onValueChange={setPreferredOperator}
          required
        />
        <Select
          name="business_status"
          label="初期の営業状態"
          items={statusOptions(initialBusinessStatuses)}
          value={initialStatus}
          onValueChange={(status) => {
            const result = businessStatusSchema.safeParse(status);
            if (result.success) setInitialStatus(result.data);
          }}
          required
        />
        <TextField name="effective_date" type="date" label="登録の効力開始日" />
        {corporations.length === 0 && <p>店舗を登録するには、開設者を先に登録してください。</p>}
      </SettingsForm>
    </div>
  );
}

interface StoreEditFormProps {
  store: Store;
  location: StoreLocation | null;
  brand: StoreBrand | null;
  corporations: readonly SelectOption[];
  pending: boolean;
  error: string | null;
  saved: boolean;
  onSave: (input: StoreEditAction) => void;
}

export function StoreEditForm({
  store,
  location,
  brand,
  corporations,
  pending,
  error,
  saved,
  onSave,
}: StoreEditFormProps) {
  const transitions = permittedStatusChanges[store.business_status];
  const operator = corporations.find((item) => item.value === store.corporation_id);
  const availableOperators = corporations.filter(
    (item) => item.value !== store.corporation_id && !item.disabled,
  );
  return (
    <div {...stylex.props(s.form)}>
      <Link href="/vendor/stores" {...stylex.props(s.link)}>
        店舗一覧に戻る
      </Link>
      <h2 {...stylex.props(layout.panelHeading)}>{store.name}</h2>
      {error && <Alert tone="error">{error}</Alert>}
      {saved && !pending && !error && (
        <Alert tone="success" role="status">
          変更を保存しました。
        </Alert>
      )}
      <div {...stylex.props(s.settings)}>
        <SettingsForm
          title="店舗名"
          button="店舗名を保存"
          disabled={pending || store.business_status === "preparation_cancelled"}
          onSubmit={(data) => onSave({ kind: "name", body: { name: value(data, "name") } })}
        >
          <TextField
            key={store.name}
            name="name"
            label="店舗名"
            defaultValue={store.name}
            maxLength={120}
            required
          />
        </SettingsForm>

        <SettingsForm
          title="営業状態"
          button="営業状態を変更"
          disabled={pending || transitions.length === 0}
          onSubmit={(data) => {
            const status = businessStatusSchema.safeParse(value(data, "business_status"));
            if (status.success && transitions.includes(status.data)) {
              onSave({ kind: "business-status", body: { business_status: status.data } });
            }
          }}
        >
          <p {...stylex.props(s.summary)}>現在: {businessStatusLabels[store.business_status]}</p>
          {transitions.length > 0 ? (
            <Select
              key={store.business_status}
              name="business_status"
              label="変更後の営業状態"
              items={statusOptions(transitions)}
              required
            />
          ) : (
            <p>この状態から変更できる営業状態はありません。</p>
          )}
        </SettingsForm>

        <SettingsForm
          title="システム入力状態"
          button="入力状態を切り替え"
          disabled={pending}
          onSubmit={() =>
            onSave({
              kind: "system-input-status",
              body: {
                system_input_status:
                  store.system_input_status === "enabled" ? "read_only" : "enabled",
              },
            })
          }
        >
          <p {...stylex.props(s.summary)}>
            現在: {store.system_input_status === "enabled" ? "入力可" : "参照のみ"}
          </p>
        </SettingsForm>

        <SettingsForm
          title="開設者"
          button="開設者を切り替え"
          disabled={pending || availableOperators.length === 0}
          onSubmit={(data) => {
            const corporation_id = value(data, "corporation_id");
            if (corporation_id)
              onSave({
                kind: "corporation",
                body: { corporation_id, effective_date: effectiveDate(data) },
              });
          }}
        >
          <p {...stylex.props(s.summary)}>現在: {operator?.label ?? "取得できませんでした"}</p>
          <Select
            key={store.corporation_id}
            name="corporation_id"
            label="新しい開設者"
            items={availableOperators}
            required
          />
          <TextField
            key={`date-${store.corporation_id}`}
            name="effective_date"
            label="開設者の切替日"
            type="date"
          />
        </SettingsForm>

        <SettingsForm
          title="所在地"
          button={location ? "移転を登録" : "所在地を登録"}
          disabled={pending}
          onSubmit={(data) => {
            const address = value(data, "address");
            const section = value(data, "section") || null;
            const date = effectiveDate(data);
            onSave(
              location
                ? { kind: "relocate", body: { address, section, effective_date: date } }
                : { kind: "register-location", body: { address, section, valid_from: date } },
            );
          }}
        >
          <p {...stylex.props(s.summary)}>
            現在:{" "}
            {location ? [location.address, location.section].filter(Boolean).join(" ") : "未登録"}
          </p>
          <TextField
            key={location?.id ?? "unregistered"}
            name="address"
            label="住所"
            autoComplete="street-address"
            maxLength={500}
            required
          />
          <TextField
            key={`section-${location?.id ?? "unregistered"}`}
            name="section"
            label="建物・区画"
            maxLength={200}
          />
          <TextField
            key={`date-${location?.id ?? "unregistered"}`}
            name="effective_date"
            label={location ? "移転日" : "利用開始日"}
            type="date"
          />
        </SettingsForm>

        <SettingsForm
          title="屋号"
          button={brand ? "屋号を変更" : "屋号を登録"}
          disabled={pending}
          onSubmit={(data) => {
            const brand_name = value(data, "brand_name");
            const date = effectiveDate(data);
            onSave(
              brand
                ? { kind: "switch-brand", body: { brand_name, effective_date: date } }
                : { kind: "register-brand", body: { brand_name, valid_from: date } },
            );
          }}
        >
          <p {...stylex.props(s.summary)}>現在: {brand?.brand_name ?? "未登録"}</p>
          <TextField
            key={brand?.id ?? "unregistered"}
            name="brand_name"
            label="新しい屋号"
            maxLength={120}
            required
          />
          <TextField
            key={`date-${brand?.id ?? "unregistered"}`}
            name="effective_date"
            label="屋号の適用開始日"
            type="date"
          />
        </SettingsForm>
      </div>
    </div>
  );
}

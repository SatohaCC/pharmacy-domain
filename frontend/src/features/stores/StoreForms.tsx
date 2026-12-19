"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { type ReactNode, useId } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import type { Corporation } from "@/features/corporations/schemas";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { RadioGroup } from "@/shared/ui/radio-group/RadioGroup";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { StoreLocationSection } from "./StoreLocationSection";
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

export function value(data: FormData, key: string): string {
  return String(data.get(key) ?? "").trim();
}

function effectiveDate(data: FormData): string | undefined {
  return value(data, "effective_date") || undefined;
}

function statusOptions(statuses: readonly BusinessStatus[]): SelectOption[] {
  return statuses.map((status) => ({ value: status, label: businessStatusLabels[status] }));
}

function OptionalEffectiveDate({
  label,
  date,
  onDateChange,
}: {
  label: string;
  date?: string;
  onDateChange?: (date: string) => void;
}) {
  return (
    <details>
      <summary>日付を指定（省略時は当日）</summary>
      <TextField
        style={formFieldWidths.date}
        name="effective_date"
        type="date"
        label={label}
        value={date}
        onValueChange={onDateChange}
      />
    </details>
  );
}

export function SettingsForm({
  title,
  button,
  disabled,
  submitDisabled = false,
  children,
  onSubmit,
}: {
  title: string;
  button: string;
  disabled: boolean;
  submitDisabled?: boolean;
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
          if (!disabled && !submitDisabled) onSubmit(new FormData(event.currentTarget));
        }}
      >
        <fieldset disabled={disabled} {...stylex.props(s.form, s.fields)}>
          {children}
          <Button type="submit" disabled={disabled || submitDisabled} style={s.button}>
            {button}
          </Button>
        </fieldset>
      </form>
    </section>
  );
}

export function StoreCreateForm({
  corporation,
  brands,
  pending,
  error,
  onCreate,
}: {
  corporation: Pick<Corporation, "id" | "name" | "status">;
  brands: readonly SelectOption[];
  pending: boolean;
  error: string | null;
  onCreate: (input: StoreCreateInput) => void;
}) {
  const statuses =
    corporation.status === "active"
      ? initialBusinessStatuses
      : initialBusinessStatuses.filter((status) => status !== "preparing");
  return (
    <div {...stylex.props(s.form)}>
      <Link
        href={`/vendor/corporations/${encodeURIComponent(corporation.id)}/edit`}
        {...stylex.props(s.link)}
      >
        法人の管理画面に戻る
      </Link>
      {error && <Alert tone="error">{error}</Alert>}
      <SettingsForm
        title="新規店舗登録"
        button="店舗を登録"
        disabled={pending || brands.length === 0}
        onSubmit={(data) => {
          const status = businessStatusSchema.safeParse(value(data, "business_status"));
          const brand_id = value(data, "brand_id");
          const ev = value(data, "evidence");
          if (status.success && brands.some((brand) => brand.value === brand_id)) {
            onCreate({
              name: value(data, "name"),
              corporation_id: corporation.id,
              brand_id,
              business_status: status.data,
              effective_from: effectiveDate(data),
              ...(ev ? { evidence: ev } : {}),
            });
          }
        }}
      >
        <p {...stylex.props(s.summary)}>所属法人　{corporation.name}</p>
        {brands.length === 0 && <p>法人の「屋号」タブで屋号を登録してください。</p>}
        <Select style={formFieldWidths.name} name="brand_id" label="屋号" items={brands} required />
        <TextField
          style={formFieldWidths.name}
          name="name"
          label="店舗名"
          maxLength={120}
          required
        />
        <RadioGroup
          name="business_status"
          label="初期の営業状態"
          items={statusOptions(statuses)}
          defaultValue={corporation.status === "active" ? "preparing" : undefined}
          required
        />
        <OptionalEffectiveDate label="登録日" />
        <TextField
          style={formFieldWidths.longText}
          name="evidence"
          label="根拠メモ（任意）"
          maxLength={500}
        />
      </SettingsForm>
    </div>
  );
}

interface StoreEditFormProps {
  store: Store;
  location: StoreLocation | null;
  locationHistoryList?: readonly StoreLocation[];
  isLoadingLocations?: boolean;
  locationsError?: string | null;
  onRetryLocations?: () => void;
  onLoadRevisionHistory?: (locationId: string) => Promise<readonly StoreLocation[]>;
  brand: StoreBrand | null;
  section?: "settings" | "corporation" | "location" | "brand";
  corporations: readonly SelectOption[];
  brandOptions?: readonly SelectOption[];
  brandDate?: string;
  onBrandDateChange?: (date: string) => void;
  brandCatalogLoading?: boolean;
  brandCatalogError?: string | null;
  pending: boolean;
  onSave: (input: StoreEditAction) => void;
}

const EMPTY_BRAND_OPTIONS: readonly SelectOption[] = [];

export function StoreEditForm({
  store,
  location,
  locationHistoryList,
  isLoadingLocations,
  locationsError,
  onRetryLocations,
  onLoadRevisionHistory,
  brand,
  section = "settings",
  corporations,
  brandOptions = EMPTY_BRAND_OPTIONS,
  brandDate,
  onBrandDateChange,
  brandCatalogLoading = false,
  brandCatalogError,
  pending,
  onSave,
}: StoreEditFormProps) {
  const transitions = permittedStatusChanges[store.business_status];
  const operator = corporations.find((item) => item.value === store.corporation_id);
  const availableOperators = corporations.filter(
    (item) => item.value !== store.corporation_id && !item.disabled,
  );
  const availableBrands = brandOptions.filter((item) => item.value !== brand?.catalog_brand_id);
  return (
    <div {...stylex.props(s.form)}>
      <div {...stylex.props(s.settings)}>
        {section === "settings" && (
          <SettingsForm
            title="店舗設定"
            button="店舗設定を保存"
            disabled={pending}
            onSubmit={(data) => {
              const name = value(data, "name");
              const status = businessStatusSchema.safeParse(value(data, "business_status"));
              const input = value(data, "system_input_status");
              const body: Extract<StoreEditAction, { kind: "settings" }>["body"] = {};
              if (name && name !== store.name) body.name = name;
              if (
                status.success &&
                status.data !== store.business_status &&
                transitions.includes(status.data)
              ) {
                body.business_status = status.data;
              }
              if (
                (input === "enabled" || input === "read_only") &&
                input !== store.system_input_status
              ) {
                body.system_input_status = input;
              }
              const ev = value(data, "evidence");
              if (Object.keys(body).length > 0) {
                if (ev) body.evidence = ev;
                onSave({ kind: "settings", body });
              }
            }}
          >
            <div {...stylex.props(s.summary)}>
              <p>薬局名 ＝ 屋号 ＋ 店舗名</p>
              <p>現在の薬局名: {brand ? `${brand.brand_name} ${store.name}` : store.name}</p>
            </div>
            <TextField
              style={formFieldWidths.name}
              key={store.name}
              name="name"
              label="店舗名"
              defaultValue={store.name}
              maxLength={120}
              disabled={store.business_status === "preparation_cancelled"}
              required
            />
            <RadioGroup
              key={store.business_status}
              name="business_status"
              label="営業状態"
              items={statusOptions([store.business_status, ...transitions])}
              defaultValue={store.business_status}
              required
            />
            <RadioGroup
              key={store.system_input_status}
              name="system_input_status"
              label="システム入力状態"
              items={[
                { value: "enabled", label: "入力可" },
                { value: "read_only", label: "参照のみ" },
              ]}
              defaultValue={store.system_input_status}
              required
            />
            <TextField
              style={formFieldWidths.longText}
              name="evidence"
              label="根拠メモ（任意）"
              maxLength={500}
            />
          </SettingsForm>
        )}

        {section === "corporation" && (
          <SettingsForm
            title="所属法人"
            button="所属法人を切り替え"
            disabled={pending || availableOperators.length === 0}
            onSubmit={(data) => {
              const corporation_id = value(data, "corporation_id");
              const ev = value(data, "evidence");
              if (corporation_id)
                onSave({
                  kind: "corporation",
                  body: {
                    corporation_id,
                    effective_date: effectiveDate(data),
                    ...(ev ? { evidence: ev } : {}),
                  },
                });
            }}
          >
            <p {...stylex.props(s.summary)}>現在: {operator?.label ?? "取得できませんでした"}</p>
            <Select
              style={formFieldWidths.name}
              key={store.corporation_id}
              name="corporation_id"
              label="変更先の法人"
              items={availableOperators}
              required
            />
            <OptionalEffectiveDate key={`date-${store.corporation_id}`} label="所属法人の切替日" />
            <TextField
              style={formFieldWidths.longText}
              name="evidence"
              label="根拠メモ（任意）"
              maxLength={500}
            />
          </SettingsForm>
        )}

        {section === "location" && (
          <StoreLocationSection
            location={location}
            locationHistoryList={locationHistoryList}
            isLoadingLocations={isLoadingLocations}
            locationsError={locationsError}
            onRetryLocations={onRetryLocations}
            onLoadRevisionHistory={onLoadRevisionHistory}
            pending={pending}
            onSave={onSave}
          />
        )}

        {section === "brand" && (
          <>
            <SettingsForm
              title="屋号"
              button={brand ? "屋号を変更" : "屋号を登録"}
              disabled={pending}
              submitDisabled={
                brandCatalogLoading || Boolean(brandCatalogError) || availableBrands.length === 0
              }
              onSubmit={(data) => {
                const brand_id = value(data, "brand_id");
                if (!availableBrands.some((item) => item.value === brand_id)) return;
                const date = effectiveDate(data);
                const ev = value(data, "evidence");
                onSave(
                  brand
                    ? {
                        kind: "switch-brand",
                        body: {
                          brand_id,
                          effective_date: date,
                          ...(ev ? { evidence: ev } : {}),
                        },
                      }
                    : {
                        kind: "register-brand",
                        body: { brand_id, valid_from: date, ...(ev ? { evidence: ev } : {}) },
                      },
                );
              }}
            >
              <p {...stylex.props(s.summary)}>
                {brandDate ? "指定日" : "現在"}: {brand?.brand_name ?? "未登録"}
              </p>
              <OptionalEffectiveDate
                label={brand ? "屋号の切替日" : "屋号の適用開始日"}
                date={brandDate}
                onDateChange={onBrandDateChange}
              />
              {brandCatalogError && <Alert tone="error">{brandCatalogError}</Alert>}
              {!brandCatalogLoading && !brandCatalogError && availableBrands.length === 0 && (
                <p>選べる屋号はありません。法人の「屋号」タブで登録できます。</p>
              )}
              <Select
                style={formFieldWidths.name}
                key={`${brand?.id ?? "unregistered"}:${brandDate}`}
                name="brand_id"
                label="新しい屋号"
                items={availableBrands}
                disabled={brandCatalogLoading || Boolean(brandCatalogError)}
                required
              />
              <TextField
                style={formFieldWidths.longText}
                name="evidence"
                label="根拠メモ（任意）"
                maxLength={500}
              />
            </SettingsForm>
            {brand && !brand.valid_to && (
              <SettingsForm
                key={`end-${brand.id}`}
                title="現在の屋号を終了"
                button="屋号を終了"
                disabled={pending}
                onSubmit={(data) => {
                  const valid_to = value(data, "valid_to");
                  const ev = value(data, "evidence");
                  if (valid_to) {
                    onSave({
                      kind: "end-brand",
                      assignmentId: brand.id,
                      body: { valid_to, ...(ev ? { evidence: ev } : {}) },
                    });
                  }
                }}
              >
                <p {...stylex.props(s.summary)}>対象屋号: {brand.brand_name}</p>
                <TextField
                  style={formFieldWidths.date}
                  name="valid_to"
                  type="date"
                  label="屋号の終了日"
                  defaultValue={formatBusinessDateInTokyo()}
                  required
                />
                <TextField
                  style={formFieldWidths.longText}
                  name="evidence"
                  label="根拠メモ（任意）"
                  maxLength={500}
                />
              </SettingsForm>
            )}
          </>
        )}
      </div>
    </div>
  );
}

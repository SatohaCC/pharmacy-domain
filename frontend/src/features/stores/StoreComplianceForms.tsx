"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  type DetailMutation,
  type FacilityLicense,
  type InsuranceDesignation,
  type LicenseKind,
  licenseKind,
  type StoreSnapshot,
} from "./detail-api";
import { SettingsForm, value } from "./StoreForms";
import { storesStyles as s } from "./Stores.styles";
import { businessStatusLabels, businessStatusSchema } from "./store-model";

const licenseLabels: Record<LicenseKind, string> = {
  pharmacy_opening: "薬局開設許可",
  narcotics_retail: "麻薬小売業免許",
  store_sales: "店舗販売業許可",
  other: "その他の行政許可",
};

type SaveProps = { pending: boolean; onSave: (input: DetailMutation) => void };
const NO_PREDECESSOR = "none";

const toTokyoDatetime = (raw: string) => (raw ? `${raw}+09:00` : undefined);

function LicenseCreateForm({ items, pending, onSave }: SaveProps & { items: FacilityLicense[] }) {
  const [kind, setKind] = useState<LicenseKind>("pharmacy_opening");
  const labels = Object.entries(licenseLabels).map(([entry, label]) => ({ value: entry, label }));
  const predecessors = items
    .filter((item) => item.kind === kind)
    .map((item) => ({
      value: item.id,
      label: `${item.number}（${item.valid_from}開始）`,
    }));
  return (
    <SettingsForm
      title="行政許可を登録"
      button="許可を登録"
      disabled={pending}
      onSubmit={(form) =>
        onSave({
          kind: "license",
          body: {
            kind,
            holder: value(form, "holder"),
            issuer: value(form, "issuer"),
            number: value(form, "number"),
            valid_from: value(form, "valid_from"),
            valid_to: value(form, "valid_to") || null,
            expires_on: value(form, "expires_on") || null,
            confirmed: form.has("confirmed"),
            predecessor_id: value(form, "predecessor_id") || null,
          },
        })
      }
    >
      <Select
        style={formFieldWidths.compactSelect}
        label="許可の種別"
        items={labels}
        value={kind}
        required
        onValueChange={(selected) => {
          const result = licenseKind.safeParse(selected);
          if (result.success) setKind(result.data);
        }}
      />
      <TextField
        style={formFieldWidths.name}
        label="名義人"
        name="holder"
        maxLength={200}
        required
      />
      <TextField
        style={formFieldWidths.name}
        label="許可権者"
        name="issuer"
        maxLength={200}
        required
      />
      <TextField
        style={formFieldWidths.referenceCode}
        label="許可番号"
        name="number"
        maxLength={100}
        required
      />
      <TextField
        style={formFieldWidths.date}
        label="許可の適用開始日"
        name="valid_from"
        type="date"
        required
      />
      <TextField
        style={formFieldWidths.date}
        label="許可の適用終了日"
        name="valid_to"
        type="date"
        description="指定した日は適用期間に含まれません。"
      />
      <TextField
        style={formFieldWidths.date}
        label="許可証の有効期限日"
        name="expires_on"
        type="date"
        required={kind === "narcotics_retail"}
      />
      {predecessors.length > 0 && (
        <Select
          style={formFieldWidths.name}
          key={kind}
          name="predecessor_id"
          label="更新元の許可"
          items={predecessors}
        />
      )}
      <Checkbox name="confirmed" label="許可証を確認済み" />
    </SettingsForm>
  );
}

export function StoreLicenseForms({
  items,
  guard,
  pending,
  onSave,
}: SaveProps & {
  items: FacilityLicense[];
  guard: { as_of: string; allowed: boolean; license_number: string | null };
}) {
  const narcotics = items.filter((item) => item.kind === "narcotics_retail");
  const hasCurrentLicense = narcotics.some(
    (item) =>
      item.valid_from <= guard.as_of &&
      (!item.valid_to || guard.as_of < item.valid_to) &&
      (!item.expires_on || guard.as_of <= item.expires_on),
  );
  const warning =
    narcotics.length === 0
      ? "免許は未登録です。"
      : hasCurrentLicense
        ? "有効期間内の免許は未確認です。"
        : "登録済みの免許は有効期間外です。";
  return (
    <div {...stylex.props(s.settings)}>
      <LicenseCreateForm items={items} pending={pending} onSave={onSave} />
      <section aria-labelledby="license-heading" {...stylex.props(layout.panel)}>
        <h2 id="license-heading" {...stylex.props(s.heading)}>
          登録済みの行政許可
        </h2>
        <Alert tone={guard.allowed ? "success" : "warning"}>
          {guard.allowed
            ? `${guard.as_of} 時点の有効な麻薬小売業免許番号: ${guard.license_number}`
            : `${guard.as_of} 時点で有効かつ確認済みの麻薬小売業免許を確認できません。${warning}`}
        </Alert>
        {items.length === 0 && <p>行政許可は未登録です。</p>}
        {items.map((item) => (
          <article key={item.id} {...stylex.props(s.form)}>
            <h3 {...stylex.props(s.heading)}>
              {licenseLabels[item.kind]} {item.number}
            </h3>
            <p {...stylex.props(s.summary)}>
              {item.holder} / {item.issuer} / 適用開始 {item.valid_from}
              {item.valid_to ? ` / 適用終了 ${item.valid_to}` : ""}
              {item.expires_on ? ` / 期限 ${item.expires_on}` : ""}
            </p>
            <p {...stylex.props(s.summary)}>{item.confirmed ? "確認済み" : "未確認"}</p>
            <Button
              variant="outlined"
              disabled={pending}
              style={s.button}
              onClick={() =>
                onSave({
                  kind: "license-confirmation",
                  body: {
                    license_kind: item.kind,
                    number: item.number,
                    valid_from: item.valid_from,
                    data: { confirmed: !item.confirmed },
                  },
                })
              }
            >
              {item.confirmed ? "確認を取り消す" : "確認済みにする"}
            </Button>
          </article>
        ))}
      </section>
    </div>
  );
}

export function StoreDesignationForms({
  items,
  operator,
  predecessorStore,
  storeChoices,
  predecessors,
  predecessorLoading,
  predecessorError,
  onPredecessorStoreChange,
  onPredecessorRetry,
  pending,
  onSave,
}: SaveProps & {
  items: InsuranceDesignation[];
  operator: { id: string; name: string };
  predecessorStore: string | null;
  storeChoices: readonly SelectOption[];
  predecessors: InsuranceDesignation[];
  predecessorLoading: boolean;
  predecessorError: string | null;
  onPredecessorStoreChange: (storeId: string | null) => void;
  onPredecessorRetry: () => void;
}) {
  return (
    <div {...stylex.props(s.settings)}>
      <SettingsForm
        title="保険薬局指定を登録"
        button="指定を登録"
        disabled={pending}
        submitDisabled={
          predecessorStore !== null &&
          (predecessorLoading || predecessors.length === 0 || Boolean(predecessorError))
        }
        onSubmit={(form) => {
          const predecessorId = value(form, "predecessor_id");
          if (predecessorStore !== null && !predecessorId) return;
          onSave({
            kind: "designation",
            body: {
              corporation_id: operator.id,
              prefecture: value(form, "prefecture"),
              fee_schedule: value(form, "fee_schedule"),
              institution: value(form, "institution"),
              designated_on: value(form, "designated_on"),
              valid_from: value(form, "valid_from"),
              valid_to: value(form, "valid_to") || null,
              predecessor_id: predecessorId || null,
            },
          });
        }}
      >
        <p {...stylex.props(s.summary)}>指定を受けた開設者　{operator.name}</p>
        <div {...stylex.props(s.row)}>
          <TextField
            style={formFieldWidths.inlineCode}
            controlStyle={formFieldWidths.twoDigits}
            name="prefecture"
            label="都道府県コード（2桁）"
            inputMode="numeric"
            maxLength={2}
            required
          />
          <TextField
            style={formFieldWidths.inlineCode}
            controlStyle={formFieldWidths.oneDigit}
            name="fee_schedule"
            label="点数表区分（1桁）"
            inputMode="numeric"
            maxLength={1}
            required
          />
          <TextField
            style={formFieldWidths.inlineCode}
            controlStyle={formFieldWidths.sevenDigits}
            name="institution"
            label="機関コード（7桁）"
            inputMode="numeric"
            maxLength={7}
            required
          />
        </div>
        <TextField
          style={formFieldWidths.date}
          name="designated_on"
          type="date"
          label="指定日"
          required
        />
        <TextField
          style={formFieldWidths.date}
          name="valid_from"
          type="date"
          label="コードの適用開始日"
          required
        />
        <TextField
          style={formFieldWidths.date}
          name="valid_to"
          type="date"
          label="コードの適用終了日"
        />
        <Select
          style={formFieldWidths.name}
          label="承継元の店舗"
          description="引き継ぐ旧保険薬局指定が登録されている店舗です。新規指定は「承継元なし」を選びます。"
          value={predecessorStore ?? NO_PREDECESSOR}
          items={[{ value: NO_PREDECESSOR, label: "承継元なし" }, ...storeChoices]}
          onValueChange={(chosen) => {
            onPredecessorStoreChange(chosen === NO_PREDECESSOR ? null : chosen);
          }}
        />
        {predecessorStore !== null && (
          <Select
            style={formFieldWidths.name}
            key={predecessorStore}
            name="predecessor_id"
            label="承継元の指定"
            items={predecessors.map((item) => ({ value: item.id, label: item.code }))}
            disabled={predecessorLoading || predecessors.length === 0}
            required
          />
        )}
        {predecessorError && (
          <Alert tone="error" action={<Button onClick={onPredecessorRetry}>再試行</Button>}>
            {predecessorError}
          </Alert>
        )}
      </SettingsForm>
      <section aria-labelledby="insurance-heading" {...stylex.props(layout.panel)}>
        <h2 id="insurance-heading" {...stylex.props(s.heading)}>
          登録済みの保険薬局指定
        </h2>
        {items.length === 0 && <p>保険薬局指定は未登録です。</p>}
        {items.map((item) => (
          <article key={item.id} {...stylex.props(s.form)}>
            <h3 {...stylex.props(s.heading)}>{item.code}</h3>
            <p {...stylex.props(s.summary)}>
              指定日 {item.designated_on} / 適用開始 {item.valid_from}
              {item.valid_to ? ` / 適用終了 ${item.valid_to}` : ""}
            </p>
            {item.predecessor_id && (
              <p>
                承継元:{" "}
                {[...items, ...predecessors].find((other) => other.id === item.predecessor_id)
                  ?.code ?? item.predecessor_id}
              </p>
            )}
            <p>{item.activated_at ? "適用済み" : "未適用"}</p>
            {item.electronic_certificate_installed_at && (
              <p>
                電子証明書のインストール日時:{" "}
                {new Date(item.electronic_certificate_installed_at).toLocaleString("ja-JP", {
                  timeZone: "Asia/Tokyo",
                })}
                （日本時間）
              </p>
            )}
            {!item.activated_at && (
              <SettingsForm
                title="電子証明書の確認とコードの切替"
                button="店舗履歴に切替を記録"
                disabled={pending}
                onSubmit={(form) => {
                  const installed =
                    item.electronic_certificate_installed_at ??
                    toTokyoDatetime(value(form, "installed_at"));
                  if (installed) {
                    onSave({
                      kind: "designation-ready",
                      body: {
                        code: item.code,
                        designated_on: item.designated_on,
                        valid_from: item.valid_from,
                        electronic_certificate_installed_at: installed,
                      },
                    });
                  }
                }}
              >
                {!item.electronic_certificate_installed_at && (
                  <TextField
                    style={formFieldWidths.dateTime}
                    label="インストール日時（日本時間）"
                    name="installed_at"
                    type="datetime-local"
                    required
                  />
                )}
              </SettingsForm>
            )}
          </article>
        ))}
      </section>
    </div>
  );
}

export type SnapshotQuery = { as_of: string; recorded_as_of?: string };

type Intervals = NonNullable<StoreSnapshot["opening_hours"]>["opening_intervals"];
function formatIntervals(items: Intervals | undefined): string {
  return items?.map((interval) => `${interval.start}–${interval.end}`).join("、") || "なし";
}

export function StoreSnapshotView({
  snapshot,
  operatorName,
  operatorError,
  onOperatorRetry,
  pending,
  error,
  day,
  onLookup,
}: {
  snapshot: StoreSnapshot | null;
  operatorName: string | null;
  operatorError: string | null;
  onOperatorRetry: () => void;
  pending: boolean;
  error: string | null;
  day: string;
  onLookup: (query: SnapshotQuery) => void;
}) {
  const status = businessStatusSchema.safeParse(snapshot?.store.business_status);
  return (
    <div {...stylex.props(s.form)}>
      <SettingsForm
        title="基準日時点の店舗情報"
        button="時点照会"
        disabled={pending}
        onSubmit={(form) =>
          onLookup({
            as_of: value(form, "as_of"),
            recorded_as_of: toTokyoDatetime(value(form, "recorded_as_of")),
          })
        }
      >
        <TextField
          style={formFieldWidths.date}
          name="as_of"
          type="date"
          label="基準日"
          defaultValue={day}
          required
        />
        <TextField
          style={formFieldWidths.dateTime}
          name="recorded_as_of"
          type="datetime-local"
          label="記録時点（日本時間）"
        />
      </SettingsForm>
      {error && <Alert tone="error">{error}</Alert>}
      {snapshot && !pending && (
        <section aria-labelledby="snapshot-heading" {...stylex.props(layout.panel)}>
          <h2 id="snapshot-heading" {...stylex.props(s.heading)}>
            {snapshot.as_of} の店舗情報
          </h2>
          <p>
            記録時点:{" "}
            {snapshot.recorded_as_of
              ? new Date(snapshot.recorded_as_of).toLocaleString("ja-JP", {
                  timeZone: "Asia/Tokyo",
                })
              : "最新の記録"}
          </p>
          {operatorError && (
            <Alert
              tone="error"
              action={<Button onClick={onOperatorRetry}>所属法人情報を再取得</Button>}
            >
              所属法人情報を取得できませんでした。{operatorError}
            </Alert>
          )}
          <dl>
            <dt>店舗</dt>
            <dd>{snapshot.pharmacy_name || snapshot.store.name}</dd>
            <dt>所属法人</dt>
            <dd>{operatorName ?? `ID: ${snapshot.store.corporation_id}`}</dd>
            <dt>営業状態</dt>
            <dd>
              {status.success ? businessStatusLabels[status.data] : snapshot.store.business_status}
            </dd>
            <dt>所在地</dt>
            <dd>
              {snapshot.location
                ? [snapshot.location.address, snapshot.location.section].filter(Boolean).join(" ")
                : "未登録"}
            </dd>
            {snapshot.location && (
              <>
                <dt>拠点座標</dt>
                <dd>
                  {snapshot.location.latitude == null && snapshot.location.longitude == null
                    ? "未登録"
                    : `緯度 ${snapshot.location.latitude ?? "未設定"} / 経度 ${snapshot.location.longitude ?? "未設定"}`}
                </dd>
                <dt>プライバシー配慮設備</dt>
                <dd>{snapshot.location.has_privacy_counter ? "あり" : "なし"}</dd>
                <dt>敷地内禁煙体制</dt>
                <dd>{snapshot.location.is_smoke_free_premises ? "あり" : "なし"}</dd>
                <dt>医療機関からの独立性</dt>
                <dd>
                  {snapshot.location.is_independent_from_medical_institution
                    ? "確認済み"
                    : "未確認"}
                </dd>
                <dt>拠点有効期間</dt>
                <dd>
                  {snapshot.location.valid_from} 〜 {snapshot.location.valid_to ?? "現在"}
                </dd>
              </>
            )}
            <dt>通常営業時間</dt>
            <dd>{formatIntervals(snapshot.opening_hours?.regular_intervals)}</dd>
            <dt>当日の営業時間</dt>
            <dd>
              {snapshot.opening_hours === null
                ? "未登録"
                : formatIntervals(snapshot.opening_hours.opening_intervals)}
            </dd>
            <dt>休日輪番</dt>
            <dd>{formatIntervals(snapshot.opening_hours?.rotation_intervals)}</dd>
            <dt>有効な行政許可</dt>
            <dd>
              {snapshot.facility_licenses
                .map((item) => `${licenseLabels[item.kind]} ${item.number}`)
                .join("、") || "なし"}
            </dd>
            <dt>麻薬小売業免許番号</dt>
            <dd>{snapshot.narcotics_retail_license.license_number ?? "利用できる番号なし"}</dd>
            <dt>保険薬局コード</dt>
            <dd>{snapshot.insurance_designation?.code ?? "適用済みの指定なし"}</dd>
          </dl>
        </section>
      )}
    </div>
  );
}

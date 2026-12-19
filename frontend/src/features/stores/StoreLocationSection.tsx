"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { storesStyles as s } from "./Stores.styles";
import type { StoreEditAction, StoreLocation } from "./store-model";

function parseCoordinate(
  raw: string,
  min: number,
  max: number,
  label: string,
): { value: number | null; error?: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { value: null };
  }
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num < min || num > max) {
    return {
      value: null,
      error: `${label}は ${min}〜${max} の数値で入力してください。`,
    };
  }
  return { value: num };
}

function formatLocationFlags(item: StoreLocation): string {
  const flags = [
    `プライバシー配慮設備: ${item.has_privacy_counter ? "あり" : "なし"}`,
    `敷地内禁煙: ${item.is_smoke_free_premises ? "あり" : "なし"}`,
    `医療機関からの独立性: ${item.is_independent_from_medical_institution ? "確認済み" : "未確認"}`,
  ];
  return flags.join(" / ");
}

function formatCoordinates(item: StoreLocation): string {
  if (item.latitude == null && item.longitude == null) {
    return "未登録";
  }
  return `緯度 ${item.latitude ?? "未設定"} / 経度 ${item.longitude ?? "未設定"}`;
}

/** 物理拠点（StoreLocation）の登録・移転・属性訂正・履歴一覧パネル。 */
export function StoreLocationSection(props: {
  location: StoreLocation | null;
  locationHistoryList?: readonly StoreLocation[];
  isLoadingLocations?: boolean;
  locationsError?: string | null;
  onRetryLocations?: () => void;
  onLoadRevisionHistory?: (locationId: string) => Promise<readonly StoreLocation[]>;
  pending: boolean;
  onSave: (input: StoreEditAction) => void;
}) {
  const revisionKey = props.location
    ? `${props.location.id}-${props.location.recorded_at}`
    : "unregistered";
  return <StoreLocationSectionInner key={revisionKey} {...props} />;
}

const EMPTY_LOCATION_HISTORY: readonly StoreLocation[] = [];

function StoreLocationSectionInner({
  location,
  locationHistoryList = EMPTY_LOCATION_HISTORY,
  isLoadingLocations = false,
  locationsError = null,
  onRetryLocations,
  onLoadRevisionHistory,
  pending,
  onSave,
}: {
  location: StoreLocation | null;
  locationHistoryList?: readonly StoreLocation[];
  isLoadingLocations?: boolean;
  locationsError?: string | null;
  onRetryLocations?: () => void;
  onLoadRevisionHistory?: (locationId: string) => Promise<readonly StoreLocation[]>;
  pending: boolean;
  onSave: (input: StoreEditAction) => void;
}) {
  const today = formatBusinessDateInTokyo();

  // 新規登録・移転フォームの状態
  const [address, setAddress] = useState("");
  const [section, setSection] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [hasPrivacyCounter, setHasPrivacyCounter] = useState(false);
  const [isSmokeFreePremises, setIsSmokeFreePremises] = useState(false);
  const [isIndependent, setIsIndependent] = useState(false);
  const [effectiveDate, setEffectiveDate] = useState(today);
  const [evidence, setEvidence] = useState("");
  const [registerError, setRegisterError] = useState<string | null>(null);

  // 既存拠点の訂正フォームの状態（location.id 切替時は key によりリセットされる）
  const [editAddress, setEditAddress] = useState(location?.address ?? "");
  const [editSection, setEditSection] = useState(location?.section ?? "");
  const [editLatitude, setEditLatitude] = useState(
    location?.latitude != null ? String(location.latitude) : "",
  );
  const [editLongitude, setEditLongitude] = useState(
    location?.longitude != null ? String(location.longitude) : "",
  );
  const [editPrivacyCounter, setEditPrivacyCounter] = useState(
    location?.has_privacy_counter ?? false,
  );
  const [editSmokeFreePremises, setEditSmokeFreePremises] = useState(
    location?.is_smoke_free_premises ?? false,
  );
  const [editIndependent, setEditIndependent] = useState(
    location?.is_independent_from_medical_institution ?? false,
  );
  const [editEvidence, setEditEvidence] = useState("");
  const [editError, setEditError] = useState<string | null>(null);

  // 拠点別の訂正履歴展開状態
  const [expandedRevisionById, setExpandedRevisionById] = useState<
    Record<string, readonly StoreLocation[]>
  >({});
  const [loadingRevisionId, setLoadingRevisionId] = useState<string | null>(null);
  const [revisionErrorById, setRevisionErrorById] = useState<Record<string, string>>({});

  function handleRegisterOrRelocateSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;

    const trimmedAddress = address.trim();
    if (!trimmedAddress) {
      setRegisterError("住所を入力してください。");
      return;
    }
    const lat = parseCoordinate(latitude, -90, 90, "緯度");
    if (lat.error) {
      setRegisterError(lat.error);
      return;
    }
    const lng = parseCoordinate(longitude, -180, 180, "経度");
    if (lng.error) {
      setRegisterError(lng.error);
      return;
    }
    setRegisterError(null);

    const common = {
      address: trimmedAddress,
      section: section.trim() || null,
      latitude: lat.value,
      longitude: lng.value,
      has_privacy_counter: hasPrivacyCounter,
      is_smoke_free_premises: isSmokeFreePremises,
      is_independent_from_medical_institution: isIndependent,
      evidence: evidence.trim() || null,
    };

    if (location) {
      onSave({
        kind: "relocate",
        body: {
          ...common,
          effective_date: effectiveDate.trim() || today,
        },
      });
    } else {
      onSave({
        kind: "register-location",
        body: {
          ...common,
          valid_from: effectiveDate.trim() || today,
        },
      });
    }
  }

  function handleCorrectSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || !location) return;

    const trimmedAddress = editAddress.trim();
    if (!trimmedAddress) {
      setEditError("住所を入力してください。");
      return;
    }
    const lat = parseCoordinate(editLatitude, -90, 90, "緯度");
    if (lat.error) {
      setEditError(lat.error);
      return;
    }
    const lng = parseCoordinate(editLongitude, -180, 180, "経度");
    if (lng.error) {
      setEditError(lng.error);
      return;
    }
    setEditError(null);

    onSave({
      kind: "update-location",
      locationId: location.id,
      body: {
        address: trimmedAddress,
        section: editSection.trim() || null,
        latitude: lat.value,
        longitude: lng.value,
        has_privacy_counter: editPrivacyCounter,
        is_smoke_free_premises: editSmokeFreePremises,
        is_independent_from_medical_institution: editIndependent,
        evidence: editEvidence.trim() || null,
      },
    });
  }

  async function toggleRevisionHistory(locationId: string) {
    if (expandedRevisionById[locationId]) {
      setExpandedRevisionById((prev) => {
        const next = { ...prev };
        delete next[locationId];
        return next;
      });
      return;
    }
    if (!onLoadRevisionHistory) return;
    setLoadingRevisionId(locationId);
    setRevisionErrorById((prev) => {
      const next = { ...prev };
      delete next[locationId];
      return next;
    });
    try {
      const items = await onLoadRevisionHistory(locationId);
      setExpandedRevisionById((prev) => ({ ...prev, [locationId]: items }));
    } catch (err) {
      setRevisionErrorById((prev) => ({
        ...prev,
        [locationId]: err instanceof Error ? err.message : "訂正履歴を取得できませんでした。",
      }));
    } finally {
      setLoadingRevisionId(null);
    }
  }

  return (
    <div {...stylex.props(s.form)}>
      <section aria-labelledby="location-register-heading" {...stylex.props(layout.panel)}>
        <h2 id="location-register-heading" {...stylex.props(s.heading)}>
          {location ? "所在地の移転登録" : "所在地の登録"}
        </h2>
        <p {...stylex.props(s.summary)}>
          現在:{" "}
          {location ? [location.address, location.section].filter(Boolean).join(" ") : "未登録"}
        </p>
        {location && (
          <p {...stylex.props(s.metaLine)}>
            <span>座標: {formatCoordinates(location)}</span>
            <span>{formatLocationFlags(location)}</span>
          </p>
        )}
        {registerError && (
          <Alert tone="error" role="alert">
            {registerError}
          </Alert>
        )}
        <form
          aria-labelledby="location-register-heading"
          onSubmit={handleRegisterOrRelocateSubmit}
          noValidate
        >
          <fieldset disabled={pending} {...stylex.props(s.form, s.fields)}>
            <TextField
              style={formFieldWidths.longText}
              name="location_address"
              label="住所"
              autoComplete="street-address"
              maxLength={500}
              value={address}
              onValueChange={setAddress}
              required
            />
            <TextField
              style={formFieldWidths.name}
              name="location_section"
              label="建物・区画"
              maxLength={200}
              value={section}
              onValueChange={setSection}
            />
            <div {...stylex.props(s.row)}>
              <TextField
                style={formFieldWidths.referenceCode}
                name="location_latitude"
                label="緯度（任意）"
                inputMode="decimal"
                placeholder="35.681236"
                value={latitude}
                onValueChange={setLatitude}
              />
              <TextField
                style={formFieldWidths.referenceCode}
                name="location_longitude"
                label="経度（任意）"
                inputMode="decimal"
                placeholder="139.767125"
                value={longitude}
                onValueChange={setLongitude}
              />
              <TextField
                style={formFieldWidths.date}
                name="location_effective_date"
                label={location ? "移転効力日" : "適用開始日"}
                type="date"
                value={effectiveDate}
                onValueChange={setEffectiveDate}
              />
            </div>
            <div {...stylex.props(s.checkboxGroup)}>
              <Checkbox
                label="プライバシー配慮設備あり"
                name="location_has_privacy_counter"
                checked={hasPrivacyCounter}
                onCheckedChange={(checked) => setHasPrivacyCounter(checked === true)}
              />
              <Checkbox
                label="敷地内禁煙体制あり"
                name="location_is_smoke_free_premises"
                checked={isSmokeFreePremises}
                onCheckedChange={(checked) => setIsSmokeFreePremises(checked === true)}
              />
              <Checkbox
                label="医療機関からの独立性確認済み"
                name="location_is_independent"
                checked={isIndependent}
                onCheckedChange={(checked) => setIsIndependent(checked === true)}
              />
            </div>
            <TextField
              style={formFieldWidths.longText}
              name="location_evidence"
              label="根拠メモ（任意）"
              maxLength={500}
              placeholder="例: 賃貸借契約書・現地写真で確認"
              value={evidence}
              onValueChange={setEvidence}
            />
            <Button type="submit" disabled={pending} style={s.button}>
              {location ? "移転を登録" : "所在地を登録"}
            </Button>
          </fieldset>
        </form>
      </section>

      {location && (
        <section
          key={location.id}
          aria-labelledby="location-correct-heading"
          {...stylex.props(layout.panel)}
        >
          <h2 id="location-correct-heading" {...stylex.props(s.heading)}>
            現在の拠点属性を訂正
          </h2>
          {editError && (
            <Alert tone="error" role="alert">
              {editError}
            </Alert>
          )}
          <form
            aria-labelledby="location-correct-heading"
            onSubmit={handleCorrectSubmit}
            noValidate
          >
            <fieldset disabled={pending} {...stylex.props(s.form, s.fields)}>
              <TextField
                style={formFieldWidths.longText}
                name="edit_location_address"
                label="訂正後の住所"
                maxLength={500}
                value={editAddress}
                onValueChange={setEditAddress}
                required
              />
              <TextField
                style={formFieldWidths.name}
                name="edit_location_section"
                label="訂正後の建物・区画"
                maxLength={200}
                value={editSection}
                onValueChange={setEditSection}
              />
              <div {...stylex.props(s.row)}>
                <TextField
                  style={formFieldWidths.referenceCode}
                  name="edit_location_latitude"
                  label="訂正後の緯度（任意）"
                  inputMode="decimal"
                  value={editLatitude}
                  onValueChange={setEditLatitude}
                />
                <TextField
                  style={formFieldWidths.referenceCode}
                  name="edit_location_longitude"
                  label="訂正後の経度（任意）"
                  inputMode="decimal"
                  value={editLongitude}
                  onValueChange={setEditLongitude}
                />
              </div>
              <div {...stylex.props(s.checkboxGroup)}>
                <Checkbox
                  label="プライバシー配慮設備あり（訂正）"
                  name="edit_location_has_privacy_counter"
                  checked={editPrivacyCounter}
                  onCheckedChange={(checked) => setEditPrivacyCounter(checked === true)}
                />
                <Checkbox
                  label="敷地内禁煙体制あり（訂正）"
                  name="edit_location_is_smoke_free_premises"
                  checked={editSmokeFreePremises}
                  onCheckedChange={(checked) => setEditSmokeFreePremises(checked === true)}
                />
                <Checkbox
                  label="医療機関からの独立性確認済み（訂正）"
                  name="edit_location_is_independent"
                  checked={editIndependent}
                  onCheckedChange={(checked) => setEditIndependent(checked === true)}
                />
              </div>
              <TextField
                style={formFieldWidths.longText}
                name="edit_location_evidence"
                label="訂正の根拠メモ（任意）"
                maxLength={500}
                placeholder="例: 測位値・設備確認結果を再反映"
                value={editEvidence}
                onValueChange={setEditEvidence}
              />
              <Button type="submit" variant="outlined" disabled={pending} style={s.button}>
                拠点属性を訂正
              </Button>
            </fieldset>
          </form>
        </section>
      )}

      <section aria-labelledby="location-history-heading" {...stylex.props(layout.panel)}>
        <h2 id="location-history-heading" {...stylex.props(s.heading)}>
          拠点履歴一覧
        </h2>
        {isLoadingLocations ? (
          <Spinner label="拠点履歴を読み込み中…" showLabel />
        ) : locationsError ? (
          <Alert
            tone="error"
            action={
              onRetryLocations ? (
                <Button type="button" onClick={onRetryLocations}>
                  再試行
                </Button>
              ) : undefined
            }
          >
            {locationsError}
          </Alert>
        ) : locationHistoryList.length === 0 ? (
          <p {...stylex.props(s.summary)}>拠点の履歴はまだありません。</p>
        ) : (
          <ul {...stylex.props(s.historyList)}>
            {locationHistoryList.map((item) => {
              const revisions = expandedRevisionById[item.id];
              const revError = revisionErrorById[item.id];
              return (
                <li key={item.id} {...stylex.props(s.historyCard)}>
                  <p {...stylex.props(s.summary)}>
                    <strong>{[item.address, item.section].filter(Boolean).join(" ")}</strong>
                  </p>
                  <p {...stylex.props(s.metaLine)}>
                    <span>
                      有効期間: {item.valid_from} 〜 {item.valid_to ?? "現在"}
                    </span>
                    <span>座標: {formatCoordinates(item)}</span>
                    <span>{formatLocationFlags(item)}</span>
                    <span>根拠: {item.evidence || "未記録"}</span>
                    <span>記録日時: {item.recorded_at}</span>
                  </p>
                  {onLoadRevisionHistory && (
                    <div>
                      <Button
                        type="button"
                        variant="text"
                        size="sm"
                        disabled={loadingRevisionId === item.id}
                        onClick={() => void toggleRevisionHistory(item.id)}
                      >
                        {loadingRevisionId === item.id
                          ? "訂正履歴を取得中…"
                          : revisions
                            ? "訂正履歴を閉じる"
                            : "訂正履歴を表示"}
                      </Button>
                    </div>
                  )}
                  {revError && <Alert tone="error">{revError}</Alert>}
                  {revisions && (
                    <ul {...stylex.props(s.historyList)}>
                      {revisions.map((rev) => (
                        <li key={`${rev.id}-${rev.recorded_at}`} {...stylex.props(s.metaLine)}>
                          <span>[{rev.recorded_at}]</span>
                          <span>{[rev.address, rev.section].filter(Boolean).join(" ")}</span>
                          <span>座標: {formatCoordinates(rev)}</span>
                          <span>{formatLocationFlags(rev)}</span>
                          <span>根拠: {rev.evidence || "未記録"}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}

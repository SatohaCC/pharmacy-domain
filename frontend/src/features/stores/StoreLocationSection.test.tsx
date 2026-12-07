import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { StoreSnapshotView } from "./StoreComplianceForms";
import { StoreLocationSection } from "./StoreLocationSection";
import type { StoreLocation } from "./store-model";

const sampleLocation: StoreLocation = {
  id: "loc-1",
  store_id: "store-1",
  address: "東京都新宿区西新宿1-1-1",
  section: "2階",
  latitude: 35.6895,
  longitude: 139.6917,
  has_privacy_counter: true,
  is_smoke_free_premises: true,
  is_independent_from_medical_institution: true,
  valid_from: "2026-01-01",
  valid_to: null,
  evidence: "開局届出",
  recorded_at: "2026-01-01T09:00:00+09:00",
  recorded_by: "vendor-1",
};

test("TC-01: 未登録時は緯度経度・設備3フラグ・既定当日の効力日で拠点登録し、範囲外座標は拒否する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  const today = formatBusinessDateInTokyo();

  render(<StoreLocationSection location={null} pending={false} onSave={onSave} />);

  const registerSection = screen.getByRole("region", { name: "所在地の登録" });
  expect(within(registerSection).getByLabelText("適用開始日")).toHaveValue(today);

  await user.type(within(registerSection).getByLabelText(/^住所/), "東京都渋谷区1-2-3");
  await user.type(within(registerSection).getByLabelText("建物・区画"), "1階");
  await user.type(within(registerSection).getByLabelText("緯度（任意）"), "95");
  await user.click(within(registerSection).getByRole("button", { name: "所在地を登録" }));
  expect(within(registerSection).getByText(/緯度は -90〜90 の数値/)).toBeVisible();
  expect(onSave).not.toHaveBeenCalled();

  const latInput = within(registerSection).getByLabelText("緯度（任意）");
  await user.clear(latInput);
  await user.type(latInput, "35.658");
  await user.type(within(registerSection).getByLabelText("経度（任意）"), "139.7016");
  await user.click(
    within(registerSection).getByRole("checkbox", { name: "プライバシー配慮設備あり" }),
  );
  await user.click(within(registerSection).getByRole("checkbox", { name: "敷地内禁煙体制あり" }));
  await user.click(
    within(registerSection).getByRole("checkbox", { name: "医療機関からの独立性確認済み" }),
  );
  await user.type(within(registerSection).getByLabelText("根拠メモ（任意）"), "現地確認");
  await user.click(within(registerSection).getByRole("button", { name: "所在地を登録" }));

  expect(onSave).toHaveBeenCalledWith({
    kind: "register-location",
    body: {
      address: "東京都渋谷区1-2-3",
      section: "1階",
      latitude: 35.658,
      longitude: 139.7016,
      has_privacy_counter: true,
      is_smoke_free_premises: true,
      is_independent_from_medical_institution: true,
      valid_from: today,
      evidence: "現地確認",
    },
  });
});

test("TC-02: 既存拠点の属性訂正・過去日指定移転・拠点履歴一覧と訂正履歴展開が動作する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  const onLoadRevisionHistory = vi.fn().mockResolvedValue([
    {
      ...sampleLocation,
      address: "東京都新宿区西新宿1-1-0",
      evidence: "初期入力",
      recorded_at: "2025-12-20T09:00:00+09:00",
    },
    sampleLocation,
  ]);

  render(
    <StoreLocationSection
      location={sampleLocation}
      locationHistoryList={[sampleLocation]}
      onLoadRevisionHistory={onLoadRevisionHistory}
      pending={false}
      onSave={onSave}
    />,
  );

  // 移転フォーム（過去日指定）
  const relocateSection = screen.getByRole("region", { name: "所在地の移転登録" });
  await user.type(within(relocateSection).getByLabelText(/^住所/), "東京都港区芝1-2-3");
  const relocateDateInput = within(relocateSection).getByLabelText("移転効力日");
  await user.clear(relocateDateInput);
  await user.type(relocateDateInput, "2026-04-01");
  await user.click(within(relocateSection).getByRole("button", { name: "移転を登録" }));
  expect(onSave).toHaveBeenCalledWith({
    kind: "relocate",
    body: {
      address: "東京都港区芝1-2-3",
      section: null,
      latitude: null,
      longitude: null,
      has_privacy_counter: false,
      is_smoke_free_premises: false,
      is_independent_from_medical_institution: false,
      effective_date: "2026-04-01",
      evidence: null,
    },
  });

  // 既存拠点属性の訂正
  const correctSection = screen.getByRole("region", { name: "現在の拠点属性を訂正" });
  const sectionInput = within(correctSection).getByLabelText("訂正後の建物・区画");
  await user.clear(sectionInput);
  await user.type(sectionInput, "3階");
  await user.click(
    within(correctSection).getByRole("checkbox", { name: "敷地内禁煙体制あり（訂正）" }),
  );
  await user.type(within(correctSection).getByLabelText("訂正の根拠メモ（任意）"), "区画誤記訂正");
  await user.click(within(correctSection).getByRole("button", { name: "拠点属性を訂正" }));
  expect(onSave).toHaveBeenLastCalledWith({
    kind: "update-location",
    locationId: "loc-1",
    body: {
      address: "東京都新宿区西新宿1-1-1",
      section: "3階",
      latitude: 35.6895,
      longitude: 139.6917,
      has_privacy_counter: true,
      is_smoke_free_premises: false,
      is_independent_from_medical_institution: true,
      evidence: "区画誤記訂正",
    },
  });

  // 拠点履歴一覧 & 訂正履歴展開
  const historySection = screen.getByRole("region", { name: "拠点履歴一覧" });
  expect(within(historySection).getByText("東京都新宿区西新宿1-1-1 2階")).toBeVisible();
  await user.click(within(historySection).getByRole("button", { name: "訂正履歴を表示" }));
  expect(onLoadRevisionHistory).toHaveBeenCalledWith("loc-1");
  expect(await within(historySection).findByText("東京都新宿区西新宿1-1-0 2階")).toBeVisible();
});

test("TC-04: 拠点リビジョン（recorded_at）更新時に訂正フォームと展開済み訂正履歴キャッシュがリセット・同期される", () => {
  const { rerender } = render(
    <StoreLocationSection
      location={sampleLocation}
      locationHistoryList={[sampleLocation]}
      onLoadRevisionHistory={vi.fn().mockResolvedValue([sampleLocation])}
      pending={false}
      onSave={vi.fn()}
    />,
  );

  expect(screen.getByLabelText("訂正後の建物・区画")).toHaveValue("2階");

  rerender(
    <StoreLocationSection
      location={{
        ...sampleLocation,
        section: "5階",
        recorded_at: "2026-05-01T12:00:00+09:00",
      }}
      locationHistoryList={[sampleLocation]}
      onLoadRevisionHistory={vi.fn().mockResolvedValue([sampleLocation])}
      pending={false}
      onSave={vi.fn()}
    />,
  );

  expect(screen.getByLabelText("訂正後の建物・区画")).toHaveValue("5階");
  expect(screen.getByLabelText("訂正の根拠メモ（任意）")).toHaveValue("");
});

test("TC-03: StoreSnapshotView で物理拠点の全属性を表示する", () => {
  render(
    <StoreSnapshotView
      snapshot={{
        as_of: "2026-06-01",
        recorded_as_of: null,
        store: {
          id: "store-1",
          name: "ひかり薬局",
          corporation_id: "corp-1",
          business_status: "open",
          system_input_status: "enabled",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        },
        pharmacy_name: "ひかり薬局",
        location: {
          ...sampleLocation,
          section: sampleLocation.section ?? null,
          latitude: sampleLocation.latitude ?? null,
          longitude: sampleLocation.longitude ?? null,
          valid_to: sampleLocation.valid_to ?? null,
          evidence: sampleLocation.evidence ?? null,
          recorded_by: sampleLocation.recorded_by ?? null,
        },
        opening_hours: null,
        facility_licenses: [],
        narcotics_retail_license: {
          as_of: "2026-06-01",
          allowed: false,
          license_number: null,
        },
        insurance_designation: null,
      }}
      operatorName="株式会社ひかり"
      operatorError={null}
      onOperatorRetry={vi.fn()}
      pending={false}
      error={null}
      day="2026-06-01"
      onLookup={vi.fn()}
    />,
  );

  const snapshotSection = screen.getByRole("region", { name: "2026-06-01 の店舗情報" });
  expect(within(snapshotSection).getByText("東京都新宿区西新宿1-1-1 2階")).toBeVisible();
  expect(within(snapshotSection).getByText("緯度 35.6895 / 経度 139.6917")).toBeVisible();
  expect(within(snapshotSection).getAllByText("あり")).toHaveLength(2);
  expect(within(snapshotSection).getByText("確認済み")).toBeVisible();
  expect(within(snapshotSection).getByText("2026-01-01 〜 現在")).toBeVisible();
});

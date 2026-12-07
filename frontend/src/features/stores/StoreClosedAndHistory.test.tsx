import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { StoreClosedViewOptionPanel } from "./StoreClosedViewOptionPanel";
import { StoreHistoryPanel } from "./StoreHistoryPanel";

test("TC-01: 閉店・休止店舗閲覧オプションの切替と準備中止店舗での非活性ガード", async () => {
  const user = userEvent.setup();
  const onToggle = vi.fn();

  const { rerender } = render(
    <StoreClosedViewOptionPanel
      store={{ id: "store-1", business_status: "closed" }}
      option={{
        store_id: "store-1",
        business_status: "closed",
        closed_store_view_enabled: false,
        access_mode: "denied",
        updated_at: null,
        updated_by: null,
      }}
      loading={false}
      error={null}
      onRetry={vi.fn()}
      saving={false}
      saveError={null}
      onToggle={onToggle}
    />,
  );

  const section = screen.getByRole("region", { name: "閉店・休止店舗閲覧オプション" });
  expect(within(section).getByText("閲覧オプション: 無効")).toBeVisible();
  await user.click(within(section).getByRole("button", { name: "閉店・休止店舗閲覧を有効にする" }));
  expect(onToggle).toHaveBeenCalledWith(true);

  rerender(
    <StoreClosedViewOptionPanel
      store={{ id: "store-1", business_status: "preparation_cancelled" }}
      option={{
        store_id: "store-1",
        business_status: "preparation_cancelled",
        closed_store_view_enabled: false,
        access_mode: "denied",
        updated_at: null,
        updated_by: null,
      }}
      loading={false}
      error={null}
      onRetry={vi.fn()}
      saving={false}
      saveError={null}
      onToggle={onToggle}
    />,
  );

  expect(
    within(section).getByText("準備中止の店舗には閲覧オプションを設定できません。"),
  ).toBeVisible();
  expect(
    within(section).getByRole("button", { name: "閉店・休止店舗閲覧を有効にする" }),
  ).toBeDisabled();
});

test("TC-02: 店舗変更履歴パネルで基本情報・所属法人・屋号履歴と屋号詳細履歴を表示できる", async () => {
  const user = userEvent.setup();
  const onLoadBrandHistory = vi.fn().mockResolvedValue([
    {
      id: "brand-assign-1",
      store_id: "store-1",
      brand_name: "ひかり旧屋号",
      valid_from: "2025-01-01",
      valid_to: null,
      evidence: "初期屋号",
      recorded_at: "2025-01-01T09:00:00+09:00",
      recorded_by: "vendor-1",
      catalog_brand_id: "cat-1",
    },
  ]);

  render(
    <StoreHistoryPanel
      storeHistory={[
        {
          store: {
            id: "store-1",
            name: "ひかり薬局 本店",
            corporation_id: "corp-1",
            business_status: "open",
            system_input_status: "enabled",
            created_at: "2025-01-01T00:00:00Z",
            updated_at: "2025-01-01T00:00:00Z",
          },
          valid_from: "2025-01-01",
          valid_to: null,
          recorded_at: "2025-01-01T09:00:00+09:00",
          kind: "registration",
          evidence: "開局届",
          recorded_by: "vendor-1",
        },
      ]}
      corporationsHistory={[
        {
          store_id: "store-1",
          corporation_id: "corp-1",
          valid_from: "2025-01-01",
          valid_to: null,
          evidence: "法人設立",
          recorded_at: "2025-01-01T09:00:00+09:00",
          recorded_by: "vendor-1",
        },
      ]}
      corporationNames={new Map([["corp-1", "株式会社ひかり"]])}
      brandsHistory={[
        {
          id: "brand-assign-1",
          store_id: "store-1",
          brand_name: "ひかり薬局",
          valid_from: "2025-01-01",
          valid_to: null,
          evidence: "屋号決定",
          recorded_at: "2025-01-02T09:00:00+09:00",
          recorded_by: "vendor-1",
          catalog_brand_id: "cat-1",
        },
      ]}
      onLoadBrandHistory={onLoadBrandHistory}
      loading={false}
      error={null}
      onRetry={vi.fn()}
    />,
  );

  expect(screen.getByText("ひかり薬局 本店")).toBeVisible();
  expect(screen.getByText("株式会社ひかり")).toBeVisible();
  expect(screen.getByText("ひかり薬局")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "屋号詳細履歴を表示" }));
  expect(onLoadBrandHistory).toHaveBeenCalledWith("brand-assign-1");
  expect(await screen.findByText("ひかり旧屋号")).toBeVisible();
});

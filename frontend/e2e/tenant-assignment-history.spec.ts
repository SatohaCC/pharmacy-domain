import { expect, type Locator, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

function addDays(dateStr: string, days: number): string {
  const date = new Date(`${dateStr}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/**
 * Issue #416 TC-09（AC-03・AC-04・AC-05・AC-10）:
 * 法人管理者が実画面で配属の登録・訂正・終了・異動・取消を行い、
 * 再読込後の履歴・現在配属・権限と就任の不変を確認する。
 * 店舗の所属期間は作成日から始まるため、日付は実行日の前後で構成する。
 */
/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/assign-staff-to-store.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/update-and-end-store-assignment.md
 */
test("法人管理者が配属履歴タブで登録・訂正・終了・異動・取消を行える", async ({ page }) => {
  const tenant = seedIsolatedTenantAdmin("corp-assign-history");
  const request = page.request;
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Tokyo" });
  const tomorrow = addDays(today, 1);
  const dayAfterTomorrow = addDays(today, 2);

  const login = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  // Arrange: ベンダーで法人と 2 店舗を作成する
  await login({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: "配属履歴薬局" },
  });
  expect(brand.status()).toBe(201);
  const brandId = (await brand.json()).id;
  const createStore = async (name: string) => {
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: { name, corporation_id: tenant.tenantId, brand_id: brandId, business_status: "open" },
    });
    expect(store.status()).toBe(201);
    return (await store.json()).id as string;
  };
  const storeAId = await createStore("配属履歴本店");
  await createStore("配属履歴支店");

  // Arrange: 法人管理者でスタッフ・所属契約・既存配属・資格・就任・店舗権限を用意する
  const tenantLoginBase = {
    scope_type: "tenant",
    tenant_id: tenant.tenantId,
    password: tenant.password,
  };
  await login({ ...tenantLoginBase, login_id: tenant.loginId });
  const staffResponse = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "配属",
      given_name: "花子",
      login_id: "assign-history-staff",
      password: tenantLoginBase.password,
    },
  });
  expect(staffResponse.status()).toBe(201);
  const staffInfo = await staffResponse.json();
  const staffId = staffInfo.id as string;
  const userId = staffInfo.user_id as string;

  const contract = await request.post(`/api/tenant/staff/${staffId}/relations`, {
    headers: CSRF_HEADERS,
    data: { kind: "contract", category: "正社員", valid_from: "2020-01-01", valid_to: null },
  });
  expect(contract.status(), await contract.text()).toBe(201);

  const existingAssignment = await request.post(`/api/tenant/staff/${staffId}/relations`, {
    headers: CSRF_HEADERS,
    data: {
      kind: "assignment",
      store_id: storeAId,
      category: "regular",
      valid_from: today,
      valid_to: null,
    },
  });
  expect(existingAssignment.status(), await existingAssignment.text()).toBe(201);

  const qualification = await request.post(`/api/tenant/staff/${staffId}/qualifications`, {
    headers: CSRF_HEADERS,
    data: {
      kind: "薬剤師",
      identifier: "PH-416-1",
      experience_years: "5",
      valid_from: "2020-01-01",
    },
  });
  expect(qualification.status()).toBe(201);

  const appointment = await request.post(`/api/tenant/staff/${staffId}/appointments`, {
    headers: CSRF_HEADERS,
    data: {
      store_id: storeAId,
      valid_from: today,
      valid_to: null,
      tenure_from: "2020-04-01",
      weekly_hours: "40",
      declaration: "unreported",
    },
  });
  expect(appointment.status(), await appointment.text()).toBe(201);

  const grant = await request.post(`/api/tenant/access/accounts/${userId}/permissions/grant`, {
    headers: CSRF_HEADERS,
    data: {
      operation: "medication_history_read",
      target_scope: "store",
      store_id: storeAId,
    },
  });
  expect(grant.status()).toBe(200);

  // Act: 法人管理者の実画面でユーザー詳細を開く
  await page.goto(`/tenant/staff/${userId}?from=users`);
  await expect(page.getByRole("heading", { name: "配属 花子", level: 2 })).toBeVisible();

  // 「所属・店舗設定」で現在配属を確認し、配属履歴タブへ進む
  await page
    .getByRole("button", { name: /配属履歴本店/ })
    .first()
    .click();
  await expect(page.getByRole("heading", { name: "現在配属" })).toBeVisible();
  await expect(page.getByText(`通常配属 / ${today} ～ 無期限`)).toBeVisible();
  await page.getByRole("button", { name: "配属履歴タブを開く" }).click();

  const panel = page.getByRole("tabpanel", { name: "配属履歴" });
  await expect(panel.getByRole("heading", { name: "配属履歴", level: 3 })).toBeVisible();

  const selectOption = async (comboboxName: string, optionPattern: RegExp) => {
    await panel.getByRole("combobox", { name: comboboxName }).click();
    await page.getByRole("option", { name: optionPattern }).click();
  };
  // 配属表（1 つ目の表）の行を期間テキストで特定する
  const assignmentRow = (period: string): Locator =>
    panel.locator("table").first().locator("tr", { hasText: period });
  await expect(assignmentRow(`${today} ～ 無期限`)).toBeVisible();

  // 訂正: 既存配属の区分を応援へ変更する
  await assignmentRow(`${today} ～ 無期限`).getByRole("button", { name: "配属を訂正" }).click();
  await selectOption("変更後の配属区分", /^応援$/);
  await panel.getByRole("button", { name: "配属訂正を保存" }).click();
  await expect(page.getByText("店舗配属を訂正しました。")).toBeVisible();
  await expect(assignmentRow(`${today} ～ 無期限`).getByText("応援")).toBeVisible();

  // 終了: 最終在籍日を今日にする
  await assignmentRow(`${today} ～ 無期限`).getByRole("button", { name: "配属を終了" }).click();
  await panel.getByLabel(/配属の最終在籍日/).fill(today);
  await panel.getByRole("button", { name: "配属終了を確定" }).click();
  await expect(page.getByText("店舗配属を終了しました。")).toBeVisible();
  await expect(panel.getByText(`${today} ～ ${today}`)).toBeVisible();

  // 異動: 支店へ明日（旧配属の最終日の翌日）から切り替える
  await assignmentRow(`${today} ～ ${today}`).getByRole("button", { name: "異動・切替" }).click();
  await selectOption("異動先店舗", /配属履歴支店/);
  await panel.getByLabel(/変更後の配属開始日/).fill(tomorrow);
  await panel.getByRole("button", { name: "異動・切替を保存" }).click();
  await expect(page.getByText("店舗配属を異動・切り替えました。")).toBeVisible();
  await expect(panel.getByText("配属履歴支店")).toBeVisible();
  await expect(panel.getByText(`${tomorrow} ～ 無期限`)).toBeVisible();

  // 登録と取消: 誤登録の単日応援を登録して取り消す
  await panel.getByRole("button", { name: "配属を登録" }).click();
  await selectOption("配属先店舗", /配属履歴本店/);
  await selectOption("配属区分", /^応援$/);
  await panel.getByLabel(/配属開始日/).fill(dayAfterTomorrow);
  await panel.getByLabel(/最終在籍日（任意）/).fill(dayAfterTomorrow);
  await panel.getByRole("button", { name: "登録を保存" }).click();
  await expect(page.getByText("店舗配属を登録しました。")).toBeVisible();
  await assignmentRow(`${dayAfterTomorrow} ～ ${dayAfterTomorrow}`)
    .getByRole("button", { name: "配属を取り消す" })
    .click();
  await expect(panel.getByText(/誤登録として取り消します/)).toBeVisible();
  await panel.getByRole("button", { name: "取消を確定する" }).click();
  await expect(page.getByText("店舗配属を取り消しました。")).toBeVisible();
  await expect(panel.getByText(/取消済み 1件/)).toBeVisible();
  await expect(panel.getByText(`${dayAfterTomorrow} ～ ${dayAfterTomorrow}`)).toBeHidden();
  await panel.getByRole("checkbox", { name: "取消済みも表示" }).check();
  await expect(panel.getByText(`${dayAfterTomorrow} ～ ${dayAfterTomorrow}`)).toBeVisible();
  await expect(panel.getByText("取消済み", { exact: true })).toBeVisible();

  // 再読込後も履歴と件数が保持され、就任歴が読み取り専用で併記される
  await page.reload();
  await page.getByRole("tab", { name: "配属履歴" }).click();
  const reloadedPanel = page.getByRole("tabpanel", { name: "配属履歴" });
  await expect(reloadedPanel.getByText(/配属中 1件/)).toBeVisible();
  await expect(reloadedPanel.getByText(/予定 1件/)).toBeVisible();
  await expect(reloadedPanel.getByText(/終了 0件/)).toBeVisible();
  await expect(reloadedPanel.getByText(/取消済み 1件/)).toBeVisible();
  await expect(reloadedPanel.getByText(`${today} ～ ${today}`)).toBeVisible();
  await expect(reloadedPanel.getByText(`${tomorrow} ～ 無期限`)).toBeVisible();
  await expect(reloadedPanel.getByRole("heading", { name: "管理薬剤師就任歴" })).toBeVisible();
  await expect(reloadedPanel.getByText(`${today} ～ 無期限`)).toBeVisible();

  // 「所属・店舗設定」で現在配属（本店・今日まで）を確認できる
  await page.getByRole("tab", { name: "所属・店舗設定" }).click();
  await page
    .getByRole("button", { name: /配属履歴本店/ })
    .first()
    .click();
  await expect(page.getByText(`応援 / ${today} ～ ${today}`)).toBeVisible();

  // 「履歴」タブの記録時点照会で店舗名付きスナップショットを確認できる
  await page.getByRole("tab", { name: "履歴", exact: true }).click();
  const historyPanel = page.getByRole("tabpanel", { name: "履歴", exact: true });
  await historyPanel.getByLabel(/有効基準日/).fill(dayAfterTomorrow);
  await historyPanel.getByRole("button", { name: "指定時点で照会" }).click();
  await expect(historyPanel.getByText("配属履歴支店").first()).toBeVisible();
  await expect(historyPanel.getByRole("heading", { name: "権限変更監査ログ" })).toBeVisible();

  // 配属操作後も権限と就任は変化しない
  const access = await request.get(`/api/tenant/access/accounts/${userId}`);
  expect(access.status()).toBe(200);
  const accessBody = await access.json();
  expect(
    accessBody.permissions.some(
      (permission: { operation: string; store_id: string }) =>
        permission.operation === "medication_history_read" && permission.store_id === storeAId,
    ),
  ).toBe(true);

  const appointmentsHistory = await request.get(
    `/api/tenant/staff/${staffId}/appointments/history`,
  );
  expect(appointmentsHistory.status()).toBe(200);
  const appointmentsBody = await appointmentsHistory.json();
  expect(appointmentsBody).toHaveLength(1);
  expect(appointmentsBody[0]).toMatchObject({ store_id: storeAId, store_name: "配属履歴本店" });

  // UI 上も本店の薬歴閲覧権限が維持されている
  await page.getByRole("tab", { name: "所属・店舗設定" }).click();
  await page
    .getByRole("button", { name: /配属履歴本店/ })
    .first()
    .click();
  await expect(page.getByRole("checkbox", { name: "薬歴閲覧" })).toBeChecked();
});

import { type APIRequestContext, expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  type SeededTenantAdmin,
  seedIsolatedTenantAdmins,
} from "./helpers/auth-e2e";

function offsetDate(date: string, days: number) {
  const result = new Date(`${date}T00:00:00Z`);
  result.setUTCDate(result.getUTCDate() + days);
  return result.toISOString().slice(0, 10);
}

async function post(request: APIRequestContext, path: string, data: object, status = 201) {
  const response = await request.post(path, { headers: CSRF_HEADERS, data });
  expect(response.status(), await response.text()).toBe(status);
  return response.json();
}

const loginVendor = (request: APIRequestContext) =>
  post(
    request,
    "/api/auth/login",
    { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    200,
  );

async function seedStaff(
  request: APIRequestContext,
  tenant: SeededTenantAdmin,
  name: string,
  since: string,
  stores: readonly string[],
) {
  await loginVendor(request);
  const { id: brandId } = await post(request, `/api/corporations/${tenant.tenantId}/store-brands`, {
    name,
  });
  const storeIds: string[] = [];
  for (const store of stores) {
    const { id } = await post(request, "/api/stores", {
      name: store,
      corporation_id: tenant.tenantId,
      brand_id: brandId,
      business_status: "open",
      effective_from: since,
    });
    storeIds.push(id);
  }
  await post(
    request,
    "/api/auth/login",
    {
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: tenant.loginId,
      password: tenant.password,
    },
    200,
  );
  const { id, user_id: userId } = await post(request, "/api/tenant/staff", {
    family_name: name,
    given_name: "花子",
    login_id: "assignment-staff",
    password: tenant.password,
  });
  return { id: id as string, userId: userId as string, storeIds };
}

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/assign-staff-to-store.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/update-and-end-store-assignment.md
 */
test("TC-10・TC-11: ベンダーが配属履歴を管理し、法人を切り替えて別の履歴を閲覧できる", async ({
  page,
}) => {
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["vendor-history-a", "vendor-history-b"]);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Tokyo" });
  const yesterday = offsetDate(today, -1);
  const tomorrow = offsetDate(today, 1);
  const request = page.request;
  const a = await seedStaff(request, tenantA, "第一法人", yesterday, [
    "第一法人本店",
    "第一法人支店",
  ]);
  const tenantStaff = `/api/tenant/staff/${a.id}`;
  const vendorStaff = (corp: SeededTenantAdmin, staffId: string) =>
    `/api/vendor/corporations/${corp.tenantId}/staff/${staffId}`;
  const detail = (corp: SeededTenantAdmin, staffId: string) =>
    `/vendor/corporations/${corp.tenantId}/users/${staffId}`;
  await post(request, `${tenantStaff}/relations`, {
    kind: "assignment",
    category: "regular",
    store_id: a.storeIds[1],
    valid_from: yesterday,
    valid_to: today,
  });
  await post(request, `${tenantStaff}/qualifications`, {
    kind: "薬剤師",
    identifier: "PH-417-1",
    experience_years: "5",
    valid_from: "2020-01-01",
  });
  await post(request, `${tenantStaff}/appointments`, {
    store_id: a.storeIds[0],
    valid_from: today,
    tenure_from: "2020-01-01",
    weekly_hours: "40",
    declaration: "unreported",
  });
  await post(
    request,
    `/api/tenant/access/accounts/${a.userId}/permissions/grant`,
    {
      operation: "medication_history_read",
      target_scope: "store",
      store_id: a.storeIds[0],
    },
    200,
  );
  const b = await seedStaff(request, tenantB, "第二法人", yesterday, ["第二法人本店"]);
  await post(request, `/api/tenant/staff/${b.id}/relations`, {
    kind: "assignment",
    category: "regular",
    store_id: b.storeIds[0],
    valid_from: today,
  });
  await loginVendor(request);

  const read = async (path: string) => {
    const response = await request.get(path);
    expect(response.status(), await response.text()).toBe(200);
    return response.json();
  };
  const accessPath = `/api/vendor/corporations/${tenantA.tenantId}/access/accounts/${a.userId}`;
  const appointmentsPath = `${vendorStaff(tenantA, a.id)}/appointments/history`;
  const vendor = await read("/api/auth/me");
  const accessBefore = await read(accessPath);
  expect(accessBefore.permissions).toEqual(
    expect.arrayContaining([
      expect.objectContaining({
        operation: "medication_history_read",
        store_id: a.storeIds[0],
      }),
    ]),
  );
  const appointmentsBefore = await read(appointmentsPath);
  expect(appointmentsBefore).toHaveLength(1);

  const panel = page.getByRole("tabpanel", { name: "配属履歴" });
  const timeline = panel.getByRole("table").first();
  const row = (store: string, period: string) =>
    timeline.getByRole("row").filter({ hasText: store }).filter({ hasText: period });
  const select = async (label: string, option: string) => {
    await panel.getByRole("combobox", { name: label, exact: true }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  };
  const activePeriod = `${today} ～ 無期限`;
  const oneDay = `${today} ～ ${today}`;
  const futurePeriod = `${tomorrow} ～ 無期限`;

  await test.step("過去の配属と読み取り専用の就任歴を表示し、配属を登録する", async () => {
    await page.goto(detail(tenantA, a.id));
    await page.getByRole("button", { name: "配属履歴タブを開く" }).click();
    await expect(row("第一法人支店", `${yesterday} ～ ${yesterday}`)).toBeVisible();
    const appointments = panel.getByRole("table").nth(1);
    await expect(appointments.getByRole("row", { name: /第一法人本店/ })).toContainText(
      activePeriod,
    );
    await expect(appointments.getByRole("button")).toHaveCount(0);
    await expect(panel.getByText(/雇用契約/)).toHaveCount(0);
    await panel.getByRole("button", { name: "配属を登録" }).click();
    await select("配属先店舗", "第一法人本店");
    await panel.getByLabel(/配属開始日/).fill(today);
    await panel.getByRole("button", { name: "登録を保存" }).click();
    await expect(row("第一法人本店", activePeriod)).toBeVisible();
    await page.getByRole("tab", { name: "所属・店舗設定" }).click();
    await page.getByRole("button", { name: /第一法人本店/ }).click();
    await expect(page.getByText(`通常配属 / ${activePeriod}`)).toBeVisible();
    await page.getByRole("button", { name: "配属履歴タブを開く" }).click();
  });

  await test.step("訂正と改訂参照を行い、終了後の現在配属を再読込前に確認する", async () => {
    const active = row("第一法人本店", activePeriod);
    await active.getByRole("button", { name: "配属を訂正" }).click();
    await select("変更後の配属区分", "応援");
    await panel.getByRole("button", { name: "配属訂正を保存" }).click();
    await expect(active.getByText("応援", { exact: true })).toBeVisible();
    await active.getByRole("button", { name: "改訂 2件" }).click();
    const revisions = active.getByRole("listitem");
    await expect(revisions).toHaveCount(2);
    await expect(revisions.filter({ hasText: "通常配属" })).toContainText(vendor.id);
    await expect(revisions.filter({ hasText: "応援" })).toContainText(vendor.id);
    await active.getByRole("button", { name: "配属を終了" }).click();
    await panel.getByLabel(/配属の最終在籍日/).fill(today);
    await panel.getByRole("button", { name: "配属終了を確定" }).click();
    await expect(row("第一法人本店", oneDay)).toBeVisible();
    await page.getByRole("tab", { name: "所属・店舗設定" }).click();
    await page.getByRole("button", { name: /第一法人本店/ }).click();
    await expect(page.getByText(`応援 / ${oneDay}`)).toBeVisible();
    await page.getByRole("button", { name: "配属履歴タブを開く" }).click();
  });

  await test.step("異動先の配属を取り消し、再読込後も旧配属の終了と権限・就任が保たれる", async () => {
    await row("第一法人本店", oneDay).getByRole("button", { name: "異動・切替" }).click();
    await select("異動先店舗", "第一法人支店");
    await panel.getByLabel(/変更後の配属開始日/).fill(tomorrow);
    await panel.getByRole("button", { name: "異動・切替を保存" }).click();
    const future = row("第一法人支店", futurePeriod);
    await expect(future.getByText("予定", { exact: true })).toBeVisible();
    await future.getByRole("button", { name: "配属を取り消す" }).click();
    await panel.getByRole("button", { name: "取消を確定する" }).click();
    await expect(future).toHaveCount(0);

    await page.reload();
    await page.getByRole("tab", { name: "配属履歴" }).click();
    await expect(
      panel.getByText(/配属中 1件 \/ 予定 0件 \/ 終了 1件 \/ 取消済み 1件/),
    ).toBeVisible();
    await expect(row("第一法人本店", oneDay)).toBeVisible();
    await panel.getByRole("checkbox", { name: "取消済みも表示" }).check();
    await expect(future.getByText("取消済み", { exact: true })).toBeVisible();
    const accessAfter = await read(accessPath);
    expect(accessAfter.permissions).toEqual(accessBefore.permissions);
    expect(accessAfter.managed_store_ids).toEqual(accessBefore.managed_store_ids);
    expect(await read(appointmentsPath)).toEqual(appointmentsBefore);
  });

  await test.step("別法人へ移動すると前の一覧も未保存フォームも表示されない", async () => {
    await panel.getByRole("button", { name: "配属を登録" }).click();
    await expect(panel.getByRole("button", { name: "登録を保存" })).toBeVisible();
    await page.goto(detail(tenantB, b.id));
    await page.getByRole("tab", { name: "配属履歴" }).click();
    await expect(row("第二法人本店", activePeriod)).toBeVisible();
    await expect(panel.getByText(/第一法人/)).toHaveCount(0);
    await expect(panel.getByText(/雇用契約/)).toHaveCount(0);
    await expect(panel.getByRole("button", { name: "登録を保存" })).toHaveCount(0);
  });
});

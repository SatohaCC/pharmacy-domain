import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/register-staff.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/update-staff-profile.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/deactivate-staff.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/authenticate-and-manage-personal-settings.md
 */
test("法人管理者がスタッフを登録・編集・利用停止できる", async ({ page }) => {
  const tenant = seedIsolatedTenantAdmin("corp-staff");

  // ベンダーセッションでは /tenant/staff にアクセスできず /login へリダイレクトされる。
  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");
  await page.goto("/tenant/staff");
  await page.waitForURL("**/login?next=%2Ftenant%2Fstaff");

  // 誤ったパスワード時の案内文がメール固定でなくユーザーIDにも整合していること。
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill("WrongPassword123!");
  await login.getByRole("button", { name: "ログイン" }).click();
  await expect(
    page.getByRole("region", { name: "法人ユーザーログイン" }).getByRole("alert"),
  ).toContainText("ユーザーID");

  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant/staff");

  // 法人セッションのままベンダー保護画面・APIへアクセスしても拒否される。
  expect((await page.request.get("/api/corporations")).status()).toBe(403);
  await page.goto("/vendor/corporations");
  await page.waitForURL("**/vendor/login");
  await page.goto("/tenant/staff");

  const form = page.getByRole("form", { name: "スタッフ登録" });
  await form.getByLabel("名字").fill("佐藤");
  await form.getByLabel("名前").fill("花子");
  await form.getByLabel("ユーザーID").fill("new-staff-01");
  await form.getByLabel("初期パスワード").fill(tenant.password);
  await form.getByRole("button", { name: "スタッフを登録" }).click();

  const row = page.getByText("佐藤 花子（利用中）", { exact: true });
  await expect(row).toBeVisible();
  await row.click();
  const profile = page.getByRole("form", { name: "佐藤 花子の基本情報" });
  await expect(profile.getByLabel("連絡先（任意）")).toHaveValue("");
  await profile.getByLabel("名前").fill("太郎");
  await profile.getByRole("button", { name: "基本情報を保存" }).click();
  await expect(page.getByText("佐藤 太郎（利用中）", { exact: true })).toBeVisible();
  await page
    .getByRole("form", { name: "佐藤 太郎の基本情報" })
    .getByRole("button", { name: "利用停止" })
    .click();
  await expect(page.getByText("佐藤 太郎（利用停止）", { exact: true })).toBeVisible();
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-store-operations.md
 */
test("権限を付与されたスタッフの営業時間が保存され、変更者が履歴に残る", async ({ page }) => {
  const tenant = seedIsolatedTenantAdmin("corp-schedule");
  const request = page.request;
  const login = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status()).toBe(200);
  };

  await login({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: "営業時間薬局" },
  });
  expect(brand.status()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: "本店",
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
      business_status: "open",
    },
  });
  expect(store.status()).toBe(201);
  const { id: storeId } = await store.json();
  const tenantLogin = {
    scope_type: "tenant",
    tenant_id: tenant.tenantId,
    password: tenant.password,
  };
  await login({ ...tenantLogin, login_id: tenant.loginId });
  const staff = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "山田",
      given_name: "花子",
      login_id: "schedule-staff",
      password: tenantLogin.password,
    },
  });
  expect(staff.status()).toBe(201);
  const staffInfo = await staff.json();
  const storeAdmin = await request.put(
    `/api/tenant/access/accounts/${staffInfo.user_id}/store-admins/${storeId}`,
    { headers: CSRF_HEADERS },
  );
  expect(storeAdmin.status()).toBe(200);
  const grant = await request.post(
    `/api/tenant/access/accounts/${staffInfo.user_id}/permissions/grant`,
    {
      headers: CSRF_HEADERS,
      data: {
        operation: "store_settings_manage",
        target_scope: "store",
        store_id: storeId,
      },
    },
  );
  expect(grant.status()).toBe(200);

  await login({ ...tenantLogin, login_id: "schedule-staff" });
  const changedPw = await request.post("/api/auth/change-password", {
    headers: CSRF_HEADERS,
    data: {
      current_password: tenantLogin.password,
      new_password: `${tenantLogin.password}Changed1`,
    },
  });
  expect(changedPw.status()).toBe(200);
  const schedule = `/api/tenant/stores/${storeId}/schedule`;
  const weekly = [{ weekday: 1, intervals: [{ start: "09:00", end: "18:00" }] }];
  const saved = await request.post(schedule, { headers: CSRF_HEADERS, data: { data: { weekly } } });
  expect(saved.status()).toBe(201);
  expect((await saved.json()).recorded_by).toBe(staffInfo.user_id);
  const persisted = await request.get(schedule);
  expect(persisted.status()).toBe(200);
  expect((await persisted.json()).weekly).toEqual(weekly);

  await login({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const history = await request.get(`/api/stores/${storeId}/operations`);
  expect(history.status()).toBe(200);
  expect((await history.json()).schedule.revision.recorded_by).toBe(staffInfo.user_id);
});

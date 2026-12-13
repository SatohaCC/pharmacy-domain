import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-store-care-settings.md
 */
test("委任された店舗管理者が薬歴設定を上書きし、委任外は拒否される", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("store-care");
  const storeName = `薬歴上書き-${tag}`;
  const staffLoginId = `care-staff-${tag}`;
  const staffPassword = `${tenant.password}Staff1`;
  const request = page.request;

  const vendorLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: storeName },
  });
  expect(brand.status()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: storeName,
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
      business_status: "open",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  const loginAsTenantAdmin = async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(tenant.loginId);
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });
  };

  await test.step("法人管理者が店舗の薬歴設定を上書きする", async () => {
    await loginAsTenantAdmin();
    await page.goto(`/tenant/manage/stores/${storeId}`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    await page.getByText("店舗の薬歴設定").click();
    await page.getByRole("combobox", { name: "完了後にNSIPSが変更されたとき" }).click();
    await page.getByRole("option", { name: "完了を維持して変更を表示" }).click();
    await page.getByRole("button", { name: "薬歴設定を保存" }).click();
    await expect(page.getByText("薬歴設定を保存しました。")).toBeVisible();
    await page.reload();
    await page.getByText("店舗の薬歴設定").click();
    await expect(
      page.getByRole("combobox", { name: "完了後にNSIPSが変更されたとき" }),
    ).toContainText("完了を維持して変更を表示");
    const saved = await request.get(`/api/tenant/medication-history/settings/stores/${storeId}`);
    expect(saved.status()).toBe(200);
    expect(await saved.json()).toMatchObject({
      local: { nsips_change_policy: "keep_completed" },
    });
  });

  await test.step("委任されていないスタッフの保存は拒否される", async () => {
    const adminSession = request;
    const staff = await adminSession.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "薬歴",
        given_name: "参照者",
        login_id: staffLoginId,
        password: tenant.password,
      },
    });
    expect(staff.status()).toBe(201);
    // 薬歴閲覧のみ委任し、設定変更権限は付与しない。
    const accounts = await adminSession.get("/api/tenant/access/accounts");
    expect(accounts.status()).toBe(200);
    const staffAccount = ((await accounts.json()) as { user_id: string; login_id: string }[]).find(
      (account) => account.login_id === staffLoginId,
    );
    if (staffAccount === undefined) {
      throw new Error("検証対象のスタッフが見つかりません。");
    }
    const granted = await adminSession.post(
      `/api/tenant/access/accounts/${staffAccount.user_id}/permissions/grant`,
      {
        headers: CSRF_HEADERS,
        data: {
          operation: "medication_history_read",
          target_scope: "store",
          store_id: storeId,
        },
      },
    );
    expect(granted.status()).toBe(200);
    await adminSession.post("/api/auth/logout", { headers: CSRF_HEADERS });

    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(staffLoginId);
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL(/\/change-password/, { timeout: 15_000 });
    await page.locator('input[name="current_password"]').fill(tenant.password);
    await page.locator('input[name="new_password"]').fill(staffPassword);
    await page.locator('input[name="confirm_password"]').fill(staffPassword);
    await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    // 参照自体が委任なしでは拒否されるため、バージョンは仮置きする。
    // 実装は認可検査を先に行うので、バージョン不一致の前に 403 となる。
    const forbidden = await request.put(
      `/api/tenant/medication-history/settings/stores/${storeId}`,
      {
        headers: CSRF_HEADERS,
        data: { version: "1", checklists: {}, nsips_change_policy: "reopen" },
      },
    );
    expect(forbidden.status()).toBe(403);

    await page.goto(`/tenant/manage/stores/${storeId}`);
    await expect(page.getByText("この店舗の店舗管理権限はありません。")).toBeVisible();
    await expect(page.getByRole("link", { name: "店舗業務画面へ戻る" })).toBeVisible();
  });
});

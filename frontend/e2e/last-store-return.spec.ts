import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 関連するドメインモデル:
 * - docs/pharmacy/01-organization/tenant-access.md
 */
test("店舗を選んでログアウトし、再ログインすると同じ店舗へ復帰する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("staff-return");
  const request = page.request;
  const storeUserPassword = `${tenant.password}Changed1`;

  const vendorLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `復帰検証薬局-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const brandId = ((await brand.json()) as { id: string }).id;
  const createStore = async (name: string) => {
    const response = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name,
        corporation_id: tenant.tenantId,
        brand_id: brandId,
        business_status: "open",
        effective_from: "2025-01-01",
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    return ((await response.json()) as { id: string }).id;
  };
  const store1Name = `復帰店舗1-${tag}`;
  const store2Name = `復帰店舗2-${tag}`;
  const store1Id = await createStore(store1Name);
  const store2Id = await createStore(store2Name);

  const tenantLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: tenant.loginId,
      password: tenant.password,
    },
  });
  expect(tenantLogin.status()).toBe(200);
  const staff = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "復帰検証",
      given_name: "利用者",
      login_id: "return-user",
      password: tenant.password,
    },
  });
  expect(staff.status(), await staff.text()).toBe(201);
  const staffUserId = ((await staff.json()) as { user_id: string }).user_id;
  for (const storeId of [store1Id, store2Id]) {
    const grant = await request.post(
      `/api/tenant/access/accounts/${staffUserId}/permissions/grant`,
      {
        headers: CSRF_HEADERS,
        data: {
          operation: "medication_history_read",
          target_scope: "store",
          store_id: storeId,
        },
      },
    );
    expect(grant.status(), await grant.text()).toBe(200);
  }
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  const loginAsStoreUser = async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill("return-user");
    await login.locator('input[name="password"]').fill(storeUserPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
  };

  await test.step("初回ログインでは店舗選択を表示し、店舗2を選ぶ", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill("return-user");
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/change-password**");
    await page.locator('input[name="current_password"]').fill(tenant.password);
    await page.locator('input[name="new_password"]').fill(storeUserPassword);
    await page.locator('input[name="confirm_password"]').fill(storeUserPassword);
    await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
    await page.waitForURL("**/tenant");
    await expect(page.getByText(store1Name)).toBeVisible();
    await expect(page.getByText(store2Name)).toBeVisible();

    await page.goto(`/tenant/stores/${store2Id}`);
    await expect(page.getByRole("heading", { name: store2Name })).toBeVisible();
  });

  await test.step("ログアウトして再ログインするとトップで店舗を選べる", async () => {
    await page.getByRole("link", { name: "トップページ" }).click();
    await page.waitForURL("**/tenant");
    await page.getByRole("banner").getByRole("button", { expanded: false }).click();
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await page.waitForURL("**/login");
    await loginAsStoreUser();
    await page.waitForURL("**/tenant", { timeout: 15_000 });
    await page.locator(`a[href="/tenant/stores/${store2Id}"]`).click();
    await expect(page.getByRole("heading", { name: store2Name })).toBeVisible();
  });
});

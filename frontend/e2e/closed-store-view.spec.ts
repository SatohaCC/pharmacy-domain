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
 * - docs/pharmacy/01-organization/use-cases/02-store/toggle-closed-store-view-option.md
 * - docs/pharmacy/01-organization/use-cases/02-store/view-closed-store.md
 */
test("閉店店舗の閲覧オプションを切り替え、参照専用と非表示を検証する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("store-closed-view");
  const storeName = `閉店閲覧-${tag}`;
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
  const closed = await request.patch(`/api/stores/${storeId}/business-status`, {
    headers: CSRF_HEADERS,
    data: { business_status: "closed", evidence: "閉店の検証" },
  });
  expect(closed.status()).toBe(200);
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  await test.step("閲覧オプションを有効にする", async () => {
    await page.goto(`/vendor/stores/${storeId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    await expect(page.getByRole("heading", { name: "閉店・休止店舗閲覧オプション" })).toBeVisible();
    await expect(page.getByText("閲覧オプション: 無効")).toBeVisible();
    await page.getByRole("button", { name: "閉店・休止店舗閲覧を有効にする" }).click();
    await expect(page.getByText("閲覧オプション: 有効")).toBeVisible();
  });

  const loginAsTenantAdmin = async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(tenant.loginId);
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });
  };

  await test.step("有効時は参照専用で閲覧できる", async () => {
    await loginAsTenantAdmin();
    const list = await request.get("/api/tenant/stores");
    expect(list.status()).toBe(200);
    const landed = (await list.json()) as { stores: { id: string }[] };
    expect(landed.stores.some((item) => item.id === storeId)).toBe(true);
    const detail = await request.get(`/api/tenant/stores/${storeId}`);
    expect(detail.status()).toBe(200);
    expect(await detail.json()).toMatchObject({ access_mode: "read_only" });
    await page.goto(`/tenant/stores/${storeId}`);
    await expect(page.getByText("閲覧専用").first()).toBeVisible();
  });

  await test.step("無効時は一覧に現れず直接アクセスも拒否される", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/vendor/login");
    await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
    await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/vendor/corporations");
    await page.goto(`/vendor/stores/${storeId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    await page.getByRole("button", { name: "閉店・休止店舗閲覧を無効にする" }).click();
    await expect(page.getByText("閲覧オプション: 無効")).toBeVisible();

    await loginAsTenantAdmin();
    const list = await request.get("/api/tenant/stores");
    expect(list.status()).toBe(200);
    const landed = (await list.json()) as { stores: { id: string }[] };
    expect(landed.stores.some((item) => item.id === storeId)).toBe(false);
    const detail = await request.get(`/api/tenant/stores/${storeId}`);
    expect(detail.status()).toBe(403);
  });

  await test.step("準備中止の店舗には閲覧オプションを設定できない", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    const vendorLoginAgain = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    expect(vendorLoginAgain.status()).toBe(200);
    const cancelled = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name: `準備中止閲覧-${tag}`,
        corporation_id: tenant.tenantId,
        brand_id: (await brand.json()).id,
      },
    });
    expect(cancelled.status()).toBe(201);
    const cancelledId = ((await cancelled.json()) as { id: string }).id;
    const cancelStatus = await request.patch(`/api/stores/${cancelledId}/business-status`, {
      headers: CSRF_HEADERS,
      data: { business_status: "preparation_cancelled", evidence: "準備中止の検証" },
    });
    expect(cancelStatus.status()).toBe(200);
    const enableProbe = await request.put(`/api/stores/${cancelledId}/closed-view-option`, {
      headers: CSRF_HEADERS,
      data: { enabled: true },
    });
    expect(enableProbe.status()).toBe(422);

    // API ログイン済み（ブラウザと Cookie 共有）のため直接編集画面を開く。
    await page.goto(`/vendor/stores/${cancelledId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    await expect(
      page.getByText("準備中止の店舗には閲覧オプションを設定できません。"),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "閉店・休止店舗閲覧を有効にする" }),
    ).toBeDisabled();
  });
});

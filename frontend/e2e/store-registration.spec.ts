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
 * - docs/pharmacy/01-organization/use-cases/02-store/register-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/import-legacy-store.md
 */
test("店舗を開設準備・閉店初期で登録し、登録イベントと拒否を検証する", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const operatorName = `登録の開設者-${tag}`;
  const brandName = `登録の屋号-${tag}`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const operator = await page.request.post("/api/corporations", {
    headers: CSRF_HEADERS,
    data: {
      category: "individual",
      name: operatorName,
      representative_name: operatorName,
      valid_from: "2025-01-01",
    },
  });
  expect(operator.status()).toBe(201);
  const operatorId = (await operator.json()).id as string;
  const brand = await page.request.post(`/api/corporations/${operatorId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: brandName },
  });
  expect(brand.status()).toBe(201);

  await test.step("開設準備で登録し、前後空白の除去と登録イベントを確認する", async () => {
    await page.goto(`/vendor/corporations/${operatorId}/edit`);
    await page.getByRole("tab", { name: "屋号" }).click();
    await page.getByRole("link", { name: "新規店舗登録" }).click();
    await page.waitForURL(`**/vendor/corporations/${operatorId}/stores/new`);
    await page.getByRole("combobox", { name: "屋号", exact: true }).click();
    await page.getByRole("option", { name: brandName }).click();
    await page.getByRole("textbox", { name: "店舗名" }).fill(`  準備店舗-${tag}  `);
    await page.getByRole("radio", { name: "開設準備" }).click();
    await page.getByText("日付を指定（省略時は当日）", { exact: true }).click();
    await page.getByLabel("登録日", { exact: true }).fill("2025-02-01");
    const created = page.waitForResponse(
      (candidate) =>
        new URL(candidate.url()).pathname === "/api/stores" &&
        candidate.request().method() === "POST",
    );
    await page.getByRole("button", { name: "店舗を登録" }).click();
    const response = await created;
    expect(response.status()).toBe(201);
    const body = (await response.json()) as { id: string; corporation_id: string };
    expect(body.corporation_id).toBe(operatorId);
    await page.waitForURL("**/vendor/stores/*/edit");
    await expect(page.getByRole("heading", { name: `準備店舗-${tag}` })).toBeVisible();

    const history = await page.request.get(`/api/stores/${body.id}/history`);
    expect(history.status()).toBe(200);
    const entries = (await history.json()) as { kind: string }[];
    expect(entries.length).toBeGreaterThan(0);
    expect(entries.some((entry) => entry.kind === "registration")).toBe(true);
  });

  await test.step("閉店を初期状態に指定して取り込む", async () => {
    await page.goto(`/vendor/corporations/${operatorId}/edit`);
    await page.getByRole("link", { name: "新規店舗登録" }).click();
    await page.waitForURL(`**/vendor/corporations/${operatorId}/stores/new`);
    await page.getByRole("combobox", { name: "屋号", exact: true }).click();
    await page.getByRole("option", { name: brandName }).click();
    await page.getByRole("textbox", { name: "店舗名" }).fill(`閉店取込-${tag}`);
    await page.getByRole("radio", { name: "閉店" }).click();
    await page.getByText("日付を指定（省略時は当日）", { exact: true }).click();
    await page.getByLabel("登録日", { exact: true }).fill("2024-12-01");
    const created = page.waitForResponse(
      (candidate) =>
        new URL(candidate.url()).pathname === "/api/stores" &&
        candidate.request().method() === "POST",
    );
    await page.getByRole("button", { name: "店舗を登録" }).click();
    const response = await created;
    expect(response.status()).toBe(201);
    expect(await response.json()).toMatchObject({
      corporation_id: operatorId,
      business_status: "closed",
    });
    await expect(page.getByRole("heading", { name: `閉店取込-${tag}` })).toBeVisible();
  });

  await test.step("許可されない初期状態と不正な登録を拒否する", async () => {
    const postStore = (data: Record<string, unknown>) =>
      page.request.post("/api/stores", { headers: CSRF_HEADERS, data });
    const suspended = await postStore({
      name: `休止取込-${tag}`,
      corporation_id: operatorId,
      brand_id: (await brand.json()).id,
      business_status: "suspended",
    });
    expect(suspended.status()).toBe(422);
    const future = await postStore({
      name: `未来登録-${tag}`,
      corporation_id: operatorId,
      brand_id: (await brand.json()).id,
      business_status: "preparing",
      effective_from: "2999-01-01",
    });
    expect(future.status()).toBe(422);
  });

  await test.step("未認証・テナント・CSRFなしの登録を拒否する", async () => {
    // ベンダー管理者セッションあり・CSRFヘッダなし → 403。
    const noCsrf = await page.request.post("/api/stores", {
      data: {
        name: `権限外-${tag}`,
        corporation_id: operatorId,
        brand_id: (await brand.json()).id,
      },
    });
    expect(noCsrf.status()).toBe(403);
    // 独立コンテキスト（未認証）の一覧取得 → 401。
    const anonymousStores = await request.get("/api/stores");
    expect(anonymousStores.status()).toBe(401);
    // テナントによるベンダー店舗一覧の取得 → 403。
    const tenant = seedIsolatedTenantAdmin("store-reg");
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
    const tenantStores = await request.get("/api/stores");
    expect(tenantStores.status()).toBe(403);
  });
});

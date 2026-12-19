import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/issue-first-corporation-admin.md
 */
test("法人の初回管理者を発行し、同じ法人への再発行を拒否する", async ({ page }) => {
  test.setTimeout(90_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const operatorName = `初回発行の開設者-${tag}`;
  const loginId = `corp-admin-${tag}`;
  const password = `E2eCorpAdmin123-${tag}!`;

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
  const activate = await page.request.patch(`/api/corporations/${operatorId}/usage-status`, {
    headers: CSRF_HEADERS,
    data: { usage_status: "active" },
  });
  expect(activate.status()).toBe(200);
  const brand = await page.request.post(`/api/corporations/${operatorId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `初回発行薬局-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `初回発行薬局本店-${tag}`,
      corporation_id: operatorId,
      brand_id: (await brand.json()).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = (await store.json()).id as string;

  const fillInitialAdmin = async (login: string) => {
    await page.getByRole("textbox", { name: "名字" }).fill("発行");
    await page.getByRole("textbox", { name: "名前" }).fill("太郎");
    await page.getByRole("textbox", { name: "ユーザーID" }).fill(login);
    await page.getByLabel(/初期パスワード/).fill(password);
  };

  await test.step("初回法人管理者を発行する", async () => {
    await page.goto(`/vendor/stores/${storeId}/edit`);
    await page.getByRole("tab", { name: "この店舗のユーザー" }).click();
    await expect(page.getByRole("heading", { name: "初回法人管理者の発行" })).toBeVisible();
    const issued = page.waitForResponse(
      (candidate) =>
        candidate.url().endsWith(`/api/vendor/corporations/${operatorId}/initial-admin`) &&
        candidate.request().method() === "POST",
    );
    await fillInitialAdmin(loginId);
    await page.getByRole("button", { name: "初回法人管理者を発行" }).click();
    const response = await issued;
    expect(response.status()).toBe(201);
    const created = (await response.json()) as { id: string; user_id: string };
    expect(created.user_id).toBeTruthy();
    await expect(page.getByText("初回法人管理者を発行しました。")).toBeVisible();
    const corporation = await page.request.get(`/api/corporations/${operatorId}`);
    expect(corporation.status()).toBe(200);
    const corporationKey = ((await corporation.json()) as { corporation_key: string })
      .corporation_key;
    await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(corporationKey);
    await login.getByLabel("ユーザーID").fill(loginId);
    await login.locator('input[name="password"]').fill(password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL(/\/tenant|\/change-password/, { timeout: 15_000 });
    if (page.url().includes("/change-password")) {
      await page.locator('input[name="current_password"]').fill(password);
      await page.locator('input[name="new_password"]').fill(`${password}Changed1`);
      await page.locator('input[name="confirm_password"]').fill(`${password}Changed1`);
      await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
      await page.waitForURL("**/tenant**");
    }
    await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
  });

  await test.step("同じ法人への再発行を拒否する", async () => {
    await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/vendor/login");
    await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
    await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/vendor/corporations");
    await page.goto(`/vendor/stores/${storeId}/edit`);
    await page.getByRole("tab", { name: "この店舗のユーザー" }).click();
    await expect(page.getByRole("heading", { name: "初回法人管理者の発行" })).toBeVisible();
    const rejected = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/vendor/corporations/${operatorId}/initial-admin`) &&
        response.request().method() === "POST",
    );
    await fillInitialAdmin(`second-admin-${tag}`);
    await page.getByRole("button", { name: "初回法人管理者を発行" }).click();
    expect((await rejected).status()).toBe(409);
    const usersPanel = page.getByRole("tabpanel", { name: "この店舗のユーザー" });
    await expect(usersPanel.getByRole("alert")).toBeVisible();
    await expect(page.getByText("初回法人管理者を発行しました。")).toHaveCount(0);
  });
});

import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-delegated-support-session.md
 */
test("法人管理者が保守代行セッションを承認・開始・終了し、監査履歴を確認する", async ({ page }) => {
  const tenant = seedIsolatedTenantAdmin("delegated-support");

  await page.request.post("/api/auth/login", {
    data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const me = await page.request.get("/api/auth/me");
  expect(me.ok()).toBeTruthy();
  const vendorUserId = (await me.json()).id as string;
  await page.request.post("/api/auth/logout", { headers: { ...CSRF_HEADERS } });

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant");

  await page.getByRole("link", { name: "監査・不審アクセス" }).click();
  await page.waitForURL("**/tenant/audit");

  const reason = `障害調査の代行-${Date.now()}`;

  await test.step("発行要求を作成する", async () => {
    const form = page.getByRole("form", { name: "保守代行セッションの発行" });
    await form.getByLabel("保守代行者ユーザーID").fill(vendorUserId);
    await form.getByLabel("作業理由").fill(reason);
    await form.getByRole("button", { name: "発行要求を作成" }).click();
    await expect(page.getByText("保守代行セッションの発行要求を作成しました。")).toBeVisible();
  });

  const card = page.locator("li", { hasText: reason });
  await expect(card.getByText("承認待ち")).toBeVisible();

  await test.step("承認・開始する", async () => {
    await card.getByRole("button", { name: "承認する" }).click();
    await expect(card.getByText("開始待ち")).toBeVisible();
    await card.getByRole("button", { name: "開始する" }).click();
    await expect(card.getByText("実行中")).toBeVisible();
  });

  await test.step("許可範囲内の利用可否を確認する", async () => {
    await card.getByLabel("確認する操作").fill("read");
    await card.getByRole("button", { name: "利用可否を確認する" }).click();
    await expect(card.getByText("利用できます")).toBeVisible();
  });

  await test.step("終了し、監査ログに記録される", async () => {
    await card.getByRole("button", { name: "終了する" }).click();
    await expect(card.getByText("終了済み")).toBeVisible();
    await expect(page.getByText(/保守（success）/).first()).toBeVisible();
  });
});

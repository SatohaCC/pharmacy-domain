import { expect, test } from "@playwright/test";
import { seedIsolatedTenantAdmin } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md
 */
test("法人の薬歴既定値とイベント種別を設定し、再読込後も維持する", async ({ page }) => {
  test.setTimeout(90_000);
  const tenant = seedIsolatedTenantAdmin("corp-care");
  const checklistItem = `法人既定の確認項目-${tenant.corporationKey}`;
  const eventTypeName = `E2E独自イベント-${tenant.corporationKey}`;

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();

  await test.step("薬歴既定値と独自イベント種別を保存する", async () => {
    await page.getByText("法人の薬歴設定").click();
    const checklist = page.getByRole("textbox", { name: "チェック項目" });
    await checklist.fill(checklistItem);
    await page.getByRole("button", { name: "薬歴設定を保存" }).click();
    await expect(page.getByText("薬歴設定を保存しました。")).toBeVisible();
    await page.getByRole("textbox", { name: "イベント種別名" }).fill(eventTypeName);
    await page.getByRole("button", { name: "追加" }).click();
    await expect(page.getByText(eventTypeName, { exact: true })).toBeVisible();
  });

  await test.step("再読込後も設定が残る", async () => {
    await page.reload();
    await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
    await page.getByText("法人の薬歴設定").click();
    await expect(page.getByRole("textbox", { name: "チェック項目" })).toHaveValue(checklistItem);
    await expect(page.getByText(eventTypeName, { exact: true })).toBeVisible();
  });
});

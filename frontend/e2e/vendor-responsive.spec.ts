import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, expectStacked } from "./helpers/auth-e2e";

test("狭い幅とダークテーマでログイン・法人管理・アカウント管理が横にはみ出さない", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.setViewportSize({ width: 360, height: 800 });

  await page.goto("/vendor/login");
  await expect(page.getByRole("heading", { name: "システムベンダーログイン" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );

  const emailField = page.getByLabel(/メールアドレス/);
  const loginHeading = page.getByRole("heading", { name: "システムベンダーログイン" });
  await expectStacked(loginHeading, emailField);
  await emailField.focus();
  await emailField.fill(ADMIN_EMAIL);
  const passwordField = page.locator('input[name="password"]');
  await page.keyboard.press("Tab");
  await expect(passwordField).toBeFocused();
  await passwordField.fill(ADMIN_PASSWORD);
  await passwordField.press("Enter");

  await page.waitForURL("**/vendor/corporations");
  await expect(
    page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );

  await page.getByRole("link", { name: "ベンダー社員管理" }).click();
  const createHeading = page.getByRole("heading", { name: "ベンダー社員アカウントの発行" });
  const listHeading = page.getByRole("heading", { name: "登録済みベンダーアカウント一覧" });
  await expectStacked(createHeading, listHeading);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});

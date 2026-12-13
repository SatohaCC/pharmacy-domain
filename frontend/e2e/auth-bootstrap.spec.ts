import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  consoleFrames,
  desktopViewports,
  expectSideBySide,
  resetAuthAndCorporationTables,
  runBootstrapCli,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/register-corporation.md
 * - docs/pharmacy/01-organization/use-cases/01-corporation/update-corporation.md
 * - docs/pharmacy/01-organization/use-cases/01-corporation/start-corporation-usage.md
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-vendor-users.md
 */
test("コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる", async ({
  page,
}) => {
  // 空の DB 状態で初期管理者発行と 0 件表示を検証するため、開始時にテーブルを初期化する。
  resetAuthAndCorporationTables();

  const staffEmail = "vendor-staff@vendor.example.com";
  const staffName = "ベンダー 運用社員";

  const cliOutput = runBootstrapCli({
    email: ADMIN_EMAIL,
    name: "初期システム管理者",
    password: ADMIN_PASSWORD,
  });
  expect(cliOutput).toContain("初期ベンダー管理アカウントを発行しました");

  // 2回目のコンソール発行は拒否される。
  expect(() =>
    runBootstrapCli({
      email: "second-admin@vendor.example.com",
      name: "2人目管理者",
      password: ADMIN_PASSWORD,
    }),
  ).toThrow();

  // 1. Webで初期管理者ログイン → 法人管理画面（/vendor/corporations）へ遷移する。
  await page.setViewportSize(desktopViewports[0]);
  await page.goto("/vendor/login");
  for (const viewport of desktopViewports) {
    await page.setViewportSize(viewport);
    await expectSideBySide(
      page.getByRole("heading", { name: "システムベンダーログイン" }),
      page.getByLabel(/メールアドレス/),
    );
  }

  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();

  await page.waitForURL("**/vendor/corporations");
  const corporationsHeading = page.getByRole("heading", {
    name: "登録済み企業一覧（0件）",
  });
  await expect(
    page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
  ).toBeVisible();
  await expect(corporationsHeading).toBeVisible();
  await expect(page.getByRole("navigation", { name: "ベンダーコンソール" })).toBeVisible();
  await expect(page.getByRole("link", { name: "店舗管理" })).toHaveCount(0);
  await expect(page.getByText(`初期システム管理者（${ADMIN_EMAIL}）`)).toBeVisible();

  // リロードしても Cookie 認証状態が維持される。
  await page.reload();
  await expect(corporationsHeading).toBeVisible();

  // 2. 法人一覧から登録画面（/vendor/corporations/new）へ遷移して新しい薬局法人を登録し、編集画面で更新する。
  await page.getByRole("link", { name: "新規企業を登録" }).click();
  await page.waitForURL("**/vendor/corporations/new");
  await page.locator('input[name="corporation_key"]').fill("SAKR01");
  await page.locator('input[name="name"]').fill("株式会社さくら薬局");
  await page.locator('input[name="representative_name"]').fill("佐藤 一郎");
  await page.locator('input[name="corporate_number"]').fill("1234567890123");
  await page.locator('input[name="address"]').fill("東京都新宿区1-2-3");
  await page.getByRole("button", { name: "企業（法人・個人）を登録" }).click();

  await page.waitForURL("**/vendor/corporations?notice=created");
  await expect(page.getByText("企業（テナント）を登録しました")).toBeVisible();
  await expect(page.getByText("株式会社さくら薬局").first()).toBeVisible();

  await page.getByRole("link", { name: "編集・管理" }).click();
  await page.waitForURL("**/vendor/corporations/*/edit");
  await page.getByRole("tab", { name: "利用状態・解散/合併" }).click();
  await page.getByRole("button", { name: "利用開始" }).click();
  await expect(page.getByRole("dialog", { name: "システム利用を開始しますか？" })).toBeVisible();
  await page.getByRole("button", { name: "利用を開始する" }).click();
  await expect(page.getByText("利用: 利用中").first()).toBeVisible();
  await page.getByRole("tab", { name: "基本情報" }).click();
  await page.locator('input[name="address"]').fill("東京都渋谷区4-5-6");
  await page.getByRole("button", { name: "基本情報を保存" }).click();

  await page.waitForURL("**/vendor/corporations?notice=updated");
  await expect(page.getByText("企業の基本情報を更新しました")).toBeVisible();
  await expect(page.getByText("東京都渋谷区4-5-6")).toBeVisible();

  // 3. ベンダーコンソールのナビゲーションからベンダー社員管理へ移動し、一般社員を発行する。
  await page.getByRole("link", { name: "ベンダー社員管理" }).click();
  await page.waitForURL("**/vendor/users");
  await expect(page.getByRole("heading", { name: "ベンダーアカウント管理" })).toBeVisible();

  for (const viewport of desktopViewports) {
    await page.setViewportSize(viewport);
    await expectSideBySide(
      page.getByRole("heading", { name: "ベンダー社員アカウントの発行" }),
      page.getByRole("heading", { name: "登録済みベンダーアカウント一覧" }),
    );
    await consoleFrames(page, /ベンダー社員アカウントの発行/, /登録済みベンダー/);
  }

  await page.locator('input[name="display_name"]').fill(staffName);
  await page.locator('input[name="email"]').fill(staffEmail);
  await page.getByRole("button", { name: "安全なパスワードを自動生成" }).click();

  const generatedPassword = await page.locator('input[name="password"]').inputValue();
  expect(generatedPassword.length).toBeGreaterThanOrEqual(13);

  await page.getByRole("button", { name: "ベンダー社員アカウントを発行" }).click();
  await expect(page.getByText("ベンダー社員アカウントを発行しました")).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "登録済みベンダーアカウント一覧" })
      .getByText(staffEmail, { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "ベンダー社員アカウントの発行" }).locator("code"),
  ).toHaveText(generatedPassword);

  // 4. ログアウトし、未認証で /vendor/corporations や /vendor/users にアクセスできないことを確認。
  await page.getByRole("link", { name: "法人管理", exact: true }).click();
  await page.getByRole("button", { name: "ログアウト" }).click();
  await page.waitForURL("**/vendor/login");

  await page.goto("/vendor/corporations");
  await page.waitForURL("**/vendor/login");

  // 5. Webで発行したベンダー社員アカウント（vendor_member）でログインし、初回パスワード変更後に企業登録ができることを確認。
  await page.getByLabel(/メールアドレス/).fill(staffEmail);
  await page.locator('input[name="password"]').fill(generatedPassword);
  await page.getByRole("button", { name: "ログイン" }).click();

  await page.waitForURL("**/change-password**");
  await expect(page.getByRole("heading", { name: "初回パスワードの変更" })).toBeVisible();
  await page.locator('input[name="current_password"]').fill(generatedPassword);
  await page.locator('input[name="new_password"]').fill(`${generatedPassword}New1`);
  await page.locator('input[name="confirm_password"]').fill(`${generatedPassword}New1`);
  await page.getByRole("button", { name: "パスワードを変更して続行" }).click();

  await page.waitForURL("**/vendor/corporations");
  await expect(
    page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
  ).toBeVisible();
  await expect(page.getByText(`${staffName}（${staffEmail}）`)).toBeVisible();
  await expect(page.getByText("株式会社さくら薬局").first()).toBeVisible();

  await page.getByRole("link", { name: "新規企業を登録" }).click();
  await page.waitForURL("**/vendor/corporations/new");
  await page.locator('input[name="corporation_key"]').fill("AOZR01");
  await page.locator('input[name="name"]').fill("株式会社あおぞら薬局");
  await page.locator('input[name="representative_name"]').fill("鈴木 花子");
  await page.locator('input[name="corporate_number"]').fill("9876543210123");
  await page.getByRole("button", { name: "企業（法人・個人）を登録" }).click();
  await page.waitForURL("**/vendor/corporations?notice=created");
  await expect(page.getByText("株式会社あおぞら薬局").first()).toBeVisible();

  // 一般社員が /vendor/users へ移動すると社員発行フォームは非表示で案内が表示される。
  await page.getByRole("link", { name: "ベンダー社員管理" }).click();
  await page.waitForURL("**/vendor/users");
  await expect(page.getByText("一般社員アカウントでログインしています")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "ベンダー社員アカウントの発行" }),
  ).not.toBeVisible();
});

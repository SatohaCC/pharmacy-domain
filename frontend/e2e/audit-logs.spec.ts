import { expect, test } from "@playwright/test";
import { seedIsolatedTenantAdmin } from "./helpers/auth-e2e";

test("法人管理者が監査・不審アクセス画面で包括的監査ログを確認し、定期レビュー記録を登録できる", async ({
  page,
}) => {
  const tenant = seedIsolatedTenantAdmin("audit-e2e");

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant");

  await page.getByRole("link", { name: "監査・不審アクセス" }).click();
  await page.waitForURL("**/tenant/audit");

  await expect(page.getByRole("heading", { name: "不審アクセス検知ビュー" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "包括的監査ログ" })).toBeVisible();
  // ログイン成功操作が包括的監査ログに自動記録・表示されていること。
  await expect(page.getByText(/ログイン（success）/).first()).toBeVisible();

  // 定期レビュー記録を登録し、再読込後も保持されていることを確認する。
  const reviewForm = page.getByRole("form", { name: "定期レビュー記録フォーム" });
  await reviewForm.getByLabel("レビュー確認メモ").fill("月次の不審アクセス点検を完了しました。");
  await reviewForm.getByRole("button", { name: "定期レビューを記録" }).click();

  await expect(page.getByText("定期レビュー記録を登録しました。")).toBeVisible();
  await expect(page.getByText("月次の不審アクセス点検を完了しました。")).toBeVisible();

  await page.reload();
  await expect(page.getByText("月次の不審アクセス点検を完了しました。")).toBeVisible();
});

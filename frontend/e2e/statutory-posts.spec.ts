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
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-statutory-posts.md
 */
test("情報セキュリティ責任者の交代を記録し、権限不足の更新を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("corp-posts");
  const request = page.request;

  const tenantLogin = {
    scope_type: "tenant",
    tenant_id: tenant.tenantId,
    password: tenant.password,
  };
  const loginResponse = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { ...tenantLogin, login_id: tenant.loginId },
  });
  expect(loginResponse.status()).toBe(200);
  const createStaff = async (familyName: string, loginId: string) => {
    const staff = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: familyName,
        given_name: "花子",
        login_id: loginId,
        password: tenant.password,
      },
    });
    expect(staff.status()).toBe(201);
    return ((await staff.json()) as { id: string }).id;
  };
  const firstStaffId = await createStaff(`責任者前任-${tag}`, `officer-first-${tag}`);
  const secondStaffId = await createStaff(`責任者後任-${tag}`, `officer-second-${tag}`);
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });

  const openProfileTab = async (staffId: string) => {
    await page.goto(`/vendor/corporations/${tenant.tenantId}/users/${staffId}`);
    await page.getByRole("tab", { name: "基本情報・法人権限" }).click();
  };

  await test.step("前任者を任命する", async () => {
    await openProfileTab(firstStaffId);
    await expect(page.getByText("現在の状態: 未任命")).toBeVisible();
    await page.getByRole("button", { name: "情報セキュリティ責任者に任命" }).click();
    await expect(page.getByText("情報セキュリティ責任者に任命しました。")).toBeVisible();
    await expect(page.getByText("現在の状態: 任命済み")).toBeVisible();
  });

  await test.step("後任へ切り替えると前任は外れる", async () => {
    await openProfileTab(secondStaffId);
    await page.getByRole("button", { name: "情報セキュリティ責任者に任命" }).click();
    await expect(page.getByText("情報セキュリティ責任者に任命しました。")).toBeVisible();
    await openProfileTab(firstStaffId);
    await expect(page.getByText("現在の状態: 未任命")).toBeVisible();
    await expect(page.getByRole("button", { name: "情報セキュリティ責任者に任命" })).toBeVisible();
  });

  await test.step("一般社員による任命を拒否する", async () => {
    const staffEmail = `officer-viewer-${tag}@vendor.example.com`;
    await page.goto("/vendor/users");
    await page.locator('input[name="display_name"]').fill("責任者 参照者");
    await page.locator('input[name="email"]').fill(staffEmail);
    await page.getByRole("button", { name: "安全なパスワードを自動生成" }).click();
    const generatedPassword = await page.locator('input[name="password"]').inputValue();
    await page.getByRole("button", { name: "ベンダー社員アカウントを発行" }).click();
    await expect(page.getByText("ベンダー社員アカウントを発行しました")).toBeVisible();
    await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/vendor/login");
    await page.getByLabel(/メールアドレス/).fill(staffEmail);
    await page.locator('input[name="password"]').fill(generatedPassword);
    await page.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL(/\/change-password/, { timeout: 15_000 });
    await page.locator('input[name="current_password"]').fill(generatedPassword);
    await page.locator('input[name="new_password"]').fill(`${generatedPassword}New1`);
    await page.locator('input[name="confirm_password"]').fill(`${generatedPassword}New1`);
    await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
    await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });
    await openProfileTab(firstStaffId);
    await page.getByRole("button", { name: "情報セキュリティ責任者に任命" }).click();
    await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
    await expect(page.getByText("現在の状態: 未任命")).toBeVisible();
    await expect(page.getByRole("button", { name: "情報セキュリティ責任者に任命" })).toBeVisible();
  });
});

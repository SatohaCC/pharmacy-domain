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
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-account-permissions.md
 * - docs/pharmacy/01-organization/use-cases/01-corporation/view-permission-audit-logs.md
 */
test("操作権限の付与・取消が反映され、両操作の監査記録を照会できる", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("corp-perm-audit");
  const storeName = `権限監査店舗-${tag}`;
  const staffFamilyName = `監査対象-${tag}`;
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
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await page.getByRole("link", { name: "スタッフ・権限管理を開く" }).click();
  await page.waitForURL("**/tenant/staff", { timeout: 15_000 });

  const staffForm = page.getByRole("form", { name: "スタッフ登録" });
  await staffForm.getByLabel(/名字/).fill(staffFamilyName);
  await staffForm.getByLabel(/名前/).fill("花子");
  await staffForm.getByLabel(/ユーザーID/).fill(`perm-audit-${tag}`);
  await staffForm.getByLabel(/初期パスワード/).fill(tenant.password);
  await staffForm.getByRole("button", { name: "スタッフを登録" }).click();
  await expect(staffForm.getByText("スタッフを登録しました。")).toBeVisible();

  const accounts = await request.get("/api/tenant/access/accounts");
  expect(accounts.status()).toBe(200);
  const staffAccount = ((await accounts.json()) as { user_id: string; login_id: string }[]).find(
    (account) => account.login_id === `perm-audit-${tag}`,
  );
  if (staffAccount === undefined) {
    throw new Error("検証対象のスタッフが見つかりません。");
  }
  const staffUserId = staffAccount.user_id;

  const accountDetails = page.locator("details", { hasText: staffFamilyName });
  await accountDetails.getByText(`${staffFamilyName} 花子（店舗一般利用者）`).click();
  const storeFieldset = accountDetails.locator("fieldset", { hasText: storeName });
  const readOp = storeFieldset.getByRole("checkbox", { name: "薬歴閲覧" });

  await test.step("操作権限を付与・取消する", async () => {
    await readOp.check();
    await accountDetails.getByRole("button", { name: "確認して操作権限を保存" }).click();
    await expect(
      accountDetails.getByText("操作権限を保存しました（監査記録に保存済み）。"),
    ).toBeVisible();
    await readOp.uncheck();
    await accountDetails.getByRole("button", { name: "確認して操作権限を保存" }).click();
    await expect(
      accountDetails.getByText("操作権限を保存しました（監査記録に保存済み）。"),
    ).toBeVisible();
  });

  await test.step("店舗管理者の指定・解除を行う", async () => {
    const granted = await request.put(
      `/api/tenant/access/accounts/${staffUserId}/store-admins/${storeId}`,
      { headers: CSRF_HEADERS, timeout: 20_000 },
    );
    expect(granted.status()).toBe(200);
    const revoked = await request.delete(
      `/api/tenant/access/accounts/${staffUserId}/store-admins/${storeId}`,
      { headers: CSRF_HEADERS, timeout: 20_000 },
    );
    expect(revoked.status()).toBe(200);
  });

  await test.step("変更が反映され、監査記録に残る", async () => {
    await page.reload();
    const reloadedAccount = page.locator("details", { hasText: staffFamilyName });
    await reloadedAccount.getByText(`${staffFamilyName} 花子（店舗一般利用者）`).click();
    const reloadedFieldset = reloadedAccount.locator("fieldset", { hasText: storeName });
    await expect(reloadedFieldset.getByRole("checkbox", { name: "薬歴閲覧" })).not.toBeChecked();
    await expect(
      reloadedAccount.getByRole("checkbox", { name: "店舗管理者として指定" }),
    ).not.toBeChecked();
    const audit = page.locator('section[aria-labelledby="audit-logs-heading"]');
    await expect(
      audit.getByText(new RegExp(`付与 / 薬歴閲覧.*対象: ${staffUserId}`)),
    ).toBeVisible();
    await expect(
      audit.getByText(new RegExp(`取消 / 薬歴閲覧.*対象: ${staffUserId}`)),
    ).toBeVisible();
    await expect(
      audit.getByText(new RegExp(`付与 / 店舗管理者.*対象: ${staffUserId}`)),
    ).toBeVisible();
    await expect(
      audit.getByText(new RegExp(`取消 / 店舗管理者.*対象: ${staffUserId}`)),
    ).toBeVisible();
  });
});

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
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-job-titles.md
 */
test("職種の既定権限を変更しても既存権限は保たれ、明示適用で反映される", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("corp-jobtitle");
  const storeName = `職種検証店舗-${tag}`;
  const staffFamilyName = `既定反映-${tag}`;

  const vendorLogin = await page.request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await page.request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: storeName },
  });
  expect(brand.status()).toBe(201);
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: storeName,
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
      business_status: "open",
    },
  });
  expect(store.status()).toBe(201);
  await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });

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
  await staffForm.getByLabel(/ユーザーID/).fill(`jobtitle-staff-${tag}`);
  await staffForm.getByLabel(/初期パスワード/).fill(tenant.password);
  await staffForm.getByRole("combobox", { name: "職種" }).click();
  await page.getByRole("option", { name: "薬剤師" }).click();
  await staffForm.getByRole("checkbox", { name: storeName }).check();
  await staffForm.getByRole("button", { name: "スタッフを登録" }).click();
  await expect(staffForm.getByText("スタッフを登録しました。")).toBeVisible();

  const accountDetails = page.locator("details", { hasText: staffFamilyName });
  const storeFieldset = accountDetails.locator("fieldset", { hasText: storeName });
  await accountDetails.getByText(staffFamilyName).first().click();
  await expect(storeFieldset.getByRole("checkbox", { name: "薬歴記載" })).toBeChecked();

  const jobDetails = page.locator("details", { hasText: "薬剤師（既定:" });
  await jobDetails.getByText("薬剤師（既定:").click();
  await jobDetails.getByRole("checkbox", { name: "薬歴記載" }).uncheck();
  await jobDetails.getByRole("button", { name: "既定権限を保存" }).click();
  await expect(
    jobDetails.getByText("職種「薬剤師」の既定権限を保存しました（既存アカウント権限は維持）。"),
  ).toBeVisible();
  await expect(storeFieldset.getByRole("checkbox", { name: "薬歴記載" })).toBeChecked();

  await jobDetails.getByRole("button", { name: "既存アカウントへ既定権限を反映" }).click();
  await expect(jobDetails.getByText(/既存アカウント \d+ 件へ反映しました/)).toBeVisible();
  await expect(storeFieldset.getByRole("checkbox", { name: "薬歴記載" })).not.toBeChecked();

  await page.reload();
  const reloadedAccount = page.locator("details", { hasText: staffFamilyName });
  await reloadedAccount.getByText(staffFamilyName).first().click();
  await expect(
    reloadedAccount
      .locator("fieldset", { hasText: storeName })
      .getByRole("checkbox", { name: "薬歴記載" }),
  ).not.toBeChecked();
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-job-titles.md
 */
test("ベンダーの既定職種が新規法人に反映される", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const defaultName = `E2E既定職種-${tag}`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });
  await page.goto("/vendor/default-job-titles");
  await expect(page.getByRole("heading", { name: "デフォルト職種・既定権限" })).toBeVisible();
  await page.getByRole("textbox", { name: "職種名" }).fill(defaultName);
  await page.getByRole("checkbox", { name: "薬歴閲覧" }).check();
  const created = page.waitForResponse(
    (response) =>
      response.url().includes("/api/vendor/default-job-titles") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "デフォルト職種を追加" }).click();
  const createResponse = await created;
  expect(createResponse.status()).toBe(201);
  const defaultId = ((await createResponse.json()) as { id: string }).id;
  await expect(page.getByText("デフォルト職種を追加しました。")).toBeVisible();

  try {
    const operator = await page.request.post("/api/corporations", {
      headers: CSRF_HEADERS,
      data: {
        category: "individual",
        name: `既定職種の開設者-${tag}`,
        representative_name: `既定職種の開設者-${tag}`,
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
    const admin = await page.request.post(`/api/vendor/corporations/${operatorId}/initial-admin`, {
      headers: CSRF_HEADERS,
      data: {
        family_name: "既定",
        given_name: "管理者",
        login_id: `default-admin-${tag}`,
        email: null,
        password: tenantPassword(),
        valid_until: null,
      },
    });
    expect(admin.status()).toBe(201);
    const corporation = await page.request.get(`/api/corporations/${operatorId}`);
    expect(corporation.status()).toBe(200);
    const corporationKey = ((await corporation.json()) as { corporation_key: string })
      .corporation_key;
    await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });

    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(corporationKey);
    await login.getByLabel("ユーザーID").fill(`default-admin-${tag}`);
    await login.locator('input[name="password"]').fill(tenantPassword());
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL(/\/tenant|\/change-password/, { timeout: 15_000 });
    if (page.url().includes("/change-password")) {
      await page.locator('input[name="current_password"]').fill(tenantPassword());
      await page.locator('input[name="new_password"]').fill(`${tenantPassword()}Changed1`);
      await page.locator('input[name="confirm_password"]').fill(`${tenantPassword()}Changed1`);
      await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
      await page.waitForURL("**/tenant**", { timeout: 15_000 });
    }
    await page.goto("/tenant/staff");
    await expect(page.getByText(new RegExp(`${defaultName}（既定:`))).toBeVisible();
  } finally {
    await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    const vendorLogin = await page.request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    if (vendorLogin.status() === 200) {
      await page.request.delete(`/api/vendor/default-job-titles/${defaultId}`, {
        headers: CSRF_HEADERS,
      });
    }
  }
});

function tenantPassword(): string {
  return "TenantExample123!";
}

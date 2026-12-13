import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { CSRF_HEADERS, seedIsolatedTenantAdmins } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/record-professional-development.md
 */
test("スタッフが資格更新と地域活動実績を登録し、管理者が確認状態と種別・有効期間を区別して参照する", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA] = seedIsolatedTenantAdmins([`staff-pd-${tag}`]);
  const request = page.request;
  const staffPassword = "StaffProfDev123!";
  const staffLoginId = `pd-staff-${tag}`;

  // 法人管理者でログインして対象スタッフを作成
  const adminLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    },
  });
  expect(adminLogin.status(), await adminLogin.text()).toBe(200);

  const staffRes = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "研鑽",
      given_name: "薬剤師",
      login_id: staffLoginId,
      password: tenantA.password,
    },
  });
  expect(staffRes.status(), await staffRes.text()).toBe(201);
  const staffBody = (await staffRes.json()) as { id: string; user_id: string };

  // 初回ログイン時のパスワード変更を済ませる
  const firstStaffLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: staffLoginId,
      password: tenantA.password,
    },
  });
  expect(firstStaffLogin.status(), await firstStaffLogin.text()).toBe(200);
  const changePw = await request.post("/api/auth/change-password", {
    headers: CSRF_HEADERS,
    data: {
      current_password: tenantA.password,
      new_password: staffPassword,
    },
  });
  expect(changePw.status(), await changePw.text()).toBe(200);
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await test.step("アカウント本人が /tenant/professional-development から活動実績と認定資格更新を登録する", async () => {
    await page.goto("/login");
    const loginForm = page.getByRole("form", { name: "法人ログイン" });
    await loginForm.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await loginForm.getByLabel("ユーザーID").fill(staffLoginId);
    await loginForm.locator('input[name="password"]').fill(staffPassword);
    await loginForm.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant**", { timeout: 15_000 });

    await page.goto("/tenant/professional-development");
    await expect(
      page.getByRole("heading", { name: "研修・地域活動・認定資格更新の記録" }),
    ).toBeVisible();

    const form = page.getByRole("form", { name: "資格更新・研修・地域活動実績を登録" });
    await form.getByLabel("名称（研修名・認定資格名・活動名）").fill(`認定薬剤師更新-${tag}`);
    await form.getByLabel("主催者・認定機関").fill("日本薬剤師研修センター");
    await form.getByLabel("有効終了日（任意）").fill("2029-04-01");
    await form.getByLabel("証憑（証明書番号・保管メモ・任意）").fill(`CERT-${tag}`);
    await form.getByRole("button", { name: "実績を登録" }).click();

    await expect(page.getByText(`認定薬剤師更新-${tag}`)).toBeVisible();
    await expect(page.getByText("根拠未確認（集計外）: 1件")).toBeVisible();

    await form.getByLabel("名称（研修名・認定資格名・活動名）").fill(`地域健康教室-${tag}`);
    await form.getByLabel("主催者・認定機関").fill("市区町村薬剤師会");
    await form.getByRole("button", { name: "実績を登録" }).click();

    await expect(page.getByText(`地域健康教室-${tag}`)).toBeVisible();
    await expect(page.getByText("根拠未確認（集計外）: 2件")).toBeVisible();
  });

  await test.step("法人管理者がユーザー詳細の資格タブで証憑あり実績を確認済みにし、集計対象と未確認を区別して確認する", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const loginForm = page.getByRole("form", { name: "法人ログイン" });
    await loginForm.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await loginForm.getByLabel("ユーザーID").fill(tenantA.loginId);
    await loginForm.locator('input[name="password"]').fill(tenantA.password);
    await loginForm.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/staff/${encodeURIComponent(staffBody.user_id)}`);
    await page.getByRole("tab", { name: "資格・免許" }).click();

    await expect(page.getByText(`認定薬剤師更新-${tag}`)).toBeVisible();
    await expect(page.getByText(`地域健康教室-${tag}`)).toBeVisible();

    const certRow = page.locator("tr", { hasText: `認定薬剤師更新-${tag}` });
    await certRow.getByRole("button", { name: "確認済みにする" }).click();

    await expect(page.getByText("確認済み集計対象: 1件")).toBeVisible();
    await expect(page.getByText("根拠未確認（集計外）: 1件")).toBeVisible();
  });
});

import { expect, test } from "@playwright/test";
import { CSRF_HEADERS, seedIsolatedTenantAdmin } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/reset-staff-password.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/update-staff-profile.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/deactivate-staff.md
 */
test("パスワード再設定・利用終了日・利用停止がセッションとログインに効く", async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("staff-lifecycle");
  const request = page.request;
  const loginTenant = async (
    jar: typeof request,
    loginId: string,
    password: string,
  ): Promise<number> => {
    const response = await jar.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: {
        scope_type: "tenant",
        tenant_id: tenant.tenantId,
        login_id: loginId,
        password,
      },
    });
    return response.status();
  };
  const changePassword = async (
    jar: typeof request,
    current: string,
    next: string,
  ): Promise<number> => {
    const response = await jar.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: current, new_password: next },
    });
    return response.status();
  };

  await loginTenant(request, tenant.loginId, tenant.password);
  const createStaff = async (loginId: string, givenName: string) => {
    const response = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "lifecycle",
        given_name: givenName,
        login_id: loginId,
        password: tenant.password,
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    return (await response.json()) as { id: string; user_id: string };
  };
  const resetTarget = await createStaff("lifecycle-reset", "再設定対象");
  const endDateTarget = await createStaff("lifecycle-enddate", "終了日対象");
  const deactivateTarget = await createStaff("lifecycle-deactivate", "停止対象");

  await test.step("パスワード再設定で旧セッションと旧パスワードを無効化する", async () => {
    const otherContext = await browser.newContext();
    const otherPage = await otherContext.newPage();
    const otherRequest = otherPage.request;
    await otherPage.goto("/login");
    expect(await loginTenant(otherRequest, "lifecycle-reset", tenant.password)).toBe(200);
    expect(await changePassword(otherRequest, tenant.password, `${tenant.password}Own1`)).toBe(200);
    expect((await otherRequest.get("/api/auth/me")).status()).toBe(200);

    const reset = await request.post(`/api/tenant/staff/${resetTarget.id}/reset-password`, {
      headers: CSRF_HEADERS,
      data: { password: `${tenant.password}Temp1` },
    });
    expect(reset.status(), await reset.text()).toBe(200);

    // 再設定後は既存セッションも旧パスワードも使えない。
    expect((await otherRequest.get("/api/auth/me")).status()).toBe(401);
    expect(await loginTenant(otherRequest, "lifecycle-reset", `${tenant.password}Own1`)).toBe(401);
    await otherContext.close();

    // 仮パスワードでのログインではパスワード変更が求められる。
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const loginForm = page.getByRole("form", { name: "法人ログイン" });
    await loginForm.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await loginForm.getByLabel("ユーザーID").fill("lifecycle-reset");
    await loginForm.locator('input[name="password"]').fill(`${tenant.password}Temp1`);
    await loginForm.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/change-password**");
    expect(await loginTenant(request, tenant.loginId, tenant.password)).toBe(200);
  });

  await test.step("利用終了日を過ぎたスタッフの既存セッションとログインを拒否する", async () => {
    const otherContext = await browser.newContext();
    const otherPage = await otherContext.newPage();
    const otherRequest = otherPage.request;
    await otherPage.goto("/login");
    expect(await loginTenant(otherRequest, "lifecycle-enddate", tenant.password)).toBe(200);
    expect(await changePassword(otherRequest, tenant.password, `${tenant.password}Own1`)).toBe(200);
    expect((await otherRequest.get("/api/auth/me")).status()).toBe(200);

    const yesterdayInTokyo = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(
      new Date(Date.now() - 86_400_000),
    );
    const updated = await request.patch(`/api/tenant/staff/${endDateTarget.id}`, {
      headers: CSRF_HEADERS,
      data: {
        family_name: "lifecycle",
        given_name: "終了日対象",
        valid_until: yesterdayInTokyo,
      },
    });
    expect(updated.status(), await updated.text()).toBe(200);
    expect(await updated.json()).toMatchObject({ valid_until: yesterdayInTokyo });

    expect((await otherRequest.get("/api/auth/me")).status()).toBe(401);
    expect(await loginTenant(otherRequest, "lifecycle-enddate", `${tenant.password}Own1`)).toBe(
      401,
    );
    await otherContext.close();

    expect(await loginTenant(request, tenant.loginId, tenant.password)).toBe(200);
  });

  await test.step("利用停止したスタッフの既存セッションと再ログインを拒否する", async () => {
    const otherContext = await browser.newContext();
    const otherPage = await otherContext.newPage();
    const otherRequest = otherPage.request;
    await otherPage.goto("/login");
    expect(await loginTenant(otherRequest, "lifecycle-deactivate", tenant.password)).toBe(200);
    expect(await changePassword(otherRequest, tenant.password, `${tenant.password}Own1`)).toBe(200);
    expect((await otherRequest.get("/api/auth/me")).status()).toBe(200);

    const deactivated = await request.post(`/api/tenant/staff/${deactivateTarget.id}/deactivate`, {
      headers: CSRF_HEADERS,
    });
    expect(deactivated.status(), await deactivated.text()).toBe(200);
    expect(await deactivated.json()).toMatchObject({ active: false });

    expect((await otherRequest.get("/api/auth/me")).status()).toBe(401);
    expect(await loginTenant(otherRequest, "lifecycle-deactivate", `${tenant.password}Own1`)).toBe(
      401,
    );
    await otherContext.close();
  });
});

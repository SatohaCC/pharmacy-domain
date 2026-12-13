import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmins,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/record-staff-leave-and-return.md
 */
test("休業登録から復職登録を経て在籍期間合算根拠を表示し、権限外操作を拒否する", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["staff-leave-a", "staff-leave-b"]);
  const request = page.request;
  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
    return (await response.json()) as {
      user: { must_change_password?: boolean };
    };
  };
  const loginStaff = async (tenantId: string, loginId: string, password: string) => {
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantId,
      login_id: loginId,
      password,
    });
    const changed = await request.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: password, new_password: `${password}Changed1` },
    });
    expect(changed.status(), await changed.text()).toBe(200);
  };

  await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `休業検証薬局-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `休業検証店舗-${tag}`,
      corporation_id: tenantA.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  await apiLogin({
    scope_type: "tenant",
    tenant_id: tenantA.tenantId,
    login_id: tenantA.loginId,
    password: tenantA.password,
  });
  const createStaff = async (loginId: string, extra: Record<string, unknown> = {}) => {
    const created = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "休業検証",
        given_name: loginId,
        login_id: loginId,
        password: tenantA.password,
        ...extra,
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    return (await created.json()) as { id: string; user_id: string };
  };
  const targetLoginId = `leave-target-${tag}`;
  const viewerLoginId = `leave-viewer-${tag}`;
  const generalLoginId = `leave-general-${tag}`;
  const target = await createStaff(targetLoginId);
  await createStaff(viewerLoginId, { admin_role: "corporation_viewer" });
  await createStaff(generalLoginId);
  await createStaff(`leave-manager-${tag}`, { managed_store_ids: [storeId] });

  const assign = await request.post(`/api/tenant/staff/${target.id}/relations`, {
    headers: CSRF_HEADERS,
    data: { kind: "assignment", store_id: storeId, category: "regular", valid_from: "2025-01-01" },
  });
  expect(assign.status(), await assign.text()).toBe(201);

  let leaveId = "";
  await test.step("法人管理者が育休を登録し、重複期間を拒否する", async () => {
    const created = await request.post(`/api/tenant/staff/${target.id}/leave`, {
      headers: CSRF_HEADERS,
      data: {
        category: "childcare",
        store_id: storeId,
        start_date: "2025-04-01",
        end_date: "2025-09-30",
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    const body = (await created.json()) as { id: string; return_date: unknown };
    leaveId = body.id;
    expect(body.return_date).toBeNull();

    const overlapped = await request.post(`/api/tenant/staff/${target.id}/leave`, {
      headers: CSRF_HEADERS,
      data: {
        category: "caregiving",
        store_id: storeId,
        start_date: "2025-09-30",
        end_date: "2025-12-31",
      },
    });
    expect(overlapped.status(), await overlapped.text()).toBe(409);
  });

  await test.step("同一店舗へ復職し、合算根拠が返る", async () => {
    const returned = await request.post(`/api/tenant/staff/${target.id}/leave/${leaveId}/return`, {
      headers: CSRF_HEADERS,
      data: { return_date: "2025-10-01", return_store_id: storeId },
    });
    expect(returned.status(), await returned.text()).toBe(200);

    const tenure = await request.get(
      `/api/tenant/staff/${target.id}/leave/tenure-basis?store_id=${storeId}`,
    );
    expect(tenure.status(), await tenure.text()).toBe(200);
    const basis = (await tenure.json()) as {
      carried_over: boolean;
      combined_days: number;
      pre_leave_days: number;
      post_return_days: number;
      basis: string;
    };
    expect(basis.carried_over).toBe(true);
    expect(basis.combined_days).toBe(basis.pre_leave_days + basis.post_return_days);
    expect(basis.basis).toContain("合算");
  });

  await test.step("権限外の操作と他法人の参照を拒否する", async () => {
    await loginStaff(tenantA.tenantId, viewerLoginId, tenantA.password);
    const viewerList = await request.get(`/api/tenant/staff/${target.id}/leave`);
    expect(viewerList.status()).toBe(403);

    await loginStaff(tenantA.tenantId, generalLoginId, tenantA.password);
    const generalCreate = await request.post(`/api/tenant/staff/${target.id}/leave`, {
      headers: CSRF_HEADERS,
      data: { category: "maternity", store_id: storeId, start_date: "2026-01-01" },
    });
    expect(generalCreate.status()).toBe(403);

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantB.tenantId,
      login_id: tenantB.loginId,
      password: tenantB.password,
    });
    const cross = await request.get(`/api/tenant/staff/${target.id}/leave`);
    expect(cross.status()).toBe(404);
  });

  await test.step("スタッフ詳細画面に休業・復職と合算根拠が表示される", async () => {
    await page.context().clearCookies();
    await page.goto("/login");
    const relogin = page.getByRole("form", { name: "法人ログイン" });
    await relogin.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await relogin.getByLabel("ユーザーID").fill(tenantA.loginId);
    await relogin.locator('input[name="password"]').fill(tenantA.password);
    await relogin.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/staff/${target.user_id}`);
    await page.getByRole("tab", { name: "資格・免許" }).click();
    await expect(page.getByRole("heading", { name: "休業・復職" })).toBeVisible();
    await expect(page.getByText("育児休業").first()).toBeVisible();

    await page.getByRole("combobox", { name: "対象店舗" }).first().click();
    await page.getByRole("option", { name: new RegExp(`休業検証店舗-${tag}`) }).click();
    await page.getByRole("button", { name: "算定根拠を表示" }).click();
    await expect(page.getByText(/合算在籍期間:/)).toBeVisible();
    await expect(page.getByText(/合算あり/)).toBeVisible();
  });
});

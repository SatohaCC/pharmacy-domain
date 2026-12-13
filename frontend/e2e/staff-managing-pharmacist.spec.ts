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
 * - docs/pharmacy/01-organization/use-cases/03-staff/appoint-and-assess-managing-pharmacist.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/change-managing-pharmacist.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-qualifications.md
 */
test("管理薬剤師を就任・交代させ、重複と無資格の就任を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("staff-mp");
  const request = page.request;
  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `就任検証薬局-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `就任検証店舗-${tag}`,
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  await page.goto("/login");
  const loginForm = page.getByRole("form", { name: "法人ログイン" });
  await loginForm.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await loginForm.getByLabel("ユーザーID").fill(tenant.loginId);
  await loginForm.locator('input[name="password"]').fill(tenant.password);
  await loginForm.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();

  const createStaff = async (loginId: string) => {
    const response = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "管理薬剤師",
        given_name: loginId,
        login_id: loginId,
        password: tenant.password,
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    return ((await response.json()) as { id: string }).id;
  };
  const grantPharmacistQualification = async (
    staffId: string,
    identifier: string,
    kind = "薬剤師",
  ) => {
    const response = await request.post(`/api/tenant/staff/${staffId}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind,
        identifier,
        experience_years: "5",
        valid_from: "2020-01-01",
      },
    });
    expect(response.status(), await response.text()).toBe(201);
  };
  const appointmentBody = (validFrom: string, validTo: string | null) => ({
    store_id: storeId,
    valid_from: validFrom,
    valid_to: validTo,
    tenure_from: "2025-01-01",
    weekly_hours: "32.5",
  });

  const predecessorId = await createStaff("mp-predecessor");
  const successorId = await createStaff("mp-successor");
  const unqualifiedId = await createStaff("mp-unqualified");
  await grantPharmacistQualification(predecessorId, `PH-PRE-${tag}`);
  // 要件評価の経験要件は「保険薬剤師」資格で判定される。
  await grantPharmacistQualification(predecessorId, `IH-PRE-${tag}`, "保険薬剤師");
  await grantPharmacistQualification(successorId, `PH-SUC-${tag}`);

  let predecessorAppointmentId = "";
  await test.step("前任者を管理薬剤師に就任させ、要件評価を確認する", async () => {
    const created = await request.post(`/api/tenant/staff/${predecessorId}/appointments`, {
      headers: CSRF_HEADERS,
      data: appointmentBody("2025-02-01", null),
    });
    expect(created.status(), await created.text()).toBe(201);
    predecessorAppointmentId = ((await created.json()) as { id: string }).id;
    // 届出なしでは評価対象外になり、届出ありでは要件を満たす（経験5年・週32.5時間・在籍1年以上）。
    const notNotified = await request.get(
      `/api/tenant/staff/${predecessorId}/appointments/assessment?store_id=${storeId}&as_of=2026-02-01&notification_status=not_notified`,
    );
    expect(notNotified.status()).toBe(200);
    expect(await notNotified.json()).toMatchObject({ status: "not_applicable", missing: [] });
    const assessment = await request.get(
      `/api/tenant/staff/${predecessorId}/appointments/assessment?store_id=${storeId}&as_of=2026-02-01&notification_status=notified`,
    );
    expect(assessment.status()).toBe(200);
    expect(await assessment.json()).toMatchObject({
      store_id: storeId,
      as_of: "2026-02-01",
      status: "compliant",
      missing: [],
    });
  });

  await test.step("重なる就任と無資格者の就任を拒否する", async () => {
    const overlap = await request.post(`/api/tenant/staff/${successorId}/appointments`, {
      headers: CSRF_HEADERS,
      data: appointmentBody("2025-03-01", null),
    });
    expect(overlap.status()).toBe(409);
    const unqualified = await request.post(`/api/tenant/staff/${unqualifiedId}/appointments`, {
      headers: CSRF_HEADERS,
      data: appointmentBody("2025-07-01", null),
    });
    expect(unqualified.status()).toBe(422);
  });

  await test.step("前任者を終了し、同じ日から後任者を就任させる", async () => {
    const ended = await request.put(
      `/api/tenant/staff/${predecessorId}/appointments/${predecessorAppointmentId}`,
      {
        headers: CSRF_HEADERS,
        data: appointmentBody("2025-02-01", "2025-04-01"),
      },
    );
    expect(ended.status(), await ended.text()).toBe(200);
    const successor = await request.post(`/api/tenant/staff/${successorId}/appointments`, {
      headers: CSRF_HEADERS,
      data: appointmentBody("2025-04-01", null),
    });
    expect(successor.status(), await successor.text()).toBe(201);
    const successorAppointmentId = ((await successor.json()) as { id: string }).id;

    const predecessorView = await request.get(
      `/api/tenant/staff/${predecessorId}/appointments?as_of=2025-04-01`,
    );
    expect(predecessorView.status()).toBe(200);
    expect(await predecessorView.json()).toEqual([]);
    const successorView = await request.get(
      `/api/tenant/staff/${successorId}/appointments?as_of=2025-04-01`,
    );
    expect(successorView.status()).toBe(200);
    expect(await successorView.json()).toEqual([
      expect.objectContaining({
        id: successorAppointmentId,
        data: expect.objectContaining({ store_id: storeId, valid_from: "2025-04-01" }),
      }),
    ]);
  });
});

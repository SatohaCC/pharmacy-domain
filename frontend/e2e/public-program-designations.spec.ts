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
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-public-program-designations.md
 */
test("公費指定を店舗別・制度別に登録し基準日ごとに有効な指定を確認する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA, tenantB] = seedIsolatedTenantAdmins([
    `public-program-a-${tag}`,
    `public-program-b-${tag}`,
  ]);
  const request = page.request;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `公費指定検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `公費指定検証店舗-${tag}`,
      corporation_id: tenantA.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;
  const tenantBase = `/api/tenant/stores/${storeId}/public-program-designations`;
  const vendorBase = `/api/vendor/stores/${storeId}/public-program-designations`;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    },
  });

  const designationBody = (kind: string, number: string, validFrom: string) => ({
    kind,
    number,
    authority: "東京都福祉保健局",
    valid_from: validFrom,
    valid_to: null,
    confirmed: true,
    evidence: `指定書-${tag}`,
  });

  let assistanceId = "";
  await test.step("AC-01: 同じ店舗に適用期間の異なる複数制度を登録し基準日で確認できる", async () => {
    const assistance = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: designationBody("public_assistance", `生活保護001-${tag}`, "2026-04-01"),
    });
    expect(assistance.status(), await assistance.text()).toBe(201);
    assistanceId = ((await assistance.json()) as { id: string }).id;

    const workers = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: designationBody("workers_compensation", `労災002-${tag}`, "2026-04-01"),
    });
    expect(workers.status(), await workers.text()).toBe(201);

    const care = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: designationBody("long_term_care", `介護003-${tag}`, "2026-05-01"),
    });
    expect(care.status(), await care.text()).toBe(201);

    const inApril = await request.get(tenantBase, { params: { as_of: "2026-04-15" } });
    expect(inApril.status(), await inApril.text()).toBe(200);
    const aprilKinds = ((await inApril.json()) as { items: Array<{ kind: string }> }).items.map(
      (item) => item.kind,
    );
    expect(aprilKinds).toEqual(
      expect.arrayContaining(["public_assistance", "workers_compensation"]),
    );
    expect(aprilKinds).not.toContain("long_term_care");

    const inJune = await request.get(tenantBase, { params: { as_of: "2026-06-15" } });
    const juneKinds = ((await inJune.json()) as { items: Array<{ kind: string }> }).items.map(
      (item) => item.kind,
    );
    expect(juneKinds).toEqual(
      expect.arrayContaining(["public_assistance", "workers_compensation", "long_term_care"]),
    );
  });

  await test.step("AC-02: 同一制度の重複期間を拒否し、更新で適用期間を改訂できる", async () => {
    const duplicate = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: designationBody("public_assistance", `生活保護004-${tag}`, "2026-06-01"),
    });
    expect(duplicate.status()).toBe(409);

    const updated = await request.patch(`${tenantBase}/${assistanceId}`, {
      headers: CSRF_HEADERS,
      data: {
        number: `生活保護001改-${tag}`,
        authority: "東京都福祉保健局",
        valid_from: "2026-04-01",
        valid_to: "2027-03-31",
        confirmed: true,
      },
    });
    expect(updated.status(), await updated.text()).toBe(200);
    expect(((await updated.json()) as { number: string }).number).toBe(`生活保護001改-${tag}`);

    const afterEnd = await request.get(tenantBase, {
      params: { as_of: "2027-04-01", kind: "public_assistance" },
    });
    expect(afterEnd.status(), await afterEnd.text()).toBe(200);
    expect(((await afterEnd.json()) as { total: number }).total).toBe(0);
  });

  await test.step("AC-03: 他法人の管理者は参照できず、ベンダーは参照・登録できる", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: {
        scope_type: "tenant",
        tenant_id: tenantB.tenantId,
        login_id: tenantB.loginId,
        password: tenantB.password,
      },
    });
    const crossList = await request.get(tenantBase);
    expect(crossList.status()).toBe(404);
    const crossOne = await request.get(`${tenantBase}/${assistanceId}`);
    expect(crossOne.status()).toBe(404);

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    const vendorList = await request.get(vendorBase, { params: { as_of: "2026-06-15" } });
    expect(vendorList.status(), await vendorList.text()).toBe(200);
    expect(((await vendorList.json()) as { total: number }).total).toBeGreaterThanOrEqual(3);

    const vendorRegistered = await request.post(vendorBase, {
      headers: CSRF_HEADERS,
      data: designationBody("tuberculosis", `結核005-${tag}`, "2026-04-01"),
    });
    expect(vendorRegistered.status(), await vendorRegistered.text()).toBe(201);

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: {
        scope_type: "tenant",
        tenant_id: tenantA.tenantId,
        login_id: tenantA.loginId,
        password: tenantA.password,
      },
    });
  });

  await test.step("画面に店舗別・制度別の登録と基準日照会が反映される", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login?next=%2Ftenant%2Fpublic-program-designations");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).pressSequentially(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").pressSequentially(tenantA.loginId);
    await login.locator('input[name="password"]').pressSequentially(tenantA.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant/public-program-designations", { timeout: 30_000 });

    await page.getByRole("combobox", { name: "対象店舗" }).click();
    await page.getByRole("option", { name: new RegExp(`公費指定検証店舗-${tag}`) }).click();
    await page.getByRole("textbox", { name: "基準日" }).fill("2026-06-15");
    await expect(page.getByText(/制度: 生活保護/).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/生活保護001改-/).first()).toBeVisible();
    await expect(page.getByText(/制度: 労災/).first()).toBeVisible();
    await expect(page.getByText(/制度: 介護保険/).first()).toBeVisible();
  });
});

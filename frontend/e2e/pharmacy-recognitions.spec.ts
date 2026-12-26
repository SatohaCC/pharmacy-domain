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
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-pharmacy-recognition.md
 */
test("薬局認定を登録し更新申請を認定確認して新旧の認定期間を確認する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA, tenantB] = seedIsolatedTenantAdmins([
    `pharmacy-recognition-a-${tag}`,
    `pharmacy-recognition-b-${tag}`,
  ]);
  const request = page.request;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `薬局認定検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `薬局認定検証店舗-${tag}`,
      corporation_id: tenantA.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;
  const tenantBase = `/api/tenant/stores/${storeId}/pharmacy-recognitions`;
  const vendorBase = `/api/vendor/stores/${storeId}/pharmacy-recognitions`;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    },
  });

  const recognitionBody = (
    kind: string,
    validFrom: string,
    options: { status?: string; validTo?: string | null; predecessorId?: string | null } = {},
  ) => ({
    kind,
    authority: "都道府県知事",
    valid_from: validFrom,
    valid_to: options.validTo ?? null,
    status: options.status ?? "confirmed",
    predecessor_id: options.predecessorId ?? null,
    evidence: `認定通知書-${tag}`,
  });

  let regionalId = "";
  let healthId = "";
  await test.step("AC-01: 認定確認済みは有効とし、申請中は認定として扱わない", async () => {
    const regional = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: recognitionBody("regional_partnership", "2026-04-01"),
    });
    expect(regional.status(), await regional.text()).toBe(201);
    regionalId = ((await regional.json()) as { id: string }).id;

    const health = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: recognitionBody("health_promotion_support", "2026-04-01", {
        status: "application_pending",
      }),
    });
    expect(health.status(), await health.text()).toBe(201);
    const healthJson = (await health.json()) as { id: string; status: string };
    healthId = healthJson.id;
    expect(healthJson.status).toBe("application_pending");

    const effective = await request.get(tenantBase, { params: { as_of: "2026-05-01" } });
    expect(effective.status(), await effective.text()).toBe(200);
    const effectiveKinds = (
      (await effective.json()) as { items: Array<{ kind: string }> }
    ).items.map((item) => item.kind);
    expect(effectiveKinds).toContain("regional_partnership");
    expect(effectiveKinds).not.toContain("health_promotion_support");

    const all = await request.get(tenantBase);
    const allItems = ((await all.json()) as { items: Array<{ id: string; status: string }> }).items;
    expect(allItems.find((item) => item.id === healthId)?.status).toBe("application_pending");
  });

  let renewalId = "";
  await test.step("AC-02: 確認済み同士の重複を拒否し、更新申請の認定確認で旧認定を閉じる", async () => {
    const duplicate = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: recognitionBody("regional_partnership", "2027-04-01"),
    });
    expect(duplicate.status()).toBe(409);

    const renewal = await request.post(tenantBase, {
      headers: CSRF_HEADERS,
      data: recognitionBody("regional_partnership", "2028-04-01", {
        status: "application_pending",
        validTo: "2030-04-01",
        predecessorId: regionalId,
      }),
    });
    expect(renewal.status(), await renewal.text()).toBe(201);
    renewalId = ((await renewal.json()) as { id: string }).id;

    // 更新申請中は旧認定が有効なままである。
    const beforeConfirm = await request.get(tenantBase, {
      params: { as_of: "2028-05-01", kind: "regional_partnership" },
    });
    expect(
      ((await beforeConfirm.json()) as { items: Array<{ id: string }> }).items.map(
        (item) => item.id,
      ),
    ).toEqual([regionalId]);

    const confirmed = await request.post(`${tenantBase}/${renewalId}/confirm`, {
      headers: CSRF_HEADERS,
      data: { evidence: `更新認定通知書-${tag}` },
    });
    expect(confirmed.status(), await confirmed.text()).toBe(200);
    const confirmedJson = (await confirmed.json()) as {
      status: string;
      predecessor_id: string;
    };
    expect(confirmedJson.status).toBe("confirmed");
    expect(confirmedJson.predecessor_id).toBe(regionalId);

    const old = await request.get(`${tenantBase}/${regionalId}`);
    expect(old.status(), await old.text()).toBe(200);
    expect(((await old.json()) as { valid_to: string | null }).valid_to).toBe("2028-04-01");

    const inNewPeriod = await request.get(tenantBase, {
      params: { as_of: "2028-05-01", kind: "regional_partnership" },
    });
    expect(
      ((await inNewPeriod.json()) as { items: Array<{ id: string }> }).items.map((item) => item.id),
    ).toEqual([renewalId]);

    const reconfirm = await request.post(`${tenantBase}/${renewalId}/confirm`, {
      headers: CSRF_HEADERS,
      data: {},
    });
    expect(reconfirm.status()).toBe(409);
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
    expect((await request.get(tenantBase)).status()).toBe(404);
    expect((await request.get(`${tenantBase}/${regionalId}`)).status()).toBe(404);

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    const vendorList = await request.get(vendorBase, { params: { as_of: "2028-05-01" } });
    expect(vendorList.status(), await vendorList.text()).toBe(200);
    const vendorIds = ((await vendorList.json()) as { items: Array<{ id: string }> }).items.map(
      (item) => item.id,
    );
    expect(vendorIds).toContain(renewalId);
    expect(vendorIds).not.toContain(healthId);

    const vendorRegistered = await request.post(vendorBase, {
      headers: CSRF_HEADERS,
      data: recognitionBody("specialized_medical_partnership", "2026-04-01"),
    });
    expect(vendorRegistered.status(), await vendorRegistered.text()).toBe(201);
  });

  await test.step("画面に新旧の認定期間・根拠と申請中が反映される", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login?next=%2Ftenant%2Fpharmacy-recognitions");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).pressSequentially(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").pressSequentially(tenantA.loginId);
    await login.locator('input[name="password"]').pressSequentially(tenantA.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant/pharmacy-recognitions", { timeout: 30_000 });

    await page.getByRole("combobox", { name: "対象店舗" }).click();
    await page.getByRole("option", { name: new RegExp(`薬局認定検証店舗-${tag}`) }).click();
    await expect(page.getByText(/認定区分: 地域連携薬局/).first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText(/状態: 申請中/).first()).toBeVisible();
    await expect(page.getByText(new RegExp(`更新認定通知書-${tag}`)).first()).toBeVisible();
    await expect(page.getByText(/2028-04-01 〜 2030-04-01/).first()).toBeVisible();
  });
});

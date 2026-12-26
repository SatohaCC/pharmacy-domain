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
 * - docs/pharmacy/01-organization/use-cases/03-staff/track-pharmacist-regulatory-notices.md
 */
test("薬剤師異動届出を複数提出先に登録し提出・受理を独立して追跡する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA, tenantB] = seedIsolatedTenantAdmins([
    `pharmacist-notices-a-${tag}`,
    `pharmacist-notices-b-${tag}`,
  ]);
  const request = page.request;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `異動届出検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `異動届出検証店舗-${tag}`,
      corporation_id: tenantA.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    },
  });

  const staff = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "検証",
      given_name: "薬剤師",
      login_id: `pharm-${tag}`,
      password: tenantA.password,
    },
  });
  expect(staff.status(), await staff.text()).toBe(201);
  const staffId = ((await staff.json()) as { id: string }).id;

  const draftBody = (recipientKind: string, recipient: string) => ({
    staff_id: staffId,
    store_id: storeId,
    movement_kind: "transfer",
    recipient_kind: recipientKind,
    recipient,
    effective_date: "2026-04-01",
    submission_deadline: "2026-04-30",
    submission_copy_refs: [`copy-draft-${tag}`],
  });

  let bureauId = "";
  let centerId = "";
  await test.step("AC-01: 一つの異動に地方厚生局と保健所への届出を登録できる", async () => {
    const bureau = await request.post("/api/tenant/pharmacist-notices/drafts", {
      headers: CSRF_HEADERS,
      data: draftBody("regional_bureau", "地方厚生局"),
    });
    expect(bureau.status(), await bureau.text()).toBe(201);
    const bureauJson = (await bureau.json()) as { id: string; is_accepted: boolean };
    expect(bureauJson.is_accepted).toBe(false);
    bureauId = bureauJson.id;

    const center = await request.post("/api/tenant/pharmacist-notices/drafts", {
      headers: CSRF_HEADERS,
      data: draftBody("health_center", "保健所"),
    });
    expect(center.status(), await center.text()).toBe(201);
    centerId = ((await center.json()) as { id: string }).id;

    // 同一異動・同一提出先の重複登録は409で拒否される。
    const duplicate = await request.post("/api/tenant/pharmacist-notices/drafts", {
      headers: CSRF_HEADERS,
      data: draftBody("regional_bureau", "地方厚生局"),
    });
    expect(duplicate.status()).toBe(409);
  });

  await test.step("AC-02: 宛先ごとに提出・差戻し・再提出・受理を独立して追跡できる", async () => {
    const submitted = await request.post(`/api/tenant/pharmacist-notices/${bureauId}/submit`, {
      headers: CSRF_HEADERS,
      data: { submission_copy_refs: [`bureau-copy-${tag}`] },
    });
    expect(submitted.status(), await submitted.text()).toBe(200);

    const returned = await request.post(`/api/tenant/pharmacist-notices/${bureauId}/return`, {
      headers: CSRF_HEADERS,
      data: { return_reason: "提出先の誤り" },
    });
    expect(returned.status(), await returned.text()).toBe(200);
    expect(((await returned.json()) as { status: string }).status).toBe("returned");

    // 保健所分は地方厚生局分の差戻しの影響を受けない。
    const centerNow = await request.get(`/api/tenant/pharmacist-notices/${centerId}`);
    expect(centerNow.status(), await centerNow.text()).toBe(200);
    expect(((await centerNow.json()) as { status: string }).status).toBe("preparing");

    const resubmitted = await request.post(`/api/tenant/pharmacist-notices/${bureauId}/submit`, {
      headers: CSRF_HEADERS,
      data: { submission_copy_refs: [`bureau-copy-fixed-${tag}`] },
    });
    expect(resubmitted.status(), await resubmitted.text()).toBe(200);

    const accepted = await request.post(`/api/tenant/pharmacist-notices/${bureauId}/accept`, {
      headers: CSRF_HEADERS,
    });
    expect(accepted.status(), await accepted.text()).toBe(200);
    const acceptedJson = (await accepted.json()) as {
      status: string;
      is_accepted: boolean;
      history: string[];
    };
    expect(acceptedJson.status).toBe("accepted");
    expect(acceptedJson.is_accepted).toBe(true);
    expect(acceptedJson.history).toEqual(["submitted", "returned", "resubmitted", "accepted"]);
  });

  await test.step("AC-03: 他法人の管理者は対象届出を参照できない", async () => {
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
    const cross = await request.get(`/api/tenant/pharmacist-notices/${bureauId}`);
    expect(cross.status()).toBe(404);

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

  await test.step("画面に同一異動の複数提出先と受理状態が反映される", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login?next=%2Ftenant%2Fpharmacist-notices");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).pressSequentially(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").pressSequentially(tenantA.loginId);
    await login.locator('input[name="password"]').pressSequentially(tenantA.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant/pharmacist-notices", { timeout: 30_000 });

    await page.getByRole("combobox", { name: "対象店舗" }).click();
    await page.getByRole("option", { name: new RegExp(`異動届出検証店舗-${tag}`) }).click();
    await page.getByRole("combobox", { name: "対象スタッフ" }).click();
    await page.getByRole("option", { name: new RegExp(`pharm-${tag}`) }).click();
    await expect(page.getByText(/提出先: 地方厚生局/).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/提出先: 保健所/).first()).toBeVisible();
    await expect(page.getByText(/bureau-copy-fixed-/).first()).toBeVisible();
    await expect(page.getByText(/状態: accepted/).first()).toBeVisible();
  });
});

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
 * - docs/pharmacy/01-organization/use-cases/02-store/assess-and-file-facility-standards.md
 */
test("施設基準を評価して届出と受理確認を行い、根拠不足を判定不能として扱う", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA] = seedIsolatedTenantAdmins([`facility-standards-${tag}`]);
  const request = page.request;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `施設基準検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `施設基準検証店舗-${tag}`,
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

  await test.step("AC-01: 根拠不足の評価は判定不能となり受理扱いにならない", async () => {
    const assessed = await request.post("/api/tenant/facility-standards/assessments", {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        requirement_version_id: `req-r8-${tag}`,
        standard_code: "dispensing-basic",
        verified_evidence_ids: [`unverified-${tag}`],
      },
    });
    expect(assessed.status(), await assessed.text()).toBe(201);
    const body = (await assessed.json()) as { result: string; effective_for_billing: boolean };
    expect(body.result).toBe("indeterminate");
    expect(body.effective_for_billing).toBe(false);
  });

  let assessmentId = "";
  let notificationId = "";
  await test.step("評価から届出の提出まで進める", async () => {
    const assessed = await request.post("/api/tenant/facility-standards/assessments", {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        requirement_version_id: `req-r8-${tag}`,
        standard_code: "dispensing-basic",
        evidence_refs: [`ledger-${tag}`],
      },
    });
    expect(assessed.status(), await assessed.text()).toBe(201);
    assessmentId = ((await assessed.json()) as { id: string }).id;

    const draft = await request.post("/api/tenant/facility-standards/notifications/drafts", {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        requirement_version_id: `req-r8-${tag}`,
        kind: "new",
        assessment_id: assessmentId,
        evidence_refs: [`ledger-${tag}`],
        applicable_from: "2026-05-01",
      },
    });
    expect(draft.status(), await draft.text()).toBe(201);
    const draftBody = (await draft.json()) as { id: string; effective_for_billing: boolean };
    expect(draftBody.effective_for_billing).toBe(false);
    notificationId = draftBody.id;

    const submitted = await request.post(
      `/api/tenant/facility-standards/notifications/${notificationId}/submit`,
      { headers: CSRF_HEADERS, data: { evidence_refs: [`ledger-${tag}`] } },
    );
    expect(submitted.status(), await submitted.text()).toBe(200);
    expect(
      ((await submitted.json()) as { effective_for_billing: boolean }).effective_for_billing,
    ).toBe(false);
  });

  await test.step("受理確認で算定有効となり画面に反映される", async () => {
    const confirmed = await request.post(
      `/api/tenant/facility-standards/notifications/${notificationId}/confirm`,
      { headers: CSRF_HEADERS },
    );
    expect(confirmed.status(), await confirmed.text()).toBe(200);
    const body = (await confirmed.json()) as {
      status: string;
      effective_for_billing: boolean;
      history: string[];
    };
    expect(body.status).toBe("confirmed");
    expect(body.effective_for_billing).toBe(true);
    expect(body.history).toEqual(["submitted", "confirmed"]);

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login?next=%2Ftenant%2Ffacility-standards");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).pressSequentially(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").pressSequentially(tenantA.loginId);
    await login.locator('input[name="password"]').pressSequentially(tenantA.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant/facility-standards", { timeout: 30_000 });

    await page.getByRole("combobox", { name: "対象店舗" }).click();
    await page.getByRole("option", { name: new RegExp(`施設基準検証店舗-${tag}`) }).click();
    await expect(page.getByText("判定: indeterminate（判定不能）").first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("状態: confirmed").first()).toBeVisible({ timeout: 15_000 });
  });
});

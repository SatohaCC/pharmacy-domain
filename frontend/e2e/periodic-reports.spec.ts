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
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-periodic-regulatory-reports.md
 */
test("定期行政報告を提出・差戻し・受理し医療安全点検を記録する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA] = seedIsolatedTenantAdmins([`periodic-reports-${tag}`]);
  const request = page.request;

  await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `定期報告検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `定期報告検証店舗-${tag}`,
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

  const draftBody = {
    store_id: storeId,
    target_period_start: "2025-04-01",
    target_period_end: "2026-03-31",
    submission_deadline: "2026-05-31",
    recipient: "地方厚生局",
    submission_copy_refs: [`copy-draft-${tag}`],
  };

  let gmisId = "";
  await test.step("AC-01: G-MIS を提出し差戻し・再提出・受理し提出控えを確認する", async () => {
    const draft = await request.post("/api/tenant/periodic-reports/reports/drafts", {
      headers: CSRF_HEADERS,
      data: { ...draftBody, kind: "g_mis" },
    });
    expect(draft.status(), await draft.text()).toBe(201);
    const draftJson = (await draft.json()) as { id: string; is_accepted: boolean };
    expect(draftJson.is_accepted).toBe(false);
    gmisId = draftJson.id;

    const submitted = await request.post(`/api/tenant/periodic-reports/reports/${gmisId}/submit`, {
      headers: CSRF_HEADERS,
      data: { submission_copy_refs: [`gmis-copy-${tag}`] },
    });
    expect(submitted.status(), await submitted.text()).toBe(200);
    expect(((await submitted.json()) as { is_accepted: boolean }).is_accepted).toBe(false);

    const returned = await request.post(`/api/tenant/periodic-reports/reports/${gmisId}/return`, {
      headers: CSRF_HEADERS,
      data: { return_reason: "対象期間の記載誤り" },
    });
    expect(returned.status(), await returned.text()).toBe(200);
    expect(((await returned.json()) as { status: string }).status).toBe("returned");

    const resubmitted = await request.post(
      `/api/tenant/periodic-reports/reports/${gmisId}/submit`,
      { headers: CSRF_HEADERS, data: { submission_copy_refs: [`gmis-copy-fixed-${tag}`] } },
    );
    expect(resubmitted.status(), await resubmitted.text()).toBe(200);
    const resubmittedJson = (await resubmitted.json()) as { submission_copy_refs: string[] };
    expect(resubmittedJson.submission_copy_refs).toEqual([`gmis-copy-fixed-${tag}`]);

    const accepted = await request.post(`/api/tenant/periodic-reports/reports/${gmisId}/accept`, {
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

  await test.step("医療安全点検を記録し参照できる", async () => {
    const inspection = await request.post("/api/tenant/periodic-reports/inspections", {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        target_period_start: "2026-04-01",
        target_period_end: "2026-06-30",
        guideline_ref: `医療安全管理指針-${tag}`,
        procedure_refs: ["手順書-01"],
        findings: ["手順書の周知不足"],
        items: [
          { item_code: "safety-01", item_name: "インシデント報告手順", result: "compliant" },
          {
            item_code: "safety-02",
            item_name: "手順書の周知",
            result: "non_compliant",
            note: "掲示が未実施",
          },
        ],
      },
    });
    expect(inspection.status(), await inspection.text()).toBe(201);
    const inspectionJson = (await inspection.json()) as { has_non_compliance: boolean };
    expect(inspectionJson.has_non_compliance).toBe(true);

    const listed = await request.get("/api/tenant/periodic-reports/inspections", {
      params: { store_id: storeId },
    });
    expect(listed.status(), await listed.text()).toBe(200);
    expect(((await listed.json()) as { total: number }).total).toBeGreaterThanOrEqual(1);
  });

  await test.step("画面に受理済み報告と点検記録が反映される", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login?next=%2Ftenant%2Fperiodic-reports");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).pressSequentially(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").pressSequentially(tenantA.loginId);
    await login.locator('input[name="password"]').pressSequentially(tenantA.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant/periodic-reports", { timeout: 30_000 });

    await page.getByRole("combobox", { name: "対象店舗" }).click();
    await page.getByRole("option", { name: new RegExp(`定期報告検証店舗-${tag}`) }).click();
    await expect(page.getByText(/gmis-copy-fixed-/).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/状態: accepted/).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/医療安全管理指針-/).first()).toBeVisible({ timeout: 15_000 });
  });
});

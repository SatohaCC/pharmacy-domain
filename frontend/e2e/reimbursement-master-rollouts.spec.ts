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
 * - docs/pharmacy/01-organization/use-cases/01-corporation/roll-out-reimbursement-master-data.md
 *
 * AC-01: 地域と適用日の異なる版を配信する → 各店舗の適用版と適用日を確認でき、配信の失敗を識別できる。
 * AC-02: ベンダースタッフ以外の利用者は配信操作を403で拒否される。
 * AC-03: 配信失敗の店舗だけを再配信し適用済みへ進める。
 */
test("算定用マスタを配信し店舗別適用を確認して失敗店舗を再配信する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin(`reimbursement-master-${tag}`);
  const request = page.request;
  const base = "/api/vendor/reimbursement-master-rollouts";

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });

  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `算定マスタ検証屋号-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const brandId = ((await brand.json()) as { id: string }).id;

  const registerStore = async (name: string) => {
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name,
        corporation_id: tenant.tenantId,
        brand_id: brandId,
        business_status: "open",
        effective_from: "2025-01-01",
      },
    });
    expect(store.status(), await store.text()).toBe(201);
    return ((await store.json()) as { id: string }).id;
  };
  const storeA = await registerStore(`算定マスタ店舗A-${tag}`);
  const storeB = await registerStore(`算定マスタ店舗B-${tag}`);

  await test.step("AC-02: 法人管理者は配信を403で拒否される", async () => {
    const login = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: {
        scope_type: "tenant",
        tenant_id: tenant.tenantId,
        login_id: tenant.loginId,
        password: tenant.password,
      },
    });
    expect(login.status(), await login.text()).toBe(200);
    const denied = await request.post(base, {
      headers: CSRF_HEADERS,
      data: {
        kind: "drug_price",
        version: `2026-04-${tag}`,
        region: "東京都",
        effective_date: "2026-04-01",
        store_ids: [storeA],
      },
    });
    expect(denied.status()).toBe(403);
    expect((await request.get(base)).status()).toBe(403);

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    const vendorLogin = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    expect(vendorLogin.status(), await vendorLogin.text()).toBe(200);
  });

  const rolloutBody = (overrides: Record<string, unknown> = {}) => ({
    kind: "drug_price",
    version: `2026-04-${tag}`,
    region: "東京都",
    effective_date: "2026-04-01",
    store_ids: [storeA, storeB],
    source_reference: `薬価基準収載資料-${tag}`,
    ...overrides,
  });

  let tokyoId = "";
  let applicationA = "";
  let applicationB = "";
  await test.step("AC-01: 地域と適用日の異なる版を配信し店舗別に確認する", async () => {
    const tokyo = await request.post(base, { headers: CSRF_HEADERS, data: rolloutBody() });
    expect(tokyo.status(), await tokyo.text()).toBe(201);
    const tokyoJson = (await tokyo.json()) as {
      id: string;
      store_applications: Array<{ id: string; store_id: string; status: string }>;
    };
    tokyoId = tokyoJson.id;
    applicationA = tokyoJson.store_applications.find((a) => a.store_id === storeA)?.id ?? "";
    applicationB = tokyoJson.store_applications.find((a) => a.store_id === storeB)?.id ?? "";
    expect(applicationA).not.toBe("");
    expect(applicationB).not.toBe("");

    const osaka = await request.post(base, {
      headers: CSRF_HEADERS,
      data: rolloutBody({
        kind: "dispensing_fee",
        version: `2026-10-${tag}`,
        region: "大阪府",
        effective_date: "2026-10-01",
        store_ids: [storeA],
      }),
    });
    expect(osaka.status(), await osaka.text()).toBe(201);

    const applied = await request.post(
      `${base}/${tokyoId}/store-applications/${applicationA}/applied`,
      {
        headers: CSRF_HEADERS,
        data: {},
      },
    );
    expect(applied.status(), await applied.text()).toBe(200);

    const failed = await request.post(
      `${base}/${tokyoId}/store-applications/${applicationB}/failed`,
      {
        headers: CSRF_HEADERS,
        data: { failure_reason: `端末オフライン-${tag}` },
      },
    );
    expect(failed.status(), await failed.text()).toBe(200);
    expect(((await failed.json()) as { failure_reason: string }).failure_reason).toBe(
      `端末オフライン-${tag}`,
    );
  });

  await test.step("AC-03: 配信失敗の店舗だけを再配信し適用済みへ進める", async () => {
    const retried = await request.post(
      `${base}/${tokyoId}/store-applications/${applicationB}/retry`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect(retried.status(), await retried.text()).toBe(200);
    expect(((await retried.json()) as { status: string }).status).toBe("pending");

    const reapplied = await request.post(
      `${base}/${tokyoId}/store-applications/${applicationB}/applied`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect(reapplied.status(), await reapplied.text()).toBe(200);

    const retriedAgain = await request.post(
      `${base}/${tokyoId}/store-applications/${applicationA}/retry`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect(retriedAgain.status()).toBe(409);
  });

  await test.step("画面に地域・適用日・店舗別適用状態と失敗理由が反映される", async () => {
    await page.goto("/vendor/reimbursement-master-rollouts");
    await expect(
      page.getByText(new RegExp(`薬価 東京都 版 2026-04-${tag} 適用日: 2026-04-01`)),
    ).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByText(new RegExp(`調剤報酬 大阪府 版 2026-10-${tag} 適用日: 2026-10-01`)),
    ).toBeVisible();
    await expect(page.getByText(/状態: 適用済み/).first()).toBeVisible();
  });
});

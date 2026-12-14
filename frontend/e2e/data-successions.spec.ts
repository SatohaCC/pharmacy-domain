import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/execute-data-succession.md
 *
 * AC-01: 承認済み範囲だけ承継して再試行する → 重複や範囲外のコピーが発生しない。
 * AC-02: 承継後に譲渡前の調剤・請求実績を変更しようとする → 変更が拒否される。
 */
test("データ承継を実行し、重複コピーと遡及修正を拒否する", async ({ page }) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });

  const registerCorporation = async (name: string) => {
    const response = await page.request.post("/api/corporations", {
      headers: CSRF_HEADERS,
      data: {
        category: "corporation",
        name,
        representative_name: name,
        valid_from: "2025-01-01",
      },
    });
    expect(response.status()).toBe(201);
    return (await response.json()).id as string;
  };
  const sourceId = await registerCorporation(`承継元-${tag}`);
  const targetId = await registerCorporation(`承継先-${tag}`);

  const brand = await page.request.post(`/api/corporations/${sourceId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `承継屋号-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      brand_id: (await brand.json()).id,
      name: `承継店舗-${tag}`,
      corporation_id: sourceId,
      business_status: "open",
      effective_from: "2025-06-01",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = (await store.json()).id as string;

  let successionId = "";

  await test.step("対象・件数を確認して下書きを作成する", async () => {
    await page.goto("/vendor/data-successions");
    await page.getByLabel("承継元法人ID").fill(sourceId);
    await page.getByLabel("承継先法人ID").fill(targetId);
    await page.getByLabel("対象店舗ID").fill(storeId);
    await page.getByRole("button", { name: "下書きを作成する" }).click();
    await expect(page.getByText(`承継元: ${sourceId} → 承継先: ${targetId}`).first()).toBeVisible({
      timeout: 15_000,
    });
    const listed = await page.request.get("/api/vendor/data-successions", {
      params: { corporation_id: sourceId },
    });
    expect(listed.status()).toBe(200);
    const items = (await listed.json()).items as { id: string }[];
    expect(items.length).toBeGreaterThanOrEqual(1);
    successionId = items[items.length - 1].id;
    expect(successionId).not.toBe("");
  });

  await test.step("承認して実行し、同じ冪等キーで再試行する", async () => {
    const approve = await page.request.post(
      `/api/vendor/data-successions/${successionId}/approve`,
      { headers: CSRF_HEADERS, data: { evidence: "譲渡契約書を確認" } },
    );
    expect(approve.status()).toBe(200);
    expect((await approve.json()).status).toBe("approved");

    const key = `e2e-succession-${tag}`;
    const executed = await page.request.post(
      `/api/vendor/data-successions/${successionId}/execute`,
      { headers: CSRF_HEADERS, data: { idempotency_key: key } },
    );
    expect(executed.status()).toBe(200);
    expect((await executed.json()).status).toBe("executed");

    const replayed = await page.request.post(
      `/api/vendor/data-successions/${successionId}/execute`,
      { headers: CSRF_HEADERS, data: { idempotency_key: key } },
    );
    expect(replayed.status()).toBe(200);
    expect((await replayed.json()).executed_at).toBe((await executed.json()).executed_at);

    const conflictKey = await page.request.post(
      `/api/vendor/data-successions/${successionId}/execute`,
      { headers: CSRF_HEADERS, data: { idempotency_key: `e2e-succession-other-${tag}` } },
    );
    expect([400, 409, 422]).toContain(conflictKey.status());
  });

  await test.step("店舗コピーを記録し、重複と範囲外を拒否する", async () => {
    await page.goto("/vendor/data-successions");
    await expect(page.getByText("状態: executed").first()).toBeVisible({ timeout: 15_000 });

    const copied = await page.request.post(`/api/vendor/data-successions/${successionId}/copies`, {
      headers: CSRF_HEADERS,
      data: { source_store_id: storeId, target_store_id: storeId },
    });
    expect(copied.status()).toBe(200);
    expect((await copied.json()).pending_store_ids).toEqual([]);

    const duplicate = await page.request.post(
      `/api/vendor/data-successions/${successionId}/copies`,
      {
        headers: CSRF_HEADERS,
        data: { source_store_id: storeId, target_store_id: storeId },
      },
    );
    expect([400, 409, 422]).toContain(duplicate.status());

    const outOfScope = await page.request.post(
      `/api/vendor/data-successions/${successionId}/copies`,
      {
        headers: CSRF_HEADERS,
        data: { source_store_id: "store-unknown", target_store_id: "store-unknown" },
      },
    );
    expect([400, 404, 409, 422]).toContain(outOfScope.status());
  });

  await test.step("遡及修正を拒否し、移行後と未確定は許可する", async () => {
    await page.goto("/vendor/data-successions");
    await page.getByLabel("照会対象の承継ID").fill(successionId);
    await page.getByLabel("記録日").fill("2026-03-31");
    await page.getByRole("button", { name: "遡及可否を照会する" }).click();
    await expect(page.getByRole("alert").filter({ hasText: /移行|遡及|修正|拒否/ })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("承認済み参照範囲の移行日: 2026-04-01")).toBeVisible({
      timeout: 15_000,
    });

    const rejected = await page.request.get(
      `/api/vendor/data-successions/${successionId}/retroactive-check`,
      { params: { record_date: "2026-03-31", confirmed: "true" } },
    );
    expect(rejected.status()).toBe(422);

    const allowed = await page.request.get(
      `/api/vendor/data-successions/${successionId}/retroactive-check`,
      { params: { record_date: "2026-04-01", confirmed: "true" } },
    );
    expect(allowed.status()).toBe(200);
    expect(await allowed.json()).toEqual({ allowed: true });
  });
});

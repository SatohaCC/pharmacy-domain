import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/export-records-for-retention.md
 *
 * AC-01: 承認済み対象を出力し保管担当者へ引き渡す → 件数・期限・受領・復元確認を監査でき、対象外の記録を含まない。
 * AC-02: 保管契約の未確認・未承認のままでは承認・出力が停止する。
 * AC-03: 同じ冪等キーの再実行は同一結果を返し、対象外の混入は拒否される。
 */
test("法定保存データ出力を承認・出力・引渡し・受領・復元確認する", async ({ page }) => {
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
  const corporationId = await registerCorporation(`廃業法人-${tag}`);
  const otherId = await registerCorporation(`対象外法人-${tag}`);

  const brand = await page.request.post(`/api/corporations/${corporationId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `廃業屋号-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      brand_id: (await brand.json()).id,
      name: `廃業店舗-${tag}`,
      corporation_id: corporationId,
      business_status: "open",
      effective_from: "2025-06-01",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = (await store.json()).id as string;

  let exportId = "";

  await test.step("AC-02: 保管契約の未確認・未承認では承認と出力を止める", async () => {
    const unconfirmed = await page.request.post("/api/vendor/retention-exports", {
      headers: CSRF_HEADERS,
      data: {
        corporation_id: corporationId,
        store_ids: [storeId],
        record_types: ["medication_history", "prescription"],
        retention_until: "2031-03-31",
        custodian_name: "保管担当者",
        storage_contract_confirmed: false,
      },
    });
    expect(unconfirmed.status()).toBe(201);
    const unconfirmedId = (await unconfirmed.json()).id as string;

    const blockedApprove = await page.request.post(
      `/api/vendor/retention-exports/${unconfirmedId}/approve`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect([400, 409, 422]).toContain(blockedApprove.status());

    const blockedExport = await page.request.post(
      `/api/vendor/retention-exports/${unconfirmedId}/export`,
      { headers: CSRF_HEADERS, data: { idempotency_key: `retention-blocked-${tag}` } },
    );
    expect([400, 409, 422]).toContain(blockedExport.status());
  });

  await test.step("AC-01: 対象・件数を確認して出力手続を作成する", async () => {
    await page.goto("/vendor/retention-exports");
    await page.getByLabel("出力対象法人ID").fill(corporationId);
    await page.getByLabel("対象店舗ID").fill(storeId);
    await page.getByLabel("保管担当者名").fill("保管担当者");
    await page.getByLabel("保管契約を確認済み").check();
    const [createResponse] = await Promise.all([
      page.waitForResponse(
        (response) =>
          response.url().endsWith("/api/vendor/retention-exports") &&
          response.request().method() === "POST",
      ),
      page.getByRole("button", { name: "作成する" }).click(),
    ]);
    expect(createResponse.status()).toBe(201);
    exportId = ((await createResponse.json()) as { id: string }).id;
    await expect(page.getByText(exportId).first()).toBeVisible({
      timeout: 15_000,
    });
    expect(exportId).not.toBe("");
  });

  await test.step("AC-01: 承認して出力し、件数と期限を確認する", async () => {
    const approve = await page.request.post(`/api/vendor/retention-exports/${exportId}/approve`, {
      headers: CSRF_HEADERS,
      data: { evidence: "保管契約を確認済み" },
    });
    expect(approve.status()).toBe(200);
    expect((await approve.json()).status).toBe("approved");

    await page.goto("/vendor/retention-exports");
    await page.getByLabel(`${exportId}の冪等キー`).fill(`retention-key-${tag}`);
    await page.getByLabel(`${exportId}の出力件数`).fill("medication_history:12, prescription:7");
    await page.getByRole("button", { name: "出力する" }).click();
    await page
      .getByRole("dialog", { name: "法定保存データを出力" })
      .getByRole("button", { name: "確認して進む" })
      .click();
    await expect(page.getByText("状態: exported").first()).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByText("出力件数: medication_history=12, prescription=7").first(),
    ).toBeVisible({ timeout: 15_000 });

    const detail = await page.request.get(`/api/vendor/retention-exports/${exportId}`);
    expect(detail.status()).toBe(200);
    expect((await detail.json()).retention_until).toBe("2031-03-31");
  });

  await test.step("AC-03: 同じ冪等キーで再試行し、異なるキーを拒否する", async () => {
    const exported = await page.request.get(`/api/vendor/retention-exports/${exportId}`);
    const exportedAt = (await exported.json()).exported_at as string;

    const replayed = await page.request.post(`/api/vendor/retention-exports/${exportId}/export`, {
      headers: CSRF_HEADERS,
      data: {
        idempotency_key: `retention-key-${tag}`,
        record_counts: [["medication_history", 12]],
      },
    });
    expect(replayed.status()).toBe(200);
    expect((await replayed.json()).exported_at).toBe(exportedAt);

    const conflictKey = await page.request.post(
      `/api/vendor/retention-exports/${exportId}/export`,
      {
        headers: CSRF_HEADERS,
        data: { idempotency_key: `retention-key-other-${tag}` },
      },
    );
    expect([400, 409, 422]).toContain(conflictKey.status());
  });

  await test.step("AC-03: 対象外法人・店舗の混入を拒否する", async () => {
    const mixed = await page.request.post("/api/vendor/retention-exports", {
      headers: CSRF_HEADERS,
      data: {
        corporation_id: otherId,
        store_ids: [storeId],
        record_types: ["medication_history"],
        retention_until: "2031-03-31",
        custodian_name: "保管担当者",
        storage_contract_confirmed: true,
      },
    });
    expect([400, 404, 409, 422]).toContain(mixed.status());
  });

  await test.step("AC-01: 引渡し・受領・復元確認を記録する", async () => {
    const handedOver = await page.request.post(
      `/api/vendor/retention-exports/${exportId}/handover`,
      { headers: CSRF_HEADERS, data: { evidence: "媒体を引き渡し" } },
    );
    expect(handedOver.status()).toBe(200);
    expect((await handedOver.json()).status).toBe("handed_over");

    const earlyRestore = await page.request.post(
      `/api/vendor/retention-exports/${exportId}/restore`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect([400, 409, 422]).toContain(earlyRestore.status());

    const received = await page.request.post(`/api/vendor/retention-exports/${exportId}/receive`, {
      headers: CSRF_HEADERS,
      data: { evidence: "受領書を受領" },
    });
    expect(received.status()).toBe(200);
    expect((await received.json()).status).toBe("received");

    const restored = await page.request.post(`/api/vendor/retention-exports/${exportId}/restore`, {
      headers: CSRF_HEADERS,
      data: { evidence: "復元確認済み" },
    });
    expect(restored.status()).toBe(200);
    expect((await restored.json()).status).toBe("restored");

    await page.goto("/vendor/retention-exports");
    await expect(page.getByText("状態: restored").first()).toBeVisible({ timeout: 15_000 });
  });
});

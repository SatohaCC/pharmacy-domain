import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/confirm-reimbursement-group.md
 */
test("同一グループ判定を確定し、履歴と4点セットを確認する", async ({ page }) => {
  test.setTimeout(120_000);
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
  const parentId = await registerCorporation(`同一G親-${tag}`);
  const childId = await registerCorporation(`同一G子-${tag}`);

  await test.step("法人間関係を登録する", async () => {
    const response = await page.request.post("/api/corporate-relations", {
      headers: CSRF_HEADERS,
      data: {
        source_corporation_id: parentId,
        target_corporation_id: childId,
        relation_type: "parent_child",
        valid_from: "2026-01-01",
        evidence: "株式取得契約",
      },
    });
    expect(response.status()).toBe(201);
  });

  await test.step("同一グループ判定を確定する", async () => {
    await page.goto("/vendor/group-assessments");
    await page.getByRole("textbox", { name: "制度版" }).fill("2026-04");
    await page.getByLabel("基準日").fill("2026-04-01");
    await page.getByRole("textbox", { name: "対象法人ID" }).fill(`${parentId}, ${childId}`);
    await page.getByRole("textbox", { name: "根拠" }).fill("関係図を確認");
    await page.getByRole("button", { name: "確定する" }).click();
    await page
      .getByRole("dialog", { name: "同一グループ判定を確定" })
      .getByRole("button", { name: "確認して進む" })
      .click();
    const members = [parentId, childId].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0)).join(", ");
    await expect(page.getByText(`結果メンバー: ${members}`).first()).toBeVisible({
      timeout: 15_000,
    });
  });

  await test.step("訂正後に再評価を別履歴として残す", async () => {
    await page.getByRole("textbox", { name: "根拠" }).fill("関係図を再確認");
    await page.getByRole("button", { name: "確定する" }).click();
    await page
      .getByRole("dialog", { name: "同一グループ判定を確定" })
      .getByRole("button", { name: "確認して進む" })
      .click();
    await expect(page.getByText("制度版: 2026-04").nth(1)).toBeVisible({
      timeout: 15_000,
    });
  });

  await test.step("4点セットを確認する", async () => {
    const brand = await page.request.post(`/api/corporations/${parentId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `同一G屋号-${tag}` },
    });
    expect(brand.status()).toBe(201);
    const store = await page.request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        brand_id: (await brand.json()).id,
        name: `同一G店舗-${tag}`,
        corporation_id: parentId,
        business_status: "open",
        effective_from: "2025-01-01",
      },
    });
    expect(store.status()).toBe(201);
    const storeId = (await store.json()).id as string;
    await page.getByRole("textbox", { name: "店舗ID" }).fill(storeId);
    await page.getByLabel("調剤実施日").fill("2026-04-01");
    await page.getByRole("button", { name: "4点セットを表示する" }).click();
    await expect(page.getByText(/開設者:/)).toBeVisible({ timeout: 15_000 });
  });
});

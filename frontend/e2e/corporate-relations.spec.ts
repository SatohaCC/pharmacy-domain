import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/register-corporate-relation.md
 * - docs/pharmacy/01-organization/use-cases/01-corporation/update-and-end-corporate-relation.md
 */
test("法人間関係を登録・訂正・終了し、不正な登録と根拠なし終了を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const todayInTokyo = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(
    new Date(),
  );

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations", { timeout: 15_000 });

  const registerCorporation = async (name: string) => {
    const response = await page.request.post("/api/corporations", {
      headers: CSRF_HEADERS,
      data: {
        category: "individual",
        name,
        representative_name: name,
        valid_from: "2025-01-01",
      },
    });
    expect(response.status()).toBe(201);
    return (await response.json()).id as string;
  };
  const parentName = `関係元開設者-${tag}`;
  const childName = `関係先開設者-${tag}`;
  const thirdName = `第三開設者-${tag}`;
  const parentId = await registerCorporation(parentName);
  await registerCorporation(childName);
  const thirdId = await registerCorporation(thirdName);
  const optionLabel = (name: string) => `${name}（開設者: ${name}）`;

  const registerRelation = async (source: string, target: string) => {
    await page.goto("/vendor/corporations/relations/new");
    await page.getByRole("combobox", { name: "関係元法人（親・本部等）" }).click();
    await page.getByRole("option", { name: optionLabel(source) }).click();
    await page.getByRole("combobox", { name: "関係先法人（子・加盟店等）" }).click();
    await page.getByRole("option", { name: optionLabel(target) }).click();
    await page.getByLabel(/有効開始日/).fill("2025-01-01");
    await page.getByLabel(/根拠・契約メモ/).fill("株式取得契約");
    await page.getByRole("button", { name: "法人間関係を登録" }).click();
  };
  const showTable = async () => {
    await page.getByRole("tab", { name: "一覧テーブル" }).click();
  };
  const targetRow = () =>
    page.getByRole("row").filter({ hasText: parentName }).filter({ hasText: childName });

  await test.step("二つの法人を選んで関係を登録する", async () => {
    await registerRelation(parentName, childName);
    await page.waitForURL("**/vendor/corporations/relations?notice=created", {
      timeout: 15_000,
    });
    await page.reload();
    await showTable();
    const row = page
      .getByRole("row")
      .filter({ hasText: parentName })
      .filter({ hasText: childName });
    await expect(row).toBeVisible();
  });

  await test.step("同一法人同士の登録を拒否する", async () => {
    await registerRelation(thirdName, thirdName);
    // Next.js の route announcer（role=alert）との厳密一致違反を避けるため領域内に限定する。
    const form = page.getByRole("region", { name: "親子関係・関連会社・FC/VC" });
    await expect(form.getByRole("alert")).toBeVisible();
    await expect(page).toHaveURL(/\/vendor\/corporations\/relations\/new/);
  });

  await test.step("関係を訂正する", async () => {
    await page.goto("/vendor/corporations/relations");
    await showTable();
    const row = targetRow();
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "訂正", exact: true }).click();
    await page.getByLabel("根拠・契約メモ").fill("訂正後の根拠");
    const corrected = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.startsWith("/api/corporate-relations/") &&
        response.request().method() === "PATCH",
    );
    await page.getByRole("button", { name: "訂正を保存" }).click();
    expect((await corrected).status()).toBe(200);
    await page.reload();
    await showTable();
    await expect(targetRow().getByText("訂正後の根拠")).toBeVisible();
  });

  await test.step("根拠付きで終了する", async () => {
    const row = targetRow();
    await row.getByRole("button", { name: "関係を終了" }).click();
    await page.getByLabel("終了日").fill(todayInTokyo);
    await page.getByLabel("終了根拠メモ").fill("事業譲渡契約");
    const ended = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith("/end") && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "この日で終了" }).click();
    expect((await ended).status()).toBe(200);
    await page.reload();
    await showTable();
    await expect(targetRow().getByText(`2025-01-01 〜 ${todayInTokyo}`)).toBeVisible();
    await targetRow().getByRole("button", { name: "改訂履歴" }).click();
    await expect(page.getByText("根拠: 事業譲渡契約")).toBeVisible();
  });

  await test.step("根拠のない終了を拒否する", async () => {
    await registerRelation(parentName, thirdName);
    await page.waitForURL("**/vendor/corporations/relations?notice=created", {
      timeout: 15_000,
    });
    await page.reload();
    await showTable();
    const row = page
      .getByRole("row")
      .filter({ hasText: parentName })
      .filter({ hasText: thirdName });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "関係を終了" }).click();
    await page.getByLabel("終了日").fill(todayInTokyo);
    await expect(page.getByLabel("終了根拠メモ")).toHaveJSProperty("validity.valueMissing", true);
    const relations = await page.request.get("/api/corporate-relations", {
      headers: CSRF_HEADERS,
    });
    expect(relations.status()).toBe(200);
    const target = (
      (await relations.json()) as {
        items: { id: string; source_corporation_id: string; target_corporation_id: string }[];
      }
    ).items.find(
      (relation) =>
        relation.source_corporation_id === parentId && relation.target_corporation_id === thirdId,
    );
    if (target === undefined) {
      throw new Error("検証対象の法人間関係が見つかりません。");
    }
    const rejected = await page.request.post(`/api/corporate-relations/${target.id}/end`, {
      headers: CSRF_HEADERS,
      data: { valid_to: todayInTokyo, evidence: "" },
      timeout: 20_000,
    });
    expect(rejected.status()).toBe(422);
    await expect(row.getByText("2025-01-01 〜 終了未定")).toBeVisible();
  });
});

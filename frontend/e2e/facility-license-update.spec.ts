import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/02-store/register-and-update-facility-license.md
 */
test("許可を更新して世代履歴を基準日から確認し、必須期限の欠落を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const request = page.request;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const operator = await request.post("/api/corporations", {
    headers: CSRF_HEADERS,
    data: {
      category: "individual",
      name: `許可更新の開設者-${tag}`,
      representative_name: `許可更新の開設者-${tag}`,
      valid_from: "2025-01-01",
    },
  });
  expect(operator.status()).toBe(201);
  const operatorId = (await operator.json()).id as string;
  const brand = await request.post(`/api/corporations/${operatorId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `許可更新の屋号-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `許可更新薬局-${tag}`,
      corporation_id: operatorId,
      brand_id: (await brand.json()).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  const firstNumber = `許可-更新01-${tag}`;
  const secondNumber = `許可-更新02-${tag}`;

  await test.step("麻薬小売業免許を登録して確認する", async () => {
    await page.goto(`/vendor/stores/${storeId}/edit`);
    await page.getByRole("tab", { name: "行政許可" }).click();
    await page.getByRole("combobox", { name: "許可の種別" }).click();
    await page.getByRole("option", { name: "麻薬小売業免許" }).click();
    for (const [label, fieldValue] of [
      ["名義人", `許可更新の開設者-${tag}`],
      ["許可権者", "東京都知事"],
      ["許可番号", firstNumber],
      ["許可の適用開始日", "2025-01-01"],
      ["許可証の有効期限日", "2099-12-31"],
    ] as const) {
      await page.getByLabel(label).fill(fieldValue);
    }
    await page.getByRole("button", { name: "許可を登録" }).click();
    const firstLicense = page.getByRole("article").filter({ hasText: firstNumber });
    await firstLicense.getByRole("button", { name: "確認済みにする" }).click();
    await expect(page.getByText(`有効な麻薬小売業免許番号: ${firstNumber}`)).toBeVisible();
  });

  await test.step("有効期限のない麻薬小売業免許の登録を拒否する", async () => {
    const rejected = await request.post(`/api/stores/${storeId}/licenses`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "narcotics_retail",
        holder: "名義人",
        issuer: "東京都知事",
        number: `許可-期限なし-${tag}`,
        valid_from: "2026-01-01",
      },
    });
    expect(rejected.status()).toBe(422);
  });

  await test.step("後継世代を登録して更新前後を基準日から確認する", async () => {
    await page.getByRole("combobox", { name: "許可の種別" }).click();
    await page.getByRole("option", { name: "麻薬小売業免許" }).click();
    for (const [label, fieldValue] of [
      ["名義人", `許可更新の開設者-${tag}`],
      ["許可権者", "東京都知事"],
      ["許可番号", secondNumber],
      ["許可の適用開始日", "2026-01-01"],
      ["許可証の有効期限日", "2099-12-31"],
    ] as const) {
      await page.getByLabel(label).fill(fieldValue);
    }
    await page.getByRole("combobox", { name: "更新元の許可" }).click();
    await page.getByRole("option", { name: firstNumber }).click();
    await page.getByRole("button", { name: "許可を登録" }).click();
    const secondLicense = page.getByRole("article").filter({ hasText: secondNumber });
    await expect(secondLicense).toBeVisible();
    await secondLicense.getByRole("button", { name: "確認済みにする" }).click();
    await expect(page.getByText(`有効な麻薬小売業免許番号: ${secondNumber}`)).toBeVisible();

    const allGenerations = await request.get(`/api/stores/${storeId}/licenses`);
    expect(allGenerations.status()).toBe(200);
    expect(await allGenerations.json()).toHaveLength(2);
    const generations = (await allGenerations.json()) as {
      id: string;
      number: string;
      predecessor_id: string | null;
    }[];
    const first = generations.find((item) => item.number === firstNumber);
    const second = generations.find((item) => item.number === secondNumber);
    expect(first).toBeDefined();
    expect(second).toBeDefined();
    expect(second?.predecessor_id).toBe(first?.id);
    const oldGeneration = await request.get(`/api/stores/${storeId}/licenses?as_of=2025-06-01`);
    expect(oldGeneration.status()).toBe(200);
    expect(await oldGeneration.json()).toEqual(
      expect.arrayContaining([expect.objectContaining({ number: firstNumber })]),
    );
    const newGeneration = await request.get(`/api/stores/${storeId}/licenses?as_of=2026-06-01`);
    expect(newGeneration.status()).toBe(200);
    expect(await newGeneration.json()).toEqual(
      expect.arrayContaining([expect.objectContaining({ number: secondNumber })]),
    );
  });
});

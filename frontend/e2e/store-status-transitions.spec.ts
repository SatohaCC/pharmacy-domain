import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/02-store/cancel-store-preparation.md
 * - docs/pharmacy/01-organization/use-cases/02-store/open-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/close-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/reopen-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/suspend-store.md
 */
test("店舗の営業状態を遷移・再開し、不正な遷移を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const operatorName = `遷移の開設者-${tag}`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const operator = await page.request.post("/api/corporations", {
    headers: CSRF_HEADERS,
    data: {
      category: "individual",
      name: operatorName,
      representative_name: operatorName,
      valid_from: "2025-01-01",
    },
  });
  expect(operator.status()).toBe(201);
  const operatorId = (await operator.json()).id as string;
  const brand = await page.request.post(`/api/corporations/${operatorId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `遷移の屋号-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const brandId = (await brand.json()).id as string;

  const registerStore = async (name: string) => {
    const response = await page.request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: { name, corporation_id: operatorId, brand_id: brandId },
    });
    expect(response.status()).toBe(201);
    return ((await response.json()) as { id: string }).id;
  };
  const changeStatus = (storeId: string, status: string, date?: string) =>
    page.request.patch(`/api/stores/${storeId}/business-status`, {
      headers: CSRF_HEADERS,
      data: {
        business_status: status,
        ...(date === undefined ? {} : { effective_date: date }),
        evidence: "遷移の検証",
      },
    });
  const readStatus = async (storeId: string) => {
    const response = await page.request.get(`/api/stores/${storeId}`);
    expect(response.status()).toBe(200);
    return ((await response.json()) as { business_status: string }).business_status;
  };

  const cancelId = await registerStore(`準備中止-${tag}`);
  const openId = await registerStore(`開設-${tag}`);
  const closeId = await registerStore(`閉店-${tag}`);
  const reopenId = await registerStore(`再開-${tag}`);
  const rejectId = await registerStore(`拒否検証-${tag}`);

  const changeStatusAndRead = async (storeId: string, status: string): Promise<string> => {
    const response = await changeStatus(storeId, status);
    expect(response.status()).toBe(200);
    return readStatus(storeId);
  };

  await test.step("開設準備から準備中止へ遷移する", async () => {
    await page.goto(`/vendor/stores/${cancelId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    const settings = page.getByRole("form", { name: "店舗設定" });
    await settings.getByRole("radio", { name: "準備中止" }).click();
    // 保存完了を待ってから状態を照会する（完了前の読み取りレース防止）。
    const cancelSaved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/stores/${cancelId}/settings` &&
        response.request().method() === "PATCH",
    );
    await settings.getByRole("button", { name: "店舗設定を保存" }).click();
    expect((await cancelSaved).status()).toBe(200);
    await expect(page.getByRole("heading", { name: `準備中止-${tag}` })).toBeVisible();
    expect(await readStatus(cancelId)).toBe("preparation_cancelled");
  });

  await test.step("開設準備から開設し、営業中から閉店する", async () => {
    await page.goto(`/vendor/stores/${openId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    const settings = page.getByRole("form", { name: "店舗設定" });
    await settings.getByRole("radio", { name: "営業中" }).click();
    const openSaved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/stores/${openId}/settings` &&
        response.request().method() === "PATCH",
    );
    await settings.getByRole("button", { name: "店舗設定を保存" }).click();
    expect((await openSaved).status()).toBe(200);
    await expect(page.getByRole("heading", { name: `開設-${tag}` })).toBeVisible();
    expect(await readStatus(openId)).toBe("open");

    await page.goto(`/vendor/stores/${closeId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    const closing = page.getByRole("form", { name: "店舗設定" });
    // 開設準備のままでは閉店ラジオは offered されない。
    // 先に営業中ラジオの描画を確認し、フォーム描画失敗時の素通しを防ぐ。
    await expect(closing.getByRole("radio", { name: "営業中" })).toBeVisible();
    await expect(closing.getByRole("radio", { name: "閉店" })).toHaveCount(0);
    await closing.getByRole("radio", { name: "営業中" }).click();
    const reopenSaved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/stores/${closeId}/settings` &&
        response.request().method() === "PATCH",
    );
    await closing.getByRole("button", { name: "店舗設定を保存" }).click();
    expect((await reopenSaved).status()).toBe(200);
    await expect(page.getByRole("heading", { name: `閉店-${tag}` })).toBeVisible();
    await closing.getByRole("radio", { name: "閉店" }).click();
    const closeSaved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/stores/${closeId}/settings` &&
        response.request().method() === "PATCH",
    );
    await closing.getByRole("button", { name: "店舗設定を保存" }).click();
    expect((await closeSaved).status()).toBe(200);
    await expect(page.getByRole("heading", { name: `閉店-${tag}` })).toBeVisible();
    expect(await readStatus(closeId)).toBe("closed");
  });

  await test.step("休止を経て営業中に再開する", async () => {
    expect(await changeStatusAndRead(reopenId, "open")).toBe("open");
    expect(await changeStatusAndRead(reopenId, "suspended")).toBe("suspended");
    await page.goto(`/vendor/stores/${reopenId}/edit`);
    await page.getByRole("tab", { name: "店舗設定" }).click();
    const settings = page.getByRole("form", { name: "店舗設定" });
    await settings.getByRole("radio", { name: "営業中" }).click();
    const resumeSaved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/stores/${reopenId}/settings` &&
        response.request().method() === "PATCH",
    );
    await settings.getByRole("button", { name: "店舗設定を保存" }).click();
    expect((await resumeSaved).status()).toBe(200);
    await expect(page.getByRole("heading", { name: `再開-${tag}` })).toBeVisible();
    expect(await readStatus(reopenId)).toBe("open");
  });

  await test.step("許可されない遷移と未来効力日を拒否する", async () => {
    // 開設準備中から閉店への直接遷移は拒否される。
    const directClose = await changeStatus(rejectId, "closed");
    expect(directClose.status()).toBe(422);
    // 閉店から準備中止への遷移は拒否される。
    const closeToCancel = await changeStatus(closeId, "preparation_cancelled");
    expect(closeToCancel.status()).toBe(422);
    // 未来効力日の指定は拒否される。
    const future = await changeStatus(reopenId, "closed", "2999-01-01");
    expect(future.status()).toBe(422);
    expect(await readStatus(rejectId)).toBe("preparing");
    expect(await readStatus(closeId)).toBe("closed");
    expect(await readStatus(reopenId)).toBe("open");
  });
});

import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/change-corporation-status.md
 */
test("法人の利用停止・解散・吸収合併を記録し、承継先の条件を検証する", async ({ page }) => {
  test.setTimeout(90_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const todayInTokyo = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(
    new Date(),
  );

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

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
  const suspendName = `利用停止の開設者-${tag}`;
  const dissolveName = `解散の開設者-${tag}`;
  const mergeName = `合併消滅の開設者-${tag}`;
  const survivingName = `存続の開設者-${tag}`;
  const suspendCorpId = await registerCorporation(suspendName);
  const dissolveCorpId = await registerCorporation(dissolveName);
  const mergeCorpId = await registerCorporation(mergeName);
  const survivingCorpId = await registerCorporation(survivingName);

  const startUsage = async () => {
    await page.getByRole("button", { name: "利用開始" }).click();
    await expect(page.getByRole("dialog", { name: "システム利用を開始しますか？" })).toBeVisible();
    await page.getByRole("button", { name: "利用を開始する" }).click();
    await expect(page.getByText("利用: 利用中").first()).toBeVisible();
  };

  await test.step("利用開始後に利用停止へ切り替える", async () => {
    await page.goto(`/vendor/corporations/${suspendCorpId}/edit`);
    await expect(page.getByRole("heading", { name: suspendName })).toBeVisible();
    await page.getByRole("tab", { name: "利用状態・解散/合併" }).click();
    await startUsage();
    await page.getByRole("button", { name: "利用停止" }).click();
    await expect(page.getByRole("dialog", { name: "システム利用を停止しますか？" })).toBeVisible();
    await page.getByRole("button", { name: "利用を停止する" }).click();
    await expect(page.getByText("利用: 利用停止").first()).toBeVisible();
  });

  await test.step("利用中の法人を解散として登録する", async () => {
    await page.goto(`/vendor/corporations/${dissolveCorpId}/edit`);
    const header = page.locator('section[aria-labelledby="corporation-form-heading"]');
    await expect(page.getByRole("heading", { name: dissolveName })).toBeVisible();
    await page.getByRole("tab", { name: "利用状態・解散/合併" }).click();
    await startUsage();
    await page.getByRole("combobox", { name: "変更後の状態" }).click();
    await page.getByRole("option", { name: "解散" }).click();
    await page.getByLabel("効力日").fill(todayInTokyo);
    const dissolved = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/corporations/${dissolveCorpId}/status` &&
        response.request().method() === "PATCH",
    );
    await page.getByRole("button", { name: "ステータスを変更" }).click();
    const dissolvedResponse = await dissolved;
    expect(dissolvedResponse.status()).toBe(200);
    expect(await dissolvedResponse.json()).toMatchObject({ status: "dissolved" });
    await page.reload();
    await expect(header.getByText("解散", { exact: true })).toBeVisible();
    await expect(header.getByText("利用: 利用停止")).toBeVisible();
    await page.getByRole("tab", { name: "基本情報" }).click();
    await expect(page.getByText("基本情報は編集できません")).toBeVisible();
    await expect(page.getByRole("button", { name: "基本情報を保存" })).toHaveCount(0);
    await page.getByRole("tab", { name: "変更履歴" }).click();
    await expect(page.getByText("変更履歴タイムライン")).toBeVisible();
  });

  await test.step("無効な承継先の合併を拒否する", async () => {
    const probe = async (successorId: string) =>
      page.request.post(`/api/corporations/${mergeCorpId}/merge`, {
        headers: CSRF_HEADERS,
        data: {
          surviving_corporation_id: successorId,
          effective_date: todayInTokyo,
          evidence: "無効な承継先の拒否を検証",
        },
      });
    // 法人コンテキストの遷移違反は ApplicationBadRequestError → 400 に写像される。
    const dissolvedProbe = await probe(dissolveCorpId);
    expect(dissolvedProbe.status()).toBe(400);
    const missingProbe = await probe(`missing-successor-${tag}`);
    expect(missingProbe.status()).toBe(404);
    const unchanged = await page.request.get(`/api/corporations/${mergeCorpId}`);
    expect(unchanged.status()).toBe(200);
    expect(await unchanged.json()).toMatchObject({ status: "active" });
  });

  await test.step("吸収合併を記録し、自法人は承継先に選べない", async () => {
    await page.goto(`/vendor/corporations/${mergeCorpId}/edit`);
    const header = page.locator('section[aria-labelledby="corporation-form-heading"]');
    await expect(page.getByRole("heading", { name: mergeName })).toBeVisible();
    await page.getByRole("tab", { name: "利用状態・解散/合併" }).click();
    await page.getByRole("combobox", { name: "変更後の状態" }).click();
    await page.getByRole("option", { name: "吸収合併（消滅）" }).click();
    await page.getByRole("button", { name: "ステータスを変更" }).click();
    await expect(
      page.getByText("吸収合併の場合は合併先の存続法人を指定してください。"),
    ).toBeVisible();
    await page.getByRole("combobox", { name: "合併先の存続法人" }).click();
    // 先に存続法人の選択肢が描画されたことを確認する（描画前の count 0 素通し防止）。
    await expect(
      page.getByRole("option", { name: `${survivingName}（開設者: ${survivingName}）` }),
    ).toBeVisible();
    await expect(page.getByRole("option", { name: new RegExp(mergeName) })).toHaveCount(0);
    await page
      .getByRole("option", { name: `${survivingName}（開設者: ${survivingName}）` })
      .click();
    await page.getByLabel("効力日").fill(todayInTokyo);
    await page.getByLabel("根拠・メモ").fill("吸収合併契約");
    const merged = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api/corporations/${mergeCorpId}/merge` &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "ステータスを変更" }).click();
    const mergedResponse = await merged;
    expect(mergedResponse.status()).toBe(200);
    expect(await mergedResponse.json()).toMatchObject({ status: "merged_out" });
    await page.reload();
    await expect(header.getByText("合併消滅", { exact: true })).toBeVisible();
    await page.getByRole("tab", { name: "変更履歴" }).click();
    await expect(page.getByText("変更履歴タイムライン")).toBeVisible();
    await expect(page.getByText(`合併先ID: ${survivingCorpId}`)).toBeVisible();
  });
});

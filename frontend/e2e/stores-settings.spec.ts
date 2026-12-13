import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-store-operations.md
 * - docs/pharmacy/01-organization/use-cases/02-store/register-and-update-facility-license.md
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-insurance-designation.md
 * - docs/pharmacy/01-organization/use-cases/02-store/rename-store.md
 */
test("店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する", async ({ page }) => {
  test.setTimeout(60_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const operatorName = `詳細設定の開設者-${tag}`;
  const storeName = `詳細設定薬局-${tag}`;
  const donorName = `承継元店舗-${tag}`;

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
      representative_name: "薬局花子",
      valid_from: "2025-01-01",
    },
  });
  expect(operator.status()).toBe(201);
  const operatorId = (await operator.json()).id as string;
  const brand = await page.request.post(`/api/corporations/${operatorId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: storeName },
  });
  expect(brand.status()).toBe(201);
  const brandId = (await brand.json()).id as string;
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: storeName,
      corporation_id: operatorId,
      brand_id: brandId,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status()).toBe(201);
  const storeId = (await store.json()).id as string;
  const donor = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: donorName,
      corporation_id: operatorId,
      brand_id: brandId,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(donor.status()).toBe(201);
  const previous = await page.request.post(
    `/api/stores/${(await donor.json()).id}/insurance-designations`,
    {
      headers: CSRF_HEADERS,
      data: {
        corporation_id: operatorId,
        prefecture: "01",
        fee_schedule: "4",
        institution: "0123455",
        designated_on: "2025-01-01",
        valid_from: "2025-01-01",
      },
    },
  );
  expect(previous.status()).toBe(201);
  await page.goto(`/vendor/stores/${storeId}/edit`);
  await page.getByRole("tab", { name: "店舗設定" }).click();
  const draftName = page
    .getByRole("form", { name: "店舗設定" })
    .getByRole("textbox", { name: "店舗名" });
  await draftName.fill("保存前の名前");
  await page.getByRole("tab", { name: "基本情報" }).click();
  await page.getByRole("tab", { name: "店舗設定" }).click();
  await expect(draftName).toHaveValue("保存前の名前");

  await test.step("連絡先、営業時間、日別例外、輪番、掲示を保存する", async () => {
    await page.getByRole("tab", { name: "基本情報" }).click();
    await page
      .getByRole("tabpanel", { name: "基本情報" })
      .getByLabel("運用設定の基準日")
      .fill("2026-06-01");
    await page.getByRole("button", { name: "設定を表示" }).click();
    await page.getByLabel("電話番号").fill("03-1234-5678");
    await page.getByLabel("FAX番号").fill("03-1234-5679");
    await page.getByLabel("メールアドレス", { exact: true }).fill("store@example.com");
    const monday = page.getByRole("group", { name: "月曜", exact: true });
    await monday.getByRole("button", { name: "時間帯を追加" }).click();
    await monday.getByLabel("開始時刻").fill("09:00");
    await monday.getByLabel("終了時刻").fill("17:00");
    await page.getByRole("button", { name: "例外日を追加" }).click();
    await page.getByLabel("例外の日付").fill("2026-06-02");
    await page.getByRole("combobox", { name: "例外の種類" }).click();
    await page.getByRole("option", { name: "臨時休業" }).click();
    await page.getByRole("button", { name: "輪番日を追加" }).click();
    const rotation = page.getByRole("group", { name: "休日輪番日" });
    await rotation.getByLabel("輪番の日付").fill("2026-06-01");
    await rotation.getByRole("button", { name: "時間帯を追加" }).click();
    await rotation.getByLabel("開始時刻").fill("10:00");
    await rotation.getByLabel("終了時刻").fill("12:00");
    await page.getByRole("button", { name: "基本情報を保存" }).click();
    await expect(page.getByText("店舗設定を保存しました。")).toBeVisible();
    await page.getByRole("tab", { name: "掲示・ウェブ掲載" }).click();
    const posting = page.getByRole("group", { name: "開局時間", exact: true });
    await posting.getByRole("checkbox", { name: "薬局内外の掲示を確認" }).check();
    await posting.getByRole("checkbox", { name: "自局ウェブサイトの掲載を確認" }).check();
    await page.getByRole("button", { name: "掲示確認を保存" }).click();
    await expect(page.getByText("店舗設定を保存しました。")).toBeVisible();
  });

  await test.step("行政許可と保険薬局指定を登録して確認する", async () => {
    await page.getByRole("tab", { name: "行政許可" }).click();
    await expect(page.getByText(/有効かつ確認済みの麻薬小売業免許を確認できません/)).toBeVisible();
    await page.getByRole("combobox", { name: "許可の種別" }).click();
    await page.getByRole("option", { name: "麻薬小売業免許" }).click();
    for (const [label, fieldValue] of [
      ["名義人", "薬局花子"],
      ["許可権者", "東京都知事"],
      ["許可番号", "許可-詳細01"],
      ["許可の適用開始日", "2025-01-01"],
      ["許可証の有効期限日", "2025-12-31"],
    ] as const) {
      await page.getByLabel(label).fill(fieldValue);
    }
    await page.getByRole("button", { name: "許可を登録" }).click();
    await expect(page.getByText(/登録済みの免許は有効期間外です/)).toBeVisible();
    await page.getByLabel("許可番号").fill("許可-詳細02");
    await page.getByLabel("許可の適用開始日").fill("2026-01-01");
    await page.getByLabel("許可証の有効期限日").fill("2099-12-31");
    await page.getByRole("button", { name: "許可を登録" }).click();
    const currentLicense = page.getByRole("article").filter({ hasText: "許可-詳細02" });
    await currentLicense.getByRole("button", { name: "確認済みにする" }).click();
    await expect(page.getByText(/有効な麻薬小売業免許番号:.*許可-詳細02/)).toBeVisible();

    await page.getByRole("tab", { name: "保険薬局指定" }).click();
    const designationForm = page.getByRole("form", { name: "保険薬局指定を登録" });
    await expect(
      designationForm.getByText(new RegExp(`指定を受けた開設者.*${operatorName}`)),
    ).toBeVisible();
    await expect(designationForm.getByRole("combobox", { name: "指定を受けた開設者" })).toHaveCount(
      0,
    );
    await expect(designationForm.getByText(/引き継ぐ旧保険薬局指定/)).toBeVisible();
    for (const [label, fieldValue] of [
      ["都道府県コード（2桁）", "01"],
      ["点数表区分（1桁）", "4"],
      ["機関コード（7桁）", "0123456"],
      ["指定日", "2026-04-01"],
      ["コードの適用開始日", "2026-05-01"],
    ] as const) {
      await designationForm.getByLabel(label).fill(fieldValue);
    }
    await page.getByRole("combobox", { name: "承継元の店舗" }).click();
    await page.getByRole("option", { name: donorName }).click();
    await page.getByRole("combobox", { name: "承継元の指定" }).click();
    await page.getByRole("option", { name: "0140123455" }).click();
    await page.getByRole("button", { name: "指定を登録" }).click();
    await expect(page.getByText("承継元: 0140123455")).toBeVisible();
    await expect(page.getByText("未適用", { exact: true })).toBeVisible();
    await page.getByLabel("インストール日時（日本時間）").fill("2026-04-01T09:00");
    await page.getByRole("button", { name: "店舗履歴に切替を記録" }).click();
    await expect(page.getByText("適用済み", { exact: true })).toBeVisible();
    await designationForm.getByLabel("機関コード（7桁）").fill("0123457");
    await designationForm.getByLabel("コードの適用開始日").fill("2027-05-01");
    await designationForm.getByRole("combobox", { name: "承継元の店舗" }).click();
    await page.getByRole("option", { name: storeName, exact: true }).click();
    await designationForm.getByRole("combobox", { name: "承継元の指定" }).click();
    await page.getByRole("option", { name: "0140123456" }).click();
    await designationForm.getByRole("button", { name: "指定を登録" }).click();
    await expect(page.getByText("承継元: 0140123456")).toBeVisible();
  });

  await test.step("再読み込みで設定が残り、時点照会に反映されることを確認する", async () => {
    await page.reload();
    await expect(page.getByLabel("電話番号")).toHaveValue("03-1234-5678");
    await expect(page.getByLabel("例外の日付")).toHaveValue("2026-06-02");
    await expect(page.getByLabel("輪番の日付")).toHaveValue("2026-06-01");
    await page.getByLabel("電話番号").fill("03-7777-8888");
    await page.getByRole("tab", { name: "店舗設定" }).click();
    await page.route(
      (url) => url.pathname === `/api/stores/${storeId}`,
      (route) =>
        route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "一時エラー" } }),
      { times: 1 },
    );
    const basicName = page.getByRole("form", { name: "店舗設定" });
    await basicName.getByRole("textbox", { name: "店舗名" }).fill(`${storeName}（名称変更）`);
    await basicName.getByRole("button", { name: "店舗設定を保存" }).click();
    await expect(page.getByRole("button", { name: "再試行" })).toBeVisible();
    await page.getByRole("tab", { name: "基本情報" }).click();
    await expect(page.getByLabel("電話番号")).toHaveValue("03-7777-8888");
    await page.getByRole("button", { name: "再試行" }).click();
    await expect(page.getByRole("heading", { name: `${storeName}（名称変更）` })).toBeVisible();
    await page.getByRole("tab", { name: "掲示・ウェブ掲載" }).click();
    await expect(
      page
        .getByRole("group", { name: "開局時間", exact: true })
        .getByRole("checkbox", { name: "自局ウェブサイトの掲載を確認" }),
    ).toBeChecked();
    await page.getByRole("tab", { name: "時点照会" }).click();
    const lookup = page.getByRole("form", { name: "基準日時点の店舗情報" });
    await lookup.getByLabel("基準日").fill("2026-06-01");
    await lookup.getByLabel("記録時点（日本時間）").fill("2025-01-01T09:00");
    await lookup.getByRole("button", { name: "時点照会" }).click();
    await expect(page.getByRole("tabpanel", { name: "時点照会" }).getByRole("alert")).toBeVisible();
    await lookup.getByLabel("記録時点（日本時間）").fill("2099-01-01T09:00");
    const temporalOperator = page.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname.startsWith("/api/corporations/") &&
        url.searchParams.get("as_of") === "2026-06-01" &&
        Date.parse(url.searchParams.get("recorded_as_of") ?? "") ===
          Date.parse("2099-01-01T00:00:00Z")
      );
    });
    await lookup.getByRole("button", { name: "時点照会" }).click();
    expect((await temporalOperator).status()).toBe(200);
    const snapshot = page.getByRole("region", { name: "2026-06-01 の店舗情報" });
    await expect(snapshot).toContainText(/記録時点:.*2099/);
    await expect(snapshot).toContainText(operatorName);
    await expect(snapshot).toContainText("09:00–17:00");
    await expect(snapshot).toContainText("10:00–12:00");
    await expect(snapshot).toContainText("許可-詳細02");
    await expect(snapshot).toContainText("0140123456");
  });
});

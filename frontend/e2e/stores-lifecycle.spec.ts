import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/register-store-brand.md
 * - docs/pharmacy/01-organization/use-cases/02-store/import-legacy-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/rename-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/suspend-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/change-store-system-input-status.md
 * - docs/pharmacy/01-organization/use-cases/02-store/change-store-operator.md
 * - docs/pharmacy/01-organization/use-cases/02-store/relocate-store.md
 * - docs/pharmacy/01-organization/use-cases/02-store/change-store-brand.md
 */
test("店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する", async ({
  page,
}) => {
  test.setTimeout(60_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const firstOperatorName = `店舗の開設者A-${tag}`;
  const secondOperatorName = `店舗の開設者B-${tag}`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const registerOperator = async (name: string) => {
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
  const firstOperatorId = await registerOperator(firstOperatorName);
  const secondOperatorId = await registerOperator(secondOperatorName);
  const secondBrand = await page.request.post(
    `/api/corporations/${secondOperatorId}/store-brands`,
    { headers: CSRF_HEADERS, data: { name: "ひかり中央" } },
  );
  expect(secondBrand.status()).toBe(201);
  const unrelatedBrand = await page.request.post(
    `/api/corporations/${secondOperatorId}/store-brands`,
    { headers: CSRF_HEADERS, data: { name: "みどり薬局" } },
  );
  expect(unrelatedBrand.status()).toBe(201);
  const unrelatedStore = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: "みどり薬局",
      corporation_id: secondOperatorId,
      brand_id: (await unrelatedBrand.json()).id,
    },
  });
  expect(unrelatedStore.status()).toBe(201);
  await expect(page.getByRole("link", { name: "店舗管理" })).toHaveCount(0);
  await page.goto("/vendor/stores");
  await page.waitForURL("**/vendor/corporations");
  await page.goto("/vendor/stores/new");
  await page.waitForURL("**/vendor/corporations");
  await page.goto(`/vendor/corporations/${firstOperatorId}/edit`);
  await page.getByRole("tab", { name: "屋号" }).click();
  await page.getByRole("textbox", { name: "屋号", exact: true }).fill("ひかり本店");
  await page.getByRole("button", { name: "屋号を登録" }).click();
  await expect(page.getByRole("list", { name: "登録済みの屋号" })).toContainText("ひかり本店");
  await page.getByRole("link", { name: "新規店舗登録" }).click();
  await page.waitForURL(`**/vendor/corporations/${firstOperatorId}/stores/new`);
  await expect(page.getByText(`所属法人　${firstOperatorName}`)).toBeVisible();
  await expect(page.getByRole("combobox", { name: "所属法人", exact: true })).toHaveCount(0);
  await page.getByRole("combobox", { name: "屋号", exact: true }).click();
  await expect(page.getByRole("option", { name: "ひかり中央" })).toHaveCount(0);
  await page.getByRole("option", { name: "ひかり本店" }).click();
  await page.getByRole("textbox", { name: "店舗名" }).fill("ひかり薬局本店");
  await page.getByRole("radio", { name: "営業中", exact: true }).click();
  await expect(page.getByLabel("登録日", { exact: true })).toBeHidden();
  await page.getByText("日付を指定（省略時は当日）", { exact: true }).click();
  await page.getByLabel("登録日", { exact: true }).fill("2025-02-01");
  await page.getByRole("button", { name: "店舗を登録" }).click();
  await page.waitForURL("**/vendor/stores/*/edit");
  const storeId = new URL(page.url()).pathname.split("/").at(-2);
  await expect(page.getByRole("heading", { name: "ひかり薬局本店" })).toBeVisible();

  await test.step("法人の店舗管理タブで自社の店舗だけを検索・編集できる", async () => {
    await page.goto(`/vendor/corporations/${firstOperatorId}/edit`);
    await page.getByRole("tab", { name: "変更履歴" }).click();
    await expect(
      page
        .getByRole("tabpanel", { name: "変更履歴" })
        .getByRole("heading", { name: "変更履歴タイムライン" }),
    ).toBeVisible();
    await expect(
      page.getByRole("navigation", { name: "ベンダーコンソール" }).getByRole("link", {
        name: "店舗管理",
      }),
    ).toHaveCount(0);

    await page.getByRole("tab", { name: "店舗管理" }).click();
    const stores = page.getByRole("tabpanel", { name: "店舗管理" });
    await expect(stores.getByRole("status")).toHaveText("1件");
    await expect(stores.getByRole("rowheader", { name: "ひかり薬局本店" })).toBeVisible();
    await expect(stores.getByRole("rowheader", { name: "みどり薬局" })).toHaveCount(0);

    const search = stores.getByRole("searchbox", { name: "店舗名で検索" });
    await search.fill("みどり");
    await search.press("Enter");
    await expect(stores.getByText("条件に一致する店舗がありません。")).toBeVisible();
    await search.fill("ひかり");
    await search.press("Enter");
    await stores.getByRole("link", { name: "ひかり薬局本店を編集" }).click();
    await page.waitForURL(`**/vendor/stores/${storeId}/edit`);
  });

  await expect(page.getByRole("textbox", { name: "電話番号" })).toBeVisible();
  await expect(page.getByRole("form", { name: "所属法人" })).toHaveCount(0);
  await page.getByRole("tab", { name: "店舗設定" }).click();
  const settings = page.getByRole("form", { name: "店舗設定" });
  await settings.getByRole("textbox", { name: "店舗名" }).fill("ひかり薬局中央店");
  await expect(settings.getByRole("radio", { name: "開設準備" })).toHaveCount(0);
  await settings.getByRole("radio", { name: "休止中" }).click();
  await settings.getByRole("radio", { name: "参照のみ" }).click();
  await settings.getByRole("button", { name: "店舗設定を保存" }).click();
  await expect(page.getByRole("heading", { name: "ひかり薬局中央店" })).toBeVisible();

  await page.getByRole("tab", { name: "所属法人" }).click();
  const operator = page.getByRole("form", { name: "所属法人" });
  await expect(operator.getByText(new RegExp(`現在:.*${firstOperatorName}`))).toBeVisible();
  await operator.getByRole("combobox", { name: "変更先の法人" }).click();
  await page.getByRole("option", { name: new RegExp(secondOperatorName) }).click();
  await operator.getByText("日付を指定（省略時は当日）").click();
  await operator.getByLabel("所属法人の切替日").fill("2025-03-01");
  await operator.getByRole("button", { name: "所属法人を切り替え" }).click();
  await expect(operator.getByText(new RegExp(`現在:.*${secondOperatorName}`))).toBeVisible();
  await expect(operator.getByLabel("所属法人の切替日")).toBeHidden();

  const oldLocation = await page.request.post(`/api/stores/${storeId}/locations`, {
    headers: CSRF_HEADERS,
    data: { address: "東京都千代田区1-1", valid_from: "2025-02-01" },
  });
  expect(oldLocation.status()).toBe(201);
  await page.reload();
  await page.getByRole("tab", { name: "所在地" }).click();
  const locationSection = page.getByRole("region", { name: "所在地の移転登録" });
  await expect(locationSection.getByText(/現在:.*千代田区1-1/)).toBeVisible();
  const todayInTokyo = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(
    new Date(),
  );
  await expect(locationSection.getByLabel("移転効力日")).toHaveValue(todayInTokyo);
  await locationSection.getByRole("textbox", { name: /^住所/ }).fill("東京都中央区2-2");
  await locationSection.getByRole("button", { name: "移転を登録" }).click();
  await expect(locationSection.getByText(/現在:.*中央区2-2/)).toBeVisible();

  await page.getByRole("tab", { name: "店舗設定" }).click();
  const settingsTab = page.getByRole("tabpanel", { name: "店舗設定" });
  await expect(settingsTab.getByText("薬局名 ＝ 屋号 ＋ 店舗名")).toBeVisible();
  const brand = settingsTab.getByRole("form", { name: "屋号" });
  await expect(brand.getByText(/現在:.*ひかり本店/)).toBeVisible();
  await expect(brand.getByLabel("屋号の切替日")).toBeHidden();
  await brand.getByText("日付を指定（省略時は当日）").click();
  await brand.getByLabel("屋号の切替日").fill("2025-04-01");
  await brand.getByRole("combobox", { name: "新しい屋号" }).click();
  await page.getByRole("option", { name: "ひかり中央" }).click();
  await brand.getByRole("button", { name: "屋号を変更" }).click();
  await expect(brand.getByText(/現在:.*ひかり中央/)).toBeVisible();
  await expect(settingsTab.getByText(/^現在の薬局名: ひかり中央 /)).toBeVisible();

  const [storeAtSwitch, locationAtMove, brandAtSwitch] = await Promise.all([
    page.request.get(`/api/stores/${storeId}?as_of=2025-03-01`),
    page.request.get(`/api/stores/${storeId}/locations`),
    page.request.get(`/api/stores/${storeId}/brands?as_of=2025-04-01`),
  ]);
  for (const record of [storeAtSwitch, locationAtMove, brandAtSwitch]) {
    expect(record.status()).toBe(200);
  }
  expect(await storeAtSwitch.json()).toMatchObject({ corporation_id: secondOperatorId });
  expect(await locationAtMove.json()).toContainEqual(
    expect.objectContaining({
      address: "東京都中央区2-2",
      valid_from: new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(new Date()),
    }),
  );
  expect(await brandAtSwitch.json()).toMatchObject([
    { brand_name: "ひかり中央", valid_from: "2025-04-01" },
  ]);

  await page.reload();
  await page.getByRole("tab", { name: "所属法人" }).click();
  await expect(operator.getByText(new RegExp(`現在:.*${secondOperatorName}`))).toBeVisible();
  await page.getByRole("tab", { name: "所在地" }).click();
  await expect(locationSection.getByText(/現在:.*中央区2-2/)).toBeVisible();
  await page.getByRole("tab", { name: "店舗設定" }).click();
  await expect(brand.getByText(/現在:.*ひかり中央/)).toBeVisible();
  await page.getByRole("link", { name: "所属法人の管理に戻る" }).click();
  await page.waitForURL(`**/vendor/corporations/${secondOperatorId}/edit`);
  await page.getByRole("tab", { name: "店舗管理" }).click();
  const secondOperatorStores = page.getByRole("tabpanel", { name: "店舗管理" });
  await expect(secondOperatorStores.getByRole("rowheader", { name: "みどり薬局" })).toBeVisible();
  await secondOperatorStores.getByRole("searchbox", { name: "店舗名で検索" }).fill("中央店");
  const filtered = page.waitForResponse(
    (candidate) =>
      new URL(candidate.url()).pathname === "/api/stores" &&
      new URL(candidate.url()).searchParams.get("q") === "中央店" &&
      candidate.request().method() === "GET",
  );
  await secondOperatorStores.getByRole("button", { name: "検索" }).click();
  expect((await filtered).status()).toBe(200);
  const row = secondOperatorStores.getByRole("row").filter({ hasText: "ひかり薬局中央店" });
  await expect(row).toContainText("休止中");
  await expect(row).toContainText("参照のみ");
  await expect(secondOperatorStores.getByRole("rowheader", { name: "みどり薬局" })).toHaveCount(0);

  await page.goto(`/vendor/corporations/${firstOperatorId}/edit`);
  await page.getByRole("link", { name: "新規店舗登録" }).click();
  await expect(page.getByLabel("登録日", { exact: true })).toBeHidden();
  await page.getByRole("combobox", { name: "屋号", exact: true }).click();
  await page.getByRole("option", { name: "ひかり本店" }).click();
  await page.getByRole("textbox", { name: "店舗名" }).fill("当日登録の薬局");
  const created = page.waitForResponse(
    (candidate) =>
      new URL(candidate.url()).pathname === "/api/stores" &&
      candidate.request().method() === "POST",
  );
  await page.getByRole("button", { name: "店舗を登録" }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  expect(response.request().postDataJSON()).not.toHaveProperty("effective_from");
  expect(await response.json()).toMatchObject({ corporation_id: firstOperatorId });
  await expect(page.getByRole("heading", { name: "当日登録の薬局" })).toBeVisible();
  await page.getByRole("tab", { name: "所在地" }).click();
  const newLocationSection = page.getByRole("region", { name: "所在地の登録" });
  await expect(newLocationSection.getByLabel("適用開始日")).toHaveValue(todayInTokyo);
  await newLocationSection.getByRole("textbox", { name: /^住所/ }).fill("東京都台東区3-1");
  const locationSaved = page.waitForResponse(
    (item) =>
      new URL(item.url()).pathname.endsWith("/history/updates") &&
      item.request().method() === "POST",
  );
  await newLocationSection.getByRole("button", { name: "所在地を登録" }).click();
  expect(await (await locationSaved).json()).toMatchObject({
    address: "東京都台東区3-1",
    valid_from: todayInTokyo,
  });
  await expect(
    page.getByRole("region", { name: "所在地の移転登録" }).getByText(/現在:.*台東区3-1/),
  ).toBeVisible();
});

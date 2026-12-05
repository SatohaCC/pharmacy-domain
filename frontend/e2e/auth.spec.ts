import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";

const desktopViewports = [
  { width: 1920, height: 1080 },
  { width: 1536, height: 864 },
] as const;

async function boundsOf(locator: Locator) {
  await expect(locator).toBeVisible();
  const bounds = await locator.boundingBox();
  if (!bounds) throw new Error("表示された要素の位置を取得できませんでした。");
  return bounds;
}

async function expectSideBySide(left: Locator, right: Locator) {
  await expect(left).toBeInViewport({ ratio: 1 });
  await expect(right).toBeInViewport({ ratio: 1 });
  const leftBounds = await boundsOf(left);
  const rightBounds = await boundsOf(right);
  expect(rightBounds.x).toBeGreaterThanOrEqual(leftBounds.x + leftBounds.width);
}

async function expectStacked(top: Locator, bottom: Locator) {
  const topBounds = await boundsOf(top);
  const bottomBounds = await boundsOf(bottom);
  expect(bottomBounds.y).toBeGreaterThanOrEqual(topBounds.y + topBounds.height);
}

function consoleFrames(page: Page, createTitle: RegExp, listTitle: RegExp) {
  return Promise.all(
    [
      page.locator("[data-vendor-console] header"),
      page.getByRole("region", { name: createTitle }),
      page.getByRole("region", { name: listTitle }),
    ].map((frame) =>
      frame.evaluate((element) => {
        const { x, y, width } = element.getBoundingClientRect();
        return { x, top: y + window.scrollY, width };
      }),
    ),
  );
}

const repoRoot = path.resolve(process.cwd(), "..");
const backendDir = path.join(repoRoot, "backend");
const pythonPath =
  process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");
const e2eDatabaseUrl = process.env.E2E_DATABASE_URL?.trim();
const e2eDbPath = (() => {
  const configured = process.env.E2E_DATABASE_PATH?.trim();
  if (!configured) {
    return path.join(repoRoot, ".cache", "playwright-e2e.db");
  }
  return path.isAbsolute(configured)
    ? path.resolve(configured)
    : path.resolve(backendDir, configured);
})();

function buildBackendEnv(): NodeJS.ProcessEnv {
  const nextEnv: NodeJS.ProcessEnv = { ...process.env };
  if (e2eDatabaseUrl) {
    nextEnv.DATABASE_URL = e2eDatabaseUrl;
    delete nextEnv.DATABASE_PATH;
  } else {
    nextEnv.DATABASE_PATH = e2eDbPath;
    delete nextEnv.DATABASE_URL;
  }
  return nextEnv;
}

function resetAuthAndCorporationTables(): void {
  execFileSync(
    pythonPath,
    [
      "-B",
      "-c",
      [
        "from sqlalchemy import inspect, text",
        "from app.infrastructure.config import load_settings",
        "from app.infrastructure.persistence.database import create_app_engine",
        "engine = create_app_engine(load_settings().effective_database_target)",
        "with engine.begin() as conn:",
        "    existing = set(inspect(conn).get_table_names())",
        "    access_tables = ('tenant_permission_audit_logs', 'tenant_operation_permissions',",
        "                     'tenant_store_admins', 'tenant_account_job_titles',",
        "                     'tenant_job_titles')",
        "    store_tables = ('staff_work_revisions', 'staff_appointment_revisions',",
        "                    'staff_schedule_revocations', 'staff_schedule_grants',",
        "                    'staff_qualification_revisions', 'staff_relation_revisions',",
        "                    'insurance_designation_revisions', 'facility_license_revisions',",
        "                    'store_operation_revisions', 'store_brand_catalog_links',",
        "                    'store_brand_assignment_revisions',",
        "                    'store_brand_assignments', 'store_location_revisions', 'store_locations',",
        "                    'store_events', 'stores', 'corporation_store_brands')",
        "    auth_tables = ('staff', 'auth_refresh_sessions', 'auth_role_assignments', 'auth_users')",
        "    corp_tables = ('corporate_relation_revisions', 'corporate_relations',",
        "                   'corporation_history', 'corporations')",
        "    for tbl in (*access_tables, *store_tables, *auth_tables, *corp_tables):",
        "        if tbl in existing:",
        "            conn.execute(text(f'DELETE FROM {tbl}'))",
        "engine.dispose()",
      ].join("\n"),
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      encoding: "utf8",
    },
  );
}

function runBootstrapCli(args: { email: string; name: string; password: string }): string {
  return execFileSync(
    pythonPath,
    [
      "-B",
      "-m",
      "app.cli.bootstrap_vendor_admin",
      "--email",
      args.email,
      "--name",
      args.name,
      "--password-stdin",
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      input: `${args.password}\n`,
      encoding: "utf8",
    },
  );
}

test.describe
  .serial("共通認証・ロールモデルと企業登録・ベンダーアカウント発行フロー", () => {
    const adminEmail = "initial-admin@vendor.example.com";
    const adminPassword = "InitialVendorAdmin123!";
    const staffEmail = "vendor-staff@vendor.example.com";
    const staffName = "ベンダー 運用社員";

    test.beforeAll(() => {
      resetAuthAndCorporationTables();
    });

    test("コンソール初期管理者発行 → Webログイン → 企業登録・編集 → ベンダー社員発行 → 社員ログインと企業登録ができる", async ({
      page,
    }) => {
      const cliOutput = runBootstrapCli({
        email: adminEmail,
        name: "初期システム管理者",
        password: adminPassword,
      });
      expect(cliOutput).toContain("初期ベンダー管理アカウントを発行しました");

      // 2回目のコンソール発行は拒否される。
      expect(() =>
        runBootstrapCli({
          email: "second-admin@vendor.example.com",
          name: "2人目管理者",
          password: adminPassword,
        }),
      ).toThrow();

      // 1. Webで初期管理者ログイン → 法人管理画面（/vendor/corporations）へ遷移する。
      await page.setViewportSize(desktopViewports[0]);
      await page.goto("/vendor/login");
      for (const viewport of desktopViewports) {
        await page.setViewportSize(viewport);
        await expectSideBySide(
          page.getByRole("heading", { name: "システムベンダーログイン" }),
          page.getByLabel(/メールアドレス/),
        );
      }

      await page.getByLabel(/メールアドレス/).fill(adminEmail);
      await page.locator('input[name="password"]').fill(adminPassword);
      await page.getByRole("button", { name: "ログイン" }).click();

      await page.waitForURL("**/vendor/corporations");
      const corporationsHeading = page.getByRole("heading", {
        name: "登録済み企業一覧（0件）",
      });
      await expect(
        page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
      ).toBeVisible();
      await expect(corporationsHeading).toBeVisible();
      await expect(page.getByRole("navigation", { name: "ベンダーコンソール" })).toBeVisible();
      await expect(page.getByRole("link", { name: "店舗管理" })).toHaveCount(0);
      await expect(page.getByText(`初期システム管理者（${adminEmail}）`)).toBeVisible();

      // リロードしても Cookie 認証状態が維持される。
      await page.reload();
      await expect(corporationsHeading).toBeVisible();

      // 2. 法人一覧から登録画面（/vendor/corporations/new）へ遷移して新しい薬局法人を登録し、編集画面で更新する。
      await page.getByRole("link", { name: "新規企業を登録" }).click();
      await page.waitForURL("**/vendor/corporations/new");
      await page.locator('input[name="corporation_key"]').fill("SAKR01");
      await page.locator('input[name="name"]').fill("株式会社さくら薬局");
      await page.locator('input[name="representative_name"]').fill("佐藤 一郎");
      await page.locator('input[name="corporate_number"]').fill("1234567890123");
      await page.locator('input[name="address"]').fill("東京都新宿区1-2-3");
      await page.getByRole("button", { name: "企業（法人・個人）を登録" }).click();

      await page.waitForURL("**/vendor/corporations?notice=created");
      await expect(page.getByText("企業（テナント）を登録しました")).toBeVisible();
      await expect(page.getByText("株式会社さくら薬局").first()).toBeVisible();

      await page.getByRole("link", { name: "編集・管理" }).click();
      await page.waitForURL("**/vendor/corporations/*/edit");
      await page.getByRole("tab", { name: "利用状態・解散/合併" }).click();
      await page.getByRole("button", { name: "利用開始" }).click();
      await expect(
        page.getByRole("dialog", { name: "システム利用を開始しますか？" }),
      ).toBeVisible();
      await page.getByRole("button", { name: "利用を開始する" }).click();
      await expect(page.getByText("利用: 利用中").first()).toBeVisible();
      await page.getByRole("tab", { name: "基本情報" }).click();
      await page.locator('input[name="address"]').fill("東京都渋谷区4-5-6");
      await page.getByRole("button", { name: "基本情報を保存" }).click();

      await page.waitForURL("**/vendor/corporations?notice=updated");
      await expect(page.getByText("企業の基本情報を更新しました")).toBeVisible();
      await expect(page.getByText("東京都渋谷区4-5-6")).toBeVisible();

      // 3. ベンダーコンソールのナビゲーションからベンダー社員管理へ移動し、一般社員を発行する。
      await page.getByRole("link", { name: "ベンダー社員管理" }).click();
      await page.waitForURL("**/vendor/users");
      await expect(page.getByRole("heading", { name: "ベンダーアカウント管理" })).toBeVisible();

      for (const viewport of desktopViewports) {
        await page.setViewportSize(viewport);
        await expectSideBySide(
          page.getByRole("heading", { name: "ベンダー社員アカウントの発行" }),
          page.getByRole("heading", { name: "登録済みベンダーアカウント一覧" }),
        );
        await consoleFrames(page, /ベンダー社員アカウントの発行/, /登録済みベンダー/);
      }

      await page.locator('input[name="display_name"]').fill(staffName);
      await page.locator('input[name="email"]').fill(staffEmail);
      await page.getByRole("button", { name: "安全なパスワードを自動生成" }).click();

      const generatedPassword = await page.locator('input[name="password"]').inputValue();
      expect(generatedPassword.length).toBeGreaterThanOrEqual(13);

      await page.getByRole("button", { name: "ベンダー社員アカウントを発行" }).click();
      await expect(page.getByText("ベンダー社員アカウントを発行しました")).toBeVisible();
      await expect(
        page
          .getByRole("region", { name: "登録済みベンダーアカウント一覧" })
          .getByText(staffEmail, { exact: true }),
      ).toBeVisible();
      await expect(
        page.getByRole("region", { name: "ベンダー社員アカウントの発行" }).locator("code"),
      ).toHaveText(generatedPassword);

      // 4. ログアウトし、未認証で /vendor/corporations や /vendor/users にアクセスできないことを確認。
      await page.getByRole("link", { name: "法人管理", exact: true }).click();
      await page.getByRole("button", { name: "ログアウト" }).click();
      await page.waitForURL("**/vendor/login");

      await page.goto("/vendor/corporations");
      await page.waitForURL("**/vendor/login");

      // 5. Webで発行したベンダー社員アカウント（vendor_member）でログインし、初回パスワード変更後に企業登録ができることを確認。
      await page.getByLabel(/メールアドレス/).fill(staffEmail);
      await page.locator('input[name="password"]').fill(generatedPassword);
      await page.getByRole("button", { name: "ログイン" }).click();

      await page.waitForURL("**/change-password**");
      await expect(page.getByRole("heading", { name: "初回パスワードの変更" })).toBeVisible();
      await page.locator('input[name="current_password"]').fill(generatedPassword);
      await page.locator('input[name="new_password"]').fill(`${generatedPassword}New1`);
      await page.locator('input[name="confirm_password"]').fill(`${generatedPassword}New1`);
      await page.getByRole("button", { name: "パスワードを変更して続行" }).click();

      await page.waitForURL("**/vendor/corporations");
      await expect(
        page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
      ).toBeVisible();
      await expect(page.getByText(`${staffName}（${staffEmail}）`)).toBeVisible();
      await expect(page.getByText("株式会社さくら薬局").first()).toBeVisible();

      await page.getByRole("link", { name: "新規企業を登録" }).click();
      await page.waitForURL("**/vendor/corporations/new");
      await page.locator('input[name="corporation_key"]').fill("AOZR01");
      await page.locator('input[name="name"]').fill("株式会社あおぞら薬局");
      await page.locator('input[name="representative_name"]').fill("鈴木 花子");
      await page.locator('input[name="corporate_number"]').fill("9876543210123");
      await page.getByRole("button", { name: "企業（法人・個人）を登録" }).click();
      await page.waitForURL("**/vendor/corporations?notice=created");
      await expect(page.getByText("株式会社あおぞら薬局").first()).toBeVisible();

      // 一般社員が /vendor/users へ移動すると社員発行フォームは非表示で案内が表示される。
      await page.getByRole("link", { name: "ベンダー社員管理" }).click();
      await page.waitForURL("**/vendor/users");
      await expect(page.getByText("一般社員アカウントでログインしています")).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "ベンダー社員アカウントの発行" }),
      ).not.toBeVisible();
    });

    test("狭い幅とダークテーマでログイン・法人管理・アカウント管理が横にはみ出さない", async ({
      page,
    }) => {
      await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
      await page.setViewportSize({ width: 360, height: 800 });

      await page.goto("/vendor/login");
      await expect(page.getByRole("heading", { name: "システムベンダーログイン" })).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
      ).toBe(true);

      const emailField = page.getByLabel(/メールアドレス/);
      const loginHeading = page.getByRole("heading", { name: "システムベンダーログイン" });
      await expectStacked(loginHeading, emailField);
      await emailField.focus();
      await emailField.fill(adminEmail);
      const passwordField = page.locator('input[name="password"]');
      await page.keyboard.press("Tab");
      await expect(passwordField).toBeFocused();
      await passwordField.fill(adminPassword);
      await passwordField.press("Enter");

      await page.waitForURL("**/vendor/corporations");
      await expect(
        page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
      ).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
      ).toBe(true);

      await page.getByRole("link", { name: "ベンダー社員管理" }).click();
      const createHeading = page.getByRole("heading", { name: "ベンダー社員アカウントの発行" });
      const listHeading = page.getByRole("heading", { name: "登録済みベンダーアカウント一覧" });
      await expectStacked(createHeading, listHeading);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
      ).toBe(true);
    });

    test("店舗を登録・検索し、営業状態、開設者、所在地、屋号の変更を再読み込みして確認する", async ({
      page,
    }) => {
      test.setTimeout(60_000);
      await page.goto("/vendor/login");
      await page.getByLabel(/メールアドレス/).fill(adminEmail);
      await page.locator('input[name="password"]').fill(adminPassword);
      await page.getByRole("button", { name: "ログイン" }).click();
      await page.waitForURL("**/vendor/corporations");

      const registerOperator = async (name: string) => {
        const response = await page.request.post("/api/corporations", {
          headers: { "X-Requested-With": "XMLHttpRequest" },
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
      const firstOperatorId = await registerOperator("店舗の開設者A");
      const secondOperatorId = await registerOperator("店舗の開設者B");
      const secondBrand = await page.request.post(
        `/api/corporations/${secondOperatorId}/store-brands`,
        { headers: { "X-Requested-With": "XMLHttpRequest" }, data: { name: "ひかり中央" } },
      );
      expect(secondBrand.status()).toBe(201);
      const unrelatedBrand = await page.request.post(
        `/api/corporations/${secondOperatorId}/store-brands`,
        { headers: { "X-Requested-With": "XMLHttpRequest" }, data: { name: "みどり薬局" } },
      );
      expect(unrelatedBrand.status()).toBe(201);
      const unrelatedStore = await page.request.post("/api/stores", {
        headers: { "X-Requested-With": "XMLHttpRequest" },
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
      await expect(page.getByText("所属法人　店舗の開設者A")).toBeVisible();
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
      await expect(operator.getByText(/現在:.*店舗の開設者A/)).toBeVisible();
      await operator.getByRole("combobox", { name: "変更先の法人" }).click();
      await page.getByRole("option", { name: /店舗の開設者B/ }).click();
      await operator.getByText("日付を指定（省略時は当日）").click();
      await operator.getByLabel("所属法人の切替日").fill("2025-03-01");
      await operator.getByRole("button", { name: "所属法人を切り替え" }).click();
      await expect(operator.getByText(/現在:.*店舗の開設者B/)).toBeVisible();
      await expect(operator.getByLabel("所属法人の切替日")).toBeHidden();

      const oldLocation = await page.request.post(`/api/stores/${storeId}/locations`, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        data: { address: "東京都千代田区1-1", valid_from: "2025-02-01" },
      });
      expect(oldLocation.status()).toBe(201);
      await page.reload();
      await page.getByRole("tab", { name: "所在地" }).click();
      const location = page.getByRole("form", { name: "所在地" });
      await expect(location.getByText(/現在:.*千代田区1-1/)).toBeVisible();
      await expect(location.locator('input[type="date"]')).toHaveCount(0);
      await location.getByRole("textbox", { name: "住所" }).fill("東京都中央区2-2");
      await location.getByRole("button", { name: "移転を登録" }).click();
      await expect(location.getByText(/現在:.*中央区2-2/)).toBeVisible();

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
          valid_from: new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(
            new Date(),
          ),
        }),
      );
      expect(await brandAtSwitch.json()).toMatchObject([
        { brand_name: "ひかり中央", valid_from: "2025-04-01" },
      ]);

      await page.reload();
      await page.getByRole("tab", { name: "所属法人" }).click();
      await expect(operator.getByText(/現在:.*店舗の開設者B/)).toBeVisible();
      await page.getByRole("tab", { name: "所在地" }).click();
      await expect(location.getByText(/現在:.*中央区2-2/)).toBeVisible();
      await page.getByRole("tab", { name: "店舗設定" }).click();
      await expect(brand.getByText(/現在:.*ひかり中央/)).toBeVisible();
      await page.getByRole("link", { name: "所属法人の管理に戻る" }).click();
      await page.waitForURL(`**/vendor/corporations/${secondOperatorId}/edit`);
      await page.getByRole("tab", { name: "店舗管理" }).click();
      const secondOperatorStores = page.getByRole("tabpanel", { name: "店舗管理" });
      await expect(
        secondOperatorStores.getByRole("rowheader", { name: "みどり薬局" }),
      ).toBeVisible();
      await secondOperatorStores.getByRole("searchbox", { name: "店舗名で検索" }).fill("中央店");
      const filtered = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/stores" &&
          new URL(response.url()).searchParams.get("q") === "中央店" &&
          response.request().method() === "GET",
      );
      await secondOperatorStores.getByRole("button", { name: "検索" }).click();
      expect((await filtered).status()).toBe(200);
      const row = secondOperatorStores.getByRole("row").filter({ hasText: "ひかり薬局中央店" });
      await expect(row).toContainText("休止中");
      await expect(row).toContainText("参照のみ");
      await expect(secondOperatorStores.getByRole("rowheader", { name: "みどり薬局" })).toHaveCount(
        0,
      );

      await page.goto(`/vendor/corporations/${firstOperatorId}/edit`);
      await page.getByRole("link", { name: "新規店舗登録" }).click();
      await expect(page.getByLabel("登録日", { exact: true })).toBeHidden();
      await page.getByRole("combobox", { name: "屋号", exact: true }).click();
      await page.getByRole("option", { name: "ひかり本店" }).click();
      await page.getByRole("textbox", { name: "店舗名" }).fill("当日登録の薬局");
      const created = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/stores" &&
          response.request().method() === "POST",
      );
      await page.getByRole("button", { name: "店舗を登録" }).click();
      const response = await created;
      expect(response.status()).toBe(201);
      expect(response.request().postDataJSON()).not.toHaveProperty("effective_from");
      expect(await response.json()).toMatchObject({ corporation_id: firstOperatorId });
      await expect(page.getByRole("heading", { name: "当日登録の薬局" })).toBeVisible();
      await page.getByRole("tab", { name: "所在地" }).click();
      const newLocation = page.getByRole("form", { name: "所在地" });
      await expect(newLocation.locator('input[type="date"]')).toHaveCount(0);
      await newLocation.getByRole("textbox", { name: "住所" }).fill("東京都台東区3-1");
      const locationSaved = page.waitForResponse(
        (item) =>
          new URL(item.url()).pathname.endsWith("/history/updates") &&
          item.request().method() === "POST",
      );
      await newLocation.getByRole("button", { name: "所在地を登録" }).click();
      expect(await (await locationSaved).json()).toMatchObject({
        address: "東京都台東区3-1",
        valid_from: new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(new Date()),
      });
      await expect(newLocation.getByText(/現在:.*台東区3-1/)).toBeVisible();
    });

    test("店舗の詳細設定を保存し、証明書確認後の基準日スナップショットを表示する", async ({
      page,
    }) => {
      test.setTimeout(60_000);
      await page.goto("/vendor/login");
      await page.getByLabel(/メールアドレス/).fill(adminEmail);
      await page.locator('input[name="password"]').fill(adminPassword);
      await page.getByRole("button", { name: "ログイン" }).click();
      await page.waitForURL("**/vendor/corporations");
      const headers = { "X-Requested-With": "XMLHttpRequest" };
      const operator = await page.request.post("/api/corporations", {
        headers,
        data: {
          category: "individual",
          name: "詳細設定の開設者",
          representative_name: "薬局花子",
          valid_from: "2025-01-01",
        },
      });
      expect(operator.status()).toBe(201);
      const operatorId = (await operator.json()).id as string;
      const brand = await page.request.post(`/api/corporations/${operatorId}/store-brands`, {
        headers,
        data: { name: "詳細設定薬局" },
      });
      expect(brand.status()).toBe(201);
      const brandId = (await brand.json()).id as string;
      const store = await page.request.post("/api/stores", {
        headers,
        data: {
          name: "詳細設定薬局",
          corporation_id: operatorId,
          brand_id: brandId,
          business_status: "open",
          effective_from: "2025-01-01",
        },
      });
      expect(store.status()).toBe(201);
      const storeId = (await store.json()).id as string;
      const donor = await page.request.post("/api/stores", {
        headers,
        data: {
          name: "承継元店舗",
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
          headers,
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
        await expect(
          page.getByText(/有効かつ確認済みの麻薬小売業免許を確認できません/),
        ).toBeVisible();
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
          designationForm.getByText(/指定を受けた開設者.*詳細設定の開設者/),
        ).toBeVisible();
        await expect(
          designationForm.getByRole("combobox", { name: "指定を受けた開設者" }),
        ).toHaveCount(0);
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
        await page.getByRole("option", { name: "承継元店舗" }).click();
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
        await page.getByRole("option", { name: "詳細設定薬局", exact: true }).click();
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
        await basicName.getByRole("textbox", { name: "店舗名" }).fill("詳細設定薬局（名称変更）");
        await basicName.getByRole("button", { name: "店舗設定を保存" }).click();
        await expect(page.getByRole("button", { name: "再試行" })).toBeVisible();
        await page.getByRole("tab", { name: "基本情報" }).click();
        await expect(page.getByLabel("電話番号")).toHaveValue("03-7777-8888");
        await page.getByRole("button", { name: "再試行" }).click();
        await expect(page.getByRole("heading", { name: "詳細設定薬局（名称変更）" })).toBeVisible();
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
        await expect(
          page.getByRole("tabpanel", { name: "時点照会" }).getByRole("alert"),
        ).toBeVisible();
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
        await expect(snapshot).toContainText("詳細設定の開設者");
        await expect(snapshot).toContainText("09:00–17:00");
        await expect(snapshot).toContainText("10:00–12:00");
        await expect(snapshot).toContainText("許可-詳細02");
        await expect(snapshot).toContainText("0140123456");
      });
    });
    test("法人管理者がスタッフを登録・編集・利用停止できる", async ({ page }) => {
      execFileSync(
        pythonPath,
        [
          "-B",
          "-c",
          [
            "from app.infrastructure.config import load_settings",
            "from tests.integration.test_staff_api import seed_staff_admins",
            "seed_staff_admins(load_settings().effective_database_target)",
          ].join("\n"),
        ],
        { cwd: backendDir, env: buildBackendEnv(), encoding: "utf8" },
      );
      // ベンダーセッションでは /tenant/staff にアクセスできず /login へリダイレクトされる。
      await page.goto("/vendor/login");
      await page.getByLabel(/メールアドレス/).fill(adminEmail);
      await page.locator('input[name="password"]').fill(adminPassword);
      await page.getByRole("button", { name: "ログイン" }).click();
      await page.waitForURL("**/vendor/corporations");
      await page.goto("/tenant/staff");
      await page.waitForURL("**/login?next=%2Ftenant%2Fstaff");

      // 誤ったパスワード時の案内文がメール固定でなくユーザーIDにも整合していること。
      const login = page.getByRole("form", { name: "法人ログイン" });
      await login.getByRole("textbox", { name: /法人Key/ }).fill("CORPA1");
      await login.getByLabel("ユーザーID").fill("admin");
      await login.locator('input[name="password"]').fill("WrongPassword123!");
      await login.getByRole("button", { name: "ログイン" }).click();
      await expect(
        page.getByRole("region", { name: "法人ユーザーログイン" }).getByRole("alert"),
      ).toContainText("ユーザーID");

      await login.locator('input[name="password"]').fill("TenantExample123!");
      await login.getByRole("button", { name: "ログイン" }).click();
      await page.waitForURL("**/tenant/staff");

      // 法人セッションのままベンダー保護画面・APIへアクセスしても拒否される。
      expect((await page.request.get("/api/corporations")).status()).toBe(403);
      await page.goto("/vendor/corporations");
      await page.waitForURL("**/vendor/login");
      await page.goto("/tenant/staff");

      const form = page.getByRole("form", { name: "スタッフ登録" });
      await form.getByLabel("名字").fill("佐藤");
      await form.getByLabel("名前").fill("花子");
      await form.getByLabel("ユーザーID").fill("new-staff-01");
      await form.getByLabel("初期パスワード").fill("TenantExample123!");
      await form.getByRole("button", { name: "スタッフを登録" }).click();

      const row = page.getByText("佐藤 花子（利用中）", { exact: true });
      await expect(row).toBeVisible();
      await row.click();
      const profile = page.getByRole("form", { name: "佐藤 花子の基本情報" });
      await expect(profile.getByLabel("連絡先（任意）")).toHaveValue("");
      await profile.getByLabel("名前").fill("太郎");
      await profile.getByRole("button", { name: "基本情報を保存" }).click();
      await expect(page.getByText("佐藤 太郎（利用中）", { exact: true })).toBeVisible();
      await page
        .getByRole("form", { name: "佐藤 太郎の基本情報" })
        .getByRole("button", { name: "利用停止" })
        .click();
      await expect(page.getByText("佐藤 太郎（利用停止）", { exact: true })).toBeVisible();
    });

    test("権限を付与されたスタッフの営業時間が保存され、変更者が履歴に残る", async ({ page }) => {
      const headers = { "X-Requested-With": "XMLHttpRequest" };
      const request = page.request;
      const login = async (data: Record<string, string>) => {
        const response = await request.post("/api/auth/login", { headers, data });
        expect(response.status()).toBe(200);
      };

      await login({ scope_type: "vendor", email: adminEmail, password: adminPassword });
      const tenantId = "corp-a";
      const brand = await request.post(`/api/corporations/${tenantId}/store-brands`, {
        headers,
        data: { name: "営業時間薬局" },
      });
      expect(brand.status()).toBe(201);
      const store = await request.post("/api/stores", {
        headers,
        data: {
          name: "本店",
          corporation_id: tenantId,
          brand_id: (await brand.json()).id,
          business_status: "open",
        },
      });
      expect(store.status()).toBe(201);
      const { id: storeId } = await store.json();
      const tenantLogin = {
        scope_type: "tenant",
        tenant_id: tenantId,
        password: "TenantExample123!",
      };
      await login({ ...tenantLogin, login_id: "admin" });
      const staff = await request.post("/api/tenant/staff", {
        headers,
        data: {
          family_name: "山田",
          given_name: "花子",
          login_id: "schedule-staff",
          password: tenantLogin.password,
        },
      });
      expect(staff.status()).toBe(201);
      const staffInfo = await staff.json();
      const grant = await request.put(
        `/api/tenant/staff/${staffInfo.id}/store-schedule-access/${storeId}`,
        { headers },
      );
      expect(grant.status()).toBe(204);

      await login({ ...tenantLogin, login_id: "schedule-staff" });
      const changedPw = await request.post("/api/auth/change-password", {
        headers,
        data: {
          current_password: tenantLogin.password,
          new_password: `${tenantLogin.password}Changed1`,
        },
      });
      expect(changedPw.status()).toBe(200);
      const schedule = `/api/tenant/stores/${storeId}/schedule`;
      const weekly = [{ weekday: 1, intervals: [{ start: "09:00", end: "18:00" }] }];
      const saved = await request.post(schedule, { headers, data: { data: { weekly } } });
      expect(saved.status()).toBe(201);
      expect((await saved.json()).recorded_by).toBe(staffInfo.user_id);
      const persisted = await request.get(schedule);
      expect(persisted.status()).toBe(200);
      expect((await persisted.json()).weekly).toEqual(weekly);

      await login({ scope_type: "vendor", email: adminEmail, password: adminPassword });
      const history = await request.get(`/api/stores/${storeId}/operations`);
      expect(history.status()).toBe(200);
      expect((await history.json()).schedule.revision.recorded_by).toBe(staffInfo.user_id);
    });

    test("法人管理者が職種・既定権限を追加し、初期選択表示の確認後にスタッフの個人権限を保存できる", async ({
      page,
    }) => {
      const headers = { "X-Requested-With": "XMLHttpRequest" };
      await page.request.post("/api/auth/login", {
        headers,
        data: { scope_type: "vendor", email: adminEmail, password: adminPassword },
      });
      const brand = await page.request.post("/api/corporations/corp-a/store-brands", {
        headers,
        data: { name: "権限検証薬局" },
      });
      expect(brand.status()).toBe(201);
      const store = await page.request.post("/api/stores", {
        headers,
        data: {
          name: "検証店舗A",
          corporation_id: "corp-a",
          brand_id: (await brand.json()).id,
          business_status: "open",
        },
      });
      expect(store.status()).toBe(201);

      await page.goto("/login");
      const login = page.getByRole("form", { name: "法人ログイン" });
      await login.getByRole("textbox", { name: /法人Key/ }).fill("CORPA1");
      await login.getByLabel("ユーザーID").fill("admin");
      await login.locator('input[name="password"]').fill("TenantExample123!");
      await login.getByRole("button", { name: "ログイン" }).click();
      await page.waitForURL("**/tenant");
      await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
      await page.getByRole("link", { name: "スタッフ・権限管理を開く" }).click();
      await page.waitForURL("**/tenant/staff");

      // 初期職種（薬剤師・事務・栄養士・調剤アシスタント）が表示されていることを確認し、新規職種「登録販売者」を追加する。
      await expect(page.getByText(/薬剤師（既定:.*薬歴閲覧/)).toBeVisible();
      await expect(page.getByText(/事務（既定:.*薬歴閲覧/)).toBeVisible();
      await expect(page.getByText(/栄養士（既定:.*薬歴閲覧/)).toBeVisible();
      await expect(page.getByText(/調剤アシスタント（既定:.*薬歴閲覧/)).toBeVisible();

      const jobTitleForm = page.getByRole("form", { name: "職種追加" });
      await jobTitleForm.getByLabel(/新規職種名/).fill("登録販売者");
      await jobTitleForm.getByRole("checkbox", { name: "個人設定変更" }).check();
      await jobTitleForm.getByRole("button", { name: "職種を追加" }).click();
      await expect(jobTitleForm.getByText("職種「登録販売者」を追加しました。")).toBeVisible();

      // スタッフ登録フォームで「登録販売者」を選ぶと既定権限が初期選択表示され、店舗選択後に保存できる。
      const staffForm = page.getByRole("form", { name: "スタッフ登録" });
      await staffForm.getByLabel(/名字/).fill("高橋");
      await staffForm.getByLabel(/名前/).fill("美咲");
      await staffForm.getByLabel(/ユーザーID/).fill("dietitian-e2e");
      await staffForm.getByLabel(/初期パスワード/).fill("TenantExample123!");
      await staffForm.getByRole("combobox", { name: "職種" }).click();
      await page.getByRole("option", { name: "登録販売者" }).click();
      await expect(staffForm.getByRole("checkbox", { name: "薬歴閲覧" })).toBeChecked();
      await expect(staffForm.getByRole("checkbox", { name: "個人設定変更" })).toBeChecked();
      await staffForm.getByRole("checkbox", { name: "検証店舗A" }).check();
      await staffForm.getByRole("button", { name: "スタッフを登録" }).click();

      await expect(staffForm.getByText("スタッフを登録しました。")).toBeVisible();
      await expect(page.getByText(/高橋 美咲（店舗一般利用者・登録販売者）/)).toBeVisible();
      await expect(page.getByRole("heading", { name: "権限変更監査記録" })).toBeVisible();
    });

    test("TC-02: 利用可能店舗 0件・1件・2件のロール別ログイン直後遷移と店舗一覧戻り", async ({
      page,
    }) => {
      const headers = { "X-Requested-With": "XMLHttpRequest" };
      const password = "TenantExample123!";

      const loginAsTenant = async (corporationKey: string, loginId: string) => {
        await page.goto("/login");
        const login = page.getByRole("form", { name: "法人ログイン" });
        await login.getByRole("textbox", { name: /法人Key/ }).fill(corporationKey);
        await login.getByLabel("ユーザーID").fill(loginId);
        await login.locator('input[name="password"]').fill(password);
        await login.getByRole("button", { name: "ログイン" }).click();
      };

      // 1. 店舗0件の法人（corp-b）: 法人管理者は管理メニュー付き空状態画面
      await loginAsTenant("CORPB1", "admin");
      await page.waitForURL("**/tenant");
      await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
      await expect(page.getByText("利用可能な店舗はありません。")).toBeVisible();
      await expect(page.getByRole("link", { name: "スタッフ・権限管理を開く" })).toBeVisible();
      await page.getByRole("button", { name: "ログアウト" }).click();
      await page.waitForURL("**/login");

      // 2. 法人Aに2店舗登録し、0件・1件・2件のスタッフを用意
      await page.request.post("/api/auth/login", {
        headers,
        data: { scope_type: "vendor", email: adminEmail, password: adminPassword },
      });
      const brand = await page.request.post("/api/corporations/corp-a/store-brands", {
        headers,
        data: { name: "遷移検証薬局" },
      });
      expect(brand.status()).toBe(201);
      const brandId = (await brand.json()).id;
      const store1Res = await page.request.post("/api/stores", {
        headers,
        data: {
          name: "遷移店舗1",
          corporation_id: "corp-a",
          brand_id: brandId,
          business_status: "open",
        },
      });
      const store2Res = await page.request.post("/api/stores", {
        headers,
        data: {
          name: "遷移店舗2",
          corporation_id: "corp-a",
          brand_id: brandId,
          business_status: "open",
        },
      });
      expect(store1Res.status()).toBe(201);
      expect(store2Res.status()).toBe(201);
      const store1Id = (await store1Res.json()).id;
      const store2Id = (await store2Res.json()).id;

      await page.request.post("/api/auth/login", {
        headers,
        data: { scope_type: "tenant", tenant_id: "corp-a", login_id: "admin", password },
      });
      const zeroUser = await (
        await page.request.post("/api/tenant/staff", {
          headers,
          data: { family_name: "零", given_name: "太郎", login_id: "route-zero", password },
        })
      ).json();
      expect(zeroUser.user_id).toBeTruthy();

      const oneStoreAdmin = await (
        await page.request.post("/api/tenant/staff", {
          headers,
          data: { family_name: "単一", given_name: "管理者", login_id: "route-one-sa", password },
        })
      ).json();
      expect(
        (
          await page.request.put(
            `/api/tenant/access/accounts/${oneStoreAdmin.user_id}/store-admins/${store1Id}`,
            { headers },
          )
        ).status(),
      ).toBe(200);

      const twoStoreUser = await (
        await page.request.post("/api/tenant/staff", {
          headers,
          data: { family_name: "複数", given_name: "利用者", login_id: "route-two-su", password },
        })
      ).json();
      for (const sid of [store1Id, store2Id]) {
        expect(
          (
            await page.request.post(
              `/api/tenant/access/accounts/${twoStoreUser.user_id}/permissions/grant`,
              {
                headers,
                data: {
                  operation: "medication_history_read",
                  target_scope: "store",
                  store_id: sid,
                },
              },
            )
          ).status(),
        ).toBe(200);
      }

      const completeForcePasswordChange = async () => {
        await page.waitForURL("**/change-password**");
        await page.locator('input[name="current_password"]').fill(password);
        await page.locator('input[name="new_password"]').fill(`${password}Changed1`);
        await page.locator('input[name="confirm_password"]').fill(`${password}Changed1`);
        await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
      };

      // 3. 店舗0件の一般利用者: 初回PW変更後に案内＋ログアウト画面
      await page.request.post("/api/auth/logout", { headers });
      await loginAsTenant("CORPA1", "route-zero");
      await completeForcePasswordChange();
      await page.waitForURL("**/tenant");
      await expect(
        page.getByText("利用可能な店舗がありません（管理者に権限設定を依頼してください）"),
      ).toBeVisible();
      await page.getByRole("button", { name: "ログアウト" }).first().click();
      await page.waitForURL("**/login");

      // 4. 店舗1件の店舗管理者: 初回PW変更後に対象店舗へ自動遷移し、「店舗一覧へ」で一覧へ戻れる
      await loginAsTenant("CORPA1", "route-one-sa");
      await completeForcePasswordChange();
      await page.waitForURL(`**/tenant/stores/${store1Id}`);
      await expect(page.getByRole("heading", { name: "遷移店舗1" })).toBeVisible();
      await page.getByRole("link", { name: "店舗一覧へ" }).click();
      await page.waitForURL("**/tenant/stores");
      await expect(page.getByText("遷移店舗1")).toBeVisible();
      await page.getByRole("button", { name: "ログアウト" }).click();
      await page.waitForURL("**/login");

      // 5. 店舗2件の一般利用者: 初回PW変更後に店舗選択一覧を表示し、各店舗へ移動可能
      await loginAsTenant("CORPA1", "route-two-su");
      await completeForcePasswordChange();
      await page.waitForURL("**/tenant");
      await expect(page.getByText("遷移店舗1")).toBeVisible();
      await expect(page.getByText("遷移店舗2")).toBeVisible();
    });
  });

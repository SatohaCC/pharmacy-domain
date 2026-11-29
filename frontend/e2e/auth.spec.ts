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
        "    store_tables = ('insurance_designation_revisions', 'facility_license_revisions',",
        "                    'store_operation_revisions', 'store_brand_assignment_revisions',",
        "                    'store_brand_assignments', 'store_location_revisions', 'store_locations',",
        "                    'store_events', 'stores')",
        "    auth_tables = ('auth_refresh_sessions', 'auth_role_assignments', 'auth_users')",
        "    corp_tables = ('corporate_relation_revisions', 'corporate_relations',",
        "                   'corporation_history', 'corporations')",
        "    for tbl in (*store_tables, *auth_tables, *corp_tables):",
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
      await page.goto("/login");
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
      await expect(
        page.getByRole("heading", { name: "導入企業（法人・個人開設者）管理" }),
      ).toBeVisible();
      await expect(page.getByText(`初期システム管理者（${adminEmail}）`)).toBeVisible();

      // リロードしても Cookie 認証状態が維持される。
      await page.reload();
      await expect(page.getByText(`初期システム管理者（${adminEmail}）`)).toBeVisible();

      // 2. 法人一覧から登録画面（/vendor/corporations/new）へ遷移して新しい薬局法人を登録し、編集画面で更新する。
      await page.getByRole("link", { name: "新規企業を登録" }).click();
      await page.waitForURL("**/vendor/corporations/new");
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

      // 3. 上部ナビゲーションからベンダー社員管理（/vendor/users）へ移動し、一般社員を発行する。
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
      await page.getByRole("button", { name: "ログアウト" }).click();
      await page.waitForURL("**/login");

      await page.goto("/vendor/corporations");
      await page.waitForURL("**/login");

      // 5. Webで発行したベンダー社員アカウント（vendor_member）でログインし、企業登録ができることを確認。
      await page.getByLabel(/メールアドレス/).fill(staffEmail);
      await page.locator('input[name="password"]').fill(generatedPassword);
      await page.getByRole("button", { name: "ログイン" }).click();

      await page.waitForURL("**/vendor/corporations");
      await expect(page.getByText(`${staffName}（${staffEmail}）`)).toBeVisible();
      await expect(page.getByText("株式会社さくら薬局").first()).toBeVisible();

      await page.getByRole("link", { name: "新規企業を登録" }).click();
      await page.waitForURL("**/vendor/corporations/new");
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

      await page.goto("/login");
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
      await page.goto("/login");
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
      await registerOperator("店舗の開設者A");
      const secondOperatorId = await registerOperator("店舗の開設者B");
      const unrelatedStore = await page.request.post("/api/stores", {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        data: { name: "みどり薬局", corporation_id: secondOperatorId },
      });
      expect(unrelatedStore.status()).toBe(201);
      await page.getByRole("link", { name: "店舗管理" }).click();
      await page.getByRole("link", { name: "新規店舗登録" }).click();
      await page.getByRole("textbox", { name: "店舗名" }).fill("ひかり薬局本店");
      await page.getByRole("combobox", { name: "開設者", exact: true }).click();
      await page.getByRole("option", { name: /店舗の開設者A/ }).click();
      await page.getByRole("combobox", { name: "初期の営業状態" }).click();
      await page.getByRole("option", { name: "営業中", exact: true }).click();
      await page.getByLabel("登録の効力開始日").fill("2025-02-01");
      await page.getByRole("button", { name: "店舗を登録" }).click();
      await page.waitForURL("**/vendor/stores/*/edit");
      await expect(page.getByRole("heading", { name: "ひかり薬局本店" })).toBeVisible();

      const editName = page.getByRole("form", { name: "店舗名" });
      await editName.getByRole("textbox", { name: "店舗名" }).fill("ひかり薬局中央店");
      await editName.getByRole("button", { name: "店舗名を保存" }).click();
      await expect(page.getByRole("heading", { name: "ひかり薬局中央店" })).toBeVisible();

      const status = page.getByRole("form", { name: "営業状態" });
      await status.getByRole("combobox").click();
      await expect(page.getByRole("option", { name: "開設準備" })).toHaveCount(0);
      await page.getByRole("option", { name: "休止中" }).click();
      await status.getByRole("button", { name: "営業状態を変更" }).click();
      await expect(status.getByText(/現在:.*休止中/)).toBeVisible();

      const input = page.getByRole("form", { name: "システム入力状態" });
      await input.getByRole("button", { name: "入力状態を切り替え" }).click();
      await expect(input.getByText(/現在:.*参照のみ/)).toBeVisible();

      const operator = page.getByRole("form", { name: "開設者" });
      await operator.getByRole("combobox").click();
      await page.getByRole("option", { name: /店舗の開設者B/ }).click();
      await operator.getByLabel("開設者の切替日").fill("2025-03-01");
      await operator.getByRole("button", { name: "開設者を切り替え" }).click();
      await expect(operator.getByText(/現在:.*店舗の開設者B/)).toBeVisible();
      await expect(operator.getByLabel("開設者の切替日")).toHaveValue("");

      const location = page.getByRole("form", { name: "所在地" });
      await location.getByRole("textbox", { name: "住所" }).fill("東京都千代田区1-1");
      await location.getByLabel("利用開始日").fill("2025-02-01");
      await location.getByRole("button", { name: "所在地を登録" }).click();
      await expect(location.getByText(/現在:.*千代田区1-1/)).toBeVisible();
      await expect(location.getByLabel("移転日")).toHaveValue("");
      await location.getByRole("textbox", { name: "住所" }).fill("東京都中央区2-2");
      await location.getByLabel("移転日").fill("2025-04-01");
      await location.getByRole("button", { name: "移転を登録" }).click();
      await expect(location.getByText(/現在:.*中央区2-2/)).toBeVisible();

      const brand = page.getByRole("form", { name: "屋号" });
      await brand.getByRole("textbox", { name: "新しい屋号" }).fill("ひかり本店");
      await brand.getByLabel("屋号の適用開始日").fill("2025-02-01");
      await brand.getByRole("button", { name: "屋号を登録" }).click();
      await expect(brand.getByText(/現在:.*ひかり本店/)).toBeVisible();
      await expect(brand.getByLabel("屋号の適用開始日")).toHaveValue("");
      await brand.getByRole("textbox", { name: "新しい屋号" }).fill("ひかり中央");
      await brand.getByLabel("屋号の適用開始日").fill("2025-04-01");
      await brand.getByRole("button", { name: "屋号を変更" }).click();
      await expect(brand.getByText(/現在:.*ひかり中央/)).toBeVisible();

      await page.reload();
      await expect(operator.getByText(/現在:.*店舗の開設者B/)).toBeVisible();
      await expect(location.getByText(/現在:.*中央区2-2/)).toBeVisible();
      await expect(brand.getByText(/現在:.*ひかり中央/)).toBeVisible();
      await page.getByRole("link", { name: "店舗一覧に戻る" }).click();
      await expect(page.getByRole("rowheader", { name: "みどり薬局" })).toBeVisible();
      await page.getByRole("searchbox", { name: "店舗名で検索" }).fill("中央店");
      const filtered = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/stores" &&
          new URL(response.url()).searchParams.get("q") === "中央店" &&
          response.request().method() === "GET",
      );
      await page.getByRole("button", { name: "検索" }).click();
      expect((await filtered).status()).toBe(200);
      const row = page.getByRole("row").filter({ hasText: "ひかり薬局中央店" });
      await expect(row).toContainText("休止中");
      await expect(row).toContainText("参照のみ");
      await expect(page.getByRole("rowheader", { name: "みどり薬局" })).toHaveCount(0);
    });
  });

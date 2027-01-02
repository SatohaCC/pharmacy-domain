import crypto from "node:crypto";
import { expect, type Page, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

declare global {
  interface Window {
    __tenantHeaderEl?: Element | null;
    __tenantHeaderObserver?: MutationObserver;
    __tenantHeaderMutations?: Array<{
      type: string;
      target: string;
      attributeName: string | null;
    }>;
  }
}

async function assertTenantHeaderPreserved(page: Page, expectedActiveLinkName: string) {
  await expect(page.locator("[data-tenant-console] header")).toHaveCount(1);
  await expect(page.locator("header")).toHaveCount(1);
  await expect(page.locator("main#main-content")).toHaveCount(1);

  const check = await page.evaluate(() => {
    const header = document.querySelector("[data-tenant-console] header");
    return {
      sameNode: header !== null && header === window.__tenantHeaderEl,
      mutations: window.__tenantHeaderMutations ?? [],
    };
  });
  expect(check.sameNode).toBe(true);
  expect(check.mutations).toEqual([]);

  const nav = page.getByRole("navigation", { name: "法人・店舗管理メニュー" });
  await expect(nav).toBeVisible();
  const activeLinks = await nav.locator('a[aria-current="page"]').allTextContents();
  expect(activeLinks).toEqual([expectedActiveLinkName]);
}

/**
 * 関連するドメインモデル:
 * - docs/pharmacy/01-organization/tenant-access.md
 */
test("テナント永続シェルでヘッダーが再レンダリングされず、全管理導線・ロール制限・薬歴業務導線が機能する", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 1280, height: 720 });
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin(`tenant-shell-${tag}`);
  const request = page.request;
  const viewerLoginId = `viewer-${tag}`;
  const staffLoginId = `staff-${tag}`;
  const userPassword = `${tenant.password}Changed1`;

  let storeId = "";
  await test.step("店舗・法人一般者・店舗一般者を準備する", async () => {
    const vendorLogin = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    });
    expect(vendorLogin.status(), await vendorLogin.text()).toBe(200);
    const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `シェル検証屋号-${tag}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name: `シェル検証店舗-${tag}`,
        corporation_id: tenant.tenantId,
        brand_id: ((await brand.json()) as { id: string }).id,
        business_status: "open",
        effective_from: "2025-01-01",
      },
    });
    expect(store.status(), await store.text()).toBe(201);
    storeId = ((await store.json()) as { id: string }).id;

    const adminLogin = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: {
        scope_type: "tenant",
        tenant_id: tenant.tenantId,
        login_id: tenant.loginId,
        password: tenant.password,
      },
    });
    expect(adminLogin.status(), await adminLogin.text()).toBe(200);

    const viewerRes = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "閲覧",
        given_name: "太郎",
        login_id: viewerLoginId,
        password: tenant.password,
        admin_role: "corporation_viewer",
      },
    });
    expect(viewerRes.status(), await viewerRes.text()).toBe(201);

    const staffRes = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "店舗",
        given_name: "花子",
        login_id: staffLoginId,
        password: tenant.password,
      },
    });
    expect(staffRes.status(), await staffRes.text()).toBe(201);
    const staffUserId = ((await staffRes.json()) as { user_id: string }).user_id;
    const grantRes = await request.post(
      `/api/tenant/access/accounts/${staffUserId}/permissions/grant`,
      {
        headers: CSRF_HEADERS,
        data: {
          operation: "medication_history_read",
          target_scope: "store",
          store_id: storeId,
        },
      },
    );
    expect(grantRes.status(), await grantRes.text()).toBe(200);

    // 2人の初回パスワード変更を API で済ませる。
    for (const loginId of [viewerLoginId, staffLoginId]) {
      const login = await request.post("/api/auth/login", {
        headers: CSRF_HEADERS,
        data: {
          scope_type: "tenant",
          tenant_id: tenant.tenantId,
          login_id: loginId,
          password: tenant.password,
        },
      });
      expect(login.status(), await login.text()).toBe(200);
      const changed = await request.post("/api/auth/change-password", {
        headers: CSRF_HEADERS,
        data: { current_password: tenant.password, new_password: userPassword },
      });
      expect(changed.status(), await changed.text()).toBe(200);
    }

    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("法人管理者は4項目の共通ヘッダーと14項目の管理メニューで各画面へ遷移できる", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(tenant.loginId);
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant");

    const header = page.locator("[data-tenant-console] header");
    await expect(header).toBeVisible();
    await expect(header.getByRole("link", { name: "トップページ" })).toHaveAttribute(
      "href",
      "/tenant",
    );
    await expect(header.getByRole("link", { name: "患者一覧" })).toHaveCount(0);
    await expect(header.getByText("店舗未選択", { exact: true })).toBeVisible();
    await expect(header.getByRole("link")).toHaveCount(1);
    await expect(page.locator("header")).toHaveCount(1);
    await expect(page.locator("main#main-content")).toHaveCount(1);

    const stickyMetrics = await page.evaluate(() => {
      const headerEl = document.querySelector("[data-tenant-console] header");
      const mainEl = document.querySelector("main#main-content");
      if (!headerEl || !mainEl) return null;
      const position = getComputedStyle(headerEl).position;
      const spacer = document.createElement("div");
      spacer.style.height = "1400px";
      mainEl.appendChild(spacer);
      window.scrollTo({ top: 500, behavior: "instant" });
      const scrollY = window.scrollY;
      const rectTop = headerEl.getBoundingClientRect().top;
      spacer.remove();
      window.scrollTo({ top: 0, behavior: "instant" });
      return { position, scrollY, rectTop };
    });
    expect(stickyMetrics?.position).toBe("sticky");
    expect(stickyMetrics?.scrollY).toBeGreaterThan(0);
    expect(stickyMetrics?.rectTop).toBeGreaterThanOrEqual(0);
    expect(stickyMetrics?.rectTop).toBeLessThanOrEqual(2);

    const nav = page.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    await expect(nav.getByRole("link")).toHaveCount(14);

    await page.evaluate(() => {
      const headerEl = document.querySelector("[data-tenant-console] header");
      window.__tenantHeaderEl = headerEl;
      window.__tenantHeaderMutations = [];
      if (!headerEl) return;
      const observer = new MutationObserver((records) => {
        for (const record of records) {
          window.__tenantHeaderMutations?.push({
            type: record.type,
            target: (record.target as Element).tagName ?? record.target.nodeName,
            attributeName: record.attributeName,
          });
        }
      });
      observer.observe(headerEl, {
        childList: true,
        subtree: true,
        attributes: true,
        characterData: true,
      });
      window.__tenantHeaderObserver = observer;
    });

    for (const [linkName, urlPart, heading] of [
      ["施設基準", "**/tenant/facility-standards", "施設基準管理"],
      ["定期報告", "**/tenant/periodic-reports", "定期行政報告管理"],
      ["薬剤師異動届", "**/tenant/pharmacist-notices", "薬剤師異動届出追跡"],
      ["薬局認定", "**/tenant/pharmacy-recognitions", "薬局認定登録"],
      ["公費指定", "**/tenant/public-program-designations", "公費負担医療などの指定登録"],
      ["同一グループ判定", "**/tenant/group-assessments", "同一グループ判定"],
      ["データ承継", "**/tenant/data-successions", "データ承継"],
      ["法定保存出力", "**/tenant/retention-exports", "法定保存データ出力"],
      ["端末証明書管理", "**/tenant/corporation/terminal-certificates", "端末証明書管理"],
    ] as const) {
      await nav.getByRole("link", { name: linkName, exact: true }).click();
      await page.waitForURL(urlPart);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await assertTenantHeaderPreserved(page, linkName);
    }

    // サイドメニューはヘッダー外で折りたため、画面遷移後も開閉状態を保つ。
    const desktopViewport = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 800 });
    await expect(page.getByRole("button", { name: "サイドメニューを閉じる" })).toBeVisible();
    await page.getByRole("button", { name: "サイドメニューを閉じる" }).click();
    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "サイドメニューを開く" })).toBeVisible();
    await page.getByRole("button", { name: "サイドメニューを開く" }).click();
    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
    if (desktopViewport) await page.setViewportSize(desktopViewport);
    await page.getByRole("button", { name: "サイドメニューを閉じる" }).click();
    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toHaveCount(0);
    await page
      .getByRole("navigation", { name: "パンくずリスト" })
      .getByRole("link", { name: "自法人情報" })
      .click();
    await page.waitForURL("**/tenant/corporation");
    await expect(
      page.getByRole("heading", { level: 1, name: "自法人情報・法人間関係" }),
    ).toBeVisible();
    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "サイドメニューを開く" })).toBeVisible();
    await page.getByRole("button", { name: "サイドメニューを開く" }).click();
    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeVisible();

    await header.getByRole("link", { name: "トップページ" }).click();
    await page.waitForURL("**/tenant");
    await page.getByRole("banner").getByRole("button", { expanded: false }).click();
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await page.waitForURL("**/login");
  });

  await test.step("法人一般者は10項目のみ表示され、専用4画面への直アクセスは権限不足アラートになる", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(viewerLoginId);
    await login.locator('input[name="password"]').fill(userPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant");

    const nav = page.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    await expect(nav.getByRole("link")).toHaveCount(10);
    await expect(nav.getByRole("link", { name: "同一グループ判定" })).toHaveCount(0);

    const groupAssessmentRequests: string[] = [];
    const onRequest = (req: { url: () => string }) => {
      if (req.url().includes("/api/tenant/group-assessments")) {
        groupAssessmentRequests.push(req.url());
      }
    };
    page.on("request", onRequest);
    await page.goto("/tenant/group-assessments");
    await expect(page.getByRole("main").getByRole("alert")).toContainText(
      "同一グループ判定は法人管理者のみ利用できます。",
    );
    expect(groupAssessmentRequests).toEqual([]);
    page.off("request", onRequest);
    await expect(page.locator("header")).toHaveCount(1);
    await expect(page.locator("main#main-content")).toHaveCount(1);

    await page.getByRole("link", { name: "トップページ" }).click();
    await page.waitForURL("**/tenant");
    await page.getByRole("banner").getByRole("button", { expanded: false }).click();
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await page.waitForURL("**/login");
  });

  await test.step("店舗一般者は業務シェルで薬歴業務へ遷移でき、単一ランドマークでログアウトできる", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(staffLoginId);
    await login.locator('input[name="password"]').fill(userPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant");
    await page.getByRole("link", { name: "店舗画面を開く" }).click();
    await page.waitForURL(`**/tenant/stores/${storeId}`);

    await expect(page.getByRole("navigation", { name: "法人・店舗管理メニュー" })).toHaveCount(0);
    await expect(page.locator("header")).toHaveCount(1);
    await expect(page.locator("main#main-content")).toHaveCount(1);

    const viewport = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 800 });
    await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
    const businessActions = page.getByRole("region", { name: "店舗業務" });
    await expect(businessActions.getByRole("link", { name: "患者一覧を開く" })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
    if (viewport) await page.setViewportSize(viewport);

    await page.getByRole("link", { name: "患者一覧を開く" }).click();
    await page.waitForURL(`**/tenant/patients?storeId=${storeId}`);
    await expect(page.getByRole("heading", { level: 1, name: "患者一覧" })).toBeVisible();
    await expect(page.locator("header")).toHaveCount(1);
    await expect(page.locator("main#main-content")).toHaveCount(1);

    await page.getByRole("link", { name: "トップページ" }).click();
    await page.waitForURL("**/tenant");
    await page
      .getByRole("region", { name: "よく使う機能" })
      .getByRole("link", { name: "研修・資格実績" })
      .click();
    await page.waitForURL("**/tenant/professional-development");
    await expect(
      page.getByRole("heading", { name: "研修・地域活動・認定資格更新の記録" }),
    ).toBeVisible();
    await expect(page.locator("header")).toHaveCount(1);
    await expect(page.locator("main#main-content")).toHaveCount(1);

    await page.getByRole("link", { name: "トップページ" }).click();
    await page.waitForURL("**/tenant");
    await page.getByRole("banner").getByRole("button", { expanded: false }).click();
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await page.waitForURL("**/login");
  });
});

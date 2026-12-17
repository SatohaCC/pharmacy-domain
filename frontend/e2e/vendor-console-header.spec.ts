import { expect, type Page, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD } from "./helpers/auth-e2e";

declare global {
  interface Window {
    __vendorHeaderEl?: Element | null;
    __vendorHeaderObserver?: MutationObserver;
    __vendorHeaderMutations?: Array<{
      type: string;
      target: string;
      attributeName: string | null;
    }>;
  }
}

async function assertHeaderPreserved(page: Page, expectedActiveLinkName?: string) {
  await expect(page.locator("[data-vendor-console] header")).toHaveCount(1);
  await expect(page.locator("header")).toHaveCount(1);
  await expect(page.locator("main#main-content")).toHaveCount(1);

  const check = await page.evaluate(() => {
    const header = document.querySelector("[data-vendor-console] header");
    return {
      sameNode: header !== null && header === window.__vendorHeaderEl,
      mutations: window.__vendorHeaderMutations ?? [],
    };
  });
  expect(check.sameNode).toBe(true);
  expect(check.mutations).toEqual([]);

  const nav = page.getByRole("navigation", { name: "ベンダーコンソール" });
  await expect(nav).toBeVisible();
  const activeLinks = await nav.locator('a[aria-current="page"]').allTextContents();
  expect(activeLinks).toEqual(expectedActiveLinkName ? [expectedActiveLinkName] : []);
}

test("ベンダーログイン後は常駐ヘッダーが再レンダリングされず、全画面操作とログアウトが行える", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 720 });

  // ログイン前にはベンダーヘッダーは描画されない。
  await page.goto("/vendor/login");
  await expect(page.getByRole("heading", { name: "システムベンダーログイン" })).toBeVisible();
  await expect(page.locator("[data-vendor-console] header")).toHaveCount(0);

  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const header = page.locator("[data-vendor-console] header");
  await expect(header).toBeVisible();
  await expect(header.getByText("ベンダー管理", { exact: true })).toBeVisible();
  await expect(header.getByRole("link", { name: "システムベンダーコンソール" })).toBeVisible();
  await expect(header.getByText("管理者", { exact: true })).toBeVisible();
  await expect(header.getByText(`ログイン中: 初期システム管理者（${ADMIN_EMAIL}）`)).toBeVisible();
  await expect(header.getByRole("button", { name: "ログアウト" })).toBeVisible();
  await expect(page.locator("header")).toHaveCount(1);
  await expect(page.locator("main#main-content")).toHaveCount(1);

  // スクロールしても上部固定（position: sticky）で視認できることを確認する。
  const stickyMetrics = await page.evaluate(() => {
    const headerEl = document.querySelector("[data-vendor-console] header");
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
  expect(stickyMetrics).not.toBeNull();
  expect(stickyMetrics?.position).toBe("sticky");
  expect(stickyMetrics?.scrollY).toBeGreaterThan(0);
  expect(stickyMetrics?.rectTop).toBeGreaterThanOrEqual(0);
  expect(stickyMetrics?.rectTop).toBeLessThanOrEqual(2);

  // ヘッダーDOMノード参照と MutationObserver を仕掛けて遷移・操作中の再レンダリング／DOM変更を監視する。
  await page.evaluate(() => {
    const headerEl = document.querySelector("[data-vendor-console] header");
    window.__vendorHeaderEl = headerEl;
    window.__vendorHeaderMutations = [];
    if (!headerEl) return;
    const observer = new MutationObserver((records) => {
      for (const record of records) {
        window.__vendorHeaderMutations?.push({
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
    window.__vendorHeaderObserver = observer;
  });

  // 1. サイドバーからベンダー社員管理へ移動し、他画面のフォーム操作を行う。
  await page
    .getByRole("navigation", { name: "ベンダーコンソール" })
    .getByRole("link", { name: "ベンダー社員管理" })
    .click();
  await page.waitForURL("**/vendor/users");
  await expect(
    page.getByRole("heading", { level: 1, name: "ベンダーアカウント管理" }),
  ).toBeVisible();
  await page.locator('input[name="display_name"]').fill("再レンダリング確認用入力");
  await assertHeaderPreserved(page, "ベンダー社員管理");

  // 2. 法人間関係へ移動。
  await page
    .getByRole("navigation", { name: "ベンダーコンソール" })
    .getByRole("link", { name: "法人間関係" })
    .click();
  await page.waitForURL("**/vendor/corporations/relations");
  await expect(page.getByRole("heading", { level: 1, name: "法人間関係管理" })).toBeVisible();
  await assertHeaderPreserved(page, "法人間関係");

  // 3. デフォルト職種・既定権限へ移動。
  await page
    .getByRole("navigation", { name: "ベンダーコンソール" })
    .getByRole("link", { name: "デフォルト職種・既定権限" })
    .click();
  await page.waitForURL("**/vendor/default-job-titles");
  await expect(
    page.getByRole("heading", { level: 1, name: "デフォルト職種・既定権限" }),
  ).toBeVisible();
  await assertHeaderPreserved(page, "デフォルト職種・既定権限");

  // 4. 法人管理へ戻り、さらに新規企業登録画面へ遷移。
  await page
    .getByRole("navigation", { name: "ベンダーコンソール" })
    .getByRole("link", { name: "法人管理" })
    .click();
  await page.waitForURL("**/vendor/corporations");
  await expect(
    page.getByRole("heading", { level: 1, name: "導入企業（法人・個人開設者）管理" }),
  ).toBeVisible();
  await assertHeaderPreserved(page, "法人管理");

  await page.getByRole("link", { name: "新規企業を登録" }).click();
  await page.waitForURL("**/vendor/corporations/new");
  await expect(
    page.getByRole("heading", { level: 1, name: "新規企業（法人・個人開設者）の登録" }),
  ).toBeVisible();
  await assertHeaderPreserved(page, "法人管理");

  // 監視終了後、サイドバー折りたたみ状態が画面遷移をまたいで維持されることを確認する。
  await page.evaluate(() => {
    window.__vendorHeaderObserver?.disconnect();
  });
  const closeMenuButton = page.getByRole("button", { name: "サイドメニューを閉じる" });
  await expect(closeMenuButton).toHaveAttribute("aria-controls", /.+/);
  await closeMenuButton.click();
  await expect(page.getByRole("navigation", { name: "ベンダーコンソール" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "サイドメニューを開く" })).not.toHaveAttribute(
    "aria-controls",
  );

  await page.getByRole("link", { name: "法人一覧へ戻る" }).click();
  await page.waitForURL("**/vendor/corporations");
  await expect(page.getByRole("navigation", { name: "ベンダーコンソール" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "サイドメニューを開く" })).not.toHaveAttribute(
    "aria-controls",
  );
  await page.getByRole("button", { name: "サイドメニューを開く" }).click();
  await expect(page.getByRole("navigation", { name: "ベンダーコンソール" })).toBeVisible();

  // 新規系ベンダーページ（/vendor/data-successions）でも常駐ヘッダー・見出し・単一 main が表示され、そのままログアウトできる。
  await page.goto("/vendor/data-successions");
  await expect(page.getByRole("heading", { level: 1, name: "データ承継" })).toBeVisible();
  await expect(header.getByText("ベンダー管理", { exact: true })).toBeVisible();
  await expect(header.getByText(`ログイン中: 初期システム管理者（${ADMIN_EMAIL}）`)).toBeVisible();
  await expect(page.locator("header")).toHaveCount(1);
  await expect(page.locator("main#main-content")).toHaveCount(1);

  await header.getByRole("button", { name: "ログアウト" }).click();
  await page.waitForURL("**/vendor/login");
  await expect(page.locator("[data-vendor-console] header")).toHaveCount(0);
});

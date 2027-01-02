import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
  seedIsolatedTenantAdmins,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-job-titles.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/register-staff.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-account-permissions.md
 */
test("法人管理者が職種・既定権限を追加し、初期選択表示の確認後にスタッフの個人権限を保存できる", async ({
  page,
}) => {
  const tenant = seedIsolatedTenantAdmin("corp-perm");

  const vendorLogin = await page.request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await page.request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: "権限検証薬局" },
  });
  expect(brand.status()).toBe(201);
  const store = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: "検証店舗A",
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
      business_status: "open",
    },
  });
  expect(store.status()).toBe(201);
  await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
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
  await staffForm.getByLabel(/初期パスワード/).fill(tenant.password);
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

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/authenticate-and-manage-personal-settings.md
 */
test("TC-02: 利用可能店舗 0件・1件・2件のロール別ログイン直後遷移と店舗一覧戻り", async ({
  page,
}) => {
  const [emptyTenant, multiTenant] = seedIsolatedTenantAdmins(["corp-empty", "corp-route"]);

  const loginAsTenant = async (corporationKey: string, loginId: string, password: string) => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(corporationKey);
    await login.getByLabel("ユーザーID").fill(loginId);
    await login.locator('input[name="password"]').fill(password);
    await login.getByRole("button", { name: "ログイン" }).click();
  };

  // 1. 店舗0件の法人: 法人管理者は管理メニュー付き空状態画面
  await loginAsTenant(emptyTenant.corporationKey, emptyTenant.loginId, emptyTenant.password);
  await page.waitForURL("**/tenant");
  await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
  await expect(page.getByText("利用可能な店舗はありません。")).toBeVisible();
  await expect(page.getByRole("link", { name: "スタッフ・権限管理を開く" })).toBeVisible();
  await page.getByRole("banner").getByRole("button", { expanded: false }).click();
  await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
  await page.waitForURL("**/login");

  // 2. もう一方の法人に2店舗登録し、0件・1件・2件のスタッフを用意
  const vendorLogin = await page.request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await page.request.post(`/api/corporations/${multiTenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: "遷移検証薬局" },
  });
  expect(brand.status()).toBe(201);
  const brandId = (await brand.json()).id;
  const store1Res = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: "遷移店舗1",
      corporation_id: multiTenant.tenantId,
      brand_id: brandId,
      business_status: "open",
    },
  });
  const store2Res = await page.request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: "遷移店舗2",
      corporation_id: multiTenant.tenantId,
      brand_id: brandId,
      business_status: "open",
    },
  });
  expect(store1Res.status()).toBe(201);
  expect(store2Res.status()).toBe(201);
  const store1Id = (await store1Res.json()).id;
  const store2Id = (await store2Res.json()).id;

  const tenantLoginRes = await page.request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: {
      scope_type: "tenant",
      tenant_id: multiTenant.tenantId,
      login_id: multiTenant.loginId,
      password: multiTenant.password,
    },
  });
  expect(tenantLoginRes.status()).toBe(200);

  const zeroUser = await (
    await page.request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "零",
        given_name: "太郎",
        login_id: "route-zero",
        password: multiTenant.password,
      },
    })
  ).json();
  expect(zeroUser.user_id).toBeTruthy();

  const oneStoreAdmin = await (
    await page.request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "単一",
        given_name: "管理者",
        login_id: "route-one-sa",
        password: multiTenant.password,
      },
    })
  ).json();
  expect(
    (
      await page.request.put(
        `/api/tenant/access/accounts/${oneStoreAdmin.user_id}/store-admins/${store1Id}`,
        { headers: CSRF_HEADERS },
      )
    ).status(),
  ).toBe(200);

  const twoStoreUser = await (
    await page.request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "複数",
        given_name: "利用者",
        login_id: "route-two-su",
        password: multiTenant.password,
      },
    })
  ).json();
  for (const sid of [store1Id, store2Id]) {
    expect(
      (
        await page.request.post(
          `/api/tenant/access/accounts/${twoStoreUser.user_id}/permissions/grant`,
          {
            headers: CSRF_HEADERS,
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
    await page.locator('input[name="current_password"]').fill(multiTenant.password);
    await page.locator('input[name="new_password"]').fill(`${multiTenant.password}Changed1`);
    await page.locator('input[name="confirm_password"]').fill(`${multiTenant.password}Changed1`);
    await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
  };

  // 3. 店舗0件の一般利用者: 初回PW変更後に案内＋ログアウト画面
  await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  await loginAsTenant(multiTenant.corporationKey, "route-zero", multiTenant.password);
  await completeForcePasswordChange();
  await page.waitForURL("**/tenant");
  await expect(
    page.getByText("利用可能な店舗がありません（管理者に権限設定を依頼してください）"),
  ).toBeVisible();
  await page.getByRole("banner").getByRole("button", { expanded: false }).click();
  await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
  await page.waitForURL("**/login");

  // 4. 店舗1件の店舗管理者: 初回PW変更後に対象店舗へ自動遷移し、トップページから一覧へ戻れる
  await loginAsTenant(multiTenant.corporationKey, "route-one-sa", multiTenant.password);
  await completeForcePasswordChange();
  await page.waitForURL("**/tenant");
  await page.getByRole("link", { name: "店舗画面を開く" }).click();
  await page.waitForURL(`**/tenant/stores/${store1Id}`);
  await expect(page.getByRole("heading", { name: "遷移店舗1" })).toBeVisible();
  await page.getByRole("link", { name: "トップページ" }).click();
  await page.waitForURL("**/tenant");
  const stores = page.getByRole("region", { name: "利用可能な店舗一覧", exact: true });
  await expect(stores.getByText(/遷移店舗1/)).toBeVisible();
  await page.getByRole("banner").getByRole("button", { expanded: false }).click();
  await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
  await page.waitForURL("**/login");

  // 5. 店舗2件の一般利用者: 初回PW変更後に店舗選択一覧を表示し、各店舗へ移動可能
  await loginAsTenant(multiTenant.corporationKey, "route-two-su", multiTenant.password);
  await completeForcePasswordChange();
  await page.waitForURL("**/tenant");
  const homeStores = page.getByRole("region", { name: "利用可能な店舗一覧" });
  await expect(homeStores.getByText(/遷移店舗1/)).toBeVisible();
  await expect(homeStores.getByText(/遷移店舗2/)).toBeVisible();
});

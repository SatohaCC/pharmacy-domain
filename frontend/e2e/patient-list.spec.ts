import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/** 対応ユースケース: docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md */
test("患者一覧で店舗を切り替え、患者詳細を開いて新規患者を登録できる", async ({ page }) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("patient-list");
  const patientId = `patient-list-internal-${tenant.corporationKey}`;
  const staffLogin = `patient-list-staff-${tenant.corporationKey}`;
  const api = "/api/tenant/medication-history";
  const listPath = "/tenant/patients";
  const listUrl = (storeId: string) => `${listPath}?storeId=${storeId}`;

  async function post(path: string, data: Record<string, unknown>, status: number) {
    const response = await page.request.post(path, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response;
  }

  const stores = await test.step("テナント・店舗・記録と操作権限を準備する", async () => {
    await post(
      "/api/auth/login",
      { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
      200,
    );
    const brand = await post(
      `/api/corporations/${tenant.tenantId}/store-brands`,
      { name: "患者一覧検証" },
      201,
    );
    const { id: brandId } = (await brand.json()) as { id: string };
    async function createStore(name: string) {
      const response = await post(
        "/api/stores",
        {
          name,
          corporation_id: tenant.tenantId,
          brand_id: brandId,
          business_status: "open",
          effective_from: "2025-01-01",
        },
        201,
      );
      return ((await response.json()) as { id: string }).id;
    }
    const own = await createStore("一覧検証A店");
    const other = await createStore("一覧検証B店");
    const denied = await createStore("一覧検証権限外店");
    await post(
      "/api/auth/login",
      {
        scope_type: "tenant",
        tenant_id: tenant.tenantId,
        login_id: tenant.loginId,
        password: tenant.password,
      },
      200,
    );
    const staff = await post(
      "/api/tenant/staff",
      {
        family_name: "一覧",
        given_name: "担当",
        login_id: staffLogin,
        password: tenant.password,
      },
      201,
    );
    const { user_id: userId } = (await staff.json()) as { user_id: string };
    for (const [storeId, operation] of [
      [own, "medication_history_read"],
      [own, "medication_history_write"],
      [other, "medication_history_read"],
    ]) {
      await post(
        `/api/tenant/access/accounts/${userId}/permissions/grant`,
        {
          operation,
          target_scope: "store",
          store_id: storeId,
        },
        200,
      );
    }

    const patientRef = seedCarePatientProfile(tenant.tenantId, patientId, {
      fullName: "一覧 太郎",
      fullNameKana: "イチラン タロウ",
      birthDate: "1988-08-10",
    });
    seedCarePatientProfile(tenant.tenantId, `${patientId}-no-visit`, {
      fullName: "受付 なし子",
      fullNameKana: "ウケツケ ナシコ",
    });
    await post(
      "/api/auth/login",
      {
        scope_type: "tenant",
        tenant_id: tenant.tenantId,
        login_id: staffLogin,
        password: tenant.password,
      },
      200,
    );
    await post(
      "/api/auth/change-password",
      {
        current_password: tenant.password,
        new_password: `${tenant.password}Next1`,
      },
      200,
    );
    const event = await post(
      `${api}/stores/${own}/events`,
      {
        patient_id: patientId,
        event_type_id: "prescription",
        occurred_at: "2026-01-01T10:00:00+09:00",
        dispensed_medications: [{ brand_name: "一覧検証錠" }],
      },
      201,
    );
    const { id } = (await event.json()) as { id: string };
    const draft = await page.request.put(`${api}/stores/${own}/events/${id}/draft`, {
      headers: CSRF_HEADERS,
      data: { version: 1, entries: { SOAP: "一覧用の検証本文" } },
    });
    expect(draft.status(), await draft.text()).toBe(200);
    return { storeA: own, storeB: other, restricted: denied, patientRef };
  });

  const { storeA, storeB, restricted, patientRef } = stores;
  const storeSelect = page.getByRole("combobox", { name: "店舗" });
  const patientRow = page.getByRole("row", { name: /一覧 太郎/ });
  const content = page.getByRole("main");

  await test.step("URLと店舗の選択を同期し、自店舗の記録だけを数える", async () => {
    await page.goto(listUrl(restricted));
    await expect(content.getByRole("alert")).toContainText(
      "指定された店舗の患者情報を利用する権限がありません。",
    );
    await expect(page.getByRole("table")).toHaveCount(0);

    await page.goto(`/tenant/stores/${storeA}`);
    await page.getByRole("link", { name: "患者一覧を開く" }).click();
    await expect(page).toHaveURL(listUrl(storeA));
    await expect(storeSelect).toHaveText(/一覧検証A店/);
    await expect(patientRow.getByRole("cell", { name: "1件" })).toBeVisible();
    await storeSelect.click();
    await page.getByRole("option", { name: /一覧検証B店/ }).click();
    await expect(page).toHaveURL(listUrl(storeB));
    await expect(storeSelect).toHaveText(/一覧検証B店/);
    await expect(patientRow.getByRole("cell", { name: "0件" })).toBeVisible();
    await page.goBack();
    await expect(page).toHaveURL(`/tenant/stores/${storeA}`);
    await page.goForward();
    await expect(page).toHaveURL(listUrl(storeB));
    await expect(patientRow.getByRole("cell", { name: "0件" })).toBeVisible();
    await page.getByRole("banner").getByRole("link", { name: "患者一覧", exact: true }).click();
    await expect(page).toHaveURL(listUrl(storeA));
    await expect(storeSelect).toHaveText(/一覧検証A店/);
  });

  await test.step("複合検索から内部IDを表示せず患者詳細を開く", async () => {
    await page.goto(listUrl(storeA));
    await expect(page.getByRole("row", { name: /受付 なし子/ })).toBeVisible();
    await page.getByRole("textbox", { name: "薬剤名検索" }).fill("一覧検証錠");
    const text = page.getByRole("textbox", { name: "過去薬歴テキスト検索" });
    await text.fill("存在しない本文");
    await expect(page.getByText("患者が見つかりません。")).toBeVisible();
    await text.fill("検証本文");
    await page.getByRole("checkbox", { name: "薬歴未確定" }).check();
    await expect(patientRow).toBeVisible();
    await expect(page.getByRole("row", { name: /受付 なし子/ })).toHaveCount(0);
    expect(await content.innerHTML()).not.toContain(patientId);
    await patientRow.getByRole("cell", { name: "イチラン タロウ" }).click();
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patientRef}\\?storeId=${storeA}`));
    await expect(page.getByRole("region", { name: "患者プロフィール" })).toContainText("一覧 太郎");
    await expect(
      page.getByRole("region", { name: "履歴表示" }).getByRole("button", { name: /処方箋受付/ }),
    ).toBeVisible();
    expect(await content.innerHTML()).not.toContain(patientId);
  });

  await test.step("記載権限のある店舗で患者を登録して一覧へ戻る", async () => {
    await page.goto(listUrl(storeB));
    await page.getByRole("button", { name: "＋患者登録" }).click();
    await expect(content.getByRole("alert")).toContainText("患者を登録する権限がありません。");
    await storeSelect.click();
    await page.getByRole("option", { name: /一覧検証A店/ }).click();
    await expect(page).toHaveURL(`${listPath}/new?storeId=${storeA}`);
    await expect(storeSelect).toHaveText(/一覧検証A店/);
    const form = page.getByRole("form", { name: "患者登録" });
    await expect(form).toBeVisible();
    await form.getByRole("textbox", { name: "氏名" }).fill("登録 確認子");
    await form.getByRole("textbox", { name: "フリガナ" }).fill("トウロク カクニンコ");
    await form.getByRole("button", { name: "登録する" }).click();
    await expect(page).toHaveURL(listUrl(storeA));
    await expect(page.getByRole("row", { name: /登録 確認子/ })).toContainText("受付なし");
  });
});

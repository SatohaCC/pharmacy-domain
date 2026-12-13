import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md
 */
test("法人の薬歴既定値とイベント種別を設定し、再読込後も維持する", async ({ page }) => {
  test.setTimeout(90_000);
  const tenant = seedIsolatedTenantAdmin("corp-care");
  const checklistItem = `法人既定の確認項目-${tenant.corporationKey}`;
  const eventTypeName = `E2E独自イベント-${tenant.corporationKey}`;

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(tenant.loginId);
  await login.locator('input[name="password"]').fill(tenant.password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();

  await test.step("薬歴既定値と独自イベント種別を保存する", async () => {
    await page.getByText("法人の薬歴設定").click();
    const checklist = page.getByRole("textbox", { name: "チェック項目" });
    await checklist.fill(checklistItem);
    await page.getByRole("button", { name: "薬歴設定を保存" }).click();
    await expect(page.getByText("薬歴設定を保存しました。")).toBeVisible();
    await page.getByRole("textbox", { name: "イベント種別名" }).fill(eventTypeName);
    await page.getByRole("button", { name: "追加" }).click();
    await expect(page.getByText(eventTypeName, { exact: true })).toBeVisible();
  });

  await test.step("再読込後も設定が残る", async () => {
    await page.reload();
    await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();
    await page.getByText("法人の薬歴設定").click();
    await expect(page.getByRole("textbox", { name: "チェック項目" })).toHaveValue(checklistItem);
    await expect(page.getByText(eventTypeName, { exact: true })).toBeVisible();
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md
 */
test("既存イベントは作成時の解決値を維持し、新規イベントは新しい既定値で解決される", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("corp-care-events");
  const patientId = `care-e2e-patient-${tenant.corporationKey}`;
  const writerLoginId = `care-writer-${tenant.corporationKey}`;
  const writerPassword = `${tenant.password}Changed1`;
  const request = page.request;

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeId = "";
  await test.step("店舗と記録者を準備し、基準既定値で既存イベントを作成する", async () => {
    await apiLogin({
      scope_type: "vendor",
      email: ADMIN_EMAIL,
      password: ADMIN_PASSWORD,
    });
    const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `薬歴店舗-${tenant.corporationKey}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name: `薬歴店舗-${tenant.corporationKey}`,
        corporation_id: tenant.tenantId,
        brand_id: (await brand.json()).id,
        business_status: "open",
        effective_from: "2025-01-01",
      },
    });
    expect(store.status(), await store.text()).toBe(201);
    storeId = ((await store.json()) as { id: string }).id;

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: tenant.loginId,
      password: tenant.password,
    });
    const baseline = await request.put("/api/tenant/medication-history/settings/corporation", {
      headers: CSRF_HEADERS,
      data: {
        version: null,
        checklists: { prescription: ["SOAP"] },
        nsips_change_policy: "reopen",
      },
    });
    expect(baseline.status(), await baseline.text()).toBe(200);

    const staff = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "検証",
        given_name: "記録者",
        login_id: writerLoginId,
        password: tenant.password,
      },
    });
    expect(staff.status(), await staff.text()).toBe(201);
    const writer = (await staff.json()) as { user_id: string };
    for (const operation of ["medication_history_write", "medication_history_read"]) {
      const grant = await request.post(
        `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
        {
          headers: CSRF_HEADERS,
          data: { operation, target_scope: "store", store_id: storeId },
        },
      );
      expect(grant.status(), await grant.text()).toBe(200);
    }

    // 既存イベントの作成・確認は画面がないため API で行う。
    seedCarePatientProfile(tenant.tenantId, patientId);
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: writerLoginId,
      password: tenant.password,
    });
    const changed = await request.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: tenant.password, new_password: writerPassword },
    });
    expect(changed.status(), await changed.text()).toBe(200);
  });

  const createEvent = async () => {
    const response = await request.post(`/api/tenant/medication-history/stores/${storeId}/events`, {
      headers: CSRF_HEADERS,
      data: {
        patient_id: patientId,
        event_type_id: "prescription",
        occurred_at: "2026-01-01T10:00:00+09:00",
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    return ((await response.json()) as { id: string }).id;
  };
  const readEvents = async () => {
    const response = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/patient-history`,
      { headers: CSRF_HEADERS, data: { patient_id: patientId } },
    );
    expect(response.status(), await response.text()).toBe(200);
    return (await response.json()).events as { id: string; settings: { checklist: string[] } }[];
  };

  let existingEventId = "";
  await test.step("基準既定値でイベントを作成し、解決値を確認する", async () => {
    existingEventId = await createEvent();
    expect(
      (await readEvents()).find((row) => row.id === existingEventId)?.settings.checklist,
    ).toEqual(["SOAP"]);
  });

  await test.step("法人の既定値をブラウザーで変更する", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(tenant.loginId);
    await login.locator('input[name="password"]').fill(tenant.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });
    await page.getByText("法人の薬歴設定", { exact: true }).click();
    const checklist = page.getByRole("textbox", { name: "チェック項目" });
    await expect(checklist).toHaveValue("SOAP");
    await checklist.fill("残薬確認\n副作用確認");
    await page.getByRole("button", { name: "薬歴設定を保存" }).click();
    await expect(page.getByText("薬歴設定を保存しました。")).toBeVisible();
  });

  await test.step("既存イベントは旧解決値を保ち、新規イベントは新既定値で解決される", async () => {
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: writerLoginId,
      password: writerPassword,
    });
    expect(
      (await readEvents()).find((row) => row.id === existingEventId)?.settings.checklist,
    ).toEqual(["SOAP"]);
    const newEventId = await createEvent();
    expect((await readEvents()).find((row) => row.id === newEventId)?.settings.checklist).toEqual([
      "残薬確認",
      "副作用確認",
    ]);
  });
});

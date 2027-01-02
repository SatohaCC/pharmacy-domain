import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/** JST 当日の 00:00:00（RFC 3339, +09:00）を返す（午前中実行時の未来日時 422 を防ぐ）。 */
function todayJstAtNoonIso(): string {
  const parts = new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const part = (type: string) => parts.find((entry) => entry.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}T00:00:00+09:00`;
}

/** テスト間で共有可能な検証用セットアップ（店舗A/B/権限外・職員・患者・当日/過去イベント）。 */
async function setupPatientListScenario(
  page: import("@playwright/test").Page,
  tag: string,
  extraPatientsCount = 0,
) {
  const tenant = seedIsolatedTenantAdmin(tag);
  const patientId = `${tag}-internal-${tenant.corporationKey}`;
  const staffLogin = `${tag}-staff-${tenant.corporationKey}`;
  const staffPassword = `${tenant.password}Next1`;
  const api = "/api/tenant/medication-history";

  async function post(path: string, data: Record<string, unknown>, status: number) {
    const response = await page.request.post(path, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response;
  }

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
  const storeA = await createStore("一覧検証A店");
  const storeB = await createStore("一覧検証B店");
  const storeReadOnly = await createStore("一覧検証閲覧専用店");
  const restricted = await createStore("一覧検証権限外店");

  await post("/api/auth/logout", { headers: CSRF_HEADERS }, 204).catch(async () => {
    const out = await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    expect(out.status()).toBe(204);
  });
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
    [storeA, "medication_history_read"],
    [storeA, "medication_history_write"],
    [storeB, "medication_history_read"],
    [storeB, "medication_history_write"],
    [storeReadOnly, "medication_history_read"],
  ]) {
    await post(
      `/api/tenant/access/accounts/${userId}/permissions/grant`,
      { operation, target_scope: "store", store_id: storeId },
      200,
    );
  }

  const todayPatientRef = seedCarePatientProfile(tenant.tenantId, `${patientId}-today`, {
    fullName: "当日 太郎",
    fullNameKana: "トウジツ タロウ",
    birthDate: "1988-08-10",
  });
  const pastPatientRef = seedCarePatientProfile(tenant.tenantId, patientId, {
    fullName: "一覧 太郎",
    fullNameKana: "イチラン タロウ",
    birthDate: "1988-08-10",
  });
  seedCarePatientProfile(tenant.tenantId, `${patientId}-no-visit`, {
    fullName: "受付 なし子",
    fullNameKana: "ウケツケ ナシコ",
  });
  const storeBOnlyPatientId = `${patientId}-store-b-only`;
  seedCarePatientProfile(tenant.tenantId, storeBOnlyPatientId, {
    fullName: "他店 のみ子",
    fullNameKana: "タテン ノミコ",
  });

  const extraPatients: Array<{ id: string; ref: string; name: string }> = [];
  for (let i = 1; i <= extraPatientsCount; i++) {
    const id = `${patientId}-tab-${i}`;
    const name = `タブ 患者${i}`;
    const ref = seedCarePatientProfile(tenant.tenantId, id, {
      fullName: name,
      fullNameKana: `タブ カンジャ${i}`,
    });
    extraPatients.push({ id, ref, name });
  }

  const staffOut = await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  expect(staffOut.status()).toBe(204);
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
    { current_password: tenant.password, new_password: staffPassword },
    200,
  );

  // 当日イベント（storeA）
  const todayEv = await post(
    `${api}/stores/${storeA}/events`,
    {
      patient_id: `${patientId}-today`,
      event_type_id: "prescription",
      occurred_at: todayJstAtNoonIso(),
      dispensed_medications: [{ brand_name: "当日検証錠" }],
    },
    201,
  );
  const { id: todayEvId } = (await todayEv.json()) as { id: string };
  const todayDraft = await page.request.put(`${api}/stores/${storeA}/events/${todayEvId}/draft`, {
    headers: CSRF_HEADERS,
    data: { version: 1, entries: { SOAP: "当日の検証本文" } },
  });
  expect(todayDraft.status(), await todayDraft.text()).toBe(200);

  // 過去イベント（storeA）
  const pastEv = await post(
    `${api}/stores/${storeA}/events`,
    {
      patient_id: patientId,
      event_type_id: "prescription",
      occurred_at: "2026-01-01T10:00:00+09:00",
      dispensed_medications: [{ brand_name: "一覧検証錠" }],
    },
    201,
  );
  const { id: pastEvId } = (await pastEv.json()) as { id: string };
  const pastDraft = await page.request.put(`${api}/stores/${storeA}/events/${pastEvId}/draft`, {
    headers: CSRF_HEADERS,
    data: { version: 1, entries: { SOAP: "一覧用の検証本文" } },
  });
  expect(pastDraft.status(), await pastDraft.text()).toBe(200);

  // 他店のみイベント（storeB）
  const storeBEv = await post(
    `${api}/stores/${storeB}/events`,
    {
      patient_id: storeBOnlyPatientId,
      event_type_id: "prescription",
      occurred_at: todayJstAtNoonIso(),
      dispensed_medications: [{ brand_name: "他店専用検証錠" }],
    },
    201,
  );
  const { id: storeBEvId } = (await storeBEv.json()) as { id: string };
  const storeBDraft = await page.request.put(`${api}/stores/${storeB}/events/${storeBEvId}/draft`, {
    headers: CSRF_HEADERS,
    data: { version: 1, entries: { SOAP: "他店専用の検証本文" } },
  });
  expect(storeBDraft.status(), await storeBDraft.text()).toBe(200);

  // タブ検証用の当日イベント（storeA）
  const extraEventIds: Record<string, string> = {};
  for (const extra of extraPatients) {
    const ev = await post(
      `${api}/stores/${storeA}/events`,
      {
        patient_id: extra.id,
        event_type_id: "prescription",
        occurred_at: todayJstAtNoonIso(),
      },
      201,
    );
    const { id } = (await ev.json()) as { id: string };
    extraEventIds[extra.ref] = id;
    const draft = await page.request.put(`${api}/stores/${storeA}/events/${id}/draft`, {
      headers: CSRF_HEADERS,
      data: { version: 1, entries: { SOAP: `${extra.name}の初期本文` } },
    });
    expect(draft.status(), await draft.text()).toBe(200);
  }

  return {
    tenant,
    staffLogin,
    staffPassword,
    patientId,
    storeA,
    storeB,
    storeReadOnly,
    restricted,
    todayPatientRef,
    pastPatientRef,
    todayEvId,
    extraPatients,
    extraEventIds,
  };
}

/** 対応ユースケース: docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md */
test("患者一覧で選択店舗・当日来局既定・複合検索・新規患者登録・詳細タブ起動を確認する", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const setup = await setupPatientListScenario(page, "patient-list");
  const { storeA, storeB, storeReadOnly, restricted, patientId, pastPatientRef } = setup;
  const listPath = "/tenant/patients";
  const listUrl = (storeId: string) => `${listPath}?storeId=${storeId}`;
  const patientRow = page.getByRole("row", { name: /一覧 太郎/ });
  const todayRow = page.getByRole("row", { name: /当日 太郎/ });
  const storeBOnlyRow = page.getByRole("row", { name: /他店 のみ子/ });
  const content = page.getByRole("main");

  async function openListAtStore(storeId: string) {
    await page.getByRole("link", { name: "トップページ", exact: true }).click();
    await page.locator(`a[href="/tenant/stores/${storeId}"]`).click();
    await page.getByRole("link", { name: "患者一覧を開く" }).click();
    await expect(page).toHaveURL(listUrl(storeId));
  }

  await test.step("一覧は選択店舗と一致する URL のみ表示し、既定は本回来局 ON・当日来局のみ", async () => {
    await page.goto(listUrl(restricted));
    await expect(content.getByText("トップページで店舗を選択してください。")).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
    await page.goto(listUrl(storeA));
    await expect(content.getByText("トップページで店舗を選択してください。")).toBeVisible();

    await openListAtStore(storeA);
    // コンパクトヘッダーが適用される。
    await expect(page.getByRole("banner")).toHaveAttribute("data-header-density", "compact");
    await expect(page.getByRole("checkbox", { name: "本回来局" })).toBeChecked();
    await expect(todayRow).toBeVisible();
    await expect(patientRow).toHaveCount(0);
    await expect(storeBOnlyRow).toHaveCount(0);

    // 本回来局を外すと選択店舗の過去患者・新規未記録患者が表示され、他店のみ患者は除外される。
    await page.getByRole("checkbox", { name: "本回来局" }).uncheck();
    await expect(patientRow.getByRole("cell", { name: "1件" })).toBeVisible();
    await expect(page.getByRole("row", { name: /受付 なし子/ })).toBeVisible();
    await expect(storeBOnlyRow).toHaveCount(0);
    await page.getByRole("textbox", { name: "薬剤名検索" }).fill("他店専用検証錠");
    await expect(page.getByText("患者が見つかりません。")).toBeVisible();
    await page.getByRole("textbox", { name: "薬剤名検索" }).fill("");

    // storeB へ切替（タブ 0 件なので確認なし）すると storeB の当日患者のみ表示される。
    await openListAtStore(storeB);
    await expect(page.getByRole("checkbox", { name: "本回来局" })).toBeChecked();
    await expect(storeBOnlyRow).toBeVisible();
    await expect(todayRow).toHaveCount(0);
    await page.getByRole("checkbox", { name: "本回来局" }).uncheck();
    await expect(patientRow).toHaveCount(0);
    await expect(page.getByRole("row", { name: /受付 なし子/ })).toBeVisible();
  });

  await test.step("複合検索から内部IDを表示せず患者詳細タブを開く", async () => {
    await openListAtStore(storeA);
    await page.getByRole("checkbox", { name: "本回来局" }).uncheck();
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
    await expect(page).toHaveURL(
      new RegExp(`/tenant/patients/${pastPatientRef}\\?storeId=${storeA}`),
    );
    await expect(page.getByRole("main")).toHaveAttribute("data-workspace-density", "wide");
    await expect(page.getByRole("navigation", { name: "患者詳細タブ" })).toBeVisible();
    await expect(
      page.getByRole("banner").getByRole("navigation", { name: "患者詳細タブ" }),
    ).toBeVisible();
    await expect(page.getByRole("navigation", { name: "患者詳細タブ" })).not.toContainText(
      "開いている患者:",
    );
    await expect(page.getByRole("region", { name: "患者プロフィール" })).toContainText("一覧 太郎");
    expect(await content.innerHTML()).not.toContain(patientId);
  });

  await test.step("記載権限のある店舗で患者を登録して一覧へ戻る", async () => {
    await page
      .getByRole("navigation", { name: "患者詳細タブ" })
      .getByRole("button", { name: "一覧 太郎のタブを閉じる" })
      .click();
    await openListAtStore(storeReadOnly);
    await page.getByRole("button", { name: "＋患者登録" }).click();
    await expect(content.getByRole("alert")).toContainText("患者を登録する権限がありません。");
    await openListAtStore(storeA);
    await page.getByRole("button", { name: "＋患者登録" }).click();
    await expect(page).toHaveURL(`${listPath}/new?storeId=${storeA}`);
    const form = page.getByRole("form", { name: "患者登録" });
    await expect(form).toBeVisible();
    await form.getByRole("textbox", { name: "氏名" }).fill("登録 確認子");
    await form.getByRole("textbox", { name: "フリガナ" }).fill("トウロク カクニンコ");
    await form.getByRole("button", { name: "登録する" }).click();
    await expect(page).toHaveURL(listUrl(storeA));
    // 登録直後の受付なし患者は本回来局を外すと一覧に現れる。
    await page.getByRole("checkbox", { name: "本回来局" }).uncheck();
    await expect(page.getByRole("row", { name: /登録 確認子/ })).toContainText("受付なし");
  });
});

/** 対応ユースケース: docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md */
test("患者詳細タブの上限5件・個別閉じ・店舗切替/ログアウト部分失敗・離脱確認と非復元を検証する", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const setup = await setupPatientListScenario(page, "patient-tabs", 5);
  const { storeA, storeB, extraPatients, extraEventIds, staffLogin, staffPassword, tenant } = setup;
  const tabNav = page.getByRole("navigation", { name: "患者詳細タブ" });
  const footerBar = page.getByRole("tablist", { name: "患者詳細機能バー" });

  function getExtraPatient(index: number) {
    const patient = extraPatients[index];
    if (!patient) throw new Error(`テスト患者が見つかりません: index=${index}`);
    return patient;
  }

  function getExtraEventId(patientRef: string) {
    const eventId = extraEventIds[patientRef];
    if (!eventId) throw new Error(`テストイベントが見つかりません: ref=${patientRef}`);
    return eventId;
  }

  async function openListA() {
    await page.getByRole("link", { name: "トップページ", exact: true }).click();
    const storeACard = page
      .locator("li")
      .filter({ has: page.locator(`a[href="/tenant/stores/${storeA}"]`) });
    await storeACard.getByRole("link", { name: "店舗画面を開く" }).click();
    await page.getByRole("link", { name: "患者一覧を開く" }).click();
    await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
  }

  async function openPatientFromList(name: string) {
    await page
      .getByRole("row", { name: new RegExp(name) })
      .getByRole("button", { name })
      .click();
  }

  await test.step("同一患者の重複防止と最大5人・6人目拒否を確認する", async () => {
    await page.goto("/tenant");
    await openListA();
    for (const [i, patient] of extraPatients.entries()) {
      await openPatientFromList(patient.name);
      await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient.ref}`));
      await expect(tabNav).toContainText(`${i + 1}/5`);
      await tabNav.getByRole("link", { name: "患者一覧" }).click();
      await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
    }
    const patient0 = getExtraPatient(0);
    // 同一患者の再選択は重複せず 5/5 のまま。
    await openPatientFromList(patient0.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await expect(tabNav).toContainText("5/5");
    await tabNav.getByRole("link", { name: "患者一覧" }).click();
    await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
    // 6人目（当日 太郎）は上限案内を出して開かない。
    await openPatientFromList("当日 太郎");
    await expect(page.getByRole("main").getByRole("alert")).toContainText("5人");
    await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
  });

  await test.step("タブ切替での下書き維持・beforeunload・個別閉じ確認を検証する", async () => {
    const patient0 = getExtraPatient(0);
    const patient1 = getExtraPatient(1);
    const patient2 = getExtraPatient(2);

    await tabNav.getByRole("link", { name: patient0.name }).click();
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await expect(page.getByRole("region", { name: "患者プロフィール" })).toContainText(
      patient0.name,
    );
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    const textarea = page.getByRole("textbox", { name: "記載内容" });
    await textarea.fill("未保存タブ1の下書き");

    const dirtyBeforeUnload = await page.evaluate(() => {
      const event = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(event);
      return event.defaultPrevented;
    });
    expect(dirtyBeforeUnload).toBe(true);

    // 2人目に移動して未保存下書きを入力後、1人目に戻ると下書きが維持されている。
    await tabNav.getByRole("link", { name: patient1.name }).click();
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient1.ref}`));
    await expect(page.getByRole("region", { name: "患者プロフィール" })).toContainText(
      patient1.name,
    );
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    await page.getByRole("textbox", { name: "記載内容" }).fill("未保存タブ2の下書き");
    await tabNav.getByRole("link", { name: patient0.name }).click();
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await expect(page.getByRole("region", { name: "患者プロフィール" })).toContainText(
      patient0.name,
    );
    await expect(page.getByRole("textbox", { name: "記載内容" })).toHaveValue(
      "未保存タブ1の下書き",
    );

    // 未保存なしの3〜5人目は確認なしで即座に閉じる。
    for (let i = 2; i < 5; i++) {
      await tabNav
        .getByRole("button", { name: `${getExtraPatient(i).name}のタブを閉じる` })
        .click();
    }
    await expect(tabNav).toContainText("2/5");

    // 3人目（未変更）を追加してから個別閉じ確認のキャンセルを試す。
    await tabNav.getByRole("link", { name: "患者一覧" }).click();
    await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
    await openPatientFromList(patient2.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient2.ref}`));
    await expect(tabNav).toContainText("3/5");

    await tabNav.getByRole("button", { name: `${patient0.name}のタブを閉じる` }).click();
    const closeDialog = page.getByRole("dialog", { name: "未保存の薬歴があります" });
    await expect(closeDialog).toBeVisible();
    await closeDialog.getByRole("button", { name: "キャンセル" }).click();
    await expect(tabNav).toContainText("3/5");
  });

  await test.step("店舗切替の確認キャンセル・保存部分失敗での中止・全成功での切替を確認する", async () => {
    const patient0 = getExtraPatient(0);
    const patient1 = getExtraPatient(1);
    const patient2 = getExtraPatient(2);
    const failEventId = getExtraEventId(patient1.ref);
    const failSecondRoute = async (route: import("@playwright/test").Route) => {
      await route.fulfill({ status: 500, json: { detail: "一時保存失敗" } });
    };
    await page.route(`**/events/${failEventId}/draft`, failSecondRoute);

    await page.getByRole("link", { name: "トップページ", exact: true }).click();
    const storeBCard = page
      .locator("li")
      .filter({ has: page.locator(`a[href="/tenant/stores/${storeB}"]`) });
    await storeBCard.getByRole("link", { name: "店舗画面を開く" }).click();
    const switchDialog = page.getByRole("dialog", { name: "店舗を切り替えますか？" });
    await expect(switchDialog).toBeVisible();
    await switchDialog.getByRole("button", { name: "キャンセル" }).click();
    await expect(page).toHaveURL("/tenant");
    await expect(tabNav).toContainText("3/5");

    // 続行すると成功（タブ1）と未変更（タブ3）だけ閉じ、失敗（タブ2）だけ残して中止する。
    await storeBCard.getByRole("link", { name: "店舗画面を開く" }).click();
    await page
      .getByRole("dialog", { name: "店舗を切り替えますか？" })
      .getByRole("button", { name: "続行して切り替える" })
      .click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText("店舗切替を中止しました");
    await expect(tabNav).toContainText("1/5");
    await expect(tabNav).toContainText(patient1.name);
    await expect(tabNav).not.toContainText(patient0.name);
    await expect(tabNav).not.toContainText(patient2.name);
    await expect(page).toHaveURL("/tenant");

    // 障害解除後に再実行すると保存・全タブ閉じ・storeB 切替が完了する。
    await page.unroute(`**/events/${failEventId}/draft`, failSecondRoute);
    await storeBCard.getByRole("link", { name: "店舗画面を開く" }).click();
    await page
      .getByRole("dialog", { name: "店舗を切り替えますか？" })
      .getByRole("button", { name: "続行して切り替える" })
      .click();
    await expect(page).toHaveURL(`/tenant/stores/${storeB}`);
    await expect(tabNav).toHaveCount(0);
  });

  await test.step("再読込後のタブ非復元と、ログアウト時の保存部分失敗・成功を確認する", async () => {
    const patient0 = getExtraPatient(0);
    const patient1 = getExtraPatient(1);
    await openListA();
    await openPatientFromList(patient0.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await expect(tabNav).toContainText("1/5");
    await tabNav.getByRole("link", { name: "患者一覧" }).click();
    await expect(page).toHaveURL(`/tenant/patients?storeId=${storeA}`);
    await openPatientFromList(patient1.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient1.ref}`));
    await expect(tabNav).toContainText("2/5");
    // 未保存なしなので beforeunload は無効。
    const cleanBeforeUnload = await page.evaluate(() => {
      const event = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(event);
      return event.defaultPrevented;
    });
    expect(cleanBeforeUnload).toBe(false);
    // SPA 遷移中はタブが維持され、トップページ上での再読込後は復元されない。
    await page.getByRole("link", { name: "トップページ", exact: true }).click();
    await expect(page).toHaveURL("/tenant");
    await expect(tabNav).toContainText("2/5");
    await page.reload();
    await expect(tabNav).toHaveCount(0);

    // 再度患者1を開き、未保存下書きでログアウト部分失敗→中止→回復後に成功。
    await openListA();
    await openPatientFromList(patient0.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await expect(footerBar).toBeVisible();
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    await page.getByRole("textbox", { name: "記載内容" }).fill("ログアウト前の下書き");
    const evId = getExtraEventId(patient0.ref);
    const failLogoutRoute = async (route: import("@playwright/test").Route) => {
      await route.fulfill({ status: 500, json: { detail: "ログアウト前保存失敗" } });
    };
    await page.route(`**/events/${evId}/draft`, failLogoutRoute);

    await page.getByRole("banner").getByRole("button", { expanded: false }).click();
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText(
      "ログアウトを中止しました",
    );
    await expect(tabNav).toContainText(patient0.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));

    await page.unroute(`**/events/${evId}/draft`, failLogoutRoute);
    await page.getByRole("banner").getByRole("button", { name: "ログアウト" }).click();
    await page.waitForURL("**/login");

    // 再ログイン後に保存された本文が残っていることを確認する。
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(staffLogin);
    await login.locator('input[name="password"]').fill(staffPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant");
    await openListA();
    await openPatientFromList(patient0.name);
    await expect(page).toHaveURL(new RegExp(`/tenant/patients/${patient0.ref}`));
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    await expect(page.getByRole("textbox", { name: "記載内容" })).toHaveValue(
      "ログアウト前の下書き",
    );
  });
});

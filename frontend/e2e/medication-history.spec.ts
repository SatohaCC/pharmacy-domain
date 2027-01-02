import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
  seedIsolatedTenantAdmins,
  updateCarePatientAllergies,
} from "./helpers/auth-e2e";

/**
 * 対応仕様:
 * - docs/pharmacy/01-organization/doc-impl-gap-review.md (A-14: 確定後追記・訂正時の原記載保持)
 * - docs/pharmacy/01-organization/tenant-access.md (店舗境界: 他店舗の記録・引継ぎの遮断)
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/correct-after-confirmation.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/import-demo-nsips-reception.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/save-medication-history-draft.md
 * このテストは A-14 の原記載保持を検証する。2件目のテストが NSIPS 差分確認と店舗境界を検証する。
 */
test("確定後に追記・訂正しても原記載が残り履歴として参照できる", async ({ page }) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("med-hist");
  const patientId = `med-hist-patient-${tenant.corporationKey}`;
  const writerLoginId = `med-hist-writer-${tenant.corporationKey}`;
  const writerPassword = `${tenant.password}Changed1`;
  const request = page.request;

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeId = "";
  await test.step("店舗・記録者・患者を準備し確定済みイベントを作る", async () => {
    await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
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
        brand_id: ((await brand.json()) as { id: string }).id,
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
    const writer = (await staff.json()) as { user_id: string; id: string };
    const qualification = await request.post(`/api/tenant/staff/${writer.id}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "保険薬剤師",
        identifier: "検証用資格番号",
        experience_years: "1",
        valid_from: "2025-01-01",
        valid_to: null,
      },
    });
    expect(qualification.status(), await qualification.text()).toBe(201);
    for (const operation of [
      "medication_history_write",
      "medication_history_read",
      "medication_history_confirm",
    ]) {
      const grant = await request.post(
        `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
        { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: storeId } },
      );
      expect(grant.status(), await grant.text()).toBe(200);
    }

    seedCarePatientProfile(tenant.tenantId, patientId, {
      fullName: "検証 太郎",
      fullNameKana: "ケンショウ タロウ",
      birthDate: "1990-01-15",
      sex: "male",
    });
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

    const created = await request.post(`/api/tenant/medication-history/stores/${storeId}/events`, {
      headers: CSRF_HEADERS,
      data: {
        patient_id: patientId,
        event_type_id: "prescription",
        occurred_at: "2026-01-01T10:00:00+09:00",
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    const eventId = ((await created.json()) as { id: string }).id;
    const drafted = await request.put(
      `/api/tenant/medication-history/stores/${storeId}/events/${eventId}/draft`,
      { headers: CSRF_HEADERS, data: { version: 1, entries: { SOAP: "腹痛あり" } } },
    );
    expect(drafted.status(), await drafted.text()).toBe(200);
    const confirmed = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/events/${eventId}/confirm`,
      { headers: CSRF_HEADERS, data: { version: 2 } },
    );
    expect(confirmed.status(), await confirmed.text()).toBe(200);
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("画面から追記・訂正を作成して確定する", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(writerLoginId);
    await login.locator('input[name="password"]').fill(writerPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/stores/${storeId}`);
    await page.goto(`/tenant/medication-history?storeId=${storeId}`);
    await expect(page).toHaveURL(`/tenant/medication-history?storeId=${storeId}`);
    await expect(page.getByRole("combobox", { name: "店舗" })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "患者ID" })).toHaveCount(0);
    await page.getByRole("tab", { name: "患者氏名検索" }).click();
    const searchPanel = page.getByRole("tabpanel", { name: "患者氏名検索" });
    await searchPanel.getByRole("textbox", { name: /患者氏名/ }).fill("検証 太郎");
    await searchPanel.getByRole("button", { name: "患者を検索" }).click();
    await searchPanel.getByRole("button", { name: "選択" }).first().click();
    await expect(page.getByRole("button", { name: /処方箋受付/ }).first()).toBeVisible();
    await page
      .getByRole("button", { name: /処方箋受付/ })
      .first()
      .click();

    await page.getByRole("textbox", { name: "追記・訂正の内容" }).fill("腹痛と吐き気あり");
    await page
      .getByRole("textbox", { name: "追記・訂正の理由" })
      .fill("聞き取り内容の誤りを訂正する");
    await page.getByRole("button", { name: "追記・訂正を作成" }).click();
    await expect(page.getByText("訂正前: 腹痛あり").first()).toBeVisible();
    await expect(page.getByText("訂正後: 腹痛と吐き気あり").first()).toBeVisible();
    await page.getByRole("button", { name: "追記・訂正を確定" }).click();
    await expect(page.getByText("確定済み").first()).toBeVisible();
  });

  await test.step("原記載が確定時のまま残る", async () => {
    const read = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/patient-history`,
      { headers: CSRF_HEADERS, data: { patient_id: patientId } },
    );
    expect(read.status(), await read.text()).toBe(200);
    const events = ((await read.json()) as { events: { draft: Record<string, string> }[] }).events;
    expect(events[0]?.draft).toEqual({ SOAP: "腹痛あり" });
  });

  await test.step("架空NSIPS受付を取り込み、下書きを再表示する", async () => {
    await page.getByRole("textbox", { name: "架空のNSIPS受付データ" }).fill(
      JSON.stringify({
        file_name: "A_20260102-0001.json",
        patient: {
          insurance_symbol: "1234",
          insurance_number: "567890",
          name: "検証 患者",
          kana: "ケンショウ カンジャ",
          date_of_birth: "1990-01-01",
          sex: "female",
          address: "東京都千代田区千代田1-1",
        },
        prescription: {
          institution_name: "サンプル内科クリニック",
          department_name: "内科",
          prescriber_name: "佐藤 花子",
          prescription_date: "2026-01-02",
          dispensing_date: "2026-01-02",
          rp_groups: [
            {
              rp_number: 1,
              dosage_form_code: "1",
              usage_name: "1日3回 毎食後",
              dispensing_quantity: 14,
              drugs: [
                {
                  drug_code: "620000001",
                  drug_name: "アムロジピン錠5mg",
                  dosage: "1錠",
                  days_supply: 14,
                },
              ],
            },
          ],
        },
        billing: { points: [] },
      }),
    );
    await page.getByRole("button", { name: "架空の受付を取り込む" }).click();
    const reception = page.getByRole("button", { name: /処方箋受付.*2026-01-02/ });
    await expect(reception).toHaveAttribute("aria-pressed", "true");
    const note = page.getByRole("textbox", { name: "記載内容" });
    await note.fill("架空の受付から作成した下書き");
    const save = page.waitForResponse(
      (response) => response.request().method() === "PUT" && response.url().endsWith("/draft"),
    );
    await page.getByRole("button", { name: "下書きを保存" }).click();
    const saved = await save;
    expect(saved.ok()).toBe(true);
    const { id, version } = (await saved.json()) as { id: string; version: number };
    const withOtherEntry = await request.put(saved.url(), {
      headers: CSRF_HEADERS,
      data: {
        version,
        entries: { SOAP: "架空の受付から作成した下書き", 残薬: "検証用の残薬記録" },
      },
    });
    expect(withOtherEntry.ok()).toBe(true);
    await expect(page.getByRole("button", { name: "下書きを保存" })).toBeEnabled();
    await page.reload();
    await page.getByRole("tab", { name: "患者氏名検索" }).click();
    const reloadedSearchPanel = page.getByRole("tabpanel", { name: "患者氏名検索" });
    await reloadedSearchPanel.getByRole("textbox", { name: /患者氏名/ }).fill("けんしょう");
    await reloadedSearchPanel.getByRole("button", { name: "患者を検索" }).click();
    await reloadedSearchPanel.getByRole("button", { name: "選択" }).first().click();
    await reception.click();
    await expect(note).toHaveValue("架空の受付から作成した下書き");
    await note.fill("追記した下書き");
    const edited = page.waitForResponse(
      (response) => response.request().method() === "PUT" && response.url() === saved.url(),
    );
    await page.getByRole("button", { name: "下書きを保存" }).click();
    expect((await edited).ok()).toBe(true);
    const history = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/patient-history`,
      { headers: CSRF_HEADERS, data: { patient_id: patientId } },
    );
    expect(history.ok()).toBe(true);
    const result = (await history.json()) as {
      events: { id: string; draft: Record<string, string> | null }[];
    };
    expect(result.events.find((event) => event.id === id)?.draft).toEqual({
      SOAP: "追記した下書き",
      残薬: "検証用の残薬記録",
    });
  });
});

/**
 * 対応ユースケース・仕様:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md
 * - docs/pharmacy/01-organization/doc-impl-gap-review.md (A-14)
 * - docs/pharmacy/01-organization/tenant-access.md (店舗境界: NSIPS 差分確認と関連・引継ぎの店舗外遮断)
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/handover-medication-follow-up.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/link-patient-care-events.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/reconfirm-nsips-difference.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md
 * このテストは NSIPS 差分確認と関連・引継ぎの店舗境界を検証する。1件目のテストが A-14 の原記載保持を検証する。
 */
test("NSIPS差分確認の再完了と関連・引継ぎが店舗境界に従う", async ({ page }) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("med-nsips");
  const patientId = `med-nsips-patient-${tenant.corporationKey}`;
  const writerLoginId = `med-nsips-writer-${tenant.corporationKey}`;
  const writerPassword = `${tenant.password}Changed1`;
  const request = page.request;

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeA = "";
  let storeB = "";
  let firstEvent = "";
  let secondEvent = "";
  await test.step("2店舗・2イベントを確定済みで用意する", async () => {
    await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
    const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `薬歴店舗-${tenant.corporationKey}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const brandId = ((await brand.json()) as { id: string }).id;
    for (const suffix of ["A", "B"]) {
      const store = await request.post("/api/stores", {
        headers: CSRF_HEADERS,
        data: {
          name: `薬歴店舗${suffix}-${tenant.corporationKey}`,
          corporation_id: tenant.tenantId,
          brand_id: brandId,
          business_status: "open",
          effective_from: "2025-01-01",
        },
      });
      expect(store.status(), await store.text()).toBe(201);
      if (suffix === "A") {
        storeA = ((await store.json()) as { id: string }).id;
      } else {
        storeB = ((await store.json()) as { id: string }).id;
      }
    }

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: tenant.loginId,
      password: tenant.password,
    });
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
    const writer = (await staff.json()) as { user_id: string; id: string };
    const qualification = await request.post(`/api/tenant/staff/${writer.id}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "保険薬剤師",
        identifier: "検証用資格番号",
        experience_years: "1",
        valid_from: "2025-01-01",
        valid_to: null,
      },
    });
    expect(qualification.status(), await qualification.text()).toBe(201);
    for (const store of [storeA, storeB]) {
      for (const operation of [
        "medication_history_write",
        "medication_history_read",
        "medication_history_confirm",
      ]) {
        const grant = await request.post(
          `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
          { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: store } },
        );
        expect(grant.status(), await grant.text()).toBe(200);
      }
    }

    seedCarePatientProfile(tenant.tenantId, patientId, {
      fullName: "関連 確認",
      fullNameKana: "カンレン カクニン",
      birthDate: "1988-03-20",
      sex: "female",
    });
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

    for (const [index, store] of [storeA, storeA].entries()) {
      // 2件目は1件目より過去の発生時刻にする。作成順と発生時刻順を逆転させても
      // 一覧の並びが発生時刻順で決定論的になることを検証するため（同時刻だと順序が非決定性になる）。
      const created = await request.post(`/api/tenant/medication-history/stores/${store}/events`, {
        headers: CSRF_HEADERS,
        data: {
          patient_id: patientId,
          event_type_id: "prescription",
          occurred_at: index === 0 ? "2026-01-01T10:00:00+09:00" : "2026-01-01T09:00:00+09:00",
        },
      });
      expect(created.status(), await created.text()).toBe(201);
      const eventId = ((await created.json()) as { id: string }).id;
      const drafted = await request.put(
        `/api/tenant/medication-history/stores/${store}/events/${eventId}/draft`,
        { headers: CSRF_HEADERS, data: { version: 1, entries: { SOAP: `相談${index}` } } },
      );
      expect(drafted.status(), await drafted.text()).toBe(200);
      const confirmed = await request.post(
        `/api/tenant/medication-history/stores/${store}/events/${eventId}/confirm`,
        { headers: CSRF_HEADERS, data: { version: 2 } },
      );
      expect(confirmed.status(), await confirmed.text()).toBe(200);
      if (index === 0) {
        firstEvent = eventId;
      } else {
        secondEvent = eventId;
      }
    }
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("NSIPS変更の反映と差分確認の再完了を行う", async () => {
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: writerLoginId,
      password: writerPassword,
    });
    const changed = await request.post(
      `/api/tenant/medication-history/stores/${storeA}/events/${firstEvent}/nsips-change`,
      { headers: CSRF_HEADERS, data: { receipt_version: 1, base_version: 3 } },
    );
    expect(changed.status(), await changed.text()).toBe(200);
    expect((await changed.json()) as { reopen_pending: boolean }).toEqual(
      expect.objectContaining({ reopen_pending: true }),
    );
    const done = await request.post(
      `/api/tenant/medication-history/stores/${storeA}/events/${firstEvent}/nsips-recomplete`,
      { headers: CSRF_HEADERS, data: { receipt_version: 1, base_version: 4 } },
    );
    expect(done.status(), await done.text()).toBe(200);
    expect((await done.json()) as { reopen_pending: boolean }).toEqual(
      expect.objectContaining({ reopen_pending: false }),
    );
  });

  await test.step("イベント関連と店舗間引継ぎを行い権限外を拒否する", async () => {
    const linked = await request.post(
      `/api/tenant/medication-history/stores/${storeA}/event-links`,
      {
        headers: CSRF_HEADERS,
        data: {
          source_event_id: firstEvent,
          target_event_id: secondEvent,
          relation_type: "related",
        },
      },
    );
    expect(linked.status(), await linked.text()).toBe(201);
    const duplicate = await request.post(
      `/api/tenant/medication-history/stores/${storeA}/event-links`,
      {
        headers: CSRF_HEADERS,
        data: {
          source_event_id: firstEvent,
          target_event_id: secondEvent,
          relation_type: "related",
        },
      },
    );
    expect(duplicate.status(), await duplicate.text()).toBe(409);

    const handed = await request.post(
      `/api/tenant/medication-history/stores/${storeB}/follow-up-handovers`,
      {
        headers: CSRF_HEADERS,
        data: {
          source_event_id: firstEvent,
          event_type_id: "follow_up",
          occurred_at: "2026-01-02T10:00:00+09:00",
        },
      },
    );
    expect(handed.status(), await handed.text()).toBe(201);
    const handover = (await handed.json()) as { receiving_event_id: string };
    expect(handover.receiving_event_id).not.toBe(firstEvent);

    const unrelated = await request.post(
      "/api/tenant/medication-history/stores/unknown-store/event-links",
      {
        headers: CSRF_HEADERS,
        data: {
          source_event_id: firstEvent,
          target_event_id: secondEvent,
          relation_type: "related",
        },
      },
    );
    expect([403, 404]).toContain(unrelated.status());
    const sameStore = await request.post(
      `/api/tenant/medication-history/stores/${storeA}/follow-up-handovers`,
      {
        headers: CSRF_HEADERS,
        data: {
          source_event_id: firstEvent,
          event_type_id: "follow_up",
          occurred_at: "2026-01-02T10:00:00+09:00",
        },
      },
    );
    expect(sameStore.status(), await sameStore.text()).toBe(422);
  });

  await test.step("画面でNSIPS状態と関連・引継ぎ結果を確認する", async () => {
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(writerLoginId);
    await login.locator('input[name="password"]').fill(writerPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    const medicationUrl = (store: string) => `/tenant/medication-history?storeId=${store}`;
    const storeSelect = page.getByRole("combobox", { name: "店舗" });
    const browserSearchRequests: string[] = [];
    page.on("request", (outgoing) => {
      if (outgoing.url().includes("/patient-history")) browserSearchRequests.push(outgoing.url());
    });

    await page.goto(medicationUrl("outside-store"));
    await expect(page.getByText(/指定された店舗の薬歴を閲覧できません/)).toBeVisible();
    await expect(page.getByRole("tab", { name: "患者氏名検索" })).toHaveCount(0);
    expect(browserSearchRequests).toHaveLength(0);

    await page.goto(medicationUrl(storeA));
    await expect(storeSelect).toHaveText(/薬歴店舗A/);
    await storeSelect.click();
    await page.getByRole("option", { name: /薬歴店舗B/ }).click();
    await expect(page).toHaveURL(medicationUrl(storeB));
    await expect(storeSelect).toHaveText(/薬歴店舗B/);
    await page.reload();
    await expect(storeSelect).toHaveText(/薬歴店舗B/);
    await page.goBack();
    await expect(page).toHaveURL(medicationUrl(storeA));
    await expect(storeSelect).toHaveText(/薬歴店舗A/);
    await page.goForward();
    await expect(storeSelect).toHaveText(/薬歴店舗B/);

    await page.goto("/tenant/medication-history");
    await expect(page.getByRole("tab", { name: "患者氏名検索" })).toHaveCount(0);
    await storeSelect.click();
    await page.getByRole("option", { name: /薬歴店舗A/ }).click();
    await expect(page).toHaveURL(medicationUrl(storeA));

    await expect(page.getByRole("textbox", { name: "患者ID" })).toHaveCount(0);
    await page.getByRole("tab", { name: "患者氏名検索" }).click();
    const searchPanel = page.getByRole("tabpanel", { name: "患者氏名検索" });
    await searchPanel.getByRole("textbox", { name: /患者氏名/ }).fill("関連 確認");
    await searchPanel.getByRole("button", { name: "患者を検索" }).click();
    const historyLoaded = page.waitForResponse(
      (response) =>
        response
          .url()
          .includes(`/api/tenant/medication-history/stores/${storeA}/patient-history`) &&
        response.request().method() === "POST",
    );
    await searchPanel.getByRole("button", { name: "選択" }).first().click();
    await historyLoaded;
    const targetEventButton = page.getByRole("button", { name: /処方箋受付.*確定済み/ }).first();
    await expect(targetEventButton).toBeVisible({ timeout: 15_000 });
    await targetEventButton.click();
    await expect(targetEventButton).toHaveAttribute("aria-pressed", "true", { timeout: 15_000 });
    await expect(page.getByText("受信版: 1").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(`${firstEvent} → ${secondEvent}（related）`)).toBeVisible();
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/view-todays-patients.md
 * 初期表示の本日の患者一覧・1行1イベント・共通識別項目・内部患者ID非露出・未来予定抑止を検証する。
 */
test("本日の患者一覧が初期表示され1行1イベントと内部患者ID非露出で業務開始できる", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("med-daily");
  const patientId = `med-daily-secret-${tenant.corporationKey}`;
  const writerLoginId = `med-daily-writer-${tenant.corporationKey}`;
  const writerPassword = `${tenant.password}Changed1`;
  const request = page.request;

  const formatJstDate = (offsetDays = 0) => {
    const base = new Date(Date.now() + offsetDays * 86_400_000);
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Tokyo",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(base);
  };
  const todayJst = formatJstDate(0);
  const tomorrowJst = formatJstDate(1);

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeId = "";
  await test.step("当日2イベントと翌日フォロー予定を用意する", async () => {
    await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
    const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `当日一覧店舗-${tenant.corporationKey}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name: `当日一覧店舗-${tenant.corporationKey}`,
        corporation_id: tenant.tenantId,
        brand_id: ((await brand.json()) as { id: string }).id,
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
    const staff = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "当日",
        given_name: "確認者",
        login_id: writerLoginId,
        password: tenant.password,
      },
    });
    expect(staff.status(), await staff.text()).toBe(201);
    const writer = (await staff.json()) as { user_id: string; id: string };
    const qualification = await request.post(`/api/tenant/staff/${writer.id}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "保険薬剤師",
        identifier: "DAILY-Q-01",
        experience_years: "2",
        valid_from: "2025-01-01",
        valid_to: null,
      },
    });
    expect(qualification.status(), await qualification.text()).toBe(201);
    for (const operation of [
      "medication_history_read",
      "medication_history_write",
      "medication_history_confirm",
    ]) {
      const grant = await request.post(
        `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
        { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: storeId } },
      );
      expect(grant.status(), await grant.text()).toBe(200);
    }

    seedCarePatientProfile(tenant.tenantId, patientId, {
      fullName: "山田 太郎",
      fullNameKana: "ヤマダ タロウ",
      birthDate: "1990-05-10",
      sex: "male",
      hasOngoingPrecaution: true,
    });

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

    const nowMs = Date.now();
    const jstDayStartMs = Date.parse(`${todayJst}T00:00:00+09:00`);
    const safeOffsetIso = (secondsAgo: number) =>
      new Date(Math.max(jstDayStartMs, nowMs - secondsAgo * 1000)).toISOString();

    const prescription = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/events`,
      {
        headers: CSRF_HEADERS,
        data: {
          patient_id: patientId,
          event_type_id: "prescription",
          occurred_at: safeOffsetIso(5),
        },
      },
    );
    expect(prescription.status(), await prescription.text()).toBe(201);
    const prescriptionId = ((await prescription.json()) as { id: string }).id;
    const drafted = await request.put(
      `/api/tenant/medication-history/stores/${storeId}/events/${prescriptionId}/draft`,
      { headers: CSRF_HEADERS, data: { version: 1, entries: { SOAP: "本日下書き" } } },
    );
    expect(drafted.status(), await drafted.text()).toBe(200);

    const consultation = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/events`,
      {
        headers: CSRF_HEADERS,
        data: {
          patient_id: patientId,
          event_type_id: "in_person",
          occurred_at: safeOffsetIso(120),
        },
      },
    );
    expect(consultation.status(), await consultation.text()).toBe(201);

    const tomorrowPlan = await request.post(
      `/api/tenant/medication-history/stores/${storeId}/events`,
      {
        headers: CSRF_HEADERS,
        data: {
          patient_id: patientId,
          event_type_id: "follow_up",
          scheduled_at: `${tomorrowJst}T10:00:00+09:00`,
        },
      },
    );
    expect(tomorrowPlan.status(), await tomorrowPlan.text()).toBe(201);
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("初期表示と未来日切替をブラウザで確認する", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(writerLoginId);
    await login.locator('input[name="password"]').fill(writerPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/medication-history?storeId=${storeId}`);
    const panel = page.getByRole("region", { name: "本日の患者一覧" });
    await expect(page.getByRole("textbox", { name: "患者ID" })).toHaveCount(0);
    await expect(panel.getByRole("heading", { name: "本日の患者一覧" })).toBeVisible();
    await expect(panel.getByText("2件")).toBeVisible();
    await expect(panel.getByRole("button", { name: "薬歴を開く" })).toHaveCount(2);
    await expect(panel.getByText("山田 太郎").first()).toBeVisible();
    await expect(panel.getByText("ヤマダ タロウ").first()).toBeVisible();
    await expect(panel.getByText("1990-05-10").first()).toBeVisible();
    await expect(panel.getByText("男性").first()).toBeVisible();
    await expect(panel.getByText("下書き中")).toBeVisible();
    await expect(panel.getByText("未記載")).toBeVisible();
    expect(await panel.innerHTML()).not.toContain(patientId);

    await panel
      .locator("tr", { hasText: "下書き中" })
      .getByRole("button", { name: "薬歴を開く" })
      .click();
    const identity = page.getByRole("region", { name: "患者識別情報" });
    await expect(identity).toBeVisible();
    await expect(page.getByRole("textbox", { name: "記載内容" })).toHaveValue("本日下書き");
    expect(await identity.innerHTML()).not.toContain(patientId);

    const dateInput = panel.getByLabel("対象日");
    await dateInput.fill(tomorrowJst);
    await expect(panel.getByText("1件")).toBeVisible();
    await expect(panel.getByText(/未来日の予定イベントのみ表示/)).toBeVisible();
    await panel.getByRole("button", { name: "薬歴を開く" }).first().click();
    await expect(page.getByText(/未来予定のイベント/)).toBeVisible();
    await expect(page.getByRole("button", { name: "下書きを保存" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "確定する" })).toHaveCount(0);
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/import-demo-nsips-reception.md
 * 患者氏名検索（漢字/カナ/空白揺れ/補助条件/2文字未満抑止/他法人除外/ID非露出）と
 * 患者選択方式の架空NSIPS取込（patientId省略成功・不一致拒否）を検証する。
 */
test("患者氏名検索と患者選択方式の架空NSIPS取込で内部患者IDを露出せず操作できる", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["med-search-a", "med-search-b"]);
  const targetPatientId = `med-search-secret-${tenantA.corporationKey}`;
  const foreignPatientId = `med-search-foreign-${tenantB.corporationKey}`;
  const writerLoginId = `med-search-writer-${tenantA.corporationKey}`;
  const writerPassword = `${tenantA.password}Changed1`;
  const request = page.request;

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeA = "";
  let storeB = "";
  await test.step("自法人2店舗と他法人患者・過去薬歴を用意する", async () => {
    await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
    const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `検索薬局-${tenantA.corporationKey}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const brandId = ((await brand.json()) as { id: string }).id;
    for (const suffix of ["本店", "支店"]) {
      const store = await request.post("/api/stores", {
        headers: CSRF_HEADERS,
        data: {
          name: `${suffix}-${tenantA.corporationKey}`,
          corporation_id: tenantA.tenantId,
          brand_id: brandId,
          business_status: "open",
          effective_from: "2025-01-01",
        },
      });
      expect(store.status(), await store.text()).toBe(201);
      if (suffix === "本店") storeA = ((await store.json()) as { id: string }).id;
      else storeB = ((await store.json()) as { id: string }).id;
    }

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    });
    const staff = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "検索",
        given_name: "担当",
        login_id: writerLoginId,
        password: tenantA.password,
      },
    });
    expect(staff.status(), await staff.text()).toBe(201);
    const writer = (await staff.json()) as { user_id: string; id: string };
    for (const store of [storeA, storeB]) {
      for (const operation of ["medication_history_read", "medication_history_write"]) {
        const grant = await request.post(
          `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
          { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: store } },
        );
        expect(grant.status(), await grant.text()).toBe(200);
      }
    }

    seedCarePatientProfile(tenantA.tenantId, targetPatientId, {
      fullName: "佐藤　花子",
      fullNameKana: "サトウ ハナコ",
      birthDate: "1985-08-20",
      sex: "female",
    });
    seedCarePatientProfile(tenantB.tenantId, foreignPatientId, {
      fullName: "佐藤 別法人",
      fullNameKana: "サトウ ベツホウジン",
      birthDate: "1985-08-20",
      sex: "female",
    });

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: writerLoginId,
      password: tenantA.password,
    });
    const changed = await request.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: tenantA.password, new_password: writerPassword },
    });
    expect(changed.status(), await changed.text()).toBe(200);

    const pastEvent = await request.post(`/api/tenant/medication-history/stores/${storeB}/events`, {
      headers: CSRF_HEADERS,
      data: {
        patient_id: targetPatientId,
        event_type_id: "prescription",
        occurred_at: "2026-06-10T10:00:00+09:00",
      },
    });
    expect(pastEvent.status(), await pastEvent.text()).toBe(201);
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("検索条件・ID非露出・記録元店舗名・NSIPS省略取込と不一致拒否を確認する", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").fill(writerLoginId);
    await login.locator('input[name="password"]').fill(writerPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/medication-history?storeId=${storeA}`);
    await expect(page.getByRole("textbox", { name: "患者ID" })).toHaveCount(0);
    await page.getByRole("tab", { name: "患者氏名検索" }).click();
    const searchPanel = page.getByRole("tabpanel", { name: "患者氏名検索" });
    const nameInput = searchPanel.getByRole("textbox", { name: /患者氏名/ });

    // 2文字未満拒否
    await nameInput.fill("　佐　");
    await searchPanel.getByRole("button", { name: "患者を検索" }).click();
    await expect(searchPanel.getByRole("alert")).toContainText("2文字以上");

    // ひらがな・空白揺れで自法人候補のみ表示（他法人除外・内部ID非露出）
    await nameInput.fill("さとうはなこ");
    await searchPanel.getByRole("button", { name: "患者を検索" }).click();
    await expect(searchPanel.getByText("佐藤　花子")).toBeVisible();
    await expect(searchPanel.getByText("サトウ ハナコ")).toBeVisible();
    await expect(searchPanel.getByText("1985-08-20")).toBeVisible();
    await expect(searchPanel.getByText("女性")).toBeVisible();
    await expect(searchPanel.getByText(/支店/)).toBeVisible();
    await expect(searchPanel.getByText("佐藤 別法人")).toHaveCount(0);
    expect(await searchPanel.innerHTML()).not.toContain(targetPatientId);
    expect(await searchPanel.innerHTML()).not.toContain(foreignPatientId);

    // 患者選択後に他店舗の記録元店舗名付き過去イベントが見える
    await searchPanel.getByRole("button", { name: "選択" }).first().click();
    await expect(
      page.getByRole("button", { name: new RegExp(`処方箋受付.*支店-${tenantA.corporationKey}`) }),
    ).toBeVisible();
    expect(await page.locator("main").innerHTML()).not.toContain(targetPatientId);

    // 新構造 JSON の架空 NSIPS を取り込める
    const nsipsField = page.getByRole("textbox", { name: "架空のNSIPS受付データ" });
    await nsipsField.fill(
      JSON.stringify({
        file_name: "A_20260611-0001.json",
        patient: {
          insurance_symbol: "1234",
          insurance_number: "999001",
          name: "検証 太郎",
          kana: "ケンショウ タロウ",
          date_of_birth: "1990-01-01",
          sex: "male",
          address: "東京都千代田区千代田1-1",
        },
        prescription: {
          institution_name: "サンプル内科クリニック",
          department_name: "内科",
          prescriber_name: "佐藤 花子",
          prescription_date: "2026-06-11",
          dispensing_date: "2026-06-11",
          rp_groups: [
            {
              rp_number: 1,
              dosage_form_code: "1",
              usage_name: "1日3回 毎食後",
              dispensing_quantity: 14,
              drugs: [
                {
                  drug_code: "620000001",
                  drug_name: "アムロジピン錠5mg",
                  dosage: "1錠",
                  days_supply: 14,
                },
              ],
            },
          ],
        },
        billing: { points: [] },
      }),
    );
    await page.getByRole("button", { name: "架空の受付を取り込む" }).click();
    await expect(page.getByRole("button", { name: /処方箋受付.*2026-06-11/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    // 旧 demo v1 JSON はスキーマ違反（422）として拒否される
    await nsipsField.fill(
      JSON.stringify({
        format: "pharmacy-demo-nsips/v1",
        receiptId: "demo-mismatch-e2e-01",
        patientId: "wrong-patient-id",
        receivedAt: "2026-06-12T10:00:00+09:00",
      }),
    );
    const mismatchRes = page.waitForResponse((res) => res.url().includes("/nsips-import"));
    await page.getByRole("button", { name: "架空の受付を取り込む" }).click();
    expect((await mismatchRes).status()).toBe(422);
    await expect(page.getByRole("button", { name: /処方箋受付.*2026-06-12/ })).toHaveCount(0);
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/confirm-medication-history.md
 * 不足項目がある薬歴は確認なしで確定せず、担当者が戻るか明示確認して確定する。
 */
test("記載不足の薬歴は確認後にだけ確定できる", async ({ page }) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("med-confirm-missing");
  const patientId = `med-confirm-patient-${tenant.corporationKey}`;
  const writerLoginId = `med-confirm-writer-${tenant.corporationKey}`;
  const writerPassword = `${tenant.password}Changed1`;
  const request = page.request;
  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `記載不足確認-${tenant.corporationKey}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `記載不足確認-${tenant.corporationKey}`,
      corporation_id: tenant.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  await apiLogin({
    scope_type: "tenant",
    tenant_id: tenant.tenantId,
    login_id: tenant.loginId,
    password: tenant.password,
  });
  const settings = await request.put("/api/tenant/medication-history/settings/corporation", {
    headers: CSRF_HEADERS,
    data: {
      version: null,
      checklists: { prescription: ["O"] },
      nsips_change_policy: "reopen",
    },
  });
  expect(settings.status(), await settings.text()).toBe(200);
  const staff = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "検証",
      given_name: "薬剤師",
      login_id: writerLoginId,
      password: tenant.password,
    },
  });
  expect(staff.status(), await staff.text()).toBe(201);
  const writer = (await staff.json()) as { user_id: string; id: string };
  const qualification = await request.post(`/api/tenant/staff/${writer.id}/qualifications`, {
    headers: CSRF_HEADERS,
    data: {
      kind: "保険薬剤師",
      identifier: `検証資格-${tenant.corporationKey}`,
      experience_years: "1",
      valid_from: "2025-01-01",
      valid_to: null,
    },
  });
  expect(qualification.status(), await qualification.text()).toBe(201);
  for (const operation of [
    "medication_history_write",
    "medication_history_read",
    "medication_history_confirm",
  ]) {
    const grant = await request.post(
      `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
      { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: storeId } },
    );
    expect(grant.status(), await grant.text()).toBe(200);
  }
  seedCarePatientProfile(tenant.tenantId, patientId, {
    fullName: "確認 太郎",
    fullNameKana: "カクニン タロウ",
    birthDate: "1990-01-15",
    sex: "male",
  });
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
  const created = await request.post(`/api/tenant/medication-history/stores/${storeId}/events`, {
    headers: CSRF_HEADERS,
    data: {
      patient_id: patientId,
      event_type_id: "prescription",
      occurred_at: new Date().toISOString(),
    },
  });
  expect(created.status(), await created.text()).toBe(201);
  const eventId = ((await created.json()) as { id: string }).id;
  const drafted = await request.put(
    `/api/tenant/medication-history/stores/${storeId}/events/${eventId}/draft`,
    { headers: CSRF_HEADERS, data: { version: 1, entries: { SOAP: "服薬状況を確認した" } } },
  );
  expect(drafted.status(), await drafted.text()).toBe(200);
  await request.post("/api/auth/logout", { headers: CSRF_HEADERS });

  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
  await login.getByLabel("ユーザーID").fill(writerLoginId);
  await login.locator('input[name="password"]').fill(writerPassword);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await page.goto(`/tenant/medication-history?storeId=${storeId}`);
  const searchPanel = page.getByRole("tabpanel", { name: "患者氏名検索" });
  await page.getByRole("tab", { name: "患者氏名検索" }).click();
  await searchPanel.getByRole("textbox", { name: /患者氏名/ }).fill("確認 太郎");
  await searchPanel.getByRole("button", { name: "患者を検索" }).click();
  await searchPanel.getByRole("button", { name: "選択" }).first().click();
  await page
    .getByRole("button", { name: /処方箋受付/ })
    .first()
    .click();

  const confirmResponse = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/confirm"),
  );
  await page.getByRole("button", { name: "確定する" }).click();
  const firstConfirm = await confirmResponse;
  expect(firstConfirm.status()).toBe(409);
  await expect(page.getByRole("dialog", { name: "記載不足の確認" })).toBeVisible();
  await page
    .getByRole("dialog", { name: "記載不足の確認" })
    .getByRole("button", {
      name: "記載に戻る",
    })
    .click();
  await expect(page.getByRole("dialog", { name: "記載不足の確認" })).toHaveCount(0);

  await page.getByRole("button", { name: "確定する" }).click();
  const secondDialog = page.getByRole("dialog", { name: "記載不足の確認" });
  await expect(secondDialog).toBeVisible();
  const acknowledgedResponse = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/confirm"),
  );
  await secondDialog
    .getByRole("button", {
      name: "不足を確認して確定する",
    })
    .click();
  const acknowledged = await acknowledgedResponse;
  expect(acknowledged.status()).toBe(200);
  await expect(page.getByText("確定済み").first()).toBeVisible();
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/search-medication-history-by-drug.md
 * 薬品名横断検索（処方・調剤／頭書き併用薬／薬歴内併用薬・OTC の3区分、期間逆転拒否、
 * 他法人除外、内部患者ID非露出、結果選択から詳細・記録元店舗名確認）を検証する。
 */
test("薬品名横断検索で3区分を横断取得し期間境界・ID非露出を守って詳細を確認できる", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["med-drug-a", "med-drug-b"]);
  const dispPatientId = `med-drug-disp-${tenantA.corporationKey}`;
  const profPatientId = `med-drug-prof-${tenantA.corporationKey}`;
  const foreignPatientId = `med-drug-foreign-${tenantB.corporationKey}`;
  const writerLoginId = `med-drug-writer-${tenantA.corporationKey}`;
  const writerPassword = `${tenantA.password}Changed1`;
  const request = page.request;

  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };

  let storeA = "";
  let storeB = "";
  const formatJstDate = (offsetDays = 0) => {
    const base = new Date(Date.now() + offsetDays * 86_400_000);
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Tokyo",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(base);
  };
  const todayJst = formatJstDate(0);
  const tenDaysAgo = formatJstDate(-10);

  await test.step("3区分（処方・調剤／頭書き併用薬／薬歴内OTC）と他法人データを用意する", async () => {
    await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
    const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
      headers: CSRF_HEADERS,
      data: { name: `薬品検索薬局-${tenantA.corporationKey}` },
    });
    expect(brand.status(), await brand.text()).toBe(201);
    const brandId = ((await brand.json()) as { id: string }).id;
    for (const suffix of ["本店", "支店"]) {
      const store = await request.post("/api/stores", {
        headers: CSRF_HEADERS,
        data: {
          name: `${suffix}-${tenantA.corporationKey}`,
          corporation_id: tenantA.tenantId,
          brand_id: brandId,
          business_status: "open",
          effective_from: "2025-01-01",
        },
      });
      expect(store.status(), await store.text()).toBe(201);
      if (suffix === "本店") storeA = ((await store.json()) as { id: string }).id;
      else storeB = ((await store.json()) as { id: string }).id;
    }

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: tenantA.loginId,
      password: tenantA.password,
    });
    const staff = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "薬品",
        given_name: "検索者",
        login_id: writerLoginId,
        password: tenantA.password,
      },
    });
    expect(staff.status(), await staff.text()).toBe(201);
    const writer = (await staff.json()) as { user_id: string; id: string };
    for (const store of [storeA, storeB]) {
      for (const operation of ["medication_history_read", "medication_history_write"]) {
        const grant = await request.post(
          `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
          { headers: CSRF_HEADERS, data: { operation, target_scope: "store", store_id: store } },
        );
        expect(grant.status(), await grant.text()).toBe(200);
      }
    }

    seedCarePatientProfile(tenantA.tenantId, dispPatientId, {
      fullName: "処方 太郎",
      fullNameKana: "ショホウ タロウ",
      birthDate: "1980-04-01",
      sex: "male",
    });
    seedCarePatientProfile(tenantA.tenantId, profPatientId, {
      fullName: "頭書 花子",
      fullNameKana: "トウショ ハナコ",
      birthDate: "1990-08-15",
      sex: "female",
      concomitantMedications: [
        {
          brand_name: "ロキソニンS",
          generic_name: "ロキソプロフェン",
          ingredient_name: "ロキソプロフェンナトリウム",
        },
      ],
    });
    seedCarePatientProfile(tenantB.tenantId, foreignPatientId, {
      fullName: "他法人 患者",
      fullNameKana: "タホウジン カンジャ",
      birthDate: "1990-08-15",
      sex: "male",
      concomitantMedications: [{ brand_name: "ロキソニン錠60mg" }],
    });

    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantA.tenantId,
      login_id: writerLoginId,
      password: tenantA.password,
    });
    const changed = await request.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: tenantA.password, new_password: writerPassword },
    });
    expect(changed.status(), await changed.text()).toBe(200);

    const eventRes = await request.post(`/api/tenant/medication-history/stores/${storeB}/events`, {
      headers: CSRF_HEADERS,
      data: {
        patient_id: dispPatientId,
        event_type_id: "prescription",
        occurred_at: `${tenDaysAgo}T10:00:00+09:00`,
        dispensed_medications: [
          {
            brand_name: "ロキソニン錠60mg",
            generic_name: "ロキソプロフェンNa錠",
            ingredient_name: "ロキソプロフェンナトリウム水和物",
          },
        ],
      },
    });
    expect(eventRes.status(), await eventRes.text()).toBe(201);
    const eventId = ((await eventRes.json()) as { id: string }).id;
    const draftRes = await request.put(
      `/api/tenant/medication-history/stores/${storeB}/events/${eventId}/draft`,
      {
        headers: CSRF_HEADERS,
        data: { version: 1, entries: { OTC: "市販のロキソニンパップを併用" } },
      },
    );
    expect(draftRes.status(), await draftRes.text()).toBe(200);
    await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  });

  await test.step("薬品名検索タブで3区分一致・期間逆転抑止・ID非露出を確認する", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").fill(writerLoginId);
    await login.locator('input[name="password"]').fill(writerPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });

    await page.goto(`/tenant/medication-history?storeId=${storeA}`);
    await page.getByRole("tab", { name: "薬品名検索" }).click();
    const panel = page.getByRole("tabpanel", { name: "薬品名検索" });
    const drugInput = panel.getByRole("textbox", { name: /薬品名/ });
    const startInput = panel.getByLabel("開始日");
    const endInput = panel.getByLabel("終了日");

    await drugInput.fill("ろきそにん");
    await startInput.fill(todayJst);
    await endInput.fill(tenDaysAgo);
    await panel.getByRole("button", { name: "薬品名で検索" }).click();
    await expect(panel.getByRole("alert")).toContainText("開始日");

    await startInput.fill(tenDaysAgo);
    await endInput.fill(todayJst);
    await panel.getByRole("button", { name: "薬品名で検索" }).click();
    await expect(panel.getByText("3件")).toBeVisible();
    await expect(panel.getByText("処方・調剤")).toBeVisible();
    await expect(panel.getByText("頭書き併用薬")).toBeVisible();
    await expect(panel.getByText("薬歴内併用薬・OTC")).toBeVisible();
    await expect(panel.getByText("他法人 患者")).toHaveCount(0);
    expect(await panel.innerHTML()).not.toContain(dispPatientId);
    expect(await panel.innerHTML()).not.toContain(profPatientId);
    expect(await panel.innerHTML()).not.toContain(foreignPatientId);

    await panel.getByRole("button", { name: /処方 太郎.*処方・調剤.*薬歴を開く/ }).click();
    await expect(
      page.getByRole("button", { name: new RegExp(`処方箋受付.*支店-${tenantA.corporationKey}`) }),
    ).toBeVisible();
    expect(await page.locator("main").innerHTML()).not.toContain(dispPatientId);
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/search-medication-history-by-text.md
 */
test("本文検索で有効な薬歴を見つけて詳細を確認できる", async ({ page }) => {
  test.setTimeout(120_000);
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["med-text-a", "med-text-b"]);
  const request = page.request;
  const post = async (url: string, data: object, status: number) => {
    const response = await request.post(url, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response.json() as Promise<{ id: string; user_id: string; version: number }>;
  };
  const records =
    await test.step("両法人に一致する本文を保存し、自法人の旧記載を確定訂正する", async () => {
      const seeded: {
        storeId: string;
        patientId: string;
        eventId: string;
        login: string;
        password: string;
      }[] = [];
      for (const tenant of [tenantA, tenantB]) {
        const own = tenant === tenantA;
        await post(
          "/api/auth/login",
          { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
          200,
        );
        const brand = await post(
          `/api/corporations/${tenant.tenantId}/store-brands`,
          { name: "本文検索薬局" },
          201,
        );
        const store = await post(
          "/api/stores",
          {
            name: "本店",
            corporation_id: tenant.tenantId,
            brand_id: brand.id,
            business_status: "open",
            effective_from: "2025-01-01",
          },
          201,
        );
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
        const login = `writer-${tenant.corporationKey}`;
        const password = `${tenant.password}Changed1`;
        const writer = await post(
          "/api/tenant/staff",
          {
            family_name: "本文",
            given_name: "記録者",
            login_id: login,
            password: tenant.password,
          },
          201,
        );
        await post(
          `/api/tenant/staff/${writer.id}/qualifications`,
          {
            kind: "保険薬剤師",
            identifier: "本文検索検証",
            experience_years: "1",
            valid_from: "2025-01-01",
          },
          201,
        );
        for (const operation of [
          "medication_history_write",
          "medication_history_read",
          "medication_history_confirm",
        ]) {
          await post(
            `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
            { operation, target_scope: "store", store_id: store.id },
            200,
          );
        }
        const patientId = `patient-text-private-${tenant.corporationKey}`;
        seedCarePatientProfile(tenant.tenantId, patientId, {
          fullName: own ? "本文 花子" : "他法人 太郎",
          fullNameKana: own ? "ホンブン ハナコ" : "タホウジン タロウ",
          birthDate: "1990-01-15",
          sex: "female",
        });
        await post(
          "/api/auth/login",
          {
            scope_type: "tenant",
            tenant_id: tenant.tenantId,
            login_id: login,
            password: tenant.password,
          },
          200,
        );
        await post(
          "/api/auth/change-password",
          { current_password: tenant.password, new_password: password },
          200,
        );
        const prefix = `/api/tenant/medication-history/stores/${store.id}/events`;
        const event = await post(
          prefix,
          {
            patient_id: patientId,
            event_type_id: "prescription",
            occurred_at: "2026-01-10T10:00:00+09:00",
          },
          201,
        );
        const draft = await request.put(`${prefix}/${event.id}/draft`, {
          headers: CSRF_HEADERS,
          data: {
            version: event.version,
            entries: { SOAP: own ? "訂正前限定" : "食後 むかつきあり", 残薬: "残薬確認" },
          },
        });
        expect(draft.status(), await draft.text()).toBe(200);
        if (own) {
          const confirmed = await post(`${prefix}/${event.id}/confirm`, { version: 2 }, 200);
          const revision = await post(
            `${prefix}/${event.id}/revisions`,
            {
              kind: "correction",
              entries: { SOAP: "食後 むかつきあり" },
              reason: "聞き取りの訂正",
              base_version: confirmed.version,
            },
            201,
          );
          await post(`${prefix}/${event.id}/revisions/${revision.id}/confirm`, {}, 200);
        }
        seeded.push({ storeId: store.id, patientId, eventId: event.id, login, password });
      }
      await request.post("/api/auth/logout", { headers: CSRF_HEADERS });
      return seeded;
    });

  const [own, foreign] = records;
  if (!own || !foreign) throw new Error("本文検索に使う両法人の記録が必要です。");
  await test.step("AND とフレーズで照合し、訂正前と他法人の記載を除外する", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
    await login.getByLabel("ユーザーID").fill(own.login);
    await login.locator('input[name="password"]').fill(own.password);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant");
    await page.goto(`/tenant/medication-history?storeId=${own.storeId}`);
    await page.getByRole("tab", { name: "本文キーワード検索" }).click();
    const panel = page.getByRole("tabpanel", { name: "本文キーワード検索" });
    const query = panel.getByRole("textbox", { name: "本文キーワード" });
    const submit = panel.getByRole("button", { name: "本文で検索" });
    await query.fill("訂正前限定");
    await submit.click();
    await expect(panel.getByText("該当する薬歴が見つかりませんでした。")).toBeVisible();
    await query.fill('"食後 むかつき" AND 残薬確認');
    await submit.click();
    await expect(panel.getByText("食後 むかつきあり", { exact: true })).toBeVisible();
    await expect(panel.getByText("1件", { exact: true })).toBeVisible();
    await expect(panel.getByText("他法人 太郎")).toHaveCount(0);
    for (const secret of [own.patientId, own.eventId, foreign.patientId, foreign.eventId]) {
      expect(await panel.innerHTML()).not.toContain(secret);
    }
    await panel.getByRole("button", { name: /本文 花子.*処方箋受付.*薬歴を開く/ }).click();
    await expect(page.getByText("訂正後: 食後 むかつきあり").first()).toBeVisible();
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/filter-patients-by-care-status.md
 */
test("業務条件・患者区分抽出で全条件に該当する患者の薬歴を開く", async ({ page }) => {
  test.setTimeout(120_000);
  const tenant = seedIsolatedTenantAdmin("med-status");
  const patientId = `patient-status-private-${tenant.corporationKey}`;
  const otherId = `patient-status-partial-${tenant.corporationKey}`;
  const loginId = `status-writer-${tenant.corporationKey}`;
  const password = `${tenant.password}Changed1`;
  const todayJst = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(new Date());

  const post = async (url: string, data: object, status: number) => {
    const response = await page.request.post(url, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response.json() as Promise<{ id: string; user_id: string }>;
  };
  const { storeId, eventId, followUpId } =
    await test.step("5区分すべてに該当する患者と一部だけ該当する患者を準備する", async () => {
      await post(
        "/api/auth/login",
        { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
        200,
      );
      const brand = await post(
        `/api/corporations/${tenant.tenantId}/store-brands`,
        { name: "区分検証薬局" },
        201,
      );
      const store = await post(
        "/api/stores",
        {
          name: "本店",
          corporation_id: tenant.tenantId,
          brand_id: brand.id,
          business_status: "open",
          effective_from: "2025-01-01",
        },
        201,
      );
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
      const writer = await post(
        "/api/tenant/staff",
        {
          family_name: "区分",
          given_name: "担当",
          login_id: loginId,
          password: tenant.password,
        },
        201,
      );
      for (const operation of ["medication_history_read", "medication_history_write"]) {
        await post(
          `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
          {
            operation,
            target_scope: "store",
            store_id: store.id,
          },
          200,
        );
      }
      seedCarePatientProfile(tenant.tenantId, patientId, {
        fullName: "区分 花子",
        fullNameKana: "クブン ハナコ",
        hasOngoingPrecaution: true,
        primaryPharmacistConsentStoreId: store.id,
        primaryPharmacistConsentFrom: todayJst,
        primaryPharmacistConsentTo: todayJst,
        specificManagementTarget: true,
        specificManagementValidFrom: todayJst,
        specificManagementValidTo: todayJst,
      });
      seedCarePatientProfile(tenant.tenantId, otherId, {
        fullName: "一部 太郎",
        hasOngoingPrecaution: true,
      });
      await post(
        "/api/auth/login",
        {
          scope_type: "tenant",
          tenant_id: tenant.tenantId,
          login_id: loginId,
          password: tenant.password,
        },
        200,
      );
      await post(
        "/api/auth/change-password",
        { current_password: tenant.password, new_password: password },
        200,
      );
      const events = `/api/tenant/medication-history/stores/${store.id}/events`;
      const event = await post(
        events,
        {
          patient_id: patientId,
          event_type_id: "prescription",
          occurred_at: `${todayJst}T00:00:00+09:00`,
        },
        201,
      );
      const followUp = await post(
        events,
        {
          patient_id: patientId,
          event_type_id: "follow_up",
          scheduled_at: `${todayJst}T23:59:59+09:00`,
        },
        201,
      );
      return { storeId: store.id, eventId: event.id, followUpId: followUp.id };
    });

  await test.step("別タブの未選択送信を抑止し、AND 抽出から薬歴を表示する", async () => {
    let requests = 0;
    page.on("request", (request) => {
      if (request.url().endsWith("/patients/filter-by-status")) requests += 1;
    });
    await page.goto(`/tenant/medication-history?storeId=${storeId}`);
    const todayPanel = page.getByRole("tabpanel", { name: "本日の患者一覧" });
    await expect(todayPanel).toBeVisible();
    await expect(todayPanel.getByRole("checkbox", { name: "本日未確定" })).toHaveCount(0);

    const title = "業務条件・患者区分抽出";
    await page.getByRole("tab", { name: title }).click();
    const panel = page.getByRole("tabpanel", { name: title });
    const submit = panel.getByRole("button", { name: "条件で抽出" });
    await submit.click();
    await expect(panel.getByRole("alert")).toHaveText("条件を1つ以上選択してください。");
    expect(requests).toBe(0);

    await panel.getByRole("checkbox", { name: "継続的留意点あり" }).click();
    await submit.click();
    await expect(panel.getByRole("row", { name: /一部 太郎/ })).toBeVisible();
    const labels = [
      "本日未確定",
      "継続的留意点あり",
      "本日フォロー予定",
      "かかりつけ同意中",
      "特定管理指導対象",
    ];
    for (const label of labels.filter((value) => value !== "継続的留意点あり")) {
      await panel.getByRole("checkbox", { name: label }).click();
    }
    await submit.click();
    await expect(panel.getByRole("row", { name: /一部 太郎/ })).toHaveCount(0);
    const row = panel.getByRole("row", { name: /区分 花子/ });
    for (const label of labels) {
      await expect(row.getByText(label, { exact: true })).toBeVisible();
    }
    for (const secret of [patientId, otherId, eventId, followUpId]) {
      expect(await panel.innerHTML()).not.toContain(secret);
    }
    await row.getByRole("button", { name: "区分 花子の薬歴を開く" }).click();
    const identity = page.getByRole("region", { name: "患者識別情報" });
    await expect(identity.getByText("区分 花子", { exact: true })).toBeVisible();
    const history = page.getByRole("region", { name: "薬歴イベントの一覧" });
    await expect(history.getByRole("button", { name: /フォローアップ/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});

/**
 * 対応ユースケース:
 * - docs/pharmacy/05-pharmaceutical-care/use-cases/compare-patient-history-timeline.md
 */
test("店舗横断の履歴を個人設定順に比較し確定時点の頭書きとの差分を確認する", async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1024, height: 900 });
  const tenant = seedIsolatedTenantAdmin("med-comparison");
  const patientId = `private-comparison-patient-${tenant.corporationKey}`;
  const loginId = `compare-writer-${tenant.corporationKey}`;
  const credentials = {
    scope_type: "tenant",
    tenant_id: tenant.tenantId,
    login_id: loginId,
    password: tenant.password,
  };
  const post = async (url: string, data: object, status: number) => {
    const response = await page.request.post(url, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response.json() as Promise<{ id: string; user_id: string }>;
  };

  await post(
    "/api/auth/login",
    { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    200,
  );
  const brand = await post(
    `/api/corporations/${tenant.tenantId}/store-brands`,
    { name: "比較薬局" },
    201,
  );
  const createStore = (name: string) =>
    post(
      "/api/stores",
      {
        name,
        corporation_id: tenant.tenantId,
        brand_id: brand.id,
        business_status: "open",
        effective_from: "2025-01-01",
      },
      201,
    );
  const stores = [await createStore("比較本店"), await createStore("比較支店")] as const;
  await post("/api/auth/login", { ...credentials, login_id: tenant.loginId }, 200);
  const writer = await post(
    "/api/tenant/staff",
    {
      family_name: "比較",
      given_name: "担当",
      login_id: loginId,
      password: tenant.password,
    },
    201,
  );
  await post(
    `/api/tenant/staff/${writer.id}/qualifications`,
    {
      kind: "保険薬剤師",
      identifier: "比較検証用",
      experience_years: "1",
      valid_from: "2025-01-01",
      valid_to: null,
    },
    201,
  );
  const grants = `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`;
  await post(grants, { operation: "personal_settings_manage", target_scope: "self" }, 200);
  for (const store of stores) {
    for (const operation of [
      "medication_history_read",
      "medication_history_write",
      "medication_history_confirm",
    ]) {
      await post(grants, { operation, target_scope: "store", store_id: store.id }, 200);
    }
  }

  seedCarePatientProfile(tenant.tenantId, patientId, {
    fullName: "比較 花子",
    fullNameKana: "ヒカク ハナコ",
  });
  await post("/api/auth/login", credentials, 200);
  await post(
    "/api/auth/change-password",
    {
      current_password: tenant.password,
      new_password: `${tenant.password}Changed1`,
    },
    200,
  );
  for (const [index, store] of [stores[0], stores[1], stores[0], stores[1]].entries()) {
    const endpoint = `/api/tenant/medication-history/stores/${store.id}/events`;
    const event = await post(
      endpoint,
      {
        patient_id: patientId,
        event_type_id: "prescription",
        occurred_at: `2026-01-0${index + 1}T10:00:00+09:00`,
      },
      201,
    );
    const draft = await page.request.put(`${endpoint}/${event.id}/draft`, {
      headers: CSRF_HEADERS,
      data: { version: 1, entries: { SOAP: `比較本文${index + 1}` } },
    });
    expect(draft.status(), await draft.text()).toBe(200);
    await post(`${endpoint}/${event.id}/confirm`, { version: 2 }, 200);
  }
  updateCarePatientAllergies(tenant.tenantId, patientId, ["更新後のアレルギー"]);
  await page.goto(`/tenant/medication-history?storeId=${stores[0].id}`);
  const selectPatient = async () => {
    await page.getByRole("tab", { name: "患者氏名検索" }).click();
    const panel = page.getByRole("tabpanel", { name: "患者氏名検索" });
    await panel.getByRole("textbox", { name: /患者氏名/ }).fill("比較");
    await panel.getByRole("button", { name: "患者を検索" }).click();
    await panel.getByRole("button", { name: "選択" }).click();
  };
  await selectPatient();
  const list = page.getByRole("region", { name: "薬歴イベントの一覧" });
  const records = list.getByRole("button", { name: /処方箋受付/ });
  await expect(records.first()).toContainText("2026-01-04");
  await list.getByRole("button", { name: "古い順" }).click();
  await expect(records.first()).toContainText("2026-01-01");
  await page.reload();
  await selectPatient();
  await expect(list.getByRole("button", { name: "古い順" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(records.first()).toContainText("2026-01-01");
  await records.first().click();
  const diff = page.getByRole("region", { name: "指導当時の頭書きとの差分" });
  await expect(diff.getByText("削除: E2E検証用")).toBeVisible();
  await expect(diff.getByText("追加: 更新後のアレルギー")).toBeVisible();

  const add = list.getByRole("button", { name: "比較に追加" });
  for (let index = 0; index < 3; index += 1) await add.first().click();
  await expect(add).toBeDisabled();
  const comparison = page.getByRole("region", { name: "履歴の並列比較" });
  await expect(comparison.getByRole("article")).toHaveCount(3);
  await expect(comparison.getByText(/比較支店/)).toBeVisible();
  await page.setViewportSize({ width: 767, height: 900 });
  await expect(comparison.getByRole("article")).toHaveCount(2);
  await expect(comparison.getByText("比較本文1")).toHaveCount(0);
  await expect(comparison.getByText("比較本文2")).toBeVisible();
  await expect(comparison.getByText("比較本文3")).toBeVisible();
  await expect(page.getByText(/直近に選択した2件/)).toBeVisible();
  expect(await page.locator("body").innerHTML()).not.toContain(patientId);
});

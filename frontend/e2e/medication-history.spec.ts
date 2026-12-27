import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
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
    await page.getByRole("link", { name: "薬歴業務を開く" }).click();
    await expect(page).toHaveURL(`/tenant/medication-history?storeId=${storeId}`);
    await expect(page.getByRole("combobox", { name: "店舗" })).toBeVisible();
    await page.getByRole("textbox", { name: "患者ID" }).fill(patientId);
    await page.getByRole("button", { name: "薬歴を検索" }).click();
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
        format: "pharmacy-demo-nsips/v1",
        receiptId: "demo-001",
        patientId,
        receivedAt: "2026-01-02T10:00:00+09:00",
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
    await page.getByRole("textbox", { name: "患者ID" }).fill(patientId);
    await page.getByRole("button", { name: "薬歴を検索" }).click();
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
    await expect(page.getByRole("button", { name: "薬歴を検索" })).toHaveCount(0);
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

    await page.getByRole("link", { name: "薬歴業務", exact: true }).click();
    await expect(page).toHaveURL("/tenant/medication-history");
    await expect(page.getByRole("button", { name: "薬歴を検索" })).toHaveCount(0);
    await storeSelect.click();
    await page.getByRole("option", { name: /薬歴店舗A/ }).click();
    await expect(page).toHaveURL(medicationUrl(storeA));

    const patientInput = page.getByRole("textbox", { name: "患者ID" });
    await patientInput.fill(patientId);
    await expect(patientInput).toHaveValue(patientId);
    const historyLoaded = page.waitForResponse(
      (response) =>
        response
          .url()
          .includes(`/api/tenant/medication-history/stores/${storeA}/patient-history`) &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "薬歴を検索" }).click();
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

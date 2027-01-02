import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedCarePatientProfile,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/** 対応ユースケース: docs/pharmacy/05-pharmaceutical-care/use-cases/search-patient-medication-history.md */
test("患者詳細で3カラム表示・受付切替・新規受付・確定・閲覧専用・隠蔽404を確認する", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const tenant = seedIsolatedTenantAdmin("patient-detail");
  const patientId = `patient-detail-internal-${tenant.corporationKey}`;
  const staffLogin = `patient-detail-staff-${tenant.corporationKey}`;
  const staffPassword = `${tenant.password}Next1`;
  const api = "/api/tenant/medication-history";
  // 閲覧専用店舗（B店）自身の受付に登録する監査の確認内容（履歴表示の完了条件に使う）。
  const READONLY_STORE_AUDIT_SUMMARY = "閲覧専用店舗の監査確認済み";

  async function post(path: string, data: Record<string, unknown>, status: number) {
    const response = await page.request.post(path, { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(status);
    return response;
  }

  const setup = await test.step("テナント・店舗・権限・患者・受付を準備する", async () => {
    await post(
      "/api/auth/login",
      { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
      200,
    );
    const brand = await post(
      `/api/corporations/${tenant.tenantId}/store-brands`,
      { name: "患者詳細検証" },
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
    const storeA = await createStore("詳細検証A店");
    const storeB = await createStore("詳細検証B店");

    // B店の休止は、B店自身の受付・処方監査を作成した後で行う（閲覧専用店舗自身の履歴を検証するため）。
    const vendorLoggedOut = await page.request.post("/api/auth/logout", {
      headers: CSRF_HEADERS,
    });
    expect(vendorLoggedOut.status(), await vendorLoggedOut.text()).toBe(204);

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
        family_name: "詳細",
        given_name: "担当",
        login_id: staffLogin,
        password: tenant.password,
      },
      201,
    );
    const writer = (await staff.json()) as { user_id: string; id: string };
    const qualification = await page.request.post(`/api/tenant/staff/${writer.id}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "保険薬剤師",
        identifier: "詳細検証資格番号",
        experience_years: "5",
        valid_from: "2025-01-01",
        valid_to: null,
      },
    });
    expect(qualification.status(), await qualification.text()).toBe(201);
    for (const [storeId, operation] of [
      [storeA, "medication_history_read"],
      [storeA, "medication_history_write"],
      [storeA, "medication_history_confirm"],
      [storeB, "medication_history_read"],
      // 休止前にB店の受付・監査を作成するための一時付与（休止後は read_only モードで書込不可）。
      [storeB, "medication_history_write"],
    ] as const) {
      await post(
        `/api/tenant/access/accounts/${writer.user_id}/permissions/grant`,
        { operation, target_scope: "store", store_id: storeId },
        200,
      );
    }

    const patientRef = seedCarePatientProfile(tenant.tenantId, patientId, {
      fullName: "詳細 太郎",
      fullNameKana: "ショウサイ タロウ",
      birthDate: "1990-01-15",
      sex: "male",
    });

    const tenantLoggedOut = await page.request.post("/api/auth/logout", {
      headers: CSRF_HEADERS,
    });
    expect(tenantLoggedOut.status(), await tenantLoggedOut.text()).toBe(204);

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

    async function createEvent(storeId: string, occurredAt: string, memo: string) {
      const created = await post(
        `${api}/stores/${storeId}/events`,
        {
          patient_id: patientId,
          event_type_id: "prescription",
          occurred_at: occurredAt,
          // 過去処方マトリクスに行が表示されるよう、確定済み受付の調剤薬も持たせる。
          dispensed_medications: [{ brand_name: "アムロジピン錠5mg" }],
        },
        201,
      );
      const { id } = (await created.json()) as { id: string };
      const drafted = await page.request.put(`${api}/stores/${storeId}/events/${id}/draft`, {
        headers: CSRF_HEADERS,
        data: { version: 1, entries: { SOAP: memo } },
      });
      expect(drafted.status(), await drafted.text()).toBe(200);
      // 作成応答は内部IDのみのため、履歴から公開参照キー（監査登録の reception_ref）を引く。
      const history = await post(
        `${api}/stores/${storeId}/patient-history`,
        {
          patient_id: patientId,
        },
        200,
      );
      const historyBody = (await history.json()) as {
        events: { id: string; public_ref: string }[];
      };
      const publicRef = historyBody.events.find((event) => event.id === id)?.public_ref;
      if (!publicRef) {
        throw new Error("作成した受付の公開参照を取得できませんでした。");
      }
      return { id, publicRef };
    }
    async function confirmEvent(eventId: string) {
      const confirmed = await page.request.post(
        `${api}/stores/${storeA}/events/${eventId}/confirm`,
        {
          headers: CSRF_HEADERS,
          data: { version: 2 },
        },
      );
      expect(confirmed.status(), await confirmed.text()).toBe(200);
    }
    const pastEvent = await createEvent(
      storeA,
      "2026-01-01T10:00:00+09:00",
      "過去受付の服薬指導メモ",
    );
    await confirmEvent(pastEvent.id);
    const latestEvent = await createEvent(
      storeA,
      "2026-01-02T10:00:00+09:00",
      "最新受付の服薬指導メモ",
    );
    // 休止前のB店（閲覧専用店舗）自身の受付と処方監査を用意する。
    const storeBEvent = await createEvent(
      storeB,
      "2025-12-20T10:00:00+09:00",
      "B店受付の服薬指導メモ",
    );
    await post(
      `${api}/stores/${storeB}/patients/${patientRef}/prescription-audits`,
      {
        reception_ref: storeBEvent.publicRef,
        audited_at: "2025-12-21T10:30:00+09:00",
        interaction_status: "no_issue",
        duplication_status: "no_issue",
        contraindication_status: "needs_caution",
        confirmation_summary: READONLY_STORE_AUDIT_SUMMARY,
      },
      201,
    );
    const staffLoggedOut = await page.request.post("/api/auth/logout", {
      headers: CSRF_HEADERS,
    });
    expect(staffLoggedOut.status(), await staffLoggedOut.text()).toBe(204);

    // B店を休止し、ベンダー側で閉店・休止店舗の閲覧を有効にする（閲覧専用店舗）。
    await post(
      "/api/auth/login",
      { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
      200,
    );
    const suspended = await page.request.patch(`/api/stores/${storeB}/business-status`, {
      headers: CSRF_HEADERS,
      data: { business_status: "suspended", effective_date: "2026-01-01", evidence: "詳細検証" },
    });
    expect(suspended.status(), await suspended.text()).toBe(200);
    const option = await page.request.put(`/api/stores/${storeB}/closed-view-option`, {
      headers: CSRF_HEADERS,
      data: { enabled: true },
    });
    expect(option.status(), await option.text()).toBe(200);
    const vendorLoggedOutAfterSuspend = await page.request.post("/api/auth/logout", {
      headers: CSRF_HEADERS,
    });
    expect(vendorLoggedOutAfterSuspend.status(), await vendorLoggedOutAfterSuspend.text()).toBe(
      204,
    );
    return { storeA, storeB, patientRef, latestEventId: latestEvent.id };
  });

  const { storeA, storeB, patientRef } = setup;
  const detailUrl = (storeId: string) => `/tenant/patients/${patientRef}?storeId=${storeId}`;
  const profileRegion = page.getByRole("region", { name: "患者プロフィール" });
  const historyRegion = page.getByRole("region", { name: "履歴表示" });
  const receptionRegion = page.getByRole("region", { name: "今回処方・薬歴確認" });
  const footerBar = page.getByRole("tablist", { name: "患者詳細機能バー" });

  await test.step("画面からログインして患者詳細を開く", async () => {
    await page.goto("/login");
    const login = page.getByRole("form", { name: "法人ログイン" });
    await login.getByRole("textbox", { name: /法人Key/ }).fill(tenant.corporationKey);
    await login.getByLabel("ユーザーID").fill(staffLogin);
    await login.locator('input[name="password"]').fill(staffPassword);
    await login.getByRole("button", { name: "ログイン" }).click();
    await page.waitForURL("**/tenant", { timeout: 15_000 });
  });

  await test.step("3カラムとフッター7機能、最新受付URL同期、禁止識別子非露出を確認する", async () => {
    await page.goto(detailUrl(storeA));
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { level: 1 })).toContainText("詳細 太郎");
    await expect(main).toContainText("ショウサイ タロウ");
    await expect(main).toContainText(/1990-01-15/);
    await expect(main).toContainText(/歳/);
    await expect(main).toContainText("男性");
    await expect(profileRegion).toBeVisible();
    await expect(
      historyRegion.getByRole("button", { name: /最新受付の服薬指導メモ/ }),
    ).toBeVisible();
    await expect(receptionRegion).toContainText("最新受付の服薬指導メモ");
    const tabTexts = await footerBar.getByRole("tab").allTextContents();
    expect(tabTexts.map((text) => text.trim())).toEqual([
      "タイムライン",
      "サマリー",
      "問診・薬歴入力",
      "過去処方マトリクス",
      "使用薬剤履歴",
      "検査値",
      "処方監査",
      "残薬確認",
    ]);
    await expect(page).toHaveURL(/receptionId=cev_[0-9a-f]{12}/);
    expect(await main.innerHTML()).not.toContain(patientId);
    for (const label of ["頭書き番号", "保険記号番号", "内部患者ID", "レセコン患者番号"]) {
      await expect(page.getByText(label)).toHaveCount(0);
    }
  });

  await test.step("過去処方マトリクスへ切り替わり確定済み受付の列が表示される", async () => {
    await footerBar.getByRole("tab", { name: "過去処方マトリクス" }).click();
    const matrixTable = historyRegion.getByRole("table", { name: "過去処方マトリクス" });
    await expect(matrixTable).toBeVisible();
    await expect(matrixTable.getByRole("columnheader").first()).toContainText("薬剤名");
    await expect(matrixTable.getByRole("rowheader", { name: "アムロジピン錠5mg" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "過去処方マトリクス" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await footerBar.getByRole("tab", { name: "タイムライン" }).click();
    await expect(
      historyRegion.getByRole("button", { name: /最新受付の服薬指導メモ/ }),
    ).toBeVisible();
  });

  await test.step("使用薬剤履歴へ切り替わり確定済み調剤薬が表示される", async () => {
    await footerBar.getByRole("tab", { name: "使用薬剤履歴" }).click();
    const usageTable = historyRegion.getByRole("table", { name: "使用薬剤履歴" });
    await expect(usageTable).toBeVisible();
    await expect(usageTable).toContainText("アムロジピン錠5mg");
    await expect(usageTable).toContainText("調剤薬");
    await expect(page.getByRole("tab", { name: "使用薬剤履歴" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await footerBar.getByRole("tab", { name: "タイムライン" }).click();
    await expect(
      historyRegion.getByRole("button", { name: /最新受付の服薬指導メモ/ }),
    ).toBeVisible();
  });

  await test.step("検査値へ切り替えて登録・追記型訂正・有効値表示を確認する", async () => {
    await footerBar.getByRole("tab", { name: "検査値" }).click();
    await expect(page.getByRole("tab", { name: "検査値" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await historyRegion.getByRole("button", { name: "eGFR" }).click();
    await historyRegion.getByRole("textbox", { name: "測定値" }).fill("58.2");
    await historyRegion.getByLabel("検査日").fill("2026-01-02");
    await historyRegion.getByRole("textbox", { name: "出典" }).fill("検査結果用紙");
    await historyRegion.getByRole("button", { name: "検査値を登録" }).click();
    const labTable = historyRegion.getByRole("table", { name: "検査値" });
    await expect(labTable).toContainText("eGFR");
    await expect(labTable).toContainText("58.2");
    await expect(labTable).toContainText("検査結果用紙");
    await labTable.getByRole("button", { name: "訂正" }).first().click();
    const dialog = page.getByRole("dialog", { name: "検査値を訂正" });
    await dialog.getByRole("textbox", { name: "測定値" }).fill("61.4");
    await dialog.getByRole("textbox", { name: "訂正理由" }).fill("転記誤りの訂正");
    await dialog.getByRole("button", { name: "訂正を保存" }).click();
    await expect(dialog).toBeHidden();
    await expect(labTable).toContainText("61.4");
    await expect(labTable).not.toContainText("58.2");
    await footerBar.getByRole("tab", { name: "タイムライン" }).click();
    await expect(
      historyRegion.getByRole("button", { name: /最新受付の服薬指導メモ/ }),
    ).toBeVisible();
  });

  await test.step("処方監査へ切り替えて確認結果の記録・疑義照会連動・履歴表示を確認する", async () => {
    await footerBar.getByRole("tab", { name: "処方監査" }).click();
    await expect(page.getByRole("tab", { name: "処方監査" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await historyRegion.getByLabel("監査日時").fill("2026-01-02T10:30");
    await historyRegion
      .getByRole("textbox", { name: "確認内容" })
      .fill("相互作用・重複・禁忌を確認し問題なし");
    await historyRegion.getByRole("button", { name: "処方監査を登録" }).click();
    const auditTable = historyRegion.getByRole("table", { name: "処方監査履歴" });
    await expect(auditTable).toContainText("相互作用・重複・禁忌を確認し問題なし");
    await expect(auditTable).toContainText("2026-01-02");
    await auditTable.getByRole("button", { name: "疑義照会を記録" }).first().click();
    const dialog = page.getByRole("dialog", { name: "疑義照会を連動記録" });
    await dialog.getByLabel("照会日時").fill("2026-01-02T10:40");
    await dialog.getByRole("textbox", { name: "照会内容" }).fill("併用薬との重複有無を確認");
    await dialog.getByRole("textbox", { name: "回答内容" }).fill("継続調剤可との回答");
    await dialog.getByRole("button", { name: "疑義照会を保存" }).click();
    await expect(dialog).toBeHidden();
    await expect(auditTable).toContainText("併用薬との重複有無を確認");
    await expect(auditTable).toContainText("継続調剤可との回答");
    await footerBar.getByRole("tab", { name: "タイムライン" }).click();
    await expect(
      historyRegion.getByRole("button", { name: /最新受付の服薬指導メモ/ }),
    ).toBeVisible();
  });

  await test.step("過去受付選択・最新へ戻る・履歴移動で画面とURLを連動させる", async () => {
    await historyRegion.getByRole("button", { name: /過去受付の服薬指導メモ/ }).click();
    await expect(receptionRegion.getByText(/過去の受付を閲覧しています/)).toBeVisible();
    await expect(receptionRegion).toContainText("過去受付の服薬指導メモ");
    await receptionRegion.getByRole("button", { name: "最新の受付に戻る" }).click();
    await expect(receptionRegion.getByText(/過去の受付を閲覧しています/)).toHaveCount(0);
    await page.goBack();
    await expect(receptionRegion.getByText(/過去の受付を閲覧しています/)).toBeVisible();
    await page.goForward();
    await expect(receptionRegion.getByText(/過去の受付を閲覧しています/)).toHaveCount(0);
  });

  await test.step("問診入力を保存し、確定プレビューから2段階で確定する", async () => {
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    await historyRegion.getByRole("textbox", { name: "記載内容" }).fill("E2Eで追記した指導メモ");
    await historyRegion.getByRole("button", { name: "下書きを保存" }).click();
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
    await receptionRegion.getByRole("button", { name: "確定プレビュー" }).click();
    const preview = page.getByRole("dialog", { name: "薬歴確定プレビュー" });
    await expect(preview).toContainText("E2Eで追記した指導メモ");
    await preview.getByRole("button", { name: "確定を実行" }).click();
    await expect(preview).toBeHidden();
    const history = await page.request.post(`${api}/stores/${storeA}/patient-history`, {
      headers: CSRF_HEADERS,
      data: { patient_id: patientId },
    });
    expect(history.status(), await history.text()).toBe(200);
    const body = (await history.json()) as {
      events: {
        id: string;
        confirmed_at: string | null;
        draft: Record<string, string> | null;
        effective_entries: Record<string, string> | null;
      }[];
    };
    const latest = body.events.find((event) => event.id === setup.latestEventId);
    expect(latest).toBeDefined();
    expect(latest?.confirmed_at).toMatch(/^\d{4}-\d{2}-\d{2}T/);
    // プレビューで確認した本文が、そのまま確定後の本文として保存されている。
    expect(latest?.effective_entries?.SOAP ?? latest?.draft?.SOAP).toBe("E2Eで追記した指導メモ");
  });

  await test.step("新規受付を記録して最新受付へ切り替わる", async () => {
    await receptionRegion.getByRole("button", { name: "＋新規受付を記録" }).click();
    const dialog = page.getByRole("dialog", { name: "新規受付を記録" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "受付を登録" }).click();
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL(/receptionId=cev_[0-9a-f]{12}/);
    await footerBar.getByRole("tab", { name: "タイムライン" }).click();
    await expect(historyRegion.getByRole("button", { name: /処方箋受付/ }).first()).toBeVisible();
  });

  await test.step("閲覧専用店舗では書込操作を表示しない", async () => {
    await page.goto(detailUrl(storeB));
    await expect(page.getByText(/閲覧専用/)).toBeVisible();
    await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toContainText(
      "詳細 太郎",
    );
    await expect(profileRegion).toBeVisible();
    for (const name of ["＋新規受付を記録", "確定プレビュー", "プロフィールを編集"]) {
      await expect(page.getByRole("button", { name })).toHaveCount(0);
    }
    await footerBar.getByRole("tab", { name: "問診・薬歴入力" }).click();
    await expect(page.getByRole("button", { name: "下書きを保存" })).toHaveCount(0);
    await footerBar.getByRole("tab", { name: "検査値" }).click();
    await expect(historyRegion.getByRole("table", { name: "検査値" })).toContainText("61.4");
    await expect(historyRegion.getByRole("button", { name: "検査値を登録" })).toHaveCount(0);
    await expect(historyRegion.getByRole("button", { name: "訂正" })).toHaveCount(0);
    await footerBar.getByRole("tab", { name: "処方監査" }).click();
    // 閲覧専用店舗自身の監査が履歴表示に読み込まれるまで待ってから、操作が非表示であることを確認する。
    const auditTable = historyRegion.getByRole("table", { name: "処方監査履歴" });
    await expect(auditTable).toContainText(READONLY_STORE_AUDIT_SUMMARY);
    await expect(auditTable).toContainText("詳細検証B店");
    await expect(historyRegion.getByRole("button", { name: "処方監査を登録" })).toHaveCount(0);
    await expect(historyRegion.getByRole("button", { name: "疑義照会を記録" })).toHaveCount(0);
  });

  await test.step("他法人の患者は隠蔽エラーとなりプロフィールを表示しない", async () => {
    await page.goto(`/tenant/patients/pat_ffffffffffff?storeId=${storeA}`);
    await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
    await expect(profileRegion).toHaveCount(0);
  });
});

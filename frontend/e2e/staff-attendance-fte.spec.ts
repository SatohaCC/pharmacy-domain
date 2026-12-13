import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmin,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-attendance.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/calculate-store-fte.md
 */
test("勤務実績を訂正・確定して常勤換算を集計し、権限外の集計を拒否する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("staff-fte");
  const request = page.request;
  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };
  const loginStaff = async (loginId: string, password: string) => {
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenant.tenantId,
      login_id: loginId,
      password,
    });
    const changed = await request.post("/api/auth/change-password", {
      headers: CSRF_HEADERS,
      data: { current_password: password, new_password: `${password}Changed1` },
    });
    expect(changed.status(), await changed.text()).toBe(200);
  };

  await apiLogin({ scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `集計検証薬局-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `集計検証店舗-${tag}`,
      corporation_id: tenant.tenantId,
      brand_id: (await brand.json()).id,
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
  const createStaff = async (loginId: string) => {
    const response = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "集計検証",
        given_name: loginId,
        login_id: loginId,
        password: tenant.password,
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    return (await response.json()) as { id: string; user_id: string };
  };
  const worker = await createStaff("fte-worker");
  const viewer = await createStaff("fte-viewer");
  const storeUser = await createStaff("fte-store-user");

  const span = (day: string, start: string, end: string) => ({
    start: `${day}T${start}:00+09:00`,
    end: `${day}T${end}:00+09:00`,
  });
  const fteBody = {
    purpose: "施設基準届出",
    rule_version: "v1",
    period: {
      start: "2025-03-01T00:00:00+09:00",
      end: "2025-03-31T23:59:59+09:00",
    },
    denominator_hours: "8",
    decimal_places: 2,
    rounding: "half_up",
  };

  let workRecordId = "";
  await test.step("勤務実績を登録し、重複を拒否して訂正・確定する", async () => {
    const created = await request.post(`/api/tenant/staff/${worker.id}/work-records`, {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        kind: "actual",
        span: span("2025-03-03", "09:00", "17:00"),
        breaks: [span("2025-03-03", "12:00", "13:00")],
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    workRecordId = ((await created.json()) as { id: string }).id;

    const overlap = await request.post(`/api/tenant/staff/${worker.id}/work-records`, {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        kind: "actual",
        span: span("2025-03-03", "16:00", "20:00"),
        breaks: [],
      },
    });
    expect(overlap.status()).toBe(409);

    const corrected = await request.put(
      `/api/tenant/staff/${worker.id}/work-records/${workRecordId}`,
      {
        headers: CSRF_HEADERS,
        data: {
          store_id: storeId,
          kind: "actual",
          span: span("2025-03-03", "09:00", "18:00"),
          breaks: [span("2025-03-03", "12:00", "13:00")],
          confirmed: false,
          correction_reason: "終了時刻の訂正",
        },
      },
    );
    expect(corrected.status(), await corrected.text()).toBe(200);

    const confirmed = await request.post(
      `/api/tenant/staff/${worker.id}/work-records/${workRecordId}/confirm`,
      { headers: CSRF_HEADERS },
    );
    expect(confirmed.status(), await confirmed.text()).toBe(200);
    expect(await confirmed.json()).toMatchObject({
      data: expect.objectContaining({ confirmed: true }),
    });

    // 未確定の実績は集計対象にならない。
    const unconfirmed = await request.post(`/api/tenant/staff/${worker.id}/work-records`, {
      headers: CSRF_HEADERS,
      data: {
        store_id: storeId,
        kind: "actual",
        span: span("2025-03-04", "09:00", "17:00"),
        breaks: [],
      },
    });
    expect(unconfirmed.status(), await unconfirmed.text()).toBe(201);
  });

  let adminNetWorkSeconds = "";
  await test.step("確定済み実績だけを集計し、常勤換算と根拠を確認する", async () => {
    const fte = await request.post(`/api/tenant/stores/${storeId}/full-time-equivalents`, {
      headers: CSRF_HEADERS,
      data: fteBody,
    });
    expect(fte.status(), await fte.text()).toBe(200);
    const result = (await fte.json()) as {
      net_work_seconds: string;
      full_time_equivalents: string;
      contributions: { staff_id: string }[];
    };
    // 09:00-18:00 から休憩1時間を除いた8時間だけが集計される。
    expect(result.net_work_seconds).toBe("28800.000000");
    adminNetWorkSeconds = result.net_work_seconds;
    expect(result.contributions).toEqual(
      expect.arrayContaining([expect.objectContaining({ staff_id: worker.id })]),
    );
    expect(result.contributions).toHaveLength(1);
  });

  await test.step("法人一般者は集計でき、店舗のみの利用者は拒否される", async () => {
    const role = await request.put(
      `/api/tenant/access/accounts/${viewer.user_id}/corporation-role`,
      { headers: CSRF_HEADERS, data: { role: "corporation_viewer" } },
    );
    expect(role.status(), await role.text()).toBe(200);
    const grant = await request.post(
      `/api/tenant/access/accounts/${storeUser.user_id}/permissions/grant`,
      {
        headers: CSRF_HEADERS,
        data: {
          operation: "medication_history_read",
          target_scope: "store",
          store_id: storeId,
        },
      },
    );
    expect(grant.status(), await grant.text()).toBe(200);

    await loginStaff("fte-viewer", tenant.password);
    const viewerFte = await request.post(`/api/tenant/stores/${storeId}/full-time-equivalents`, {
      headers: CSRF_HEADERS,
      data: fteBody,
    });
    expect(viewerFte.status()).toBe(200);
    expect(await viewerFte.json()).toMatchObject({ net_work_seconds: adminNetWorkSeconds });

    await loginStaff("fte-store-user", tenant.password);
    const forbidden = await request.post(`/api/tenant/stores/${storeId}/full-time-equivalents`, {
      headers: CSRF_HEADERS,
      data: fteBody,
    });
    expect(forbidden.status()).toBe(403);
  });
});

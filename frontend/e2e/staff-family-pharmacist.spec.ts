import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  CSRF_HEADERS,
  seedIsolatedTenantAdmins,
} from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/assess-family-pharmacist.md
 */
test("かかりつけ薬剤師要件を評価し、本人・店舗・未確認根拠を分けて確定可否を判定する", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA] = seedIsolatedTenantAdmins([`staff-family-pharmacist-${tag}`]);
  const request = page.request;
  const apiLogin = async (data: Record<string, string>) => {
    const response = await request.post("/api/auth/login", { headers: CSRF_HEADERS, data });
    expect(response.status(), await response.text()).toBe(200);
  };
  const loginStaff = async (tenantId: string, loginId: string, password: string) => {
    await apiLogin({
      scope_type: "tenant",
      tenant_id: tenantId,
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
  const brand = await request.post(`/api/corporations/${tenantA.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `かかりつけ検証薬局-${tag}` },
  });
  expect(brand.status(), await brand.text()).toBe(201);
  const store = await request.post("/api/stores", {
    headers: CSRF_HEADERS,
    data: {
      name: `かかりつけ検証店-${tag}`,
      corporation_id: tenantA.tenantId,
      brand_id: ((await brand.json()) as { id: string }).id,
      business_status: "open",
      effective_from: "2025-01-01",
    },
  });
  expect(store.status(), await store.text()).toBe(201);
  const storeId = ((await store.json()) as { id: string }).id;

  await apiLogin({
    scope_type: "tenant",
    tenant_id: tenantA.tenantId,
    login_id: tenantA.loginId,
    password: tenantA.password,
  });
  const createStaff = async (loginId: string, extra: Record<string, unknown> = {}) => {
    const created = await request.post("/api/tenant/staff", {
      headers: CSRF_HEADERS,
      data: {
        family_name: "かかりつけ検証",
        given_name: loginId,
        login_id: loginId,
        password: tenantA.password,
        ...extra,
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    return (await created.json()) as { id: string; user_id: string };
  };
  const targetLoginId = `family-target-${tag}`;
  const target = await createStaff(targetLoginId);
  await createStaff(`family-viewer-${tag}`, { admin_role: "corporation_viewer" });
  await createStaff(`family-general-${tag}`);

  const assign = await request.post(`/api/tenant/staff/${target.id}/relations`, {
    headers: CSRF_HEADERS,
    data: { kind: "assignment", store_id: storeId, category: "regular", valid_from: "2025-01-01" },
  });
  expect(assign.status(), await assign.text()).toBe(201);

  const registerWeekAttendance = async (weekStart: string) => {
    const [year, month, day] = weekStart.split("-").map(Number);
    const base = new Date(
      Date.UTC(year ?? Number.NaN, (month ?? Number.NaN) - 1, day ?? Number.NaN),
    );
    for (let offset = 0; offset < 5; offset += 1) {
      const workday = new Date(base.getTime() + offset * 86_400_000).toISOString().slice(0, 10);
      const created = await request.post(`/api/tenant/staff/${target.id}/work-records`, {
        headers: CSRF_HEADERS,
        data: {
          store_id: storeId,
          kind: "actual",
          span: {
            start: `${workday}T09:00:00+09:00`,
            end: `${workday}T18:00:00+09:00`,
          },
          breaks: [{ start: `${workday}T12:00:00+09:00`, end: `${workday}T13:00:00+09:00` }],
          confirmed: true,
        },
      });
      expect(created.status(), await created.text()).toBe(201);
    }
  };
  await registerWeekAttendance("2025-09-25");

  const qualification = await request.post(`/api/tenant/staff/${target.id}/qualifications`, {
    headers: CSRF_HEADERS,
    data: {
      kind: "薬剤師",
      identifier: `pharmacist-${tag}`,
      experience_years: 3,
      valid_from: "2025-01-01",
    },
  });
  expect(qualification.status(), await qualification.text()).toBe(201);

  const registerDevelopment = async (category: string, title: string, validTo?: string) => {
    const created = await request.post(`/api/tenant/staff/${target.id}/professional-development`, {
      headers: CSRF_HEADERS,
      data: {
        category,
        title,
        organizer: "認定機関",
        occurred_on: "2025-06-01",
        valid_from: "2025-01-01",
        valid_to: validTo ?? null,
        evaluation_framework: "かかりつけ薬剤師",
        evidence_reference: `evidence-${title}`,
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    return (await created.json()) as { id: string };
  };
  const certified = await registerDevelopment("certification_renewal", `認定更新-${tag}`);
  const community = await registerDevelopment("community_activity", `地域活動-${tag}`);
  const unverified = await registerDevelopment(
    "community_activity",
    `未確認の地域活動-${tag}`,
    "2025-12-31",
  );
  for (const record of [certified, community]) {
    const verified = await request.post(
      `/api/tenant/staff/${target.id}/professional-development/${record.id}/verify`,
      { headers: CSRF_HEADERS, data: { verification_status: "verified" } },
    );
    expect(verified.status(), await verified.text()).toBe(200);
  }

  let assessmentId = "";
  await test.step("本人充足・店舗不足・未確認根拠を分けて評価する", async () => {
    const assessed = await request.post(
      `/api/tenant/staff/${target.id}/family-pharmacist-assessments`,
      {
        headers: CSRF_HEADERS,
        data: { store_id: storeId, as_of: "2025-10-01" },
      },
    );
    expect(assessed.status(), await assessed.text()).toBe(201);
    const body = (await assessed.json()) as {
      id: string;
      person_missing: string[];
      store_missing: string[];
      unverified_evidence_ids: string[];
      finalized: boolean;
    };
    assessmentId = body.id;
    expect(body.person_missing).toEqual([]);
    expect(body.store_missing).toEqual(["full_time_average_tenure", "managing_pharmacist_tenure"]);
    expect(body.unverified_evidence_ids).toEqual([unverified.id]);
    expect(body.finalized).toBe(false);
  });

  await test.step("根拠不足の確定を422で拒否する", async () => {
    const finalized = await request.post(
      `/api/tenant/staff/${target.id}/family-pharmacist-assessments/${assessmentId}/finalize`,
      { headers: CSRF_HEADERS },
    );
    expect(finalized.status(), await finalized.text()).toBe(422);
  });

  await test.step("権限外の評価・確定と参照を拒否する", async () => {
    await loginStaff(tenantA.tenantId, `family-viewer-${tag}`, tenantA.password);
    const listed = await request.get(
      `/api/tenant/staff/${target.id}/family-pharmacist-assessments`,
    );
    expect(listed.status(), await listed.text()).toBe(200);
    const deniedAssess = await request.post(
      `/api/tenant/staff/${target.id}/family-pharmacist-assessments`,
      { headers: CSRF_HEADERS, data: { store_id: storeId, as_of: "2025-10-01" } },
    );
    expect(deniedAssess.status(), await deniedAssess.text()).toBe(403);

    await loginStaff(tenantA.tenantId, `family-general-${tag}`, tenantA.password);
    const deniedList = await request.get(
      `/api/tenant/staff/${target.id}/family-pharmacist-assessments`,
    );
    expect(deniedList.status(), await deniedList.text()).toBe(403);
  });
});

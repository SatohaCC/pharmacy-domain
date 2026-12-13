import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { CSRF_HEADERS, seedIsolatedTenantAdmins } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-employment.md
 * - docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-qualifications.md
 */
test("所属契約を取り消して履歴に残し、資格を訂正して時点照会する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const [tenantA, tenantB] = seedIsolatedTenantAdmins(["staff-emp-a", "staff-emp-b"]);
  const request = page.request;
  const loginTenant = async (tenantId: string, loginId: string, password: string) => {
    const response = await request.post("/api/auth/login", {
      headers: CSRF_HEADERS,
      data: { scope_type: "tenant", tenant_id: tenantId, login_id: loginId, password },
    });
    expect(response.status(), await response.text()).toBe(200);
  };

  await page.goto("/login");
  const loginForm = page.getByRole("form", { name: "法人ログイン" });
  await loginForm.getByRole("textbox", { name: /法人Key/ }).fill(tenantA.corporationKey);
  await loginForm.getByLabel("ユーザーID").fill(tenantA.loginId);
  await loginForm.locator('input[name="password"]').fill(tenantA.password);
  await loginForm.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/tenant", { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "法人ホーム" })).toBeVisible();

  const staff = await request.post("/api/tenant/staff", {
    headers: CSRF_HEADERS,
    data: {
      family_name: "契約検証",
      given_name: "対象者",
      login_id: "employment-target",
      password: tenantA.password,
    },
  });
  expect(staff.status(), await staff.text()).toBe(201);
  const staffId = ((await staff.json()) as { id: string }).id;

  await test.step("所属契約を取り消し、現行一覧から外れて履歴に残る", async () => {
    const relation = await request.post(`/api/tenant/staff/${staffId}/relations`, {
      headers: CSRF_HEADERS,
      data: { kind: "contract", category: "正社員", valid_from: "2025-01-01" },
    });
    expect(relation.status(), await relation.text()).toBe(201);
    const relationId = ((await relation.json()) as { id: string }).id;

    const current = await request.get(`/api/tenant/staff/${staffId}/relations?as_of=2025-06-01`);
    expect(current.status()).toBe(200);
    expect(((await current.json()) as { id: string }[]).map((row) => row.id)).toContain(relationId);

    const cancelled = await request.post(
      `/api/tenant/staff/${staffId}/relations/${relationId}/cancel`,
      { headers: CSRF_HEADERS },
    );
    expect(cancelled.status(), await cancelled.text()).toBe(200);

    const afterCancel = await request.get(
      `/api/tenant/staff/${staffId}/relations?as_of=2025-06-01`,
    );
    expect(afterCancel.status()).toBe(200);
    expect(((await afterCancel.json()) as { id: string }[]).map((row) => row.id)).not.toContain(
      relationId,
    );
    const history = await request.get(
      `/api/tenant/staff/${staffId}/relations/history?kind=contract&include_cancelled=true`,
    );
    expect(history.status()).toBe(200);
    expect(await history.json()).toEqual(
      expect.arrayContaining([expect.objectContaining({ id: relationId, cancelled: true })]),
    );
  });

  let qualificationId = "";
  let firstRecordedAt = "";
  await test.step("資格を訂正し、記録時点ごとに旧値と新値を照会する", async () => {
    const created = await request.post(`/api/tenant/staff/${staffId}/qualifications`, {
      headers: CSRF_HEADERS,
      data: {
        kind: "薬剤師",
        identifier: `PH-OLD-${tag}`,
        experience_years: "5",
        valid_from: "2020-01-01",
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    const createdBody = (await created.json()) as { id: string; recorded_at: string };
    qualificationId = createdBody.id;
    firstRecordedAt = createdBody.recorded_at;

    const corrected = await request.put(
      `/api/tenant/staff/${staffId}/qualifications/${qualificationId}`,
      {
        headers: CSRF_HEADERS,
        data: {
          kind: "薬剤師",
          identifier: `PH-NEW-${tag}`,
          experience_years: "5",
          valid_from: "2020-01-01",
        },
      },
    );
    expect(corrected.status(), await corrected.text()).toBe(200);

    const current = await request.get(
      `/api/tenant/staff/${staffId}/qualifications?as_of=2025-06-01`,
    );
    expect(current.status()).toBe(200);
    expect(
      ((await current.json()) as { identifier: string }[]).map((row) => row.identifier),
    ).toEqual([`PH-NEW-${tag}`]);
    const previous = await request.get(
      `/api/tenant/staff/${staffId}/qualifications?as_of=2025-06-01&recorded_as_of=${encodeURIComponent(firstRecordedAt)}`,
    );
    expect(previous.status()).toBe(200);
    expect(
      ((await previous.json()) as { identifier: string }[]).map((row) => row.identifier),
    ).toEqual([`PH-OLD-${tag}`]);
  });

  await test.step("別法人の資格更新は拒否される", async () => {
    await loginTenant(tenantB.tenantId, tenantB.loginId, tenantB.password);
    const crossTenant = await request.put(
      `/api/tenant/staff/${staffId}/qualifications/${qualificationId}`,
      {
        headers: CSRF_HEADERS,
        data: {
          kind: "薬剤師",
          identifier: `PH-CROSS-${tag}`,
          experience_years: "5",
          valid_from: "2020-01-01",
        },
      },
    );
    expect(crossTenant.status()).toBe(404);
  });
});

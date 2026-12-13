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
 * - docs/pharmacy/01-organization/use-cases/02-store/manage-store-operations.md
 * - docs/pharmacy/01-organization/use-cases/02-store/view-closed-store.md
 */
test("閉店・休止店舗の営業時間保存が拒否され、既存記録が残る", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const tenant = seedIsolatedTenantAdmin("store-schedule-rejection");
  const request = page.request;
  const weekly = [{ weekday: 1, intervals: [{ start: "09:00", end: "17:00" }] }];

  const vendorLogin = await request.post("/api/auth/login", {
    headers: CSRF_HEADERS,
    data: { scope_type: "vendor", email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(vendorLogin.status()).toBe(200);
  const brand = await request.post(`/api/corporations/${tenant.tenantId}/store-brands`, {
    headers: CSRF_HEADERS,
    data: { name: `営業時間拒否-${tag}` },
  });
  expect(brand.status()).toBe(201);
  const brandId = ((await brand.json()) as { id: string }).id;

  const createOpenStore = async (name: string) => {
    const store = await request.post("/api/stores", {
      headers: CSRF_HEADERS,
      data: {
        name,
        corporation_id: tenant.tenantId,
        brand_id: brandId,
        business_status: "open",
        effective_from: "2020-01-01",
      },
    });
    expect(store.status()).toBe(201);
    return ((await store.json()) as { id: string }).id;
  };

  const closedStoreId = await createOpenStore(`営業時間閉店-${tag}`);
  const saved = await request.post(`/api/stores/${closedStoreId}/operations/schedule`, {
    headers: CSRF_HEADERS,
    data: { valid_from: "2025-01-01", data: { weekly } },
  });
  expect(saved.status()).toBe(201);

  const closed = await request.patch(`/api/stores/${closedStoreId}/business-status`, {
    headers: CSRF_HEADERS,
    data: { business_status: "closed", effective_date: "2026-01-01", evidence: "閉店の検証" },
  });
  expect(closed.status()).toBe(200);

  await test.step("閉店店舗への営業時間保存が拒否され既存記録が残る", async () => {
    const rejected = await request.post(`/api/stores/${closedStoreId}/operations/schedule`, {
      headers: CSRF_HEADERS,
      data: { valid_from: "2026-06-01", data: { weekly: [] } },
    });
    expect(rejected.status()).toBe(422);

    const operations = await request.get(`/api/stores/${closedStoreId}/operations`, {
      params: { as_of: "2026-06-15" },
    });
    expect(operations.status()).toBe(200);
    const body = (await operations.json()) as {
      schedule: { data: { weekly: typeof weekly } } | null;
    };
    expect(body.schedule?.data.weekly).toEqual(weekly);
  });

  const suspendedStoreId = await createOpenStore(`営業時間休止-${tag}`);
  const suspended = await request.patch(`/api/stores/${suspendedStoreId}/business-status`, {
    headers: CSRF_HEADERS,
    data: { business_status: "suspended", effective_date: "2026-01-01", evidence: "休止の検証" },
  });
  expect(suspended.status()).toBe(200);

  await test.step("休止店舗への営業時間保存が拒否される", async () => {
    const rejected = await request.post(`/api/stores/${suspendedStoreId}/operations/schedule`, {
      headers: CSRF_HEADERS,
      data: { valid_from: "2026-06-01", data: { weekly } },
    });
    expect(rejected.status()).toBe(422);
  });
});

import crypto from "node:crypto";
import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, CSRF_HEADERS } from "./helpers/auth-e2e";

/**
 * 対応ユースケース:
 * - docs/pharmacy/01-organization/use-cases/01-corporation/manage-terminal-certificates.md
 */
test("ベンダー管理画面で端末証明書を発行・更新・失効し、履歴を確認する", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const terminalLabel = `受付端末-${tag}`;
  const fingerprintA = `${"a".repeat(60)}${tag}`;
  const fingerprintB = `${"b".repeat(60)}${tag}`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const created = await page.request.post("/api/corporations", {
    headers: CSRF_HEADERS,
    data: {
      category: "individual",
      name: `証明書管理の開設者-${tag}`,
      representative_name: `証明書管理の開設者-${tag}`,
      valid_from: "2025-01-01",
    },
  });
  expect(created.status()).toBe(201);
  const corporationId = (await created.json()).id as string;
  const activated = await page.request.patch(`/api/corporations/${corporationId}/usage-status`, {
    headers: CSRF_HEADERS,
    data: { usage_status: "active" },
  });
  expect(activated.status()).toBe(200);

  await test.step("端末証明書を発行する", async () => {
    await page.goto(`/vendor/corporations/${corporationId}/terminal-certificates`);
    await expect(page.getByRole("heading", { level: 1, name: "端末証明書管理" })).toBeVisible();
    const form = page.getByRole("form", { name: "端末証明書の発行" });
    const issued = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/vendor/terminal-certificates") &&
        response.request().method() === "POST",
    );
    await form.getByLabel(/端末名/).fill(terminalLabel);
    await form.getByLabel(/フィンガープリント/).fill(fingerprintA);
    await form.getByLabel(/シリアル番号/).fill("00:11:22");
    await form.getByLabel(/有効期限/).fill("2030-12-31");
    await form.getByLabel(/発行者/).fill("CN=E2E Test CA");
    await form.getByRole("button", { name: "証明書を発行" }).click();
    expect((await issued).status()).toBe(201);
    await expect(page.getByText(`「${terminalLabel}」の証明書を発行しました。`)).toBeVisible();
    const card = page.locator("li", { has: page.locator("code", { hasText: fingerprintA }) });
    await expect(card.getByText("有効", { exact: true })).toBeVisible();
  });

  await test.step("フィンガープリントの重複登録を拒否する", async () => {
    const form = page.getByRole("form", { name: "端末証明書の発行" });
    await form.getByLabel(/端末名/).fill(`裏口端末-${tag}`);
    await form.getByLabel(/フィンガープリント/).fill(fingerprintA);
    await form.getByLabel(/シリアル番号/).fill("00:11:99");
    await form.getByLabel(/有効期限/).fill("2030-12-31");
    await form.getByRole("button", { name: "証明書を発行" }).click();
    await expect(page.getByText("発行できませんでした")).toBeVisible();
  });

  await test.step("証明書を更新して旧証明書を失効させる", async () => {
    const oldCard = page.locator("li", { has: page.locator("code", { hasText: fingerprintA }) });
    await oldCard.getByRole("button", { name: `${terminalLabel}の証明書を更新する` }).click();
    const dialog = page.getByRole("dialog", { name: "端末証明書を更新する" });
    const renewed = page.waitForResponse(
      (response) =>
        response.url().includes("/api/vendor/terminal-certificates/") &&
        response.url().endsWith("/renew") &&
        response.request().method() === "POST",
    );
    await dialog.getByLabel(/新しいフィンガープリント/).fill(fingerprintB);
    await dialog.getByLabel(/新しいシリアル番号/).fill("00:11:33");
    await dialog.getByLabel(/新しい有効期限/).fill("2031-12-31");
    await dialog.getByRole("button", { name: "更新して切り替える" }).click();
    expect((await renewed).status()).toBe(201);
    await expect(page.getByText(`「${terminalLabel}」の証明書を更新しました。`)).toBeVisible();
    await expect(oldCard.getByText("失効済み", { exact: true })).toBeVisible();
    await expect(oldCard.getByText(`「${terminalLabel}」の証明書へ切替済み`)).toBeVisible();
    const newCard = page.locator("li", { has: page.locator("code", { hasText: fingerprintB }) });
    await expect(newCard.getByText("有効", { exact: true })).toBeVisible();
  });

  await test.step("証明書を失効させて履歴を確認する", async () => {
    const newCard = page.locator("li", { has: page.locator("code", { hasText: fingerprintB }) });
    await newCard.getByRole("button", { name: `${terminalLabel}の証明書を失効させる` }).click();
    const dialog = page.getByRole("dialog", { name: "端末証明書を失効させる" });
    const revoked = page.waitForResponse(
      (response) =>
        response.url().includes("/api/vendor/terminal-certificates/") &&
        response.url().endsWith("/revoke") &&
        response.request().method() === "POST",
    );
    await dialog.getByLabel(/失効理由/).fill("端末紛失");
    await dialog.getByRole("button", { name: "失効させる" }).click();
    expect((await revoked).status()).toBe(200);
    await expect(page.getByText(`「${terminalLabel}」の証明書を失効させました。`)).toBeVisible();
    await expect(newCard.getByText("失効済み", { exact: true })).toBeVisible();
    await expect(newCard.getByText("端末紛失")).toBeVisible();
    await expect(page.getByRole("heading", { name: "証明書一覧・切替履歴" })).toBeVisible();
  });
});

test("法人管理者は自法人の証明書を管理でき、他法人・権限外の操作は拒否される", async ({ page }) => {
  test.setTimeout(120_000);
  const tag = crypto.randomBytes(2).toString("hex");
  const terminalLabel = `受付端末-${tag}`;
  const fingerprintA = `${"c".repeat(60)}${tag}`;
  const fingerprintB = `${"d".repeat(60)}${tag}`;
  const loginId = `cert-admin-${tag}`;
  const password = `E2eCert123-${tag}!`;

  await page.goto("/vendor/login");
  await page.getByLabel(/メールアドレス/).fill(ADMIN_EMAIL);
  await page.locator('input[name="password"]').fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL("**/vendor/corporations");

  const createCorporation = async (name: string) => {
    const created = await page.request.post("/api/corporations", {
      headers: CSRF_HEADERS,
      data: {
        category: "individual",
        name,
        representative_name: name,
        valid_from: "2025-01-01",
      },
    });
    expect(created.status()).toBe(201);
    const id = (await created.json()).id as string;
    const activated = await page.request.patch(`/api/corporations/${id}/usage-status`, {
      headers: CSRF_HEADERS,
      data: { usage_status: "active" },
    });
    expect(activated.status()).toBe(200);
    return id;
  };
  const corporationId = await createCorporation(`証明書管理の開設者A-${tag}`);
  const otherCorporationId = await createCorporation(`証明書管理の開設者B-${tag}`);

  const otherIssued = await page.request.post("/api/vendor/terminal-certificates", {
    headers: CSRF_HEADERS,
    data: {
      tenant_id: otherCorporationId,
      terminal_label: `他法人端末-${tag}`,
      fingerprint: fingerprintB,
      serial: "00:22:11",
      valid_to: "2030-12-31T00:00:00+09:00",
    },
  });
  expect(otherIssued.status()).toBe(201);
  const otherCertificateId = (await otherIssued.json()).id as string;

  const initialAdmin = await page.request.post(
    `/api/vendor/corporations/${corporationId}/initial-admin`,
    {
      headers: CSRF_HEADERS,
      data: {
        family_name: "証明",
        given_name: "太郎",
        login_id: loginId,
        password,
      },
    },
  );
  expect(initialAdmin.status()).toBe(201);
  const corporation = await page.request.get(`/api/corporations/${corporationId}`);
  expect(corporation.status()).toBe(200);
  const corporationKey = ((await corporation.json()) as { corporation_key: string })
    .corporation_key;

  await page.request.post("/api/auth/logout", { headers: CSRF_HEADERS });
  await page.goto("/login");
  const login = page.getByRole("form", { name: "法人ログイン" });
  await login.getByRole("textbox", { name: /法人Key/ }).fill(corporationKey);
  await login.getByLabel("ユーザーID").fill(loginId);
  await login.locator('input[name="password"]').fill(password);
  await login.getByRole("button", { name: "ログイン" }).click();
  await page.waitForURL(/\/tenant|\/change-password/, { timeout: 15_000 });
  if (page.url().includes("/change-password")) {
    await page.locator('input[name="current_password"]').fill(password);
    await page.locator('input[name="new_password"]').fill(`${password}Changed1`);
    await page.locator('input[name="confirm_password"]').fill(`${password}Changed1`);
    await page.getByRole("button", { name: "パスワードを変更して続行" }).click();
    await page.waitForURL("**/tenant**");
  }

  await test.step("法人ホームから端末証明書管理を開いて発行する", async () => {
    await page.goto("/tenant");
    await page.getByRole("link", { name: "端末証明書を管理" }).click();
    await page.waitForURL("**/tenant/corporation/terminal-certificates");
    await expect(page.getByRole("heading", { level: 1, name: "端末証明書管理" })).toBeVisible();
    const form = page.getByRole("form", { name: "端末証明書の発行" });
    const issued = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/tenant/terminal-certificates") &&
        response.request().method() === "POST",
    );
    await form.getByLabel(/端末名/).fill(terminalLabel);
    await form.getByLabel(/フィンガープリント/).fill(fingerprintA);
    await form.getByLabel(/シリアル番号/).fill("00:11:22");
    await form.getByLabel(/有効期限/).fill("2030-12-31");
    await form.getByRole("button", { name: "証明書を発行" }).click();
    expect((await issued).status()).toBe(201);
    const card = page.locator("li", { has: page.locator("code", { hasText: fingerprintA }) });
    await expect(card.getByText("有効", { exact: true })).toBeVisible();
  });

  await test.step("他法人の証明書操作を拒否する", async () => {
    const forbiddenGet = await page.request.get(
      `/api/tenant/terminal-certificates/${otherCertificateId}`,
    );
    expect(forbiddenGet.status()).toBe(403);
    const forbiddenRevoke = await page.request.post(
      `/api/tenant/terminal-certificates/${otherCertificateId}/revoke`,
      { headers: CSRF_HEADERS, data: {} },
    );
    expect(forbiddenRevoke.status()).toBe(403);
  });
});

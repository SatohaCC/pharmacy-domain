import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { evaluatePasswordPolicy } from "@/features/auth/passwordGenerator";
import { CorporationUserRegistration } from "./CorporationUserRegistration";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("CorporationUserRegistration", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("自動生成ボタンで安全な初期パスワードを設定し、そのまま法人ユーザーを発行できる", async () => {
    const user = userEvent.setup();
    const sentPayloads: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (
        url.endsWith("/api/vendor/corporations/corp-1/initial-admin") &&
        init?.method === "POST"
      ) {
        sentPayloads.push(JSON.parse(String(init.body ?? "{}")) as Record<string, unknown>);
        return jsonResponse(
          {
            id: "staff-1",
            user_id: "user-1",
            family_name: "山田",
            given_name: "太郎",
            contact: null,
            active: true,
            valid_until: null,
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${init?.method ?? "GET"} ${url}`);
    });

    render(<CorporationUserRegistration corporationId="corp-1" corporationName="テスト法人" />);

    await user.type(screen.getByLabelText(/名字/), "山田");
    await user.type(screen.getByLabelText(/名前/), "太郎");
    await user.type(screen.getByLabelText(/ユーザーID/), "corp-admin");
    await user.click(screen.getByRole("button", { name: "安全なパスワードを自動生成" }));

    const passwordInput = screen.getByLabelText(/初期パスワード/) as HTMLInputElement;
    expect(evaluatePasswordPolicy(passwordInput.value).isValid).toBe(true);
    const expectedPassword = passwordInput.value;

    await user.click(screen.getByRole("button", { name: "初回法人管理者を発行" }));

    await waitFor(() => expect(sentPayloads).toHaveLength(1));
    expect(sentPayloads[0]).toMatchObject({
      login_id: "corp-admin",
      password: expectedPassword,
    });
    expect(await screen.findByText("初回法人管理者を発行しました。")).toBeVisible();
  });
});

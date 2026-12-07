import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { evaluatePasswordPolicy } from "@/features/auth/passwordGenerator";
import * as staffApi from "@/features/staff/api";
import { CorporationUserRegistration } from "./CorporationUserRegistration";

describe("CorporationUserRegistration", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("自動生成ボタンで安全な初期パスワードを設定し、そのまま法人ユーザーを発行できる", async () => {
    const user = userEvent.setup();
    const issueSpy = vi.spyOn(staffApi, "issueInitialTenantAdmin").mockResolvedValue({
      id: "staff-1",
      user_id: "user-1",
      family_name: "山田",
      given_name: "太郎",
      contact: null,
      active: true,
      valid_until: null,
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

    await waitFor(() => expect(issueSpy).toHaveBeenCalledTimes(1));
    expect(issueSpy.mock.calls[0]?.[1]).toMatchObject({
      login_id: "corp-admin",
      password: expectedPassword,
    });
    expect(await screen.findByText("初回法人管理者を発行しました。")).toBeVisible();
  });
});

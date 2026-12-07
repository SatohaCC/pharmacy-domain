import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AuthUser } from "./schemas";
import { VendorUsersWorkspace } from "./VendorUsersWorkspace";

const adminUser: AuthUser = {
  id: "admin-1",
  email: "admin@vendor.example.com",
  display_name: "初期管理者",
  affiliation_type: "vendor",
  tenant_id: null,
  roles: ["vendor_admin"],
  status: "active",
  created_at: "2026-11-26T00:00:00Z",
  updated_at: "2026-11-26T00:00:00Z",
};

const memberUser: AuthUser = {
  id: "member-1",
  email: "member@vendor.example.com",
  display_name: "運用社員",
  affiliation_type: "vendor",
  tenant_id: null,
  roles: ["vendor_member"],
  status: "active",
  created_at: "2026-11-26T01:00:00Z",
  updated_at: "2026-11-26T01:00:00Z",
};

describe("VendorUsersWorkspace", () => {
  it("vendor_admin ロールでは安全なパスワード自動生成を使って新規ベンダー社員を発行し、成功後にフォームを初期化する", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(true);
    const onLogout = vi.fn();

    render(
      <VendorUsersWorkspace
        currentUser={adminUser}
        users={[adminUser]}
        isLoadingUsers={false}
        usersErrorMessage={null}
        isCreatingUser={false}
        createErrorMessage={null}
        createUserFacingError={null}
        lastIssuedUser={null}
        isLoggingOut={false}
        onCreateUser={onCreateUser}
        onDismissIssuedBanner={vi.fn()}
        onLogout={onLogout}
      />,
    );

    const nameInput = screen.getByLabelText(/氏名（表示名）/, { selector: "input" });
    const emailInput = screen.getByLabelText(/メールアドレス/, { selector: "input" });
    const passwordInput = screen.getByLabelText(/初期パスワード/, { selector: "input" });

    await user.type(nameInput, "運用 太郎");
    await user.type(emailInput, "taro@vendor.example.com");
    await user.click(screen.getByRole("button", { name: "安全なパスワードを自動生成" }));
    await user.click(screen.getByRole("button", { name: "ベンダー社員アカウントを発行" }));

    expect(onCreateUser).toHaveBeenCalledTimes(1);
    const payload = onCreateUser.mock.calls[0]?.[0];
    expect(payload.email).toBe("taro@vendor.example.com");
    expect(payload.display_name).toBe("運用 太郎");
    expect(payload.roles).toEqual(["vendor_member"]);
    expect(payload.password.length).toBeGreaterThanOrEqual(13);

    expect(nameInput).toHaveValue("");
    expect(emailInput).toHaveValue("");
    expect(passwordInput).toHaveValue("");

    await user.click(screen.getByRole("button", { name: "ログアウト" }));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("vendor_member ロールでは発行フォームや一覧を表示せず権限案内を表示する", () => {
    render(
      <VendorUsersWorkspace
        currentUser={memberUser}
        users={[]}
        isLoadingUsers={false}
        usersErrorMessage={null}
        isCreatingUser={false}
        createErrorMessage={null}
        createUserFacingError={null}
        lastIssuedUser={null}
        isLoggingOut={false}
        onCreateUser={vi.fn()}
        onDismissIssuedBanner={vi.fn()}
        onLogout={vi.fn()}
      />,
    );

    expect(screen.getByText("一般社員アカウントでログインしています")).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "ベンダー社員アカウントの発行" }),
    ).not.toBeInTheDocument();
  });

  it("発行時の利用終了日指定および他ベンダー社員のロール・期限・PW再設定・無効化操作を実行でき、自分自身は管理対象外となる", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(true);
    const onUpdateUser = vi.fn().mockResolvedValue(memberUser);
    const onDisableUser = vi.fn().mockResolvedValue({ ...memberUser, status: "disabled" });
    const onResetUserPassword = vi.fn().mockResolvedValue(memberUser);

    render(
      <VendorUsersWorkspace
        currentUser={adminUser}
        users={[adminUser, memberUser]}
        isLoadingUsers={false}
        usersErrorMessage={null}
        isCreatingUser={false}
        createErrorMessage={null}
        createUserFacingError={null}
        lastIssuedUser={null}
        isLoggingOut={false}
        onCreateUser={onCreateUser}
        onUpdateUser={onUpdateUser}
        onDisableUser={onDisableUser}
        onResetUserPassword={onResetUserPassword}
        onDismissIssuedBanner={vi.fn()}
        onLogout={vi.fn()}
      />,
    );

    // 自分自身には管理トグルが表示されない
    expect(screen.queryByText("アカウント管理（初期管理者）")).not.toBeInTheDocument();

    // 発行時に valid_until を指定できる
    await user.type(screen.getByLabelText(/氏名（表示名）/, { selector: "input" }), "期限 太郎");
    await user.type(
      screen.getByLabelText(/メールアドレス/, { selector: "input" }),
      "kigen@vendor.example.com",
    );
    await user.type(
      screen.getByLabelText(/利用終了日（任意）/, { selector: "input" }),
      "2027-03-31",
    );
    const [createGenBtn] = screen.getAllByRole("button", { name: "安全なパスワードを自動生成" });
    expect(createGenBtn).toBeDefined();
    if (createGenBtn) await user.click(createGenBtn);
    await user.click(screen.getByRole("button", { name: "ベンダー社員アカウントを発行" }));
    expect(onCreateUser).toHaveBeenCalledWith(
      expect.objectContaining({
        email: "kigen@vendor.example.com",
        valid_until: "2027-03-31",
      }),
    );

    // 他ユーザー行の管理パネルを開いて各操作を実行
    await user.click(screen.getByText("アカウント管理（運用社員）"));

    await user.click(screen.getByRole("button", { name: "ロールを保存" }));
    expect(onUpdateUser).toHaveBeenCalledWith({
      userId: "member-1",
      roles: ["vendor_member"],
    });

    const rowValidUntil = screen.getByLabelText("運用社員の利用終了日", { selector: "input" });
    await user.type(rowValidUntil, "2027-12-31");
    await user.click(screen.getByRole("button", { name: "利用終了日を保存" }));
    expect(onUpdateUser).toHaveBeenCalledWith({
      userId: "member-1",
      valid_until: "2027-12-31",
    });

    const resetGenButtons = screen.getAllByRole("button", { name: "安全なパスワードを自動生成" });
    const resetGenBtn = resetGenButtons[1];
    expect(resetGenBtn).toBeDefined();
    if (resetGenBtn) await user.click(resetGenBtn);
    const resetInput = screen.getByLabelText(/運用社員の新しい仮パスワード/, {
      selector: "input",
    }) as HTMLInputElement;
    const expectedPassword = resetInput.value;
    expect(expectedPassword.length).toBeGreaterThanOrEqual(13);
    await user.click(screen.getByRole("button", { name: "仮パスワードを再設定" }));
    expect(onResetUserPassword).toHaveBeenCalledWith("member-1", expectedPassword);

    await user.click(screen.getByRole("button", { name: "アカウントを無効化" }));
    expect(onDisableUser).toHaveBeenCalledWith("member-1");
  });
});

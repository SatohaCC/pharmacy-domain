import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { resolveSafeTenantRedirect, TenantLoginContainer } from "./TenantLoginContainer";
import { TENANT_CORPORATION_KEY_STORAGE_KEY, TenantLoginForm } from "./TenantLoginForm";

const replaceMock = vi.fn();
const pushMock = vi.fn();
let mockNextParam: string | null = null;

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
  useSearchParams: () => ({
    get: (key: string) => (key === "next" ? mockNextParam : null),
  }),
}));

const sampleTenantUser = {
  id: "tenant-user-1",
  email: null,
  login_id: "staff-001",
  display_name: "薬局太郎",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin" as const],
  status: "active" as const,
  created_at: "2026-11-26T00:00:00Z",
  updated_at: "2026-11-26T00:00:00Z",
};

describe("resolveSafeTenantRedirect", () => {
  it("法人配下の相対パスのみを許可し、外部や不正な遷移先は既定値へフォールバックする", () => {
    expect(resolveSafeTenantRedirect("/tenant")).toBe("/tenant");
    expect(resolveSafeTenantRedirect("/tenant/staff")).toBe("/tenant/staff");
    expect(resolveSafeTenantRedirect("/tenant/stores/123")).toBe("/tenant/stores/123");
    expect(resolveSafeTenantRedirect(null)).toBe("/tenant");
    expect(resolveSafeTenantRedirect("/vendor/corporations")).toBe("/tenant");
    expect(resolveSafeTenantRedirect("https://evil.example/")).toBe("/tenant");
    expect(resolveSafeTenantRedirect("//evil.example/")).toBe("/tenant");
    expect(resolveSafeTenantRedirect("/tenant/../vendor/users")).toBe("/tenant");
    expect(resolveSafeTenantRedirect("/tenant/staff\nLocation:x")).toBe("/tenant");
  });
});

describe("TenantLoginForm / TenantLoginContainer", () => {
  afterEach(() => {
    cleanup();
    globalThis.localStorage?.clear();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
    mockNextParam = null;
  });

  it("TC-04: 必須項目と法人Key形式を検証し、大文字正規化した法人Key・ユーザーID・パスワードを送信する", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(
      <TenantLoginForm
        isSubmitting={false}
        errorMessage={null}
        userFacingError={null}
        onSubmit={onSubmit}
      />,
    );

    await user.click(screen.getByRole("button", { name: "ログイン" }));
    expect(screen.getByText("法人Keyを入力してください。")).toBeVisible();
    expect(screen.getByText("ユーザーIDを入力してください。")).toBeVisible();
    expect(screen.getByText("パスワードを入力してください。")).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();

    await user.type(screen.getByRole("textbox", { name: /法人Key/ }), "bad");
    await user.click(screen.getByRole("button", { name: "ログイン" }));
    expect(screen.getByText("法人Keyは半角英数字6文字で入力してください。")).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();

    await user.clear(screen.getByRole("textbox", { name: /法人Key/ }));
    await user.type(screen.getByRole("textbox", { name: /法人Key/ }), "a7k3p9");
    await user.type(screen.getByLabelText(/ユーザーID/), "  STAFF-001 ");
    await user.type(screen.getByLabelText(/パスワード/, { selector: "input" }), "TenantPass123!");
    await user.click(screen.getByRole("button", { name: "ログイン" }));

    expect(onSubmit).toHaveBeenCalledWith({
      corporation_key: "A7K3P9",
      login_id: "STAFF-001",
      password: "TenantPass123!",
    });
    expect(globalThis.localStorage?.getItem(TENANT_CORPORATION_KEY_STORAGE_KEY)).toBeNull();
  });

  it("TC-04: 法人Key記憶ONで再描画時に復元され、OFF時は保存されない", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    const firstRender = render(
      <TenantLoginForm
        isSubmitting={false}
        errorMessage={null}
        userFacingError={null}
        onSubmit={onSubmit}
      />,
    );

    await user.type(screen.getByRole("textbox", { name: /法人Key/ }), "a7k3p9");
    await user.click(screen.getByRole("checkbox", { name: "この端末に法人Keyを記憶する" }));
    await user.type(screen.getByLabelText(/ユーザーID/), "staff-001");
    await user.type(screen.getByLabelText(/パスワード/, { selector: "input" }), "TenantPass123!");
    await user.click(screen.getByRole("button", { name: "ログイン" }));

    expect(globalThis.localStorage?.getItem(TENANT_CORPORATION_KEY_STORAGE_KEY)).toBe("A7K3P9");
    firstRender.unmount();

    const secondRender = render(
      <TenantLoginForm
        isSubmitting={false}
        errorMessage={null}
        userFacingError={null}
        onSubmit={onSubmit}
      />,
    );
    expect(screen.getByRole("textbox", { name: /法人Key/ })).toHaveValue("A7K3P9");
    expect(screen.getByRole("checkbox", { name: "この端末に法人Keyを記憶する" })).toBeChecked();

    await user.click(screen.getByRole("checkbox", { name: "この端末に法人Keyを記憶する" }));
    await user.type(screen.getByLabelText(/ユーザーID/), "staff-001");
    await user.type(screen.getByLabelText(/パスワード/, { selector: "input" }), "TenantPass123!");
    await user.click(screen.getByRole("button", { name: "ログイン" }));

    expect(globalThis.localStorage?.getItem(TENANT_CORPORATION_KEY_STORAGE_KEY)).toBeNull();
    secondRender.unmount();
  });

  it("既に法人セッションが有効なら即座に遷移し、ベンダーセッション時は法人ログインフォームを表示する", async () => {
    mockNextParam = "/tenant/staff";
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(Response.json(sampleTenantUser));

    const first = render(
      <QueryProvider>
        <TenantLoginContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/tenant/staff");
    });
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/me", expect.anything());
    first.unmount();

    replaceMock.mockReset();
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      Response.json({
        ...sampleTenantUser,
        affiliation_type: "vendor",
        tenant_id: null,
        roles: ["vendor_admin"],
        email: "admin@vendor.example.com",
        login_id: null,
      }),
    );

    render(
      <QueryProvider>
        <TenantLoginContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "法人ユーザーログイン" })).toBeVisible();
    });
    expect(replaceMock).not.toHaveBeenCalled();
  });
});

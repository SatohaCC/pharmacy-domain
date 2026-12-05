import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import {
  ForcePasswordChangeContainer,
  resolveSafePostPasswordChangeRedirect,
} from "./ForcePasswordChangeContainer";
import { TenantLoginContainer } from "./TenantLoginContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();
let currentSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
  useSearchParams: () => currentSearchParams,
}));

const pendingTenantUser = {
  id: "user-1",
  email: null,
  login_id: "staff-01",
  display_name: "佐藤 花子",
  affiliation_type: "tenant",
  tenant_id: "corp-a",
  roles: [],
  status: "active",
  created_at: "2026-12-05T00:00:00Z",
  updated_at: "2026-12-05T00:00:00Z",
  valid_until: null,
  must_change_password: true,
};

describe("初回パスワード変更強制フロー", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
    currentSearchParams = new URLSearchParams();
  });

  it("TenantLoginContainer は must_change_password=true のログイン後に /change-password へ遷移する", async () => {
    const user = userEvent.setup();
    currentSearchParams = new URLSearchParams("next=%2Ftenant%2Fstaff");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return new Response(JSON.stringify({ code: "UNAUTHORIZED", detail: "unauthorized" }), {
          status: 401,
        });
      }
      if (url.endsWith("/api/auth/login")) {
        return Response.json({
          user: pendingTenantUser,
          access_token_expires_in_seconds: 1800,
          refresh_token_expires_in_seconds: 28800,
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantLoginContainer />
      </QueryProvider>,
    );

    await user.type(await screen.findByRole("textbox", { name: /法人Key/ }), "CORPA1");
    await user.type(screen.getByLabelText(/ユーザーID/), "staff-01");
    await user.type(screen.getByLabelText(/^パスワード\s*\*?$/), "InitialPass123!");
    await user.click(screen.getByRole("button", { name: "ログイン" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/change-password?next=%2Ftenant%2Fstaff");
    });
  });

  it("ForcePasswordChangeContainer は確認用PW不一致を検証し、変更成功後に安全な next へ遷移する", async () => {
    const user = userEvent.setup();
    currentSearchParams = new URLSearchParams("next=%2Ftenant%2Fstaff");
    const changeBodies: unknown[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(pendingTenantUser);
      }
      if (url.endsWith("/api/auth/change-password")) {
        changeBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json({
          user: { ...pendingTenantUser, must_change_password: false },
          access_token_expires_in_seconds: 1800,
          refresh_token_expires_in_seconds: 28800,
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <ForcePasswordChangeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "初回パスワードの変更" })).toBeVisible();

    await user.type(screen.getByLabelText(/^現在のパスワード/), "InitialPass123!");
    await user.type(screen.getByLabelText(/^新しいパスワード(?!（確認）)/), "NewSecurePass123!");
    await user.type(screen.getByLabelText(/^新しいパスワード（確認）/), "DifferentPass123!");
    await user.click(screen.getByRole("button", { name: "パスワードを変更して続行" }));

    expect(
      await screen.findByText("新しいパスワードと確認用パスワードが一致しません。"),
    ).toBeVisible();
    expect(changeBodies).toHaveLength(0);

    const confirmInput = screen.getByLabelText(/^新しいパスワード（確認）/);
    await user.clear(confirmInput);
    await user.type(confirmInput, "NewSecurePass123!");
    await user.click(screen.getByRole("button", { name: "パスワードを変更して続行" }));

    await waitFor(() => expect(changeBodies).toHaveLength(1));
    expect(changeBodies[0]).toEqual({
      current_password: "InitialPass123!",
      new_password: "NewSecurePass123!",
    });
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/tenant/staff");
    });
  });

  it("resolveSafePostPasswordChangeRedirect はオープンリダイレクトや所属外パスを拒否し既定パスへ戻す", () => {
    expect(resolveSafePostPasswordChangeRedirect("//evil.example", "tenant")).toBe("/tenant");
    expect(resolveSafePostPasswordChangeRedirect("https://evil.example", "tenant")).toBe("/tenant");
    expect(resolveSafePostPasswordChangeRedirect("/tenant/../vendor", "tenant")).toBe("/tenant");
    expect(resolveSafePostPasswordChangeRedirect("/vendor/corporations", "tenant")).toBe("/tenant");
    expect(resolveSafePostPasswordChangeRedirect("/tenant/staff", "vendor")).toBe(
      "/vendor/corporations",
    );
    expect(resolveSafePostPasswordChangeRedirect("/tenant\n/staff", "tenant")).toBe("/tenant");
    expect(resolveSafePostPasswordChangeRedirect("/vendor/users", "vendor")).toBe("/vendor/users");
  });
});

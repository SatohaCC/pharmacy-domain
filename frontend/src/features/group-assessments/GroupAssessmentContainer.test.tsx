import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { GroupAssessmentContainer } from "./GroupAssessmentContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/group-assessments",
}));

const tenantAuthUser = {
  id: "user-1",
  email: null,
  login_id: "admin",
  display_name: "法人 管理者",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("GroupAssessmentContainer（一覧エラー表示）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧取得がエラーを返した際にアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      return Response.json({ error: { code: "FORBIDDEN", message: "権限不足" } }, { status: 403 });
    });

    render(
      <QueryProvider>
        <GroupAssessmentContainer scope="tenant" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
  });
});

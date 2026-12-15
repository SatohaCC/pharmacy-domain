import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { ReimbursementMasterRolloutsContainer } from "./ReimbursementMasterRolloutsContainer";

describe("ReimbursementMasterRolloutsContainer（一覧エラー表示）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧取得がエラーを返した際にアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({ error: { code: "FORBIDDEN", message: "権限不足" } }, { status: 403 }),
    );

    render(
      <QueryProvider>
        <ReimbursementMasterRolloutsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
  });
});

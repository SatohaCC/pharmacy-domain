import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { StaffRelationHistory } from "../api";
import { UserStoreAssignmentHistoryTab } from "./UserStoreAssignmentHistoryTab";

type RecordedRequest = {
  method: string;
  pathname: string;
  body: Record<string, unknown> | null;
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch(
  handler: (req: RecordedRequest) => Response | Promise<Response>,
): RecordedRequest[] {
  const requests: RecordedRequest[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const rawUrl =
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(rawUrl, "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const body =
      typeof init?.body === "string" && init.body.trim()
        ? (JSON.parse(init.body) as Record<string, unknown>)
        : null;
    const req: RecordedRequest = { method, pathname: url.pathname, body };
    requests.push(req);
    return handler(req);
  });
  return requests;
}

const relationView = {
  id: "rel-1",
  category: "regular",
  store_id: "store-1",
  valid_from: "2026-04-01",
  valid_to: null,
  recorded_at: "2026-04-01T09:00:00+09:00",
  recorded_by: "admin-1",
};

const sampleHistory: StaffRelationHistory[] = [
  {
    id: "rel-1",
    category: "regular",
    store_id: "store-1",
    store_name: "渋谷本店",
    valid_from: "2025-04-01",
    valid_to: "2026-04-01",
    effective_valid_to: null,
    cancelled: false,
    revision_count: 1,
    recorded_at: "2025-04-01T09:00:00+09:00",
    recorded_by: "admin-1",
  },
];

function renderTab() {
  const runMutation = vi.fn(async (fn: () => Promise<void>) => {
    await fn();
  });
  render(
    <UserStoreAssignmentHistoryTab
      staffId="staff-1"
      assignmentHistory={sampleHistory}
      appointmentHistory={[]}
      availableStoreOptions={[
        { value: "store-1", label: "渋谷本店" },
        { value: "store-2", label: "新宿支店" },
      ]}
      storeNameById={
        new Map([
          ["store-1", "渋谷本店"],
          ["store-2", "新宿支店"],
        ])
      }
      canEdit
      isMutating={false}
      today="2026-04-15"
      runMutation={runMutation}
    />,
  );
  return { runMutation };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Issue #416 TC-07（配線）: 配属履歴タブの登録・訂正・終了・取消", () => {
  it("登録時に最終在籍日を排他的な valid_to へ変換して送信する", async () => {
    // Arrange
    const user = userEvent.setup();
    const requests = stubFetch(() => jsonResponse(relationView, 201));
    renderTab();

    // Act
    await user.click(screen.getByRole("button", { name: "配属を登録" }));
    const validFromInput = screen.getByLabelText(/配属開始日/, { selector: "input" });
    await user.clear(validFromInput);
    await user.type(validFromInput, "2025-04-01");
    const lastDayInput = screen.getByLabelText(/最終在籍日（任意）/, { selector: "input" });
    await user.clear(lastDayInput);
    await user.type(lastDayInput, "2026-03-31");
    await user.click(screen.getByRole("button", { name: "登録を保存" }));

    // Assert: 開始 2025-04-01・最終 2026-03-31 は API 上 2026-04-01 終了
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations"),
      ).toMatchObject({
        method: "POST",
        body: {
          kind: "assignment",
          store_id: "store-1",
          valid_from: "2025-04-01",
          valid_to: "2026-04-01",
        },
      }),
    );
  });

  it("訂正時に既存の最終在籍日を表示し変更後の排他的な終了日を送信する", async () => {
    // Arrange
    const user = userEvent.setup();
    const requests = stubFetch(() => jsonResponse(relationView));
    renderTab();

    // Act
    await user.click(screen.getByRole("button", { name: "配属を訂正" }));
    const lastDayInput = screen.getByLabelText(/最終在籍日（任意）/, { selector: "input" });
    expect(lastDayInput).toHaveValue("2026-03-31");
    await user.clear(lastDayInput);
    await user.type(lastDayInput, "2025-12-31");
    await user.click(screen.getByRole("button", { name: "配属訂正を保存" }));

    // Assert
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-1"),
      ).toMatchObject({ method: "PUT", body: { valid_to: "2026-01-01" } }),
    );
  });

  it("終了時に最終在籍日を排他的な end_date へ変換して送信する", async () => {
    // Arrange
    const user = userEvent.setup();
    const requests = stubFetch(() => jsonResponse(relationView));
    renderTab();

    // Act
    await user.click(screen.getByRole("button", { name: "配属を終了" }));
    const lastDayInput = screen.getByLabelText(/配属の最終在籍日/, { selector: "input" });
    await user.clear(lastDayInput);
    await user.type(lastDayInput, "2026-02-28");
    await user.click(screen.getByRole("button", { name: "配属終了を確定" }));

    // Assert
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-1/end"),
      ).toMatchObject({ method: "POST", body: { end_date: "2026-03-01" } }),
    );
  });

  it("異動時に異動先店舗と新しい開始日・終了なしを送信する", async () => {
    // Arrange
    const user = userEvent.setup();
    const requests = stubFetch(() => jsonResponse(relationView, 201));
    renderTab();

    // Act
    await user.click(screen.getByRole("button", { name: "異動・切替" }));
    await user.click(screen.getByRole("combobox", { name: "異動先店舗" }));
    await user.click(await screen.findByRole("option", { name: /新宿支店/ }));
    const validFromInput = screen.getByLabelText(/変更後の配属開始日/, { selector: "input" });
    await user.clear(validFromInput);
    await user.type(validFromInput, "2026-05-01");
    await user.click(screen.getByRole("button", { name: "異動・切替を保存" }));

    // Assert
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-1/change"),
      ).toMatchObject({
        method: "POST",
        body: { store_id: "store-2", valid_from: "2026-05-01", valid_to: null },
      }),
    );
  });

  it("取消は確認後に実行し、キャンセルでは送信しない", async () => {
    // Arrange
    const user = userEvent.setup();
    const requests = stubFetch(() => jsonResponse({ ...relationView, cancelled: true }));
    renderTab();

    // Act: 確認フォームでキャンセルする
    await user.click(screen.getByRole("button", { name: "配属を取り消す" }));
    expect(screen.getByText(/誤登録として取り消します/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "キャンセル" }));
    expect(requests.filter((req) => req.pathname.endsWith("/cancel"))).toHaveLength(0);

    // Act: 再度開いて確定する
    await user.click(screen.getByRole("button", { name: "配属を取り消す" }));
    await user.click(screen.getByRole("button", { name: "取消を確定する" }));

    // Assert
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-1/cancel")
          ?.method,
      ).toBe("POST"),
    );
  });
});

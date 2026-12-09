import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { CorporationStoreAssignments } from "./CorporationStoreAssignments";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("選んだ法人のスタッフと店舗で配属を登録し、開始日の配属を表示する", async () => {
  const user = userEvent.setup();
  const assignment = {
    id: "assignment-1",
    store_id: "store-1",
    category: "regular",
    recorded_at: "2026-12-02T00:00:00Z",
    recorded_by: "vendor-1",
    valid_from: "2026-12-02",
    valid_to: null,
  };
  const postedPayloads: Record<string, unknown>[] = [];
  let registered = false;

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const rawUrl =
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(rawUrl, "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();

    if (method === "GET" && url.pathname === "/api/vendor/corporations/corp-1/staff") {
      return jsonResponse([
        {
          id: "staff-1",
          user_id: "user-1",
          family_name: "山田",
          given_name: "花子",
          contact: null,
          active: true,
        },
      ]);
    }
    if (
      method === "GET" &&
      url.pathname === "/api/stores" &&
      url.searchParams.get("corporation_id") === "corp-1"
    ) {
      return jsonResponse({
        items: [
          {
            id: "store-1",
            corporation_id: "corp-1",
            name: "ひかり薬局",
            business_status: "open",
            system_input_status: "enabled",
            created_at: "2026-12-01",
            updated_at: "2026-12-01",
          },
        ],
        total: 1,
      });
    }
    if (
      method === "POST" &&
      url.pathname === "/api/vendor/corporations/corp-1/staff/staff-1/assignments"
    ) {
      postedPayloads.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
      registered = true;
      return jsonResponse(assignment, 201);
    }
    if (
      method === "GET" &&
      url.pathname === "/api/vendor/corporations/corp-1/staff/staff-1/assignments"
    ) {
      return jsonResponse(
        registered && url.searchParams.get("as_of") === "2026-12-02" ? [assignment] : [],
      );
    }
    throw new Error(`想定外の通信: ${method} ${url.pathname}${url.search}`);
  });

  render(<CorporationStoreAssignments corporationId="corp-1" userId="vendor-1" />, {
    wrapper: QueryProvider,
  });

  await user.click(await screen.findByRole("combobox", { name: /配属するスタッフ/ }));
  await user.click(await screen.findByRole("option", { name: /山田 花子/ }));
  await user.click(await screen.findByRole("combobox", { name: /配属先の店舗/ }));
  await user.click(await screen.findByRole("option", { name: "ひかり薬局" }));
  fireEvent.change(screen.getByLabelText(/配属開始日/), { target: { value: "2026-12-02" } });
  await user.click(screen.getByRole("button", { name: "配属を登録" }));

  expect(await screen.findByText("店舗配属を登録しました。")).toBeVisible();
  expect(await screen.findByRole("listitem")).toHaveTextContent(/ひかり薬局（通常）.*2026-12-02/);
  expect(postedPayloads).toEqual([
    {
      kind: "assignment",
      store_id: "store-1",
      category: "regular",
      valid_from: "2026-12-02",
      valid_to: null,
    },
  ]);
});

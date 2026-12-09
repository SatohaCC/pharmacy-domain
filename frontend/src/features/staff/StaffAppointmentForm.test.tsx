import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { StaffAppointmentForm } from "./StaffAppointmentForm";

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

it("法人内のスタッフと店舗を選び、就任条件を送り、重複理由を表示する", async () => {
  const user = userEvent.setup();
  const postedPayloads: Record<string, unknown>[] = [];
  let postCount = 0;

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const rawUrl =
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(rawUrl, "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();

    if (method === "GET" && url.pathname === "/api/tenant/staff/appointment-stores") {
      return jsonResponse([{ id: "store-1", name: "ひかり薬局" }]);
    }
    if (method === "POST" && url.pathname === "/api/tenant/staff/staff-1/appointments") {
      postedPayloads.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
      postCount += 1;
      if (postCount === 1) {
        return jsonResponse(
          {
            code: "APPOINTMENT_OVERLAP",
            detail: "同じスタッフの別店舗への就任期間が重複しています。",
          },
          409,
        );
      }
      return jsonResponse(
        {
          id: "appointment-1",
          recorded_at: "2026-12-01T00:00:00Z",
          recorded_by: "admin-1",
          data: {
            declaration: "unreported",
            store_id: "store-1",
            valid_from: "2026-12-01",
            valid_to: null,
            tenure_from: "2025-12-01",
            tenure_to: null,
            weekly_hours: "32.5",
          },
        },
        201,
      );
    }
    throw new Error(`想定外の通信: ${method} ${url.pathname}${url.search}`);
  });

  render(
    <StaffAppointmentForm
      tenantId="corp-1"
      staff={[
        {
          id: "staff-1",
          user_id: "user-1",
          family_name: "山田",
          given_name: "花子",
          contact: null,
          active: true,
        },
      ]}
    />,
    { wrapper: QueryProvider },
  );

  await user.click(await screen.findByRole("combobox", { name: /就任するスタッフ/ }));
  await user.click(await screen.findByRole("option", { name: "山田 花子" }));
  await user.click(screen.getByRole("combobox", { name: /就任先の店舗/ }));
  await user.click(await screen.findByRole("option", { name: "ひかり薬局" }));
  fireEvent.change(screen.getByLabelText(/就任開始日/), { target: { value: "2026-12-01" } });
  fireEvent.change(screen.getByLabelText(/在籍開始日/), { target: { value: "2025-12-01" } });
  await user.type(screen.getByLabelText(/週勤務時間/), "32.5");
  await user.click(screen.getByRole("button", { name: "就任を登録" }));

  expect(
    await screen.findByText("同じスタッフの別店舗への就任期間が重複しています。"),
  ).toBeVisible();
  expect(postedPayloads[0]).toEqual({
    store_id: "store-1",
    valid_from: "2026-12-01",
    valid_to: null,
    tenure_from: "2025-12-01",
    tenure_to: null,
    weekly_hours: "32.5",
  });

  await user.click(screen.getByRole("button", { name: "就任を登録" }));
  expect(await screen.findByText("管理薬剤師の就任を登録しました。")).toBeVisible();
  expect(screen.getByRole("button", { name: "就任を登録" })).toBeDisabled();
});

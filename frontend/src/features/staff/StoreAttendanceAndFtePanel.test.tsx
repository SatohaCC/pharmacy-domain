import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { WorkRecord } from "./api";
import { StoreAttendanceAndFtePanel } from "./StoreAttendanceAndFtePanel";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const staffOptions = [
  { staffId: "staff-1", displayName: "鈴木 花子" },
  { staffId: "staff-2", displayName: "佐藤 一郎" },
];

const unconfirmedRecord: WorkRecord = {
  id: "work-1",
  data: {
    store_id: "store-1",
    kind: "actual",
    span: {
      start: "2026-04-01T09:00:00+09:00",
      end: "2026-04-01T18:00:00+09:00",
    },
    breaks: [
      {
        start: "2026-04-01T12:00:00+09:00",
        end: "2026-04-01T13:00:00+09:00",
      },
    ],
    confirmed: false,
  },
  recorded_at: "2026-04-01T18:05:00+09:00",
  recorded_by: "admin-1",
  correction_reason: null,
};

describe("StoreAttendanceAndFtePanel (Issue #365)", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("TC-01: 勤務実績の登録・単体/一括確認（理由不要）・訂正および 409 重複エラー表示ができる", async () => {
    const user = userEvent.setup();
    let records: WorkRecord[] = [structuredClone(unconfirmedRecord)];
    let registerCalls = 0;
    const registerPayloads: Record<string, unknown>[] = [];
    const batchConfirmPayloads: Record<string, unknown>[] = [];
    const correctionPayloads: Record<string, unknown>[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const rawUrl =
        typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(rawUrl, "http://localhost");
      const method = (init?.method ?? "GET").toUpperCase();

      if (method === "GET" && url.pathname === "/api/tenant/staff/staff-1/work-records") {
        return jsonResponse(records);
      }
      if (method === "POST" && url.pathname === "/api/tenant/staff/staff-1/work-records") {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        registerPayloads.push(body);
        registerCalls += 1;
        if (registerCalls === 1) {
          const created: WorkRecord = {
            ...structuredClone(unconfirmedRecord),
            id: "work-2",
            data: {
              ...structuredClone(unconfirmedRecord.data),
              span: {
                start: "2026-04-02T09:00:00+09:00",
                end: "2026-04-02T18:00:00+09:00",
              },
            },
          };
          records = [...records, created];
          return jsonResponse(created, 201);
        }
        return jsonResponse(
          {
            code: "WORK_RECORD_OVERLAP",
            detail: "同時刻に重複する勤務予定が既に存在します。",
          },
          409,
        );
      }
      if (
        method === "POST" &&
        url.pathname === "/api/tenant/staff/staff-1/work-records/work-1/confirm"
      ) {
        records = records.map((item) =>
          item.id === "work-1" ? { ...item, data: { ...item.data, confirmed: true } } : item,
        );
        return jsonResponse(records[0]);
      }
      if (method === "POST" && url.pathname === "/api/tenant/staff/staff-1/work-records/confirm") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { work_ids: string[] };
        batchConfirmPayloads.push(body);
        records = records.map((item) =>
          body.work_ids.includes(item.id)
            ? { ...item, data: { ...item.data, confirmed: true } }
            : item,
        );
        return jsonResponse(records.filter((item) => body.work_ids.includes(item.id)));
      }
      if (method === "PUT" && url.pathname === "/api/tenant/staff/staff-1/work-records/work-1") {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        correctionPayloads.push(body);
        records = records.map((item) =>
          item.id === "work-1"
            ? {
                ...item,
                data: { ...item.data, confirmed: true },
                correction_reason: String(body.correction_reason ?? ""),
              }
            : item,
        );
        return jsonResponse(records[0]);
      }
      throw new Error(`想定外の通信: ${method} ${url.pathname}${url.search}`);
    });

    render(
      <StoreAttendanceAndFtePanel
        storeId="store-1"
        storeName="さくら薬局 本店"
        readOnly={false}
        staffOptions={staffOptions}
      />,
    );

    expect(await screen.findByText("未確認")).toBeVisible();

    // 1. 新規登録
    await user.click(screen.getByRole("button", { name: "勤務実績を登録" }));
    await waitFor(() => expect(registerPayloads).toHaveLength(1));
    expect(registerPayloads[0]).toMatchObject({
      store_id: "store-1",
      kind: "actual",
      confirmed: false,
    });

    // 2. 単体ワンクリック確認（訂正理由不要）
    const singleConfirmButtons = await screen.findAllByRole("button", { name: "確認済みにする" });
    const [singleConfirmButton] = singleConfirmButtons;
    if (!singleConfirmButton) throw new Error("確認済みにするボタンがありません");
    await user.click(singleConfirmButton);

    // 3. 残りの未確認実績を一括確認
    await user.click(await screen.findByRole("button", { name: "未確認実績を一括確認（1件）" }));
    await waitFor(() => expect(batchConfirmPayloads).toEqual([{ work_ids: ["work-2"] }]));

    // 4. 訂正理由付き訂正
    const editButtons = await screen.findAllByRole("button", { name: "訂正" });
    const [editButton] = editButtons;
    if (!editButton) throw new Error("訂正ボタンがありません");
    await user.click(editButton);
    await user.type(screen.getByLabelText(/訂正理由/, { selector: "input" }), "打刻漏れ修正");
    await user.click(screen.getByRole("button", { name: "訂正を保存" }));
    await waitFor(() => expect(correctionPayloads).toHaveLength(1));
    expect(correctionPayloads[0]).toMatchObject({
      correction_reason: "打刻漏れ修正",
      breaks: unconfirmedRecord.data.breaks,
    });

    // 5. 409 重複エラー表示
    await user.click(screen.getByRole("button", { name: "勤務実績を登録" }));
    expect(await screen.findByText("勤務予定・実績が重複しています")).toBeVisible();
    expect(screen.getByText("同時刻に重複する勤務予定が既に存在します。")).toBeVisible();
  });

  it("TC-02: 対象資格フィルタ付きで店舗別 FTE を集計し、corporation_viewer は閲覧専用となる", async () => {
    const user = userEvent.setup();
    const ftePayloads: Record<string, unknown>[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const rawUrl =
        typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(rawUrl, "http://localhost");
      const method = (init?.method ?? "GET").toUpperCase();

      if (method === "GET" && url.pathname === "/api/tenant/staff/staff-1/work-records") {
        return jsonResponse([unconfirmedRecord]);
      }
      if (
        method === "POST" &&
        url.pathname === "/api/tenant/stores/store-1/full-time-equivalents"
      ) {
        ftePayloads.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
        return jsonResponse({
          store_id: "store-1",
          input: {
            purpose: "人員配置基準",
            rule_version: "令和6年度",
            period: {
              start: "2026-04-01T00:00:00+09:00",
              end: "2026-04-30T23:59:00+09:00",
            },
            denominator_hours: "160",
            decimal_places: 2,
            rounding: "down",
            recorded_as_of: null,
            qualification_kinds: ["薬剤師"],
          },
          net_work_seconds: "28800",
          full_time_equivalents: "0.05",
          contributions: [
            {
              work_id: "work-1",
              staff_id: "staff-1",
              staff_name: "鈴木 花子",
              qualification_kinds: ["薬剤師", "保険薬剤師"],
              recorded_at: "2026-04-01T18:05:00+09:00",
              net_work_seconds: "28800",
            },
          ],
        });
      }
      throw new Error(`想定外の通信: ${method} ${url.pathname}${url.search}`);
    });

    render(
      <StoreAttendanceAndFtePanel
        storeId="store-1"
        storeName="さくら薬局 本店"
        readOnly={true}
        staffOptions={staffOptions}
      />,
    );

    expect(
      await screen.findByText(
        /法人一般者（閲覧専用）のため、勤務予定・実績の登録・確認・訂正は行えません/,
      ),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "勤務実績を登録" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "確認済みにする" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "訂正" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "薬剤師" }));
    await user.click(screen.getByRole("button", { name: "常勤換算を集計" }));

    await waitFor(() => expect(ftePayloads).toHaveLength(1));
    expect(ftePayloads[0]).toMatchObject({ qualification_kinds: ["薬剤師"] });
    expect(await screen.findByText("常勤換算数（FTE）: 0.05")).toBeVisible();
    const fteRegion = screen.getByRole("region", { name: "さくら薬局 本店 常勤換算（FTE）集計" });
    expect(within(fteRegion).getByRole("cell", { name: "鈴木 花子" })).toBeVisible();
    expect(within(fteRegion).getByRole("cell", { name: /保険薬剤師/ })).toBeVisible();
  });
});

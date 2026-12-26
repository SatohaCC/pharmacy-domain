import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PublicProgramDesignationsContainer } from "./PublicProgramDesignationsContainer";
import {
  groupDesignationsByKind,
  PublicProgramDesignationsWorkspace,
} from "./PublicProgramDesignationsWorkspace";
import type { PublicProgramDesignation } from "./schemas";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/public-program-designations",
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

const store1 = {
  id: "store-1",
  name: "店舗1",
  pharmacy_name: "さくら薬局 本店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: true,
  permissions: [],
};

const store2 = {
  id: "store-2",
  name: "店舗2",
  pharmacy_name: "さくら薬局 支店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: [],
};

const storeOptions = [{ value: "store-1", label: "さくら薬局 本店" }];

function makeLanding(
  adminTier: "corporation_admin" | "corporation_viewer" | "store_admin",
  stores = [store1, store2],
) {
  return {
    admin_tier: adminTier,
    is_corporation_admin: adminTier === "corporation_admin",
    is_corporation_viewer: adminTier === "corporation_viewer",
    stores,
    recommended_route: "/tenant",
    empty_state_kind: "none" as const,
  };
}

const designations: PublicProgramDesignation[] = [
  {
    id: "designation-assistance",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "public_assistance",
    number: "生活保護001",
    authority: "東京都福祉保健局",
    valid_from: "2026-04-01",
    valid_to: null,
    confirmed: true,
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: "指定書確認済み",
    recorded_by: "admin-1",
  },
  {
    id: "designation-workers",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "workers_compensation",
    number: "労災002",
    authority: "労働基準監督署",
    valid_from: "2026-04-01",
    valid_to: "2027-03-31",
    confirmed: true,
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: null,
    recorded_by: "admin-1",
  },
];

function renderWorkspace(
  overrides: Partial<Parameters<typeof PublicProgramDesignationsWorkspace>[0]> = {},
) {
  const props = {
    storeId: "store-1",
    storeOptions,
    asOf: "2026-04-15",
    designations,
    actionError: null,
    isWorking: false,
    onStoreIdChange: vi.fn(),
    onAsOfChange: vi.fn(),
    onRegister: vi.fn(),
    onUpdate: vi.fn(),
    ...overrides,
  };
  render(<PublicProgramDesignationsWorkspace {...props} />);
  return props;
}

describe("PublicProgramDesignationsWorkspace", () => {
  afterEach(() => {
    cleanup();
  });

  it("複数制度を制度別にまとめ、基準日時点で有効な指定を表示する", () => {
    const groups = groupDesignationsByKind(designations);
    expect(groups).toHaveLength(2);
    expect(groups.map((group) => group.key)).toEqual(["public_assistance", "workers_compensation"]);

    renderWorkspace();

    expect(screen.getByText(/制度: 生活保護（public_assistance）/)).toBeInTheDocument();
    expect(screen.getByText(/制度: 労災（workers_compensation）/)).toBeInTheDocument();
    expect(screen.getByText(/指定番号: 生活保護001/)).toBeInTheDocument();
    expect(screen.getByText(/指定番号: 労災002/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("2026-04-15")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();
  });

  it("制度別の指定登録操作を渡し、店舗未選択時は抑止する", async () => {
    const user = userEvent.setup();
    const onRegister = vi.fn();
    const view = render(
      <PublicProgramDesignationsWorkspace
        storeId=""
        storeOptions={storeOptions}
        asOf="2026-04-15"
        designations={designations}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onAsOfChange={vi.fn()}
        onRegister={onRegister}
        onUpdate={vi.fn()}
      />,
    );

    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "介護003");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "区役所");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));
    expect(onRegister).not.toHaveBeenCalled();
    expect(screen.getByText("対象店舗を選択してください。")).toBeVisible();

    view.rerender(
      <PublicProgramDesignationsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        asOf="2026-04-15"
        designations={designations}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onAsOfChange={vi.fn()}
        onRegister={onRegister}
        onUpdate={vi.fn()}
      />,
    );
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));

    expect(onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        storeId: "store-1",
        body: expect.objectContaining({
          kind: "public_assistance",
          number: "介護003",
          authority: "区役所",
          valid_from: "2026-04-01",
          confirmed: true,
          evidence: null,
        }),
      }),
    );
  });

  it("AC-01: 改訂ボタン押下直後は更新せず既存値をフォームへ読み込み、確定時のみ onUpdate を呼ぶ", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    await user.click(
      screen.getAllByRole("button", { name: "この指定を改訂する" })[0] as HTMLElement,
    );
    expect(props.onUpdate).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: "指定番号" })).toHaveValue("生活保護001");
    expect(screen.getByRole("textbox", { name: "根拠機関" })).toHaveValue("東京都福祉保健局");
    expect(screen.getByRole("textbox", { name: "根拠メモ" })).toHaveValue("指定書確認済み");
    expect(screen.getByRole("combobox", { name: "制度種別" })).toBeDisabled();
    expect(screen.getByRole("combobox", { name: "対象店舗" })).toBeDisabled();
    expect(screen.getByLabelText("基準日")).toBeDisabled();

    await user.clear(screen.getByRole("textbox", { name: "指定番号" }));
    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "生活保護001改");
    await user.click(screen.getByRole("button", { name: "公費指定の改訂を確定する" }));

    expect(props.onUpdate).toHaveBeenCalledTimes(1);
    expect(props.onUpdate).toHaveBeenCalledWith(
      {
        storeId: "store-1",
        designationId: "designation-assistance",
        body: expect.objectContaining({
          number: "生活保護001改",
          authority: "東京都福祉保健局",
          confirmed: true,
          evidence: "指定書確認済み",
        }),
      },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    );
    // onSuccess 未呼出の間は改訂モードが維持される（失敗時に新規登録モードへ化けない）。
    expect(screen.getByRole("button", { name: "公費指定の改訂を確定する" })).toBeVisible();

    // キャンセル時は改訂モードを抜け、フォーム値も初期化される。
    await user.click(screen.getByRole("button", { name: "改訂をキャンセル" }));
    expect(screen.getByRole("button", { name: "公費指定を登録する" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "指定番号" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "根拠機関" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "対象店舗" })).toBeEnabled();
  });

  it("閲覧専用モードでは一覧のみ表示し登録・改訂操作を出さない", () => {
    renderWorkspace({ readOnly: true, viewerNotice: "閲覧専用です。" });

    expect(screen.getByText("閲覧専用モード")).toBeVisible();
    expect(screen.getByText(/指定番号: 生活保護001/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "公費指定を登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "この指定を改訂する" })).not.toBeInTheDocument();
  });
});

describe("PublicProgramDesignationsContainer（アンマウント防止・エラー表示・権限境界）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("AC-02: 一覧読み込み中（isLoading）でもアンマウントされず選択値を維持する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(Response.json(tenantAuthUser));
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Promise.resolve(Response.json(makeLanding("corporation_admin", [store1])));
      }
      return new Promise(() => {});
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(storeSelect).toHaveTextContent("さくら薬局 本店");
    expect(screen.getByText("公費指定を読み込み中…")).toBeVisible();
  });

  it("AC-03: 一覧取得がエラーを返した際にアラート表示される", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      return Response.json(
        { error: { code: "FORBIDDEN", message: "参照権限がありません。" } },
        { status: 403 },
      );
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
  });

  it("AC-03: mutation 失敗後に別 mutation が成功すると古いエラーがクリアされる", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      if (method === "GET" && url.includes("public-program-designations")) {
        return Response.json({ items: designations, total: designations.length });
      }
      if (method === "POST" && url.includes("public-program-designations")) {
        return Response.json({ error: { code: "CONFLICT", message: "重複登録" } }, { status: 409 });
      }
      if (method === "PATCH" && url.includes("public-program-designations")) {
        return Response.json({ ...designations[0], number: "生活保護001改" });
      }
      return Response.json({ items: [], total: 0 });
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    await screen.findByText(/指定番号: 生活保護001/);

    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "新規001");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "東京都");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 409");

    await user.click(
      screen.getAllByRole("button", { name: "この指定を改訂する" })[0] as HTMLElement,
    );
    await user.click(screen.getByRole("button", { name: "公費指定の改訂を確定する" }));
    await waitFor(() => {
      expect(screen.queryByRole("alert")).toBeNull();
      expect(screen.getByRole("button", { name: "公費指定を登録する" })).toBeVisible();
      expect(screen.getByRole("textbox", { name: "指定番号" })).toHaveValue("");
    });
  });

  it("改訂 API が失敗（409）したときは改訂モードが維持され、再送信も新規登録にならず改訂のままになる", async () => {
    const user = userEvent.setup();
    const methods: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      if (method === "GET" && url.includes("public-program-designations")) {
        return Response.json({ items: designations, total: designations.length });
      }
      if (url.includes("public-program-designations")) {
        methods.push(method);
        return Response.json({ error: { code: "CONFLICT", message: "競合" } }, { status: 409 });
      }
      return Response.json({ items: [], total: 0 });
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    await screen.findByText(/指定番号: 生活保護001/);

    await user.click(
      screen.getAllByRole("button", { name: "この指定を改訂する" })[0] as HTMLElement,
    );
    await user.click(screen.getByRole("button", { name: "公費指定の改訂を確定する" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 409");

    expect(screen.getByRole("button", { name: "公費指定の改訂を確定する" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "指定番号" })).toHaveValue("生活保護001");
    await user.click(screen.getByRole("button", { name: "公費指定の改訂を確定する" }));
    await waitFor(() => {
      expect(methods).toEqual(["PATCH", "PATCH"]);
    });
  });

  it("mutation エラーと一覧エラーが同時発生したとき両方が結合表示され、同一文言は重複しない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      if (method === "GET") {
        return Response.json(
          { error: { code: "FORBIDDEN", message: "参照不可" } },
          { status: 403 },
        );
      }
      return Response.json({ error: { code: "CONFLICT", message: "重複" } }, { status: 409 });
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");

    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "新規001");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "東京都");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("HTTP 409");
      expect(alert).toHaveTextContent("HTTP 403");
    });

    // 同一文言（両方 403）の場合は重複結合されない。
    vi.restoreAllMocks();
    cleanup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      return Response.json({ error: { code: "FORBIDDEN", message: "権限不足" } }, { status: 403 });
    });
    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );
    const storeSelect2 = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect2);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "新規002");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "東京都");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));
    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toBe("HTTP 403");
    });
  });

  it("法人一般者は閲覧専用で一覧を参照でき書込操作が表示されない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAuthUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_viewer", [store1]));
      }
      if (url.includes("public-program-designations")) {
        return Response.json({ items: designations, total: designations.length });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閲覧専用モード")).toBeVisible();
    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(await screen.findByText(/指定番号: 生活保護001/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "公費指定を登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "この指定を改訂する" })).not.toBeInTheDocument();
  });

  it("店舗管理者は管理対象店舗のみ選択でき、登録時に store-admin 経路を使用する", async () => {
    const user = userEvent.setup();
    const postedUrls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "POST") {
        postedUrls.push(url);
        return Response.json(designations[0], { status: 201 });
      }
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAuthUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("store_admin", [store1, store2]));
      }
      return Response.json({ items: [], total: 0 });
    });

    render(
      <QueryProvider>
        <PublicProgramDesignationsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    expect(await screen.findByRole("option", { name: "さくら薬局 本店" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "さくら薬局 支店" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "さくら薬局 本店" }));
    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "生活保護999");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "東京都");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));

    await waitFor(() => {
      expect(
        postedUrls.some((url) =>
          url.endsWith("/api/tenant/stores/store-1/public-program-designations/store-admin"),
        ),
      ).toBe(true);
    });
  });
});

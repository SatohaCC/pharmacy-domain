import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import {
  PatientTabsContext,
  type PatientTabsContextValue,
} from "@/features/tenant-home/PatientTabsContext";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDirectoryContainer } from "./PatientDirectoryContainer";

const pushMock = vi.fn();
const replaceMock = vi.fn();
let currentSearch = "storeId=store-a";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => "/tenant/patients",
  useSearchParams: () => new URLSearchParams(currentSearch),
}));

const authUser = {
  id: "user-1",
  email: null,
  login_id: "staff-01",
  display_name: "担当 薬剤師",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: [],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

const landingResponse = {
  admin_tier: "store_user" as const,
  is_corporation_admin: false,
  is_corporation_viewer: false,
  recommended_route: "/tenant",
  empty_state_kind: "none" as const,
  stores: [
    {
      id: "store-a",
      name: "さくら本店",
      business_status: "open" as const,
      closed_store_view_enabled: false,
      access_mode: "full" as const,
      is_store_admin: false,
      permissions: ["medication_history_read" as const, "medication_history_write" as const],
    },
    {
      id: "store-b",
      name: "さくら支店",
      business_status: "open" as const,
      closed_store_view_enabled: false,
      access_mode: "full" as const,
      is_store_admin: false,
      permissions: ["medication_history_read" as const],
    },
  ],
};

function makeListResponse(
  items: Array<{ patient_id: string; full_name: string; public_ref: string }>,
) {
  return {
    total_count: items.length,
    page: 1,
    page_size: 50,
    has_next: false,
    max_limit_reached: false,
    items: items.map((item) => ({
      patient_id: item.patient_id,
      patient: {
        full_name: item.full_name,
        full_name_kana: "ヤマダ タロウ",
        birth_date: "1990-01-15",
        age: 37,
        sex: "male" as const,
        last_visit_date: "2027-01-15",
        public_ref: item.public_ref,
      },
      last_event_at: "2027-01-15T01:00:00Z",
      previous_event_at: null,
      own_store_record_count: 1,
      has_unfinalized_entry: true,
      has_allergy_info: false,
      has_remaining_medication_note: false,
      has_ongoing_precaution: false,
    })),
  };
}

function renderWithShell(
  activeStoreId: string,
  openTabMock?: PatientTabsContextValue["openTab"],
  tabLimitError?: string | null,
) {
  return render(
    <QueryProvider>
      <TenantConsoleContext.Provider
        value={{
          currentUser: authUser,
          adminTier: "store_user",
          hasAccessibleStores: true,
          canOpenTraining: false,
          activeStoreId,
          isLoggingOut: false,
          onLogout: vi.fn(),
          onSelectStore: vi.fn(),
          handleSessionExpired: vi.fn(),
        }}
      >
        {openTabMock ? (
          <PatientTabsContext.Provider
            value={{
              tabs: [],
              hasAnyUnsavedDraft: false,
              isSavingTabs: false,
              tabLimitError: tabLimitError ?? null,
              clearTabLimitError: vi.fn(),
              tabActionError: null,
              clearTabActionError: vi.fn(),
              openTab: openTabMock,
              registerOrSyncTab: vi.fn(),
              syncTabMeta: vi.fn(),
              setTabDraft: vi.fn(),
              markTabDraftSaved: vi.fn(),
              setTabActiveDetailTab: vi.fn(),
              setTabReceptionId: vi.fn(),
              requestCloseTab: vi.fn(),
              hasTab: () => false,
              getTab: () => undefined,
              markNavigatingTo: vi.fn(),
              getIntendedPathname: () => null,
            }}
          >
            <PatientDirectoryContainer mode="list" />
          </PatientTabsContext.Provider>
        ) : (
          <PatientDirectoryContainer mode="list" />
        )}
      </TenantConsoleContext.Provider>
    </QueryProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  pushMock.mockReset();
  replaceMock.mockReset();
  currentSearch = "storeId=store-a";
  sessionStorage.clear();
});

describe("PatientDirectoryContainer", () => {
  it("AC-01: 初期表示で選択店舗の today_only=true と最新受付順を送信し、本回来局解除で再取得し、店舗切替で既定値へ戻る", async () => {
    const user = userEvent.setup();
    const listBodies: Array<Record<string, unknown>> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(authUser);
      if (url.endsWith("/api/tenant/stores")) return Response.json(landingResponse);
      if (url.endsWith("/api/tenant/medication-history/patients/list")) {
        listBodies.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
        return Response.json(
          makeListResponse([
            { patient_id: "internal-p1", full_name: "当日 太郎", public_ref: "pat_000000000001" },
          ]),
        );
      }
      return Response.json({});
    });

    const view = renderWithShell("store-a");

    const todayCheckbox = await screen.findByRole("checkbox", { name: "本回来局" });
    expect(todayCheckbox).toBeChecked();
    await waitFor(() => {
      expect(listBodies[0]).toMatchObject({
        store_id: "store-a",
        today_only: true,
        sort: "recent_visit_desc",
        page: 1,
      });
    });

    // 本回来局を外すと today_only: false で再取得する。
    await user.click(todayCheckbox);
    await waitFor(() => {
      expect(listBodies.at(-1)).toMatchObject({
        store_id: "store-a",
        today_only: false,
      });
    });

    // 店舗切替時はフィルタが既定値（today_only: true）に初期化される。
    currentSearch = "storeId=store-b";
    view.rerender(
      <QueryProvider>
        <TenantConsoleContext.Provider
          value={{
            currentUser: authUser,
            adminTier: "store_user",
            hasAccessibleStores: true,
            canOpenTraining: false,
            activeStoreId: "store-b",
            isLoggingOut: false,
            onLogout: vi.fn(),
            onSelectStore: vi.fn(),
            handleSessionExpired: vi.fn(),
          }}
        >
          <PatientDirectoryContainer mode="list" />
        </TenantConsoleContext.Provider>
      </QueryProvider>,
    );

    const resetCheckbox = await screen.findByRole("checkbox", { name: "本回来局" });
    expect(resetCheckbox).toBeChecked();
    await waitFor(() => {
      expect(listBodies.at(-1)).toMatchObject({
        store_id: "store-b",
        today_only: true,
        sort: "recent_visit_desc",
        page: 1,
      });
    });
  });

  it("AC-02: openTab が成功した場合のみ遷移し、上限超過時は遷移しない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(authUser);
      if (url.endsWith("/api/tenant/stores")) return Response.json(landingResponse);
      if (url.endsWith("/api/tenant/medication-history/patients/list")) {
        return Response.json(
          makeListResponse([
            { patient_id: "internal-p1", full_name: "当日 太郎", public_ref: "pat_000000000001" },
          ]),
        );
      }
      return Response.json({});
    });

    const openTab = vi
      .fn<PatientTabsContextValue["openTab"]>()
      .mockReturnValueOnce({
        ok: true,
        href: "/tenant/patients/pat_000000000001?storeId=store-a",
        reused: false,
      })
      .mockReturnValueOnce({
        ok: false,
        reason: "limit",
      });

    renderWithShell("store-a", openTab);
    const row = await screen.findByRole("row", { name: /当日 太郎/ });

    await user.click(within(row).getByRole("button", { name: "当日 太郎" }));
    expect(openTab).toHaveBeenNthCalledWith(1, {
      patientRef: "pat_000000000001",
      storeId: "store-a",
      label: "当日 太郎",
    });
    expect(pushMock).toHaveBeenCalledWith("/tenant/patients/pat_000000000001?storeId=store-a");

    pushMock.mockReset();
    await user.click(within(row).getByRole("button", { name: "当日 太郎" }));
    expect(openTab).toHaveBeenCalledTimes(2);
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("AC-02 / Blocking#3: sessionStorage 保存失敗時は openTab も遷移も実行せずエラーを表示する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(authUser);
      if (url.endsWith("/api/tenant/stores")) return Response.json(landingResponse);
      if (url.endsWith("/api/tenant/medication-history/patients/list")) {
        return Response.json(
          makeListResponse([
            { patient_id: "internal-p1", full_name: "当日 太郎", public_ref: "pat_000000000001" },
          ]),
        );
      }
      return Response.json({});
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota exceeded");
    });
    const openTab = vi.fn<PatientTabsContextValue["openTab"]>().mockReturnValue({
      ok: true,
      href: "/tenant/patients/pat_000000000001?storeId=store-a",
      reused: false,
    });

    renderWithShell("store-a", openTab);
    const row = await screen.findByRole("row", { name: /当日 太郎/ });
    await user.click(within(row).getByRole("button", { name: "当日 太郎" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("患者の選択を引き継げませんでした");
    expect(openTab).not.toHaveBeenCalled();
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("AC-02 / Blocking#3: public_ref が空または openTab が invalid を返したときはエラーを表示し遷移しない", async () => {
    const user = userEvent.setup();
    let listItems = [{ patient_id: "internal-p1", full_name: "参照なし 太郎", public_ref: "" }];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(authUser);
      if (url.endsWith("/api/tenant/stores")) return Response.json(landingResponse);
      if (url.endsWith("/api/tenant/medication-history/patients/list")) {
        return Response.json(makeListResponse(listItems));
      }
      return Response.json({});
    });
    const openTab = vi.fn<PatientTabsContextValue["openTab"]>().mockReturnValue({
      ok: false,
      reason: "invalid",
    });

    const view = renderWithShell("store-a", openTab);
    const emptyRow = await screen.findByRole("row", { name: /参照なし 太郎/ });
    await user.click(within(emptyRow).getByRole("button", { name: "参照なし 太郎" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "患者の参照情報を取得できなかったため詳細を開けませんでした。",
    );
    expect(openTab).not.toHaveBeenCalled();
    expect(pushMock).not.toHaveBeenCalled();

    view.unmount();
    listItems = [
      { patient_id: "internal-p2", full_name: "不正返却 花子", public_ref: "pat_000000000002" },
    ];
    renderWithShell("store-a", openTab);
    const invalidRow = await screen.findByRole("row", { name: /不正返却 花子/ });
    await user.click(within(invalidRow).getByRole("button", { name: "不正返却 花子" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "患者の参照情報を取得できなかったため詳細を開けませんでした。",
    );
    expect(openTab).toHaveBeenCalledTimes(1);
    expect(pushMock).not.toHaveBeenCalled();
  });
});

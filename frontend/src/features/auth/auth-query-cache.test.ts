import { renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/lib/api/apiClient";

const captured = vi.hoisted(() => ({
  options: null as {
    removeKeys?: readonly (readonly unknown[])[];
    onSuccess?: (...args: never[]) => void;
  } | null,
  queryArgs: null as {
    refetchOnWindowFocus?: boolean;
    refetchOnReconnect?: boolean;
  } | null,
  queryResult: {
    data: { id: "user-1" } as { id: string } | null,
    error: null as Error | null,
    isFetching: false,
  },
  removeQueries: vi.fn(),
  invalidateQueries: vi.fn(),
}));

vi.mock("@/shared/lib/query/useAppMutation", () => ({
  useAppMutation: (options: {
    removeKeys?: readonly (readonly unknown[])[];
    onSuccess?: (...args: never[]) => void;
  }) => {
    captured.options = options;
    return {};
  },
}));

vi.mock("@/shared/lib/query/useAppQuery", () => ({
  useAppQuery: (args: { refetchOnWindowFocus?: boolean; refetchOnReconnect?: boolean }) => {
    captured.queryArgs = args;
    return captured.queryResult;
  },
  useInvalidateAppQueries: () => captured.invalidateQueries,
}));

vi.mock("@/shared/lib/query/useRemoveQueries", () => ({
  useRemoveQueries: () => captured.removeQueries,
}));

import {
  AUTH_SESSION_CHANGED_KEY,
  useAuthLogin,
  useAuthLogout,
  useChangePassword,
  useCurrentAuthUser,
} from "./useAuth";

afterEach(() => {
  captured.removeQueries.mockClear();
  captured.invalidateQueries.mockClear();
  captured.queryArgs = null;
  captured.queryResult = { data: { id: "user-1" }, error: null, isFetching: false };
  globalThis.localStorage.removeItem(AUTH_SESSION_CHANGED_KEY);
});

it("removes medication history from the shared cache after logout", () => {
  useAuthLogout();

  expect(captured.options?.removeKeys).toContainEqual(["medication-history"]);
  captured.options?.onSuccess?.();
  expect(globalThis.localStorage.getItem(AUTH_SESSION_CHANGED_KEY)).not.toBeNull();
});

it("removes medication history and notifies other tabs after login", () => {
  useAuthLogin();

  expect(captured.options?.removeKeys).toContainEqual(["medication-history"]);
  captured.options?.onSuccess?.({} as never);
  expect(globalThis.localStorage.getItem(AUTH_SESSION_CHANGED_KEY)).not.toBeNull();
});

it("removes medication history and notifies other tabs after password change", () => {
  useChangePassword();

  expect(captured.options?.removeKeys).toContainEqual(["medication-history"]);
  captured.options?.onSuccess?.({} as never);
  expect(globalThis.localStorage.getItem(AUTH_SESSION_CHANGED_KEY)).not.toBeNull();
});

it("clears auth and medication history queries after another tab changes accounts", () => {
  renderHook(() => useCurrentAuthUser());

  window.dispatchEvent(new StorageEvent("storage", { key: AUTH_SESSION_CHANGED_KEY }));

  expect(captured.invalidateQueries).toHaveBeenCalledWith(["auth", "me"]);
  expect(captured.removeQueries).toHaveBeenCalledWith(["medication-history"]);
});

it("does not refetch the current user on window focus or reconnect", () => {
  renderHook(() => useCurrentAuthUser());

  expect(captured.queryArgs?.refetchOnWindowFocus).toBe(false);
  expect(captured.queryArgs?.refetchOnReconnect).toBe(false);
});

it("keeps the cached user when the failure is not an authentication error", () => {
  captured.queryResult = {
    data: { id: "user-1" },
    error: new ApiError("temporary failure", { status: 500, code: "HTTP_ERROR" }),
    isFetching: false,
  };

  const { result } = renderHook(() => useCurrentAuthUser());

  expect(result.current.isAuthError).toBe(false);
  expect(result.current.data).toEqual({ id: "user-1" });
});

it("hides the cached user when the session is rejected with 401", () => {
  captured.queryResult = {
    data: { id: "user-1" },
    error: new ApiError("unauthorized", { status: 401, code: "HTTP_ERROR" }),
    isFetching: false,
  };

  const { result } = renderHook(() => useCurrentAuthUser());

  expect(result.current.isAuthError).toBe(true);
  expect(result.current.data).toBeNull();
});

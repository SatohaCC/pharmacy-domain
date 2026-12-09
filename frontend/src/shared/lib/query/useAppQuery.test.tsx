import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { QueryProvider } from "./QueryProvider";
import { useAppQuery } from "./useAppQuery";

function wrapper({ children }: { children: ReactNode }) {
  return <QueryProvider>{children}</QueryProvider>;
}

describe("useAppQuery", () => {
  it("enabled が false の待機クエリでは isLoading を true にしない", () => {
    const queryFn = vi.fn(async () => "value");

    const { result } = renderHook(
      () =>
        useAppQuery({
          queryKey: ["disabled-query"],
          queryFn,
          enabled: false,
        }),
      { wrapper },
    );

    expect(result.current.isLoading).toBe(false);
    expect(result.current.isFetching).toBe(false);
    expect(result.current.data).toBeNull();
    expect(queryFn).not.toHaveBeenCalled();
  });

  it("初回取得中は isLoading と isFetching が true になり、完了後に data を返す", async () => {
    let resolveQuery!: (value: string) => void;
    const queryFn = vi.fn(
      () =>
        new Promise<string>((resolve) => {
          resolveQuery = resolve;
        }),
    );

    const { result } = renderHook(
      () =>
        useAppQuery({
          queryKey: ["active-query"],
          queryFn,
        }),
      { wrapper },
    );

    expect(result.current.isLoading).toBe(true);
    expect(result.current.isFetching).toBe(true);

    resolveQuery("loaded");

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });
    expect(result.current.isFetching).toBe(false);
    expect(result.current.data).toBe("loaded");
  });

  it("initialData 指定時はローディングなしで初期表示し、refetch で最新値を取得できる", async () => {
    let callCount = 0;
    const queryFn = vi.fn(async () => {
      callCount += 1;
      return callCount === 1 ? "revalidated" : "refetched";
    });

    const { result } = renderHook(
      () =>
        useAppQuery({
          queryKey: ["initial-data-query"],
          queryFn,
          initialData: "ssr-initial",
        }),
      { wrapper },
    );

    expect(result.current.isLoading).toBe(false);
    expect(result.current.data).toBe("ssr-initial");

    await waitFor(() => {
      expect(result.current.data).toBe("revalidated");
    });

    result.current.refetch();

    await waitFor(() => {
      expect(result.current.data).toBe("refetched");
    });
    expect(queryFn).toHaveBeenCalledTimes(2);
  });

  it("enabled が false の間は手動 refetch() を呼んでも queryFn を実行しない", async () => {
    let callCount = 0;
    const queryFn = vi.fn(async () => {
      callCount += 1;
      return `value-${callCount}`;
    });

    const { result, rerender } = renderHook(
      ({ enabled }: { enabled: boolean }) =>
        useAppQuery({
          queryKey: ["disabled-refetch-query"],
          queryFn,
          enabled,
        }),
      { initialProps: { enabled: false }, wrapper },
    );

    const stableRefetch = result.current.refetch;
    stableRefetch();
    expect(queryFn).not.toHaveBeenCalled();

    rerender({ enabled: true });

    await waitFor(() => {
      expect(result.current.data).toBe("value-1");
    });
    expect(queryFn).toHaveBeenCalledTimes(1);

    stableRefetch();

    await waitFor(() => {
      expect(result.current.data).toBe("value-2");
    });
    expect(queryFn).toHaveBeenCalledTimes(2);

    rerender({ enabled: false });
    stableRefetch();
    expect(queryFn).toHaveBeenCalledTimes(2);
  });

  it("再レンダリングや enabled 切替をまたいでも refetch の関数参照が安定している", () => {
    const queryFn = vi.fn(async () => "value");
    const { result, rerender } = renderHook(
      ({ enabled }: { enabled: boolean }) =>
        useAppQuery({
          queryKey: ["stable-refetch-query"],
          queryFn,
          enabled,
        }),
      { initialProps: { enabled: false }, wrapper },
    );

    const initialRefetch = result.current.refetch;
    rerender({ enabled: false });
    expect(result.current.refetch).toBe(initialRefetch);

    rerender({ enabled: true });
    expect(result.current.refetch).toBe(initialRefetch);
  });

  it("signal が中断されて AbortError が発生しても error に露出させない", async () => {
    const queryFn = vi.fn(
      ({ signal }: { signal: AbortSignal }) =>
        new Promise<string>((_resolve, reject) => {
          signal.addEventListener("abort", () => {
            reject(new DOMException("signal is aborted without reason", "AbortError"));
          });
        }),
    );

    const { result, unmount } = renderHook(
      () =>
        useAppQuery({
          queryKey: ["aborted-query"],
          queryFn,
        }),
      { wrapper },
    );

    unmount();
    await Promise.resolve();

    expect(result.current.error).toBeNull();
    expect(result.current.errorMessage).toBeNull();
  });
});

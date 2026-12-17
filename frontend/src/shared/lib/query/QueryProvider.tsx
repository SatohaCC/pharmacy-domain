"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useEffect, useState } from "react";

export function QueryProvider({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: false,
          },
        },
      }),
  );

  useEffect(() => {
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      // React 19 Strict Mode の二重マウント時に TanStack Query の onCancel が投げる
      // AbortError が Next.js の Error Overlay に露出するのを防ぐ。
      if (
        event.reason instanceof Error &&
        event.reason.name === "AbortError" &&
        event.reason.message === "signal is aborted without reason"
      ) {
        event.preventDefault();
      }
    };

    window.addEventListener("unhandledrejection", handleUnhandledRejection);
    return () => window.removeEventListener("unhandledrejection", handleUnhandledRejection);
  }, []);

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

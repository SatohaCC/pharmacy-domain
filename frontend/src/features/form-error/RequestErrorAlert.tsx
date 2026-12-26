"use client";

import { ApiError } from "@/shared/lib/api/apiClient";
import { FormErrorAlert } from "./FormErrorAlert";

/** 読み取りや確定操作のエラーを、操作の自動再送をせずに案内する。 */
export function RequestErrorAlert({
  error,
  title,
  backHref,
}: {
  error: Error | string | null;
  title: string;
  backHref: string;
}) {
  if (!error) return null;
  return (
    <FormErrorAlert
      message={typeof error === "string" ? error : error.message}
      error={error instanceof ApiError ? error.userFacing : null}
      fallbackTitle={title}
      backHref={backHref}
    />
  );
}

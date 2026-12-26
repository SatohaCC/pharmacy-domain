"use client";

import { useRef, useState } from "react";
import type { ApiErrorActionType, ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";

interface FormErrorAlertProps {
  message: string;
  fallbackTitle: string;
  error: ApiUserFacingError | null;
  formId?: string;
  backHref: string;
  isPending?: boolean;
}

export function FormErrorAlert({
  message,
  fallbackTitle,
  error,
  formId,
  backHref,
  isPending,
}: FormErrorAlertProps) {
  const [dismissed, setDismissed] = useState<FormErrorAlertProps["error"]>(null);
  const support = useRef<HTMLParagraphElement>(null);

  function focusInput() {
    if (!formId) return;
    const form = document.getElementById(formId);
    if (!(form instanceof HTMLFormElement)) return;
    const fieldName = error?.details?.field;
    const namedField = typeof fieldName === "string" ? form.elements.namedItem(fieldName) : null;
    const field =
      namedField instanceof HTMLElement && !namedField.matches(":disabled")
        ? namedField
        : (form.querySelector<HTMLElement>(
            ':is(input, textarea, select, button)[aria-invalid="true"]:not([disabled])',
          ) ??
          form.querySelector<HTMLElement>(
            'input:not([type="hidden"]):not([disabled]), textarea:not([disabled])',
          ));
    for (
      let details = field?.closest<HTMLDetailsElement>("details");
      details;
      details = details.parentElement?.closest<HTMLDetailsElement>("details")
    ) {
      details.open = true;
    }
    field?.focus();
  }

  function runAction(action: ApiErrorActionType) {
    switch (action) {
      case "cancel":
        setDismissed(error);
        focusInput();
        break;
      case "fix_input":
        focusInput();
        break;
      case "retry": {
        if (!formId) break;
        const form = document.getElementById(formId);
        if (form instanceof HTMLFormElement) form.requestSubmit();
        break;
      }
      case "reload":
        window.location.reload();
        break;
      case "go_back":
        window.location.assign(backHref);
        break;
      case "contact_support":
        support.current?.focus();
        break;
      case "save_draft":
        // 下書き保存は呼び出し側で除外されるため何もしない。
        break;
    }
  }

  if (error && error === dismissed) return null;

  return (
    <Alert
      tone="error"
      title={error?.title ?? fallbackTitle}
      role="alert"
      action={error?.actions
        .filter(
          ({ action_type }) =>
            action_type !== "save_draft" &&
            (formId || (action_type !== "retry" && action_type !== "fix_input")),
        )
        .map((action) => (
          <Button
            key={action.action_type}
            type="button"
            variant="text"
            disabled={isPending}
            onClick={() => runAction(action.action_type)}
          >
            {action.action_type === "contact_support" ? "問い合わせ案内を確認" : action.label}
          </Button>
        ))}
    >
      {error?.reassurance && <p>{error.reassurance}</p>}
      <p>{error?.reason ?? message}</p>
      {error?.how_to_fix && <p>{error.how_to_fix}</p>}
      {error?.way_out && (
        <p ref={support} tabIndex={-1}>
          {error.way_out}
        </p>
      )}
    </Alert>
  );
}

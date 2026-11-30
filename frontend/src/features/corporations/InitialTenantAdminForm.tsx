"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useRef, useState } from "react";
import { issueInitialTenantAdmin } from "@/features/staff/api";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";

export function InitialTenantAdminForm({
  corporationId,
  corporationName,
}: {
  corporationId: string;
  corporationName: string;
}) {
  const pending = useRef(false);
  const [state, setState] = useState<"idle" | "pending" | "issued">("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current || state === "issued") return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const password = form.elements.namedItem("password");
    if (password instanceof HTMLInputElement) password.value = "";
    pending.current = true;
    setState("pending");
    setMessage(null);
    try {
      await issueInitialTenantAdmin(corporationId, {
        family_name: String(fields.get("family_name") ?? "").trim(),
        given_name: String(fields.get("given_name") ?? "").trim(),
        email: String(fields.get("email") ?? "").trim(),
        password: String(fields.get("password") ?? ""),
      });
      setState("issued");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "初回法人管理者を発行できませんでした。");
      setState("idle");
    } finally {
      pending.current = false;
    }
  }

  return (
    <div {...stylex.props(s.editPanel)}>
      <h2>初回法人管理者の発行</h2>
      <p>
        発行先 {corporationName}（{corporationId}）
      </p>
      {message && <Alert tone="error">{message}</Alert>}
      {state === "issued" ? (
        <Alert tone="success">初回法人管理者を発行しました。</Alert>
      ) : (
        <form aria-label="初回法人管理者の発行" onSubmit={submit} {...stylex.props(s.formStack)}>
          <TextField
            name="family_name"
            label="名字"
            style={formFieldWidths.name}
            maxLength={99}
            required
          />
          <TextField
            name="given_name"
            label="名前"
            style={formFieldWidths.name}
            maxLength={99}
            required
          />
          <TextField
            name="email"
            label="認証用メールアドレス"
            type="email"
            style={formFieldWidths.email}
            autoComplete="off"
            maxLength={254}
            required
          />
          <TextField
            name="password"
            label="初期パスワード"
            type="password"
            style={formFieldWidths.name}
            autoComplete="new-password"
            maxLength={128}
            description="設定したパスワードは既存の安全な経路で本人に渡してください。"
            required
          />
          <div>
            <Button type="submit" disabled={state === "pending"}>
              {state === "pending" ? "発行中…" : "初回法人管理者を発行"}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

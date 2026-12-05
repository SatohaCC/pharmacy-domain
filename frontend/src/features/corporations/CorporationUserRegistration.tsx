"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useRef, useState } from "react";
import { issueInitialTenantAdmin, registerVendorStaff } from "@/features/staff/api";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";

export interface CreatedCorporationUser {
  id: string;
  family_name: string;
  given_name: string;
}

export function CorporationUserRegistration({
  corporationId,
  corporationName,
  onUserCreated,
}: {
  corporationId: string;
  corporationName: string;
  onUserCreated?: (user: CreatedCorporationUser) => void;
}) {
  const [initial, setInitial] = useState(true);
  const [initialIssued, setInitialIssued] = useState(false);
  return (
    <UserRegistrationForm
      key={String(initial)}
      corporationId={corporationId}
      corporationName={corporationName}
      initial={initial}
      initialIssued={initialIssued}
      onInitialIssued={(user) => {
        setInitialIssued(true);
        onUserCreated?.(user);
      }}
      onGeneralCreated={(user) => onUserCreated?.(user)}
      onSwitch={() => setInitial(!initial)}
    />
  );
}

function UserRegistrationForm({
  corporationId,
  corporationName,
  initial,
  initialIssued,
  onInitialIssued,
  onGeneralCreated,
  onSwitch,
}: {
  corporationId: string;
  corporationName: string;
  initial: boolean;
  initialIssued: boolean;
  onInitialIssued: (user: CreatedCorporationUser) => void;
  onGeneralCreated: (user: CreatedCorporationUser) => void;
  onSwitch: () => void;
}) {
  const pending = useRef(false);
  const [state, setState] = useState<"idle" | "pending" | "issued">("idle");
  const [message, setMessage] = useState<string | null>(null);
  const issued = initial ? initialIssued : state === "issued";
  const title = initial ? "初回法人管理者の発行" : "一般ユーザーの作成";
  const success = initial ? "初回法人管理者を発行しました。" : "一般ユーザーを作成しました。";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current || (initial && issued)) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const password = form.elements.namedItem("password");
    if (password instanceof HTMLInputElement) password.value = "";
    pending.current = true;
    setState("pending");
    setMessage(null);
    try {
      const email = String(fields.get("email") ?? "").trim();
      const validUntil = String(fields.get("valid_until") ?? "").trim();
      const body = {
        family_name: String(fields.get("family_name") ?? "").trim(),
        given_name: String(fields.get("given_name") ?? "").trim(),
        login_id: String(fields.get("login_id") ?? "").trim(),
        email: email || null,
        password: String(fields.get("password") ?? ""),
        valid_until: validUntil || null,
      };
      if (initial) {
        const created = await issueInitialTenantAdmin(corporationId, body);
        onInitialIssued({
          id: created.id,
          family_name: created.family_name,
          given_name: created.given_name,
        });
      } else {
        const created = await registerVendorStaff(corporationId, body);
        form.reset();
        onGeneralCreated({
          id: created.id,
          family_name: created.family_name,
          given_name: created.given_name,
        });
      }
      setState("issued");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : `${title}に失敗しました。`);
      setState("idle");
    } finally {
      pending.current = false;
    }
  }

  return (
    <div {...stylex.props(s.editPanel)}>
      <h2>{title}</h2>
      <p>
        発行先 {corporationName}（{corporationId}）
      </p>
      {!initial && <p>先に初回法人管理者を発行してください。</p>}
      {message && <Alert tone="error">{message}</Alert>}
      {issued && <Alert tone="success">{success}</Alert>}
      {(!initial || !issued) && (
        <form aria-label={title} onSubmit={submit} {...stylex.props(s.formStack)}>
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
            name="login_id"
            label="ユーザーID"
            style={formFieldWidths.email}
            autoComplete="off"
            maxLength={254}
            description="小文字英数字と記号（._@+-）3文字以上。登録後に変更できません。"
            required
          />
          <TextField
            name="email"
            label="メールアドレス（任意）"
            type="email"
            style={formFieldWidths.email}
            autoComplete="off"
            maxLength={254}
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
          <TextField
            name="valid_until"
            label="利用終了日（任意）"
            type="date"
            style={formFieldWidths.date}
            description="未設定の場合は無期限で利用できます。"
          />
          <div>
            <Button type="submit" disabled={state === "pending"}>
              {state === "pending"
                ? "登録中…"
                : initial
                  ? "初回法人管理者を発行"
                  : "一般ユーザーを作成"}
            </Button>
          </div>
        </form>
      )}
      <div>
        <Button type="button" disabled={state === "pending"} onClick={onSwitch}>
          {initial ? "一般ユーザーの作成へ" : "初回法人管理者の発行へ"}
        </Button>
      </div>
    </div>
  );
}

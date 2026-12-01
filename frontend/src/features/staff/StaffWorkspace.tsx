"use client";

import * as stylex from "@stylexjs/stylex";
import type { FormEvent } from "react";
import { useAuthLogin, useAuthLogout, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  deactivateStaff,
  fetchStaff,
  registerStaff,
  type Staff,
  type StaffProfile,
  type StaffRegistration,
  updateStaff,
} from "./api";
import { StaffAppointmentForm } from "./StaffAppointmentForm";
import { staffStyles as s } from "./StaffWorkspace.styles";

const STAFF_ROLES = [
  { value: "clerk", label: "事務員" },
  { value: "pharmacist", label: "薬剤師" },
  { value: "tenant_admin", label: "法人管理者" },
];

function value(form: FormData, name: string) {
  return String(form.get(name) ?? "");
}

function profile(form: FormData): StaffProfile {
  return {
    family_name: value(form, "family_name"),
    given_name: value(form, "given_name"),
    contact: value(form, "contact").trim() || null,
  };
}

function ProfileFields({ staff }: { staff?: Staff }) {
  return (
    <>
      <TextField
        name="family_name"
        label="名字"
        style={formFieldWidths.name}
        defaultValue={staff?.family_name}
        maxLength={99}
        required
      />
      <TextField
        name="given_name"
        label="名前"
        description="名字と名前は合わせて99文字以内"
        style={formFieldWidths.name}
        defaultValue={staff?.given_name}
        maxLength={99}
        required
      />
      <TextField
        name="contact"
        label="連絡先（任意）"
        style={formFieldWidths.longText}
        defaultValue={staff?.contact ?? ""}
        maxLength={254}
      />
    </>
  );
}

function TenantLogin({ onSuccess }: { onSuccess: () => void }) {
  const login = useAuthLogin(onSuccess);
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    login.mutate({
      scope_type: "tenant",
      tenant_id: value(form, "tenant_id").trim(),
      email: value(form, "email").trim(),
      password: value(form, "password"),
    });
  }
  return (
    <form aria-label="法人ログイン" onSubmit={handleSubmit} {...stylex.props(s.form)}>
      {login.errorMessage && <Alert tone="error">{login.errorMessage}</Alert>}
      <TextField name="tenant_id" label="法人ID" required />
      <TextField
        name="email"
        label="認証用メールアドレス"
        style={formFieldWidths.email}
        type="email"
        autoComplete="username"
        required
      />
      <TextField
        name="password"
        label="パスワード"
        style={formFieldWidths.name}
        type="password"
        autoComplete="current-password"
        required
      />
      <div>
        <Button type="submit" disabled={login.isPending}>
          ログイン
        </Button>
      </div>
    </form>
  );
}

function staffKey(tenantId: string) {
  return ["auth", "staff", tenantId] as const;
}

function StaffRegistrationForm({ tenantId }: { tenantId: string }) {
  const create = useAppMutation({
    mutationFn: registerStaff,
    invalidateKeys: [staffKey(tenantId)],
  });
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = event.currentTarget;
    const form = new FormData(target);
    const role = value(form, "role");
    if (role !== "clerk" && role !== "pharmacist" && role !== "tenant_admin") return;
    const body: StaffRegistration = {
      ...profile(form),
      email: value(form, "email").trim(),
      password: value(form, "password"),
      role,
    };
    create.mutate(body);
    const password = target.elements.namedItem("password");
    if (password instanceof HTMLInputElement) password.value = "";
  }
  return (
    <form aria-label="スタッフ登録" onSubmit={handleSubmit} {...stylex.props(s.form)}>
      {create.errorMessage && <Alert tone="error">{create.errorMessage}</Alert>}
      {create.data && <Alert tone="success">スタッフを登録しました。</Alert>}
      <ProfileFields />
      <TextField
        name="email"
        label="認証用メールアドレス"
        style={formFieldWidths.email}
        type="email"
        autoComplete="off"
        maxLength={254}
        required
      />
      <TextField
        name="password"
        label="初期パスワード"
        style={formFieldWidths.name}
        type="password"
        autoComplete="new-password"
        maxLength={128}
        description="設定したパスワードは既存の安全な経路で本人に渡してください。"
        required
      />
      <Select name="role" label="法人ロール" items={STAFF_ROLES} defaultValue="clerk" required />
      <div>
        <Button type="submit" disabled={create.isPending}>
          スタッフを登録
        </Button>
      </div>
    </form>
  );
}

function StaffRow({
  staff,
  currentUserId,
  tenantId,
}: {
  staff: Staff;
  currentUserId: string;
  tenantId: string;
}) {
  const update = useAppMutation({
    mutationFn: (data: StaffProfile) => updateStaff(staff.id, data),
    invalidateKeys: [staffKey(tenantId)],
  });
  const deactivate = useAppMutation({
    mutationFn: () => deactivateStaff(staff.id),
    invalidateKeys: [staffKey(tenantId)],
  });
  const busy = update.isPending || deactivate.isPending;
  const fullName = `${staff.family_name} ${staff.given_name}`;
  return (
    <li>
      <details>
        <summary {...stylex.props(s.summary)}>
          {fullName}（{staff.active ? "利用中" : "利用停止"}）
        </summary>
        <form
          aria-label={`${fullName}の基本情報`}
          {...stylex.props(s.form)}
          onSubmit={(event) => {
            event.preventDefault();
            update.mutate(profile(new FormData(event.currentTarget)));
          }}
        >
          <ProfileFields staff={staff} />
          {(update.errorMessage || deactivate.errorMessage) && (
            <Alert tone="error">{update.errorMessage ?? deactivate.errorMessage}</Alert>
          )}
          <div {...stylex.props(s.actions)}>
            <Button type="submit" disabled={busy}>
              基本情報を保存
            </Button>
            {staff.active && staff.user_id !== currentUserId && (
              <Button
                type="button"
                variant="outlined"
                disabled={busy}
                onClick={() => deactivate.mutate()}
              >
                利用停止
              </Button>
            )}
          </div>
        </form>
      </details>
    </li>
  );
}

function TenantStaff({ tenantId, userId }: { tenantId: string; userId: string }) {
  const list = useAppQuery({
    queryKey: staffKey(tenantId),
    queryFn: ({ signal }) => fetchStaff(signal),
    retry: false,
  });
  return (
    <>
      <section aria-labelledby="staff-registration-heading">
        <h2 id="staff-registration-heading">スタッフ登録</h2>
        <StaffRegistrationForm tenantId={tenantId} />
      </section>
      {list.data && <StaffAppointmentForm staff={list.data} tenantId={tenantId} />}
      <section aria-labelledby="staff-list-heading">
        <h2 id="staff-list-heading">スタッフ一覧</h2>
        {list.errorMessage && <Alert tone="error">{list.errorMessage}</Alert>}
        {list.isLoading && <p role="status">スタッフを読み込み中…</p>}
        {!list.isFetching && list.data?.length === 0 && <p>スタッフは登録されていません。</p>}
        {list.data && list.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {list.data.map((staff) => (
              <StaffRow key={staff.id} staff={staff} tenantId={tenantId} currentUserId={userId} />
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

export function StaffWorkspace() {
  const session = useCurrentAuthUser();
  const logout = useAuthLogout(() => session.refetch());
  const user = session.data;
  return (
    <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
      <header {...stylex.props(s.header)}>
        <h1>スタッフ管理</h1>
        {user && (
          <Button
            type="button"
            variant="outlined"
            disabled={logout.isPending}
            onClick={() => logout.mutate()}
          >
            ログアウト
          </Button>
        )}
      </header>
      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
      {session.isAuthError ? (
        <TenantLogin onSuccess={() => session.refetch()} />
      ) : user ? (
        user.affiliation_type === "tenant" &&
        user.tenant_id &&
        user.roles.includes("tenant_admin") ? (
          <TenantStaff key={user.id} tenantId={user.tenant_id} userId={user.id} />
        ) : (
          <Alert tone="info">スタッフ管理には法人管理者権限が必要です。</Alert>
        )
      ) : session.errorMessage ? (
        <Alert tone="error">{session.errorMessage}</Alert>
      ) : (
        <p role="status">認証情報を確認中…</p>
      )}
    </main>
  );
}

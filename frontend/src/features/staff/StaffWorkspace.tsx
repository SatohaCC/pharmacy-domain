"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { SecurePasswordField } from "@/features/auth/SecurePasswordField";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { TenantManagementShell } from "@/features/tenant-home/TenantManagementShell";
import { TenantPageFrame } from "@/features/tenant-home/TenantPageFrame";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  type AppointmentStoreOption,
  deactivateStaff,
  fetchAccountsAccess,
  fetchAppointmentStores,
  fetchJobTitles,
  fetchMyAccess,
  fetchStaff,
  type JobTitle,
  type JobTitleDefaultOperation,
  registerStaff,
  resetStaffPassword,
  type Staff,
  type StaffProfile,
  type StaffRegistration,
  type TenantAccountAccess,
  updateStaff,
} from "./api";
import { StaffAppointmentForm } from "./StaffAppointmentForm";
import { staffStyles as s } from "./StaffWorkspace.styles";
import { TEMPLATE_OPERATION_OPTIONS, TenantJobTitlesPanel } from "./TenantJobTitlesPanel";
import { TenantPermissionsPanel } from "./TenantPermissionsPanel";

const ADMIN_ROLE_OPTIONS = [
  { value: "none", label: "一般・店舗管理者（個別権限で指定）" },
  { value: "corporation_viewer", label: "法人一般者（閲覧専用）" },
  { value: "corporation_admin", label: "法人管理者" },
];

function value(form: FormData, name: string) {
  return String(form.get(name) ?? "");
}

function profile(form: FormData): StaffProfile {
  return {
    family_name: value(form, "family_name"),
    given_name: value(form, "given_name"),
    contact: value(form, "contact").trim() || null,
    valid_until: value(form, "valid_until").trim() || null,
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
      <TextField
        name="valid_until"
        label="利用終了日（任意）"
        type="date"
        style={formFieldWidths.date}
        defaultValue={staff?.valid_until ?? ""}
        description="未設定の場合は無期限で利用できます。設定した日付の翌日からログインできなくなります。"
      />
    </>
  );
}

function staffKey(tenantId: string) {
  return ["auth", "staff", tenantId] as const;
}

function StaffRegistrationForm({
  tenantId,
  jobTitles,
  stores,
}: {
  tenantId: string;
  jobTitles: readonly JobTitle[];
  stores: readonly AppointmentStoreOption[];
}) {
  const [adminRole, setAdminRole] = useState<"none" | "corporation_admin" | "corporation_viewer">(
    "none",
  );
  const [jobTitleId, setJobTitleId] = useState<string>("");
  const [selectedOps, setSelectedOps] = useState<JobTitleDefaultOperation[]>([]);
  const [selectedStoreIds, setSelectedStoreIds] = useState<string[]>([]);
  const [password, setPassword] = useState("");

  const create = useAppMutation({
    mutationFn: registerStaff,
    invalidateKeys: [
      staffKey(tenantId),
      ["auth", "access", "accounts", tenantId],
      ["auth", "access", "audit-logs", tenantId],
    ],
  });

  function handleJobTitleChange(nextId: string | null) {
    const id = nextId ?? "";
    setJobTitleId(id);
    const jt = jobTitles.find((item) => item.id === id);
    setSelectedOps(jt ? [...jt.default_operations] : []);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = event.currentTarget;
    const form = new FormData(target);
    const email = value(form, "email").trim();
    const initialPermissions: NonNullable<StaffRegistration["initial_permissions"]> = [];
    for (const storeId of selectedStoreIds) {
      for (const op of selectedOps) {
        if (op !== "personal_settings_manage") {
          initialPermissions.push({
            operation: op,
            target_scope: "store",
            store_id: storeId,
          });
        }
      }
    }
    if (selectedOps.includes("personal_settings_manage")) {
      initialPermissions.push({
        operation: "personal_settings_manage",
        target_scope: "self",
      });
    }

    const body: StaffRegistration = {
      ...profile(form),
      login_id: value(form, "login_id").trim(),
      email: email || null,
      password,
      admin_role: adminRole,
      job_title_id: jobTitleId || null,
      managed_store_ids: [],
      initial_permissions: initialPermissions,
    };
    create.mutate(body);
    setPassword("");
  }

  return (
    <form aria-label="スタッフ登録" onSubmit={handleSubmit} {...stylex.props(s.form)}>
      {create.errorMessage && <Alert tone="error">{create.errorMessage}</Alert>}
      {create.data && <Alert tone="success">スタッフを登録しました。</Alert>}
      <ProfileFields />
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
        style={formFieldWidths.email}
        type="email"
        autoComplete="off"
        maxLength={254}
      />
      <SecurePasswordField
        name="password"
        label="初期パスワード"
        value={password}
        onValueChange={setPassword}
        description="13文字以上128文字以下。設定したパスワードは既存の安全な経路で本人に渡してください。"
        disabled={create.isPending}
        required
      />
      <Select
        name="admin_role"
        label="管理者区分"
        items={ADMIN_ROLE_OPTIONS}
        value={adminRole}
        onValueChange={(val) =>
          setAdminRole(
            val === "corporation_admin"
              ? "corporation_admin"
              : val === "corporation_viewer"
                ? "corporation_viewer"
                : "none",
          )
        }
      />
      {jobTitles.length > 0 && (
        <Select
          name="job_title_id"
          label="職種"
          items={[
            { value: "", label: "未選択" },
            ...jobTitles.map((jt) => ({ value: jt.id, label: jt.name })),
          ]}
          value={jobTitleId}
          onValueChange={handleJobTitleChange}
        />
      )}
      {stores.length > 0 && (
        <fieldset {...stylex.props(s.fieldset)}>
          <legend>初期権限を付与する対象店舗</legend>
          <div {...stylex.props(s.checkboxRow)}>
            {stores.map((store) => (
              <Checkbox
                key={store.id}
                label={store.name}
                checked={selectedStoreIds.includes(store.id)}
                onCheckedChange={(checked) =>
                  setSelectedStoreIds((prev) =>
                    checked
                      ? prev.includes(store.id)
                        ? prev
                        : [...prev, store.id]
                      : prev.filter((id) => id !== store.id),
                  )
                }
              />
            ))}
          </div>
        </fieldset>
      )}
      <fieldset {...stylex.props(s.fieldset)}>
        <legend>初期操作権限（職種既定値から確認後に保存）</legend>
        <div {...stylex.props(s.checkboxRow)}>
          {TEMPLATE_OPERATION_OPTIONS.map((opt) => (
            <Checkbox
              key={opt.value}
              label={opt.label}
              checked={selectedOps.includes(opt.value)}
              onCheckedChange={(checked) =>
                setSelectedOps((prev) =>
                  checked
                    ? prev.includes(opt.value)
                      ? prev
                      : [...prev, opt.value]
                    : prev.filter((item) => item !== opt.value),
                )
              }
            />
          ))}
        </div>
      </fieldset>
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
    invalidateKeys: [staffKey(tenantId), ["auth", "access", "accounts", tenantId]],
  });
  const deactivate = useAppMutation({
    mutationFn: () => deactivateStaff(staff.id),
    invalidateKeys: [
      staffKey(tenantId),
      ["auth", "access", "accounts", tenantId],
      ["auth", "access", "audit-logs", tenantId],
    ],
  });
  const [resetPasswordValue, setResetPasswordValue] = useState("");
  const resetPassword = useAppMutation({
    mutationFn: (password: string) => resetStaffPassword(staff.id, password),
  });
  const busy = update.isPending || deactivate.isPending || resetPassword.isPending;
  const fullName = `${staff.family_name} ${staff.given_name}`;
  return (
    <li>
      <details>
        <summary {...stylex.props(s.summary)}>
          {fullName}（{staff.active ? "利用中" : "利用停止"}
          {staff.valid_until ? `・利用終了日: ${staff.valid_until}` : ""}）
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
            <Link href={`/tenant/staff/${encodeURIComponent(staff.user_id)}?from=users`}>
              詳細を開く
            </Link>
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
        {staff.active && staff.user_id !== currentUserId && (
          <details>
            <summary {...stylex.props(s.summary)}>パスワード再設定</summary>
            <form
              aria-label={`${fullName}のパスワード再設定`}
              {...stylex.props(s.form)}
              onSubmit={(event) => {
                event.preventDefault();
                const formEl = event.currentTarget;
                resetPassword.mutate(resetPasswordValue, {
                  onSuccess: () => {
                    setResetPasswordValue("");
                    formEl.reset();
                  },
                });
              }}
            >
              {resetPassword.errorMessage && (
                <Alert tone="error">{resetPassword.errorMessage}</Alert>
              )}
              {resetPassword.data && (
                <Alert tone="success">
                  仮パスワードを再設定しました。次回ログイン時に本人の変更が必要になります。
                </Alert>
              )}
              <SecurePasswordField
                name="reset_password"
                label="新しい仮パスワード"
                value={resetPasswordValue}
                onValueChange={setResetPasswordValue}
                description="13文字以上128文字以下。設定後、対象アカウントの既存セッションは失効します。"
                disabled={busy}
                required
              />
              <div>
                <Button type="submit" variant="outlined" disabled={busy}>
                  仮パスワードを再設定
                </Button>
              </div>
            </form>
          </details>
        )}
      </details>
    </li>
  );
}

function CorporationViewerStaffView({ tenantId }: { tenantId: string }) {
  const list = useAppQuery({
    queryKey: staffKey(tenantId),
    queryFn: ({ signal }) => fetchStaff(signal),
    retry: false,
  });
  const jobTitles = useAppQuery({
    queryKey: ["auth", "access", "job-titles", tenantId],
    queryFn: ({ signal }) => fetchJobTitles(signal),
    retry: false,
  });
  const accounts = useAppQuery({
    queryKey: ["auth", "access", "accounts", tenantId, "viewer"],
    queryFn: ({ signal }) => fetchAccountsAccess(signal),
    retry: false,
  });

  return (
    <>
      <Alert tone="info">法人一般者（閲覧専用）はスタッフ・権限の変更を行えません。</Alert>

      <section aria-labelledby="viewer-job-titles-heading">
        <h2 id="viewer-job-titles-heading">職種・既定権限一覧（閲覧専用）</h2>
        {jobTitles.errorMessage && <Alert tone="error">{jobTitles.errorMessage}</Alert>}
        {jobTitles.isLoading && <p role="status">職種を読み込み中…</p>}
        {jobTitles.data && jobTitles.data.length === 0 && <p>登録済みの職種はありません。</p>}
        {jobTitles.data && jobTitles.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {jobTitles.data.map((jt) => (
              <li key={jt.id}>
                {jt.name}（既定:{" "}
                {jt.default_operations.length > 0
                  ? jt.default_operations
                      .map(
                        (op) =>
                          TEMPLATE_OPERATION_OPTIONS.find((opt) => opt.value === op)?.label ?? op,
                      )
                      .join("・")
                  : "なし"}
                ）
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="viewer-accounts-heading">
        <h2 id="viewer-accounts-heading">アカウント権限一覧（閲覧専用）</h2>
        {accounts.errorMessage && <Alert tone="error">{accounts.errorMessage}</Alert>}
        {accounts.isLoading && <p role="status">権限一覧を読み込み中…</p>}
        {accounts.data && accounts.data.length === 0 && <p>アカウントがありません。</p>}
        {accounts.data && accounts.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {accounts.data.map((acc) => {
              const fullName =
                acc.family_name && acc.given_name
                  ? `${acc.family_name} ${acc.given_name}`
                  : (acc.login_id ?? acc.user_id);
              const tierLabel =
                acc.admin_tier === "corporation_admin"
                  ? "法人管理者"
                  : acc.admin_tier === "corporation_viewer"
                    ? "法人一般者（閲覧専用）"
                    : acc.admin_tier === "store_admin"
                      ? "店舗管理者"
                      : "店舗一般利用者";
              return (
                <li key={acc.user_id}>
                  <Link href={`/tenant/staff/${encodeURIComponent(acc.user_id)}?from=users`}>
                    {fullName}
                  </Link>
                  （{tierLabel}
                  {acc.job_title_name ? `・${acc.job_title_name}` : ""}
                  {acc.managed_stores.length > 0
                    ? `・管理店舗: ${acc.managed_stores.map((st) => st.name).join(" / ")}`
                    : ""}
                  ）
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="viewer-staff-list-heading">
        <h2 id="viewer-staff-list-heading">スタッフ一覧（閲覧専用）</h2>
        {list.errorMessage && <Alert tone="error">{list.errorMessage}</Alert>}
        {list.isLoading && <p role="status">スタッフを読み込み中…</p>}
        {list.data && list.data.length === 0 && <p>スタッフは登録されていません。</p>}
        {list.data && list.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {list.data.map((staff) => (
              <li key={staff.id}>
                {staff.family_name} {staff.given_name}（{staff.active ? "利用中" : "利用停止"}
                {staff.valid_until ? `・利用終了日: ${staff.valid_until}` : ""}）
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function TenantStaff({
  tenantId,
  userId,
  actorAccess,
}: {
  tenantId: string;
  userId: string;
  actorAccess: TenantAccountAccess;
}) {
  const isCorpAdmin = actorAccess.is_corporation_admin;
  const list = useAppQuery({
    queryKey: staffKey(tenantId),
    queryFn: ({ signal }) => fetchStaff(signal),
    enabled: isCorpAdmin,
    retry: false,
  });
  const jobTitles = useAppQuery({
    queryKey: ["auth", "access", "job-titles", tenantId],
    queryFn: ({ signal }) => fetchJobTitles(signal),
    retry: false,
  });
  const stores = useAppQuery({
    queryKey: ["auth", "staff", "appointment-stores", tenantId],
    queryFn: ({ signal }) => fetchAppointmentStores(signal),
    enabled: isCorpAdmin,
    retry: false,
  });

  const resolvedStores = isCorpAdmin ? (stores.data ?? []) : actorAccess.managed_stores;

  return (
    <>
      {isCorpAdmin && (
        <>
          <section aria-labelledby="staff-registration-heading">
            <h2 id="staff-registration-heading">スタッフ登録</h2>
            <StaffRegistrationForm
              tenantId={tenantId}
              jobTitles={jobTitles.data ?? []}
              stores={resolvedStores}
            />
          </section>
          <TenantJobTitlesPanel
            tenantId={tenantId}
            jobTitles={jobTitles.data ?? []}
            stores={resolvedStores}
          />
        </>
      )}

      <TenantPermissionsPanel
        tenantId={tenantId}
        actorAccess={actorAccess}
        stores={resolvedStores}
        storesReady={!isCorpAdmin || (stores.data !== null && !stores.errorMessage)}
        storesErrorMessage={isCorpAdmin ? stores.errorMessage : null}
        jobTitles={jobTitles.data ?? []}
      />

      {isCorpAdmin && list.data && <StaffAppointmentForm staff={list.data} tenantId={tenantId} />}

      {isCorpAdmin && (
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
      )}
    </>
  );
}

export function StaffWorkspace() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const tenantConsole = useTenantConsoleContext();
  const session = useCurrentAuthUser({ enabled: tenantConsole === null });
  const [localIsLoggingOut, setLocalIsLoggingOut] = useState(false);
  const logout = useAuthLogout(() => router.replace("/login"));
  const user = tenantConsole ? tenantConsole.currentUser : session.data;
  const isLoggingOut = tenantConsole ? tenantConsole.isLoggingOut : localIsLoggingOut;
  const requiresTenantLogin =
    tenantConsole === null &&
    (session.isAuthError ||
      Boolean(user && user.affiliation_type !== "tenant") ||
      (!session.isLoading && !session.error && !user));
  const requiresPasswordChange =
    tenantConsole === null &&
    Boolean(user && user.affiliation_type === "tenant" && user.must_change_password);

  const myAccess = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    staleTime: Number.POSITIVE_INFINITY,
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) {
      return;
    }
    if (session.isAuthError) {
      clearAuthCache();
      router.replace("/login?next=%2Ftenant%2Fstaff");
      return;
    }
    if (requiresTenantLogin) {
      router.replace("/login?next=%2Ftenant%2Fstaff");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Fstaff");
    }
  }, [
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresPasswordChange,
    requiresTenantLogin,
    router,
    session.isAuthError,
    tenantConsole,
  ]);

  const handleLogout = () => {
    if (tenantConsole) {
      tenantConsole.onLogout();
      return;
    }
    setLocalIsLoggingOut(true);
    logout.mutate(undefined, { onError: () => setLocalIsLoggingOut(false) });
  };

  if (
    !requiresTenantLogin &&
    !requiresPasswordChange &&
    user?.tenant_id &&
    myAccess.data &&
    myAccess.data.admin_tier !== "store_user"
  ) {
    const adminTier = myAccess.data.admin_tier;
    const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
    const breadcrumbs = isCorpScope
      ? [{ label: "管理ホーム", href: "/tenant" }, { label: "全社ユーザー管理" }]
      : [{ label: "店舗管理", href: "/tenant/manage/stores" }, { label: "全社ユーザー管理" }];

    return (
      <TenantManagementShell
        title="スタッフ・権限管理"
        user={user}
        adminTier={adminTier}
        activeSection="staff"
        breadcrumbs={breadcrumbs}
        isLoggingOut={isLoggingOut || logout.isPending}
        onLogout={handleLogout}
      >
        {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
        {adminTier === "corporation_viewer" ? (
          <CorporationViewerStaffView tenantId={user.tenant_id} />
        ) : (
          <TenantStaff
            key={user.id}
            tenantId={user.tenant_id}
            userId={user.id}
            actorAccess={myAccess.data}
          />
        )}
      </TenantManagementShell>
    );
  }

  const statusContent = (
    <>
      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
      {requiresTenantLogin ? (
        <p role="status">ログイン画面に移動中…</p>
      ) : requiresPasswordChange ? (
        <p role="status">パスワード変更画面に移動中…</p>
      ) : user ? (
        !user.tenant_id ? (
          <Alert tone="info">スタッフ・権限管理には法人所属が必要です。</Alert>
        ) : myAccess.isLoading ? (
          <p role="status">権限情報を確認中…</p>
        ) : myAccess.errorMessage ? (
          <Alert tone="error">{myAccess.errorMessage}</Alert>
        ) : (
          <Alert tone="info">
            スタッフ・権限管理には法人管理者または店舗管理者権限が必要です。
          </Alert>
        )
      ) : session.errorMessage ? (
        <Alert tone="error">{session.errorMessage}</Alert>
      ) : (
        <p role="status">認証情報を確認中…</p>
      )}
    </>
  );

  if (tenantConsole !== null) {
    return <TenantPageFrame title="スタッフ・権限管理">{statusContent}</TenantPageFrame>;
  }

  return (
    <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
      <header {...stylex.props(s.header)}>
        <h1>スタッフ・権限管理</h1>
        {user && user.affiliation_type === "tenant" && (
          <div {...stylex.props(s.actions)}>
            <Link href="/tenant">法人ホームへ</Link>
            <Button
              type="button"
              variant="outlined"
              disabled={logout.isPending}
              onClick={handleLogout}
            >
              ログアウト
            </Button>
          </div>
        )}
      </header>
      {statusContent}
    </main>
  );
}

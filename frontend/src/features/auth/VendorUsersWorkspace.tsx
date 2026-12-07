"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { FormErrorAlert } from "@/features/form-error/FormErrorAlert";
import type { ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { evaluatePasswordPolicy, generateSecurePassword } from "./passwordGenerator";
import { SecurePasswordField } from "./SecurePasswordField";
import type { AuthUser, VendorAssignableRole } from "./schemas";
import { formatAuthRoleLabel } from "./VendorConsoleHeader";
import { vendorConsoleLayoutStyles as layout } from "./VendorConsoleLayout.styles";
import { VendorManagementShell } from "./VendorManagementShell";
import { vendorUsersWorkspaceStyles as s } from "./VendorUsersWorkspace.styles";

const ROLE_OPTIONS: readonly SelectOption[] = [
  { value: "vendor_member", label: "一般社員（vendor_member）" },
  { value: "vendor_admin", label: "ベンダー管理者（vendor_admin）" },
];

export interface VendorUsersWorkspaceProps {
  currentUser: AuthUser;
  users: readonly AuthUser[];
  isLoadingUsers: boolean;
  usersErrorMessage: string | null;
  isCreatingUser: boolean;
  createErrorMessage: string | null;
  createUserFacingError: ApiUserFacingError | null;
  lastIssuedUser: { user: AuthUser; initialPassword: string } | null;
  isLoggingOut: boolean;
  onCreateUser: (input: {
    email: string;
    display_name: string;
    roles: VendorAssignableRole[];
    password: string;
    valid_until?: string | null;
  }) => Promise<boolean>;
  onUpdateUser?: (input: {
    userId: string;
    roles?: VendorAssignableRole[];
    valid_until?: string | null;
  }) => Promise<AuthUser | null>;
  onDisableUser?: (userId: string) => Promise<AuthUser | null>;
  onResetUserPassword?: (userId: string, password: string) => Promise<AuthUser | null>;
  manageErrorMessage?: string | null;
  isManagingUser?: boolean;
  onDismissIssuedBanner: () => void;
  onLogout: () => void;
}

/** Material Design 3 準拠のベンダー社員アカウント管理ワークスペース。 */
export function VendorUsersWorkspace({
  currentUser,
  users,
  isLoadingUsers,
  usersErrorMessage,
  isCreatingUser,
  createErrorMessage,
  createUserFacingError,
  lastIssuedUser,
  isLoggingOut,
  onCreateUser,
  onUpdateUser,
  onDisableUser,
  onResetUserPassword,
  manageErrorMessage,
  isManagingUser = false,
  onDismissIssuedBanner,
  onLogout,
}: VendorUsersWorkspaceProps) {
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<VendorAssignableRole>("vendor_member");
  const [validUntil, setValidUntil] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [copiedPassword, setCopiedPassword] = useState(false);

  const [displayNameError, setDisplayNameError] = useState<string | undefined>(undefined);
  const [emailError, setEmailError] = useState<string | undefined>(undefined);
  const [passwordError, setPasswordError] = useState<string | undefined>(undefined);

  const policy = evaluatePasswordPolicy(password);
  const isAdmin = currentUser.roles.includes("vendor_admin");

  function handleGeneratePassword() {
    const generated = generateSecurePassword(16);
    setPassword(generated);
    setShowPassword(true);
    setPasswordError(undefined);
    setCopiedPassword(false);
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = displayName.trim();
    const trimmedEmail = email.trim();

    const nextNameError = trimmedName ? undefined : "表示名を入力してください。";
    const nextEmailError = trimmedEmail ? undefined : "メールアドレスを入力してください。";
    const nextPasswordError = policy.isValid
      ? undefined
      : "13文字以上128文字以下、英大文字・英小文字・数字・記号のうち3種類以上を含めてください。";

    setDisplayNameError(nextNameError);
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);

    if (nextNameError || nextEmailError || nextPasswordError) {
      return;
    }

    const created = await onCreateUser({
      display_name: trimmedName,
      email: trimmedEmail,
      roles: [role],
      password,
      valid_until: validUntil.trim() || null,
    });
    if (created) {
      setDisplayName("");
      setEmail("");
      setRole("vendor_member");
      setValidUntil("");
      setPassword("");
      setShowPassword(false);
    }
  }

  async function handleCopyIssuedPassword(secret: string) {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      await navigator.clipboard.writeText(secret);
      setCopiedPassword(true);
    }
  }

  return (
    <div data-vendor-console="">
      <VendorManagementShell
        title="ベンダーアカウント管理"
        activeSection="users"
        breadcrumbs={[{ label: "ベンダー社員管理" }]}
        currentUser={currentUser}
        isLoggingOut={isLoggingOut}
        onLogout={onLogout}
      >
        {!isAdmin ? (
          <Alert tone="info" title="一般社員アカウントでログインしています">
            ベンダー社員アカウントの発行および全アカウント一覧の閲覧は、システムベンダー管理者（vendor_admin）のみ操作できます。
          </Alert>
        ) : (
          <div {...stylex.props(layout.panels)}>
            <section aria-labelledby="create-vendor-user-heading" {...stylex.props(layout.panel)}>
              <div>
                <h2 id="create-vendor-user-heading" {...stylex.props(layout.panelHeading)}>
                  ベンダー社員アカウントの発行
                </h2>
                <p {...stylex.props(s.sectionDescription)}>
                  新しいシステムベンダー社員アカウントを発行します。初期パスワードは安全管理ガイドライン第7.0版（13文字以上・3種類以上混在）に準拠する必要があります。
                </p>
              </div>

              {lastIssuedUser ? (
                <Alert
                  tone="success"
                  title="ベンダー社員アカウントを発行しました"
                  onDismiss={onDismissIssuedBanner}
                  dismissLabel="発行完了メッセージを閉じる"
                >
                  <p>
                    {lastIssuedUser.user.display_name}（{lastIssuedUser.user.email} /{" "}
                    {lastIssuedUser.user.roles.map(formatAuthRoleLabel).join("・")}
                    ）を登録しました。
                  </p>
                  <div {...stylex.props(s.issuedSecretBox)}>
                    <code {...stylex.props(s.issuedCode)}>{lastIssuedUser.initialPassword}</code>
                    <Button
                      variant="tonal"
                      size="sm"
                      onClick={() => void handleCopyIssuedPassword(lastIssuedUser.initialPassword)}
                    >
                      {copiedPassword ? "コピー済み" : "初期パスワードをコピー"}
                    </Button>
                  </div>
                </Alert>
              ) : null}

              {createErrorMessage ? (
                <FormErrorAlert
                  message={createErrorMessage}
                  fallbackTitle={"アカウントを発行できませんでした"}
                  error={createUserFacingError}
                  formId="vendor-user-create-form"
                  backHref="/vendor/corporations"
                  isPending={isCreatingUser}
                />
              ) : null}

              <form
                id="vendor-user-create-form"
                onSubmit={handleSubmit}
                noValidate
                {...stylex.props(s.passwordRow)}
              >
                <div {...stylex.props(s.formGrid)}>
                  <TextField
                    style={formFieldWidths.name}
                    label="氏名（表示名）"
                    name="display_name"
                    placeholder="運用 太郎"
                    value={displayName}
                    onValueChange={(value) => {
                      setDisplayName(value);
                      if (displayNameError) setDisplayNameError(undefined);
                    }}
                    errorMessage={displayNameError}
                    required
                    disabled={isCreatingUser}
                  />
                  <TextField
                    style={formFieldWidths.email}
                    label="メールアドレス"
                    name="email"
                    type="email"
                    placeholder="staff@vendor.example.com"
                    value={email}
                    onValueChange={(value) => {
                      setEmail(value);
                      if (emailError) setEmailError(undefined);
                    }}
                    errorMessage={emailError}
                    required
                    disabled={isCreatingUser}
                  />
                  <Select
                    label="ロール"
                    name="role"
                    style={s.roleField}
                    items={ROLE_OPTIONS}
                    value={role}
                    onValueChange={(value) => {
                      if (value === "vendor_admin" || value === "vendor_member") {
                        setRole(value);
                      }
                    }}
                    required
                    disabled={isCreatingUser}
                  />
                  <TextField
                    style={formFieldWidths.date}
                    label="利用終了日（任意）"
                    name="valid_until"
                    type="date"
                    description="未設定の場合は無期限で利用できます"
                    value={validUntil}
                    onValueChange={setValidUntil}
                    disabled={isCreatingUser}
                  />
                </div>

                <div {...stylex.props(s.passwordRow)}>
                  <TextField
                    style={formFieldWidths.name}
                    label="初期パスワード"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    description="13文字以上128文字以下・英大文字/英小文字/数字/記号のうち3種類以上"
                    value={password}
                    onValueChange={(value) => {
                      setPassword(value);
                      if (passwordError) setPasswordError(undefined);
                      setCopiedPassword(false);
                    }}
                    errorMessage={passwordError}
                    required
                    disabled={isCreatingUser}
                    trailing={
                      <Button
                        variant="text"
                        size="sm"
                        onClick={() => setShowPassword((prev) => !prev)}
                        aria-label={showPassword ? "初期パスワードを隠す" : "初期パスワードを表示"}
                        disabled={isCreatingUser}
                      >
                        {showPassword ? "隠す" : "表示"}
                      </Button>
                    }
                  />

                  <div {...stylex.props(s.passwordActions)}>
                    <Button
                      variant="tonal"
                      size="sm"
                      onClick={handleGeneratePassword}
                      disabled={isCreatingUser}
                    >
                      安全なパスワードを自動生成
                    </Button>
                  </div>

                  <ul {...stylex.props(s.policyList)}>
                    <li
                      {...stylex.props(policy.hasMinLength && policy.hasMaxLength && s.policyMet)}
                    >
                      13文字以上128文字以下（現在 {password.length} 文字）
                    </li>
                    <li {...stylex.props(policy.classCount >= 3 && s.policyMet)}>
                      英大文字・英小文字・数字・記号のうち3種類以上（現在 {policy.classCount} 種類）
                    </li>
                    <li {...stylex.props(policy.hasNoControlOrEdgeSpaces && s.policyMet)}>
                      前後の空白および制御文字を含まない
                    </li>
                  </ul>
                </div>

                <div {...stylex.props(s.submitRow)}>
                  <Button type="submit" variant="filled" disabled={isCreatingUser}>
                    {isCreatingUser ? "発行中…" : "ベンダー社員アカウントを発行"}
                  </Button>
                </div>
              </form>
            </section>

            <section aria-labelledby="vendor-user-list-heading" {...stylex.props(layout.panel)}>
              <div>
                <h2 id="vendor-user-list-heading" {...stylex.props(layout.panelHeading)}>
                  登録済みベンダーアカウント一覧
                </h2>
              </div>

              {manageErrorMessage ? (
                <Alert tone="error" role="alert">
                  {manageErrorMessage}
                </Alert>
              ) : null}

              {isLoadingUsers ? (
                <Spinner label="アカウント一覧を読み込み中…" showLabel />
              ) : usersErrorMessage ? (
                <Alert tone="error" title="一覧を取得できませんでした" role="alert">
                  {usersErrorMessage}
                </Alert>
              ) : (
                <ul {...stylex.props(s.userList)}>
                  {users.map((item) => (
                    <VendorUserRow
                      key={item.id}
                      item={item}
                      isSelf={item.id === currentUser.id}
                      isManagingUser={isManagingUser}
                      onUpdateUser={onUpdateUser}
                      onDisableUser={onDisableUser}
                      onResetUserPassword={onResetUserPassword}
                    />
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}
      </VendorManagementShell>
    </div>
  );
}

function VendorUserRow({
  item,
  isSelf,
  isManagingUser,
  onUpdateUser,
  onDisableUser,
  onResetUserPassword,
}: {
  item: AuthUser;
  isSelf: boolean;
  isManagingUser: boolean;
  onUpdateUser?: VendorUsersWorkspaceProps["onUpdateUser"];
  onDisableUser?: VendorUsersWorkspaceProps["onDisableUser"];
  onResetUserPassword?: VendorUsersWorkspaceProps["onResetUserPassword"];
}) {
  const initialRole: VendorAssignableRole = item.roles.includes("vendor_admin")
    ? "vendor_admin"
    : "vendor_member";
  const [nextRole, setNextRole] = useState<VendorAssignableRole>(initialRole);
  const [nextValidUntil, setNextValidUntil] = useState(item.valid_until ?? "");
  const [resetPassword, setResetPassword] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const canManage = !isSelf && Boolean(onUpdateUser || onDisableUser || onResetUserPassword);

  return (
    <li {...stylex.props(s.userItem)}>
      <div {...stylex.props(s.userItemHeader)}>
        <div {...stylex.props(s.userInfo)}>
          <p {...stylex.props(s.userName)}>{item.display_name}</p>
          <p {...stylex.props(s.userEmail)}>{item.email}</p>
          <p {...stylex.props(s.userEmail)}>利用終了日: {item.valid_until ?? "無期限"}</p>
        </div>
        <div {...stylex.props(s.userBadges)}>
          {item.roles.map((r) => (
            <Badge key={r} tone={r === "vendor_admin" ? "success" : "neutral"}>
              {formatAuthRoleLabel(r)}
            </Badge>
          ))}
          <Badge tone={item.status === "active" ? "success" : "danger"}>
            {item.status === "active" ? "有効" : "無効"}
          </Badge>
        </div>
      </div>

      {canManage ? (
        <details {...stylex.props(s.manageDetails)}>
          <summary {...stylex.props(s.manageSummary)}>
            アカウント管理（{item.display_name}）
          </summary>
          <div {...stylex.props(s.manageBody)}>
            {feedback ? <Alert tone="success">{feedback}</Alert> : null}

            {onUpdateUser ? (
              <div {...stylex.props(s.manageFormRow)}>
                <Select
                  label={`${item.display_name}のロール`}
                  items={ROLE_OPTIONS}
                  value={nextRole}
                  onValueChange={(value) => {
                    if (value === "vendor_admin" || value === "vendor_member") {
                      setNextRole(value);
                    }
                  }}
                  disabled={isManagingUser}
                />
                <Button
                  type="button"
                  variant="outlined"
                  size="sm"
                  disabled={isManagingUser}
                  onClick={async () => {
                    setFeedback(null);
                    const updated = await onUpdateUser({
                      userId: item.id,
                      roles: [nextRole],
                    });
                    if (updated) {
                      setFeedback("ロールを更新しました。");
                    }
                  }}
                >
                  ロールを保存
                </Button>

                <TextField
                  style={formFieldWidths.date}
                  label={`${item.display_name}の利用終了日`}
                  type="date"
                  value={nextValidUntil}
                  onValueChange={setNextValidUntil}
                  disabled={isManagingUser}
                />
                <Button
                  type="button"
                  variant="outlined"
                  size="sm"
                  disabled={isManagingUser}
                  onClick={async () => {
                    setFeedback(null);
                    const updated = await onUpdateUser({
                      userId: item.id,
                      valid_until: nextValidUntil.trim() || null,
                    });
                    if (updated) {
                      setFeedback("利用終了日を更新しました。");
                    }
                  }}
                >
                  利用終了日を保存
                </Button>
              </div>
            ) : null}

            {item.status === "active" && onResetUserPassword ? (
              <form
                aria-label={`${item.display_name}の仮パスワード再設定`}
                {...stylex.props(s.manageFormRow)}
                onSubmit={async (event) => {
                  event.preventDefault();
                  setFeedback(null);
                  const updated = await onResetUserPassword(item.id, resetPassword);
                  if (updated) {
                    setResetPassword("");
                    setFeedback("仮パスワードを再設定しました。");
                  }
                }}
              >
                <SecurePasswordField
                  name={`reset_password_${item.id}`}
                  label={`${item.display_name}の新しい仮パスワード`}
                  value={resetPassword}
                  onValueChange={setResetPassword}
                  disabled={isManagingUser}
                  required
                />
                <Button type="submit" variant="outlined" size="sm" disabled={isManagingUser}>
                  仮パスワードを再設定
                </Button>
              </form>
            ) : null}

            {item.status === "active" && onDisableUser ? (
              <div {...stylex.props(s.dangerRow)}>
                <Button
                  type="button"
                  variant="outlined"
                  size="sm"
                  disabled={isManagingUser}
                  onClick={async () => {
                    setFeedback(null);
                    const disabled = await onDisableUser(item.id);
                    if (disabled) {
                      setFeedback("アカウントを無効化しました。");
                    }
                  }}
                >
                  アカウントを無効化
                </Button>
              </div>
            ) : null}
          </div>
        </details>
      ) : null}
    </li>
  );
}

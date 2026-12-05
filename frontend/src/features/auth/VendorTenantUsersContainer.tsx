"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { fetchVendorTenantUsers } from "@/features/staff/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { useAuthLogout, useCurrentAuthUser } from "./useAuth";
import { vendorConsoleLayoutStyles as layout } from "./VendorConsoleLayout.styles";
import { VendorManagementShell } from "./VendorManagementShell";

/** ベンダー管理コンソールの「法人ユーザー検索」画面（全法人横断検索 → ユーザー詳細）。 */
export function VendorTenantUsersContainer() {
  const router = useRouter();
  const session = useCurrentAuthUser();
  const logout = useAuthLogout(() => router.replace("/vendor/login"));
  const [inputQuery, setInputQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");

  const user = session.data;
  const isNonVendorUser = Boolean(user && user.affiliation_type !== "vendor");
  const requiresPasswordChange = Boolean(
    user?.affiliation_type === "vendor" && user.must_change_password,
  );
  const requiresLogin = session.isAuthError || (!session.isLoading && !session.error && !user);

  useEffect(() => {
    if (logout.isPending) return;
    if (requiresLogin || isNonVendorUser) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Ftenant-users");
    }
  }, [isNonVendorUser, logout.isPending, requiresLogin, requiresPasswordChange, router]);

  const searchQuery = useAppQuery({
    queryKey: ["vendor", "tenant-users", user?.id ?? "", submittedQuery],
    queryFn: ({ signal }) => fetchVendorTenantUsers({ q: submittedQuery }, signal),
    enabled: Boolean(user && user.affiliation_type === "vendor" && !user.must_change_password),
    retry: false,
  });

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittedQuery(inputQuery.trim());
  }

  if (session.isLoading || requiresLogin || isNonVendorUser || requiresPasswordChange) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </div>
    );
  }

  if (session.error || !user) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Alert tone="error">{session.errorMessage ?? "認証情報を取得できませんでした。"}</Alert>
        </div>
      </div>
    );
  }

  return (
    <div data-vendor-console="">
      <VendorManagementShell
        title="法人ユーザー検索"
        activeSection="tenant-users"
        breadcrumbs={[{ label: "法人ユーザー検索" }]}
        currentUser={user}
        isLoggingOut={logout.isPending}
        onLogout={() => logout.mutate()}
      >
        <section aria-labelledby="vendor-tenant-users-heading" {...stylex.props(layout.panel)}>
          <h2 id="vendor-tenant-users-heading" {...stylex.props(layout.panelHeading)}>
            全法人横断ユーザー検索
          </h2>
          <form aria-label="法人ユーザー検索" onSubmit={handleSearch}>
            <TextField
              name="q"
              label="キーワード（氏名・ユーザーID・法人名・法人Key）"
              value={inputQuery}
              onValueChange={setInputQuery}
              style={formFieldWidths.longText}
            />
            <Button type="submit">検索</Button>
          </form>

          {searchQuery.isLoading && <Spinner label="ユーザーを検索中…" showLabel />}
          {searchQuery.errorMessage && <Alert tone="error">{searchQuery.errorMessage}</Alert>}
          {searchQuery.data && searchQuery.data.length === 0 && (
            <p>条件に一致する法人ユーザーが見つかりませんでした。</p>
          )}
          {searchQuery.data && searchQuery.data.length > 0 && (
            <ul>
              {searchQuery.data.map((item) => (
                <li key={`${item.corporation_id}:${item.staff_id}`}>
                  <Link
                    href={`/vendor/corporations/${encodeURIComponent(item.corporation_id)}/users/${encodeURIComponent(item.staff_id)}?from=search`}
                  >
                    {item.family_name} {item.given_name}
                    {item.login_id ? `（${item.login_id}）` : ""}
                  </Link>{" "}
                  — {item.corporation_name}（{item.corporation_key}）{" "}
                  <Badge tone={item.active ? "success" : "danger"}>
                    {item.active ? "有効" : "停止"}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </section>
      </VendorManagementShell>
    </div>
  );
}

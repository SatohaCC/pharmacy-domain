"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  fetchTenantCorporation,
  fetchTenantCorporationRelations,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
  type TenantCorporateRelation,
  type TenantCorporation,
} from "./api";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantManagementShell } from "./TenantManagementShell";
import { TenantWorkShell } from "./TenantWorkShell";

function categoryLabel(category: TenantCorporation["category"]): string {
  return category === "corporation" ? "法人" : "個人開設者";
}

function statusLabel(status: TenantCorporation["status"]): string {
  switch (status) {
    case "active":
      return "存続";
    case "dissolved":
      return "解散";
    case "merged_out":
      return "合併消滅";
  }
}

function statusTone(status: TenantCorporation["status"]): "success" | "neutral" | "danger" {
  switch (status) {
    case "active":
      return "success";
    case "dissolved":
      return "neutral";
    case "merged_out":
      return "danger";
  }
}

function usageStatusLabel(status: TenantCorporation["usage_status"] | undefined): string {
  switch (status ?? "not_started") {
    case "active":
      return "利用中";
    case "not_started":
      return "未利用";
    case "suspended":
      return "利用停止";
  }
}

function usageStatusTone(
  status: TenantCorporation["usage_status"] | undefined,
): "success" | "neutral" | "danger" {
  switch (status ?? "not_started") {
    case "active":
      return "success";
    case "not_started":
      return "neutral";
    case "suspended":
      return "danger";
  }
}

function relationTypeLabel(type: TenantCorporateRelation["relation_type"]): string {
  switch (type) {
    case "parent_child":
      return "親子関係";
    case "affiliate":
      return "関連会社";
    case "fc_vc":
      return "FC / VC 契約";
  }
}

/** 法人管理者・法人一般者向けの自法人情報および法人間関係（閲覧専用）画面コンテナ。 */
export function TenantCorporationContainer() {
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

  const landingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
  });

  const landing = landingQuery.data;
  const isCorpViewer = Boolean(landing?.is_corporation_viewer);
  const isCorpScope = Boolean(landing && (landing.is_corporation_admin || isCorpViewer));

  const corporationQuery = useAppQuery({
    queryKey: ["tenant", "corporation", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchTenantCorporation(signal),
    enabled: isCorpScope && !isLoggingOut,
    retry: false,
  });

  const relationsQuery = useAppQuery({
    queryKey: ["tenant", "corporation", "relations", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchTenantCorporationRelations(signal),
    enabled: isCorpScope && !isLoggingOut,
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) {
      return;
    }
    if (session.isAuthError) {
      clearAuthCache();
      router.replace("/login?next=%2Ftenant%2Fcorporation");
      return;
    }
    if (requiresTenantLogin) {
      router.replace("/login?next=%2Ftenant%2Fcorporation");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Fcorporation");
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

  if (landing && !isCorpScope && user) {
    const deniedAlert = (
      <Alert tone="error" title="閲覧権限がありません" role="alert">
        自法人情報および法人間関係の閲覧には法人管理者または法人一般者権限が必要です。
      </Alert>
    );
    if (landing.admin_tier === "store_admin") {
      return (
        <TenantManagementShell
          title="自法人情報・法人間関係"
          user={user}
          adminTier={landing.admin_tier}
          activeSection="corporation"
          breadcrumbs={[{ label: "自法人情報" }]}
          showWorkSwitch={landing.stores.length > 0}
          isLoggingOut={isLoggingOut || logout.isPending}
          onLogout={handleLogout}
        >
          {deniedAlert}
        </TenantManagementShell>
      );
    }
    return (
      <TenantWorkShell
        title="自法人情報・法人間関係"
        managementHref={null}
        showLogout
        isLoggingOut={isLoggingOut || logout.isPending}
        onLogout={handleLogout}
      >
        {deniedAlert}
      </TenantWorkShell>
    );
  }

  if (landing && isCorpScope && user) {
    const corp = corporationQuery.data;
    const relations = relationsQuery.data?.items ?? [];

    return (
      <TenantManagementShell
        title="自法人情報・法人間関係"
        user={user}
        adminTier={landing.admin_tier}
        activeSection="corporation"
        breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "自法人情報" }]}
        showWorkSwitch={landing.stores.length > 0}
        isLoggingOut={isLoggingOut || logout.isPending}
        onLogout={handleLogout}
      >
        <Alert tone="info" title="閲覧専用">
          法人情報の変更や解散・合併、法人間関係の登録はベンダー側で行います。ここでは自法人の登録情報とグループ関係を閲覧できます。
        </Alert>

        <section aria-labelledby="tenant-corp-profile-heading" {...stylex.props(s.section)}>
          <h2 id="tenant-corp-profile-heading">自法人の基本情報</h2>
          {corporationQuery.isLoading ? (
            <Spinner label="自法人情報を読み込み中…" showLabel />
          ) : corporationQuery.errorMessage ? (
            <Alert tone="error" title="自法人情報を取得できませんでした" role="alert">
              {corporationQuery.errorMessage}
            </Alert>
          ) : corp ? (
            <div {...stylex.props(s.profileCard)}>
              <div {...stylex.props(s.badgeRow)}>
                <strong>{corp.name}</strong>
                <Badge tone="neutral">{categoryLabel(corp.category)}</Badge>
                <Badge tone={statusTone(corp.status)}>{statusLabel(corp.status)}</Badge>
                <Badge tone={usageStatusTone(corp.usage_status)}>
                  利用: {usageStatusLabel(corp.usage_status)}
                </Badge>
              </div>
              <dl {...stylex.props(s.detailList)}>
                <div {...stylex.props(s.detailItem)}>
                  <dt {...stylex.props(s.detailTerm)}>法人Key</dt>
                  <dd {...stylex.props(s.detailValue)}>{corp.corporation_key}</dd>
                </div>
                <div {...stylex.props(s.detailItem)}>
                  <dt {...stylex.props(s.detailTerm)}>
                    {corp.category === "individual" ? "開設者氏名" : "代表者名"}
                  </dt>
                  <dd {...stylex.props(s.detailValue)}>{corp.representative_name}</dd>
                </div>
                <div {...stylex.props(s.detailItem)}>
                  <dt {...stylex.props(s.detailTerm)}>法人番号</dt>
                  <dd {...stylex.props(s.detailValue)}>{corp.corporate_number ?? "未設定"}</dd>
                </div>
                <div {...stylex.props(s.detailItem)}>
                  <dt {...stylex.props(s.detailTerm)}>本店・主たる事務所所在地</dt>
                  <dd {...stylex.props(s.detailValue)}>{corp.address || "未設定"}</dd>
                </div>
              </dl>
            </div>
          ) : null}
        </section>

        <section aria-labelledby="tenant-corp-relations-heading" {...stylex.props(s.section)}>
          <h2 id="tenant-corp-relations-heading">自法人が関わる法人間関係</h2>
          {relationsQuery.isLoading ? (
            <Spinner label="法人間関係を読み込み中…" showLabel />
          ) : relationsQuery.errorMessage ? (
            <Alert tone="error" title="法人間関係を取得できませんでした" role="alert">
              {relationsQuery.errorMessage}
            </Alert>
          ) : relations.length === 0 ? (
            <div {...stylex.props(s.emptyBox)}>
              <p>登録されている法人間関係はありません。</p>
            </div>
          ) : (
            <ul {...stylex.props(s.list)}>
              {relations.map((rel) => {
                const isSourceSelf = rel.source_corporation_id === user.tenant_id;
                const isTargetSelf = rel.target_corporation_id === user.tenant_id;
                return (
                  <li key={rel.id} {...stylex.props(s.card)}>
                    <div {...stylex.props(s.cardInfo)}>
                      <div {...stylex.props(s.badgeRow)}>
                        <Badge tone="neutral">{relationTypeLabel(rel.relation_type)}</Badge>
                        <span>
                          {rel.source_corporation_name}
                          {isSourceSelf ? "（自法人）" : ""} → {rel.target_corporation_name}
                          {isTargetSelf ? "（自法人）" : ""}
                        </span>
                      </div>
                      <p>
                        有効期間: {rel.valid_from} 〜 {rel.valid_to ?? "継続中"} / 根拠:{" "}
                        {rel.evidence}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </TenantManagementShell>
    );
  }

  return (
    <TenantWorkShell
      title="自法人情報・法人間関係"
      managementHref={null}
      showLogout={Boolean(user && user.affiliation_type === "tenant")}
      isLoggingOut={isLoggingOut || logout.isPending}
      onLogout={handleLogout}
    >
      {requiresTenantLogin ? (
        <Spinner size="lg" label="ログイン画面に移動中…" showLabel />
      ) : session.errorMessage ? (
        <Alert tone="error">{session.errorMessage}</Alert>
      ) : landingQuery.errorMessage ? (
        <Alert tone="error">{landingQuery.errorMessage}</Alert>
      ) : (
        <Spinner size="lg" label="自法人情報の権限を確認中…" showLabel />
      )}
    </TenantWorkShell>
  );
}

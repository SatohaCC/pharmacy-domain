"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { TenantManagementShell } from "@/features/tenant-home/TenantManagementShell";
import { TenantPageFrame } from "@/features/tenant-home/TenantPageFrame";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  fetchAccountAccess,
  fetchAppointmentStores,
  fetchJobTitles,
  fetchMyAccess,
  fetchPermissionAuditLogs,
  fetchSecurityOfficer,
  fetchStaffAppointmentHistory,
  fetchStaffAppointments,
  fetchStaffQualifications,
  fetchStaffRelationHistory,
  fetchStaffRelations,
} from "./api";
import { staffStyles as s } from "./StaffWorkspace.styles";
import { UserDetailTwoPane } from "./user-detail/UserDetailTwoPane";

/** 法人・店舗管理コンソール用ユーザー詳細画面（所属店舗一覧×選択店舗設定の2ペインUI）。 */
export function TenantUserDetailContainer({ userId }: { userId: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const from = searchParams.get("from") ?? "users";
  const storeId = searchParams.get("storeId");
  const storeName = searchParams.get("storeName");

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

  const targetAccess = useAppQuery({
    queryKey: ["auth", "access", "account", user?.tenant_id ?? "", userId],
    queryFn: ({ signal }) => fetchAccountAccess(userId, signal),
    enabled: Boolean(myAccess.data && myAccess.data.admin_tier !== "store_user" && !isLoggingOut),
    retry: false,
  });

  const isCorpLevel =
    myAccess.data?.admin_tier === "corporation_admin" ||
    myAccess.data?.admin_tier === "corporation_viewer";
  const targetStaffId = targetAccess.data?.staff_id ?? "";
  const [businessDate] = useState(() => formatBusinessDateInTokyo());

  const storesQuery = useAppQuery({
    queryKey: ["staff", "appointment-stores", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchAppointmentStores(signal),
    enabled: isCorpLevel && !isLoggingOut,
    retry: false,
  });

  const qualificationsQuery = useAppQuery({
    queryKey: ["staff", "qualifications", targetStaffId, businessDate],
    queryFn: ({ signal }) => fetchStaffQualifications(targetStaffId, businessDate, signal),
    enabled: Boolean(isCorpLevel && targetStaffId && !isLoggingOut),
    retry: false,
  });

  const appointmentsQuery = useAppQuery({
    queryKey: ["staff", "appointments", targetStaffId, businessDate],
    queryFn: ({ signal }) => fetchStaffAppointments(targetStaffId, businessDate, signal),
    enabled: Boolean(isCorpLevel && targetStaffId && !isLoggingOut),
    retry: false,
  });

  const relationsQuery = useAppQuery({
    queryKey: ["staff", "relations", targetStaffId, businessDate],
    queryFn: ({ signal }) => fetchStaffRelations(targetStaffId, businessDate, signal),
    enabled: Boolean(isCorpLevel && targetStaffId && !isLoggingOut),
    retry: false,
  });

  const assignmentHistoryQuery = useAppQuery({
    queryKey: ["staff", "relations-history", targetStaffId],
    queryFn: ({ signal }) =>
      fetchStaffRelationHistory(
        targetStaffId,
        { kind: "assignment", includeCancelled: true },
        signal,
      ),
    enabled: Boolean(isCorpLevel && targetStaffId && !isLoggingOut),
    retry: false,
  });

  const appointmentHistoryQuery = useAppQuery({
    queryKey: ["staff", "appointments-history", targetStaffId],
    queryFn: ({ signal }) => fetchStaffAppointmentHistory(targetStaffId, signal),
    enabled: Boolean(isCorpLevel && targetStaffId && !isLoggingOut),
    retry: false,
  });

  const securityOfficerQuery = useAppQuery({
    queryKey: ["staff", "security-officer", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchSecurityOfficer(signal),
    enabled: isCorpLevel && !isLoggingOut,
    retry: false,
  });

  const jobTitlesQuery = useAppQuery({
    queryKey: ["auth", "access", "job-titles", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchJobTitles(signal),
    enabled: isCorpLevel && !isLoggingOut,
    retry: false,
  });

  const auditLogsQuery = useAppQuery({
    queryKey: ["auth", "access", "audit-logs", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchPermissionAuditLogs(signal),
    enabled: Boolean(
      myAccess.data?.admin_tier === "corporation_admin" && targetStaffId && !isLoggingOut,
    ),
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) return;
    const nextPath = encodeURIComponent(`/tenant/staff/${userId}`);
    if (session.isAuthError || requiresTenantLogin) {
      if (session.isAuthError) clearAuthCache();
      router.replace(`/login?next=${nextPath}`);
      return;
    }
    if (requiresPasswordChange) {
      router.replace(`/change-password?next=${nextPath}`);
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
    userId,
  ]);

  const FallbackTag = tenantConsole ? "div" : "main";
  const fallbackLandmarkProps = tenantConsole ? {} : { id: "main-content", tabIndex: -1 };

  if (requiresTenantLogin || !user || myAccess.isLoading) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Spinner size="lg" label="ユーザー詳細を読み込み中…" showLabel />
      </FallbackTag>
    );
  }

  if (myAccess.errorMessage || !myAccess.data) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Alert tone="error">{myAccess.errorMessage ?? "権限情報を取得できませんでした。"}</Alert>
      </FallbackTag>
    );
  }

  const adminTier = myAccess.data.admin_tier;
  if (adminTier === "store_user") {
    const deniedContent = (
      <Alert tone="info">ユーザー詳細の閲覧には法人管理者または店舗管理者権限が必要です。</Alert>
    );
    if (tenantConsole !== null) {
      return <TenantPageFrame title="ユーザー詳細">{deniedContent}</TenantPageFrame>;
    }
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        {deniedContent}
      </main>
    );
  }

  const target = targetAccess.data;
  const targetName =
    target?.family_name && target?.given_name
      ? `${target.family_name} ${target.given_name}`
      : (target?.login_id ?? "ユーザー詳細");

  const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
  const breadcrumbs: ManagementShellBreadcrumb[] =
    from === "store" && storeId
      ? [
          ...(isCorpScope ? [{ label: "管理ホーム", href: "/tenant" }] : []),
          { label: "店舗管理", href: "/tenant/manage/stores" },
          {
            label: storeName || "店舗詳細",
            href: `/tenant/manage/stores/${encodeURIComponent(storeId)}`,
          },
          { label: targetName },
        ]
      : [
          ...(isCorpScope ? [{ label: "管理ホーム", href: "/tenant" }] : []),
          { label: "全社ユーザー管理", href: "/tenant/staff" },
          { label: targetName },
        ];

  return (
    <TenantManagementShell
      title={targetName}
      user={user}
      adminTier={adminTier}
      activeSection={from === "store" ? "stores" : "staff"}
      breadcrumbs={breadcrumbs}
      isLoggingOut={isLoggingOut || logout.isPending}
      onLogout={() => {
        if (tenantConsole) {
          tenantConsole.onLogout();
          return;
        }
        setLocalIsLoggingOut(true);
        logout.mutate(undefined, { onError: () => setLocalIsLoggingOut(false) });
      }}
    >
      {adminTier === "corporation_viewer" && (
        <Alert tone="info">法人一般者（閲覧専用）のため、ユーザー情報の変更は行えません。</Alert>
      )}
      {targetAccess.isLoading && <Spinner label="対象ユーザー情報を読み込み中…" showLabel />}
      {targetAccess.errorMessage && <Alert tone="error">{targetAccess.errorMessage}</Alert>}
      {target && (
        <section aria-labelledby="tenant-user-detail-heading">
          <h2 id="tenant-user-detail-heading">ユーザー基本情報</h2>
          <UserDetailTwoPane
            mode={
              adminTier === "corporation_admin"
                ? "corporation_admin"
                : adminTier === "corporation_viewer"
                  ? "corporation_viewer"
                  : "store_admin"
            }
            userId={target.user_id}
            staffId={target.staff_id ?? ""}
            fullName={
              `${target.family_name ?? ""} ${target.given_name ?? ""}`.trim() || target.user_id
            }
            loginId={target.login_id}
            email={target.email ?? null}
            active={target.active}
            validUntil={target.valid_until ?? null}
            corporationRole={
              target.admin_tier === "corporation_admin"
                ? "admin"
                : target.admin_tier === "corporation_viewer"
                  ? "viewer"
                  : null
            }
            jobTitleName={target.job_title_name}
            jobTitles={jobTitlesQuery.data ?? []}
            initialStoreId={storeId}
            targetAccess={target}
            availableStores={
              isCorpLevel ? (storesQuery.data ?? undefined) : myAccess.data.managed_stores
            }
            managedStoreIds={myAccess.data.managed_store_ids}
            qualifications={qualificationsQuery.data ?? undefined}
            appointments={appointmentsQuery.data ?? undefined}
            relations={relationsQuery.data ?? undefined}
            assignmentHistory={assignmentHistoryQuery.data ?? undefined}
            appointmentHistory={appointmentHistoryQuery.data ?? undefined}
            securityOfficer={securityOfficerQuery.data ?? null}
            auditLogs={auditLogsQuery.data ?? undefined}
            isSubDataLoading={
              isCorpLevel &&
              (storesQuery.isLoading ||
                qualificationsQuery.isLoading ||
                appointmentsQuery.isLoading ||
                relationsQuery.isLoading ||
                assignmentHistoryQuery.isLoading ||
                appointmentHistoryQuery.isLoading)
            }
            subDataError={
              storesQuery.errorMessage ??
              qualificationsQuery.errorMessage ??
              appointmentsQuery.errorMessage ??
              relationsQuery.errorMessage ??
              assignmentHistoryQuery.errorMessage ??
              appointmentHistoryQuery.errorMessage ??
              null
            }
            onMutated={() => {
              void targetAccess.refetch();
              if (isCorpLevel) {
                void qualificationsQuery.refetch();
                void securityOfficerQuery.refetch();
                void appointmentsQuery.refetch();
                void relationsQuery.refetch();
                void assignmentHistoryQuery.refetch();
                void appointmentHistoryQuery.refetch();
              }
              if (adminTier === "corporation_admin") {
                void auditLogsQuery.refetch();
              }
            }}
          />
          {storeId && <p>到達元店舗: {storeName ? `${storeName}（${storeId}）` : storeId}</p>}
          <p>
            {from === "store" && storeId ? (
              <Link href={`/tenant/manage/stores/${encodeURIComponent(storeId)}`}>
                {storeName ? `${storeName}の管理へ戻る` : "店舗管理詳細へ戻る"}
              </Link>
            ) : (
              <Link href="/tenant/staff">全社ユーザー管理へ戻る</Link>
            )}
          </p>
        </section>
      )}
    </TenantManagementShell>
  );
}

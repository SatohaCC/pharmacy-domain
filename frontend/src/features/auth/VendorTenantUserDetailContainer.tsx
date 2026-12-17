"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { fetchCorporationAt } from "@/features/corporations/api";
import {
  fetchVendorAccountAccess,
  fetchVendorAssignmentHistory,
  fetchVendorAssignments,
  fetchVendorJobTitles,
  fetchVendorSecurityOfficer,
  fetchVendorStaffAppointmentHistory,
  fetchVendorStaffQualifications,
  fetchVendorTenantUsers,
} from "@/features/staff/api";
import { UserDetailTwoPane } from "@/features/staff/user-detail/UserDetailTwoPane";
import { fetchStores } from "@/features/stores/api";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppQuery, useInvalidateAppQueries } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { useAuthLogout, useCurrentAuthUser } from "./useAuth";
import { useVendorConsoleContext } from "./VendorConsoleContext";
import { vendorConsoleLayoutStyles as layout } from "./VendorConsoleLayout.styles";
import { VendorManagementShell } from "./VendorManagementShell";

/** ベンダー管理コンソール用ユーザー詳細骨格画面（3ルートからの到達経路別パンくず対応）。 */
export function VendorTenantUserDetailContainer({
  corporationId,
  staffId,
}: {
  corporationId: string;
  staffId: string;
}) {
  const router = useRouter();
  const invalidateQueries = useInvalidateAppQueries();
  const searchParams = useSearchParams();
  const from = searchParams.get("from") ?? "corporation";
  const storeId = searchParams.get("storeId");
  const storeName = searchParams.get("storeName");

  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const session = useCurrentAuthUser({ enabled: !isManagedSession });
  const logout = useAuthLogout(() => router.replace("/vendor/login"));
  const user = vendorConsole?.currentUser ?? session.data;
  const isNonVendorUser = !isManagedSession && Boolean(user && user.affiliation_type !== "vendor");
  const requiresPasswordChange =
    !isManagedSession && Boolean(user?.affiliation_type === "vendor" && user.must_change_password);
  const requiresLogin =
    !isManagedSession && (session.isAuthError || (!session.isLoading && !session.error && !user));

  useEffect(() => {
    if (isManagedSession || logout.isPending) return;
    if (requiresLogin || isNonVendorUser) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Fcorporations");
    }
  }, [
    isManagedSession,
    isNonVendorUser,
    logout.isPending,
    requiresLogin,
    requiresPasswordChange,
    router,
  ]);

  const [businessDate] = useState(() => formatBusinessDateInTokyo());
  const vendorReady = isManagedSession
    ? true
    : Boolean(user && user.affiliation_type === "vendor" && !user.must_change_password);

  const corpQuery = useAppQuery({
    queryKey: ["vendor", "corporation", corporationId],
    queryFn: ({ signal }) => fetchCorporationAt(corporationId, {}, signal),
    enabled: vendorReady,
    retry: false,
  });

  const usersQuery = useAppQuery({
    queryKey: ["vendor", "tenant-users", corporationId, staffId],
    queryFn: ({ signal }) => fetchVendorTenantUsers({ corporation_id: corporationId }, signal),
    enabled: vendorReady,
    retry: false,
  });

  const storesQuery = useAppQuery({
    queryKey: ["vendor", "corporation-stores", corporationId],
    queryFn: ({ signal }) => fetchStores("", signal, corporationId),
    enabled: vendorReady,
    retry: false,
  });

  const target = usersQuery.data?.find((item) => item.staff_id === staffId) ?? null;

  const canLoadAssignments = vendorReady && target !== null;
  const assignmentScope = ["vendor", "staff-assignments", corporationId, staffId];
  const assignmentsQuery = useAppQuery({
    queryKey: [...assignmentScope, "current", businessDate],
    queryFn: ({ signal }) => fetchVendorAssignments(corporationId, staffId, businessDate, signal),
    enabled: canLoadAssignments,
    retry: false,
  });
  const assignmentHistoryQuery = useAppQuery({
    queryKey: [...assignmentScope, "history"],
    queryFn: ({ signal }) => fetchVendorAssignmentHistory(corporationId, staffId, signal),
    enabled: canLoadAssignments,
    retry: false,
  });
  const appointmentHistoryQuery = useAppQuery({
    queryKey: ["vendor", "staff-appointment-history", corporationId, staffId],
    queryFn: ({ signal }) => fetchVendorStaffAppointmentHistory(corporationId, staffId, signal),
    enabled: canLoadAssignments,
    retry: false,
  });

  const jobTitlesQuery = useAppQuery({
    queryKey: ["vendor", "job-titles", corporationId],
    queryFn: ({ signal }) => fetchVendorJobTitles(corporationId, signal),
    enabled: vendorReady,
    retry: false,
  });

  const targetAccessQuery = useAppQuery({
    queryKey: ["vendor", "account-access", corporationId, target?.user_id ?? ""],
    queryFn: ({ signal }) => fetchVendorAccountAccess(corporationId, target?.user_id ?? "", signal),
    enabled: Boolean(vendorReady && target?.user_id),
    retry: false,
  });

  const qualificationsQuery = useAppQuery({
    queryKey: ["vendor", "qualifications", corporationId, staffId, businessDate],
    queryFn: ({ signal }) =>
      fetchVendorStaffQualifications(corporationId, staffId, businessDate, signal),
    enabled: Boolean(vendorReady && staffId),
    retry: false,
  });

  const securityOfficerQuery = useAppQuery({
    queryKey: ["vendor", "security-officer", corporationId],
    queryFn: ({ signal }) => fetchVendorSecurityOfficer(corporationId, signal),
    enabled: vendorReady,
    retry: false,
  });

  if (
    !isManagedSession &&
    (session.isLoading || requiresLogin || isNonVendorUser || requiresPasswordChange)
  ) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </div>
    );
  }

  if ((!isManagedSession && session.error) || !user) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Alert tone="error">{session.errorMessage ?? "認証情報を取得できませんでした。"}</Alert>
        </div>
      </div>
    );
  }

  const corpName = corpQuery.data?.name ?? target?.corporation_name ?? corporationId;
  const staffName = target ? `${target.family_name} ${target.given_name}` : "ユーザー詳細";

  const breadcrumbs: ManagementShellBreadcrumb[] =
    from === "store" && storeId
      ? [
          { label: "法人一覧", href: "/vendor/corporations" },
          {
            label: corpName,
            href: `/vendor/corporations/${encodeURIComponent(corporationId)}/edit`,
          },
          {
            label: storeName || "店舗詳細",
            href: `/vendor/stores/${encodeURIComponent(storeId)}/edit`,
          },
          { label: staffName },
        ]
      : [
          { label: "法人一覧", href: "/vendor/corporations" },
          {
            label: corpName,
            href: `/vendor/corporations/${encodeURIComponent(corporationId)}/edit`,
          },
          { label: staffName },
        ];

  return (
    <VendorManagementShell
      title={staffName}
      activeSection="corporations"
      breadcrumbs={breadcrumbs}
      currentUser={user}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logout.isPending}
      onLogout={vendorConsole?.onLogout ?? (() => logout.mutate())}
    >
      <section aria-labelledby="vendor-user-detail-heading" {...stylex.props(layout.panel)}>
        <h2 id="vendor-user-detail-heading" {...stylex.props(layout.panelHeading)}>
          ユーザー概要
        </h2>
        {usersQuery.isLoading && <Spinner label="ユーザー情報を読み込み中…" showLabel />}
        {usersQuery.errorMessage && <Alert tone="error">{usersQuery.errorMessage}</Alert>}
        {!usersQuery.isLoading && !usersQuery.errorMessage && !target && (
          <Alert tone="error">対象のユーザーが見つかりませんでした。</Alert>
        )}
        {target && (
          <div>
            <UserDetailTwoPane
              key={JSON.stringify([corporationId, staffId])}
              mode="vendor"
              corporationId={corporationId}
              userId={target.user_id}
              staffId={target.staff_id}
              fullName={`${target.family_name} ${target.given_name}`}
              loginId={target.login_id}
              email={target.email}
              active={target.active}
              validUntil={target.valid_until}
              corporationRole={
                targetAccessQuery.data?.admin_tier === "corporation_admin"
                  ? "admin"
                  : targetAccessQuery.data?.admin_tier === "corporation_viewer"
                    ? "viewer"
                    : null
              }
              jobTitleName={targetAccessQuery.data?.job_title_name ?? null}
              jobTitles={jobTitlesQuery.data ?? []}
              initialStoreId={storeId}
              targetAccess={targetAccessQuery.data ?? undefined}
              availableStores={storesQuery.data?.items.map((st) => ({
                id: st.id,
                name: st.name,
              }))}
              affiliatedStoreIds={target.store_ids}
              qualifications={qualificationsQuery.data ?? []}
              securityOfficer={securityOfficerQuery.data ?? null}
              relations={assignmentsQuery.data ?? undefined}
              assignmentHistory={assignmentHistoryQuery.data ?? undefined}
              assignmentHistoryError={assignmentHistoryQuery.errorMessage}
              appointmentHistory={appointmentHistoryQuery.data ?? undefined}
              appointmentHistoryStatus={
                appointmentHistoryQuery.data
                  ? undefined
                  : appointmentHistoryQuery.error
                    ? "error"
                    : "loading"
              }
              isSubDataLoading={
                storesQuery.isLoading ||
                assignmentsQuery.isLoading ||
                qualificationsQuery.isLoading ||
                jobTitlesQuery.isLoading ||
                targetAccessQuery.isLoading ||
                securityOfficerQuery.isLoading
              }
              subDataError={
                storesQuery.errorMessage ??
                assignmentsQuery.errorMessage ??
                qualificationsQuery.errorMessage ??
                jobTitlesQuery.errorMessage ??
                targetAccessQuery.errorMessage ??
                securityOfficerQuery.errorMessage ??
                null
              }
              onMutated={() => {
                void invalidateQueries(assignmentScope);
                void usersQuery.refetch();
                void targetAccessQuery.refetch();
                void qualificationsQuery.refetch();
                void securityOfficerQuery.refetch();
              }}
            />
            {storeId && <p>到達元店舗: {storeName ? `${storeName}（${storeId}）` : storeId}</p>}
            <p>
              <Link href={`/vendor/corporations/${encodeURIComponent(corporationId)}/edit`}>
                法人詳細へ戻る
              </Link>
            </p>
          </div>
        )}
      </section>
    </VendorManagementShell>
  );
}

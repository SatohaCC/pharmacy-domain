"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { VendorManagementShell } from "@/features/auth/VendorManagementShell";
import { StoresListContent } from "@/features/stores/StoresContainer";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { CorporationFormPage } from "./CorporationFormPage";
import { CorporationStoreBrands } from "./CorporationStoreBrands";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";
import {
  useChangeCorporationStatus,
  useChangeCorporationUsageStatus,
  useCorporationAt,
  useCorporationHistory,
  useCorporations,
  useCorrectCorporationHistory,
  useCreateCorporation,
  useUpdateCorporation,
} from "./useCorporations";

export type CorporationFormContainerProps =
  { mode: "create" } | { mode: "edit"; corporationId: string };

/** 企業の登録・編集・状態管理画面のコンテナ。未認証・認証失効時は /vendor/login へ遷移する。 */
export function CorporationFormContainer(props: CorporationFormContainerProps) {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const [snapshotParams, setSnapshotParams] = useState<{
    as_of?: string;
    recorded_as_of?: string;
  } | null>(null);

  const resolvedUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(resolvedUser?.affiliation_type === "vendor" && resolvedUser.must_change_password);
  const isVendorUser = isManagedSession
    ? true
    : resolvedUser?.affiliation_type === "vendor" && !requiresPasswordChange;
  const isEditMode = props.mode === "edit";
  const editCorporationId = isEditMode ? props.corporationId : "";
  const corporationQuery = useCorporationAt(
    editCorporationId,
    {},
    Boolean(isVendorUser && isEditMode && editCorporationId),
  );
  const activeCorporationsQuery = useCorporations(
    { status: "active" },
    Boolean(isVendorUser && isEditMode),
  );
  const historyQuery = useCorporationHistory(
    editCorporationId,
    Boolean(isVendorUser && isEditMode && editCorporationId),
  );
  const snapshotQuery = useCorporationAt(
    editCorporationId,
    snapshotParams ?? {},
    Boolean(isVendorUser && isEditMode && editCorporationId && snapshotParams),
  );

  const createMutation = useCreateCorporation();
  const updateMutation = useUpdateCorporation();
  const changeStatusMutation = useChangeCorporationStatus();
  const changeUsageStatusMutation = useChangeCorporationUsageStatus();
  const correctHistoryMutation = useCorrectCorporationHistory();
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });

  const isNonVendorUser =
    !isManagedSession && Boolean(resolvedUser && resolvedUser.affiliation_type !== "vendor");

  const hasChildAuthError =
    isAuthenticationError(corporationQuery.error) ||
    isAuthenticationError(activeCorporationsQuery.error) ||
    isAuthenticationError(historyQuery.error) ||
    isAuthenticationError(snapshotQuery.error) ||
    isAuthenticationError(createMutation.error) ||
    isAuthenticationError(updateMutation.error) ||
    isAuthenticationError(changeStatusMutation.error) ||
    isAuthenticationError(changeUsageStatusMutation.error) ||
    isAuthenticationError(correctHistoryMutation.error);

  const hasSessionAuthError =
    (!isManagedSession && currentUserQuery.isAuthError) || hasChildAuthError;

  useEffect(() => {
    if (isManagedSession) {
      if (!vendorConsole.isLoggingOut && hasChildAuthError) {
        vendorConsole.handleSessionExpired();
      }
      return;
    }
    if (hasSessionAuthError) {
      clearAuthCache();
      router.replace("/vendor/login");
      return;
    }
    if (isNonVendorUser || (!currentUserQuery.isLoading && !currentUserQuery.data)) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      const nextTarget =
        isEditMode && editCorporationId
          ? `/vendor/corporations/${editCorporationId}/edit`
          : "/vendor/corporations/new";
      router.replace(`/change-password?next=${encodeURIComponent(nextTarget)}`);
    }
  }, [
    clearAuthCache,
    currentUserQuery.data,
    currentUserQuery.isLoading,
    editCorporationId,
    hasChildAuthError,
    hasSessionAuthError,
    isEditMode,
    isManagedSession,
    isNonVendorUser,
    requiresPasswordChange,
    router,
    vendorConsole,
  ]);

  if (isManagedSession) {
    if (hasChildAuthError) {
      return (
        <div {...stylex.props(s.loadingBox)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      );
    }
  } else if (
    currentUserQuery.isLoading ||
    hasSessionAuthError ||
    !currentUserQuery.data ||
    isNonVendorUser ||
    requiresPasswordChange
  ) {
    return (
      <div {...stylex.props(s.loadingBox)}>
        <Spinner size="lg" label="認証状態を確認中…" showLabel />
      </div>
    );
  }

  if (!resolvedUser) {
    return null;
  }

  const effectiveIsLoggingOut = vendorConsole?.isLoggingOut ?? logoutMutation.isPending;
  const effectiveOnLogout =
    vendorConsole?.onLogout ??
    (() => {
      logoutMutation.mutate();
    });

  if (props.mode === "edit") {
    if (corporationQuery.isLoading) {
      return (
        <div {...stylex.props(s.loadingBox)}>
          <Spinner size="lg" label="企業情報を読み込み中…" showLabel />
        </div>
      );
    }

    if (corporationQuery.errorMessage || !corporationQuery.data) {
      return (
        <VendorManagementShell
          title="導入企業（法人・個人開設者）の編集・管理"
          activeSection="corporations"
          breadcrumbs={[{ label: "法人一覧", href: "/vendor/corporations" }, { label: "詳細" }]}
          currentUser={resolvedUser}
          isLoggingOut={effectiveIsLoggingOut}
          onLogout={effectiveOnLogout}
        >
          <section {...stylex.props(layout.panel)}>
            <Alert tone="error" title="企業情報を取得できませんでした" role="alert">
              <p>{corporationQuery.errorMessage ?? "指定された企業が見つかりませんでした。"}</p>
            </Alert>
            <div>
              <Link href="/vendor/corporations" {...stylex.props(s.outlinedLinkButton)}>
                法人一覧へ戻る
              </Link>
            </div>
          </section>
        </VendorManagementShell>
      );
    }

    const updateUserFacingError =
      updateMutation.error instanceof ApiError ? updateMutation.error.userFacing : null;

    return (
      <CorporationFormPage
        key={corporationQuery.data.id}
        mode="edit"
        currentUser={resolvedUser}
        initialCorporation={corporationQuery.data}
        brandManagement={
          <CorporationStoreBrands
            key={corporationQuery.data.id}
            corporationId={corporationQuery.data.id}
            userId={resolvedUser.id}
          />
        }
        storeManagement={
          <StoresListContent
            key={resolvedUser.id}
            corporationId={corporationQuery.data.id}
            userId={resolvedUser.id}
          />
        }
        isSubmitting={updateMutation.isPending}
        submitErrorMessage={updateMutation.errorMessage}
        submitUserFacingError={updateUserFacingError}
        onUpdateCorporation={async (corporationId, payload) => {
          try {
            await updateMutation.mutateAsync({ corporationId, payload });
            router.push("/vendor/corporations?notice=updated");
            return true;
          } catch {
            return false;
          }
        }}
        isChangingUsageStatus={changeUsageStatusMutation.isPending}
        usageStatusErrorMessage={changeUsageStatusMutation.errorMessage}
        onChangeUsageStatus={async (corporationId, usageStatus) => {
          try {
            await changeUsageStatusMutation.mutateAsync({ corporationId, usageStatus });
            return true;
          } catch {
            return false;
          }
        }}
        activeCorporations={activeCorporationsQuery.data?.items ?? []}
        historyRecords={historyQuery.data ?? []}
        isLoadingHistory={historyQuery.isLoading}
        historyErrorMessage={historyQuery.errorMessage}
        snapshotParams={snapshotParams}
        onLookupSnapshot={setSnapshotParams}
        snapshotCorporation={snapshotParams ? (snapshotQuery.data ?? null) : null}
        isLoadingSnapshot={snapshotQuery.isFetching}
        snapshotErrorMessage={snapshotParams ? snapshotQuery.errorMessage : null}
        isChangingStatus={changeStatusMutation.isPending}
        statusErrorMessage={changeStatusMutation.errorMessage}
        onChangeStatus={async (corporationId, payload) => {
          try {
            await changeStatusMutation.mutateAsync({ corporationId, payload });
            return true;
          } catch {
            return false;
          }
        }}
        isCorrectingHistory={correctHistoryMutation.isPending}
        correctHistoryErrorMessage={correctHistoryMutation.errorMessage}
        onResetCorrectHistoryError={() => correctHistoryMutation.reset()}
        onCorrectHistory={async (corporationId, payload) => {
          try {
            await correctHistoryMutation.mutateAsync({ corporationId, payload });
            return true;
          } catch {
            return false;
          }
        }}
        isLoggingOut={effectiveIsLoggingOut}
        onLogout={effectiveOnLogout}
      />
    );
  }

  const createUserFacingError =
    createMutation.error instanceof ApiError ? createMutation.error.userFacing : null;

  return (
    <CorporationFormPage
      mode="create"
      currentUser={resolvedUser}
      isSubmitting={createMutation.isPending}
      submitErrorMessage={createMutation.errorMessage}
      submitUserFacingError={createUserFacingError}
      onCreateCorporation={async (input) => {
        try {
          await createMutation.mutateAsync(input);
          router.push("/vendor/corporations?notice=created");
          return true;
        } catch {
          return false;
        }
      }}
      isLoggingOut={effectiveIsLoggingOut}
      onLogout={effectiveOnLogout}
    />
  );
}

"use client";

import { useMemo, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchAccountsAccess } from "@/features/staff/api";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import type { SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PharmacistNoticesApiMode, PharmacistNoticesScope } from "./api";
import { PharmacistNoticesWorkspace } from "./PharmacistNoticesWorkspace";
import {
  useDraftPharmacistNotice,
  usePharmacistNotice,
  usePharmacistNotices,
  useTransitionPharmacistNotice,
} from "./usePharmacistNotices";

const VIEWER_NOTICE =
  "法人一般者（閲覧専用）のため、薬剤師異動届出の参照のみ利用できます。登録・提出・受理・差戻し操作はできません。";

/** 薬剤師異動届出追跡画面のコンテナ。vendor スコープおよび法人一般者は参照専用で動作し、店舗管理者は担当店舗の範囲で店舗管理者向け API を利用する。 */
export function PharmacistNoticesContainer({
  scope = "tenant",
}: {
  scope?: PharmacistNoticesScope;
}) {
  const auth = useScopeAuthGuard(scope);
  const tenantConsole = useTenantConsoleContext();
  const isVendor = scope === "vendor";
  const storesLandingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", auth.user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: !isVendor && auth.ready && Boolean(auth.user?.tenant_id),
    retry: false,
  });
  const accountsQuery = useAppQuery({
    queryKey: ["tenant", "access", "accounts", auth.user?.id ?? ""],
    queryFn: ({ signal }) => fetchAccountsAccess(signal),
    enabled: !isVendor && auth.ready && Boolean(auth.user?.tenant_id),
    retry: false,
  });
  const resolvedAdminTier =
    tenantConsole?.adminTier ??
    storesLandingQuery.data?.admin_tier ??
    (auth.user?.roles.includes("tenant_admin")
      ? "corporation_admin"
      : auth.user?.roles.includes("tenant_viewer")
        ? "corporation_viewer"
        : null);
  const isViewer = !isVendor && resolvedAdminTier === "corporation_viewer";
  const isStoreAdmin = !isVendor && resolvedAdminTier === "store_admin";
  const canWrite =
    !isVendor && (resolvedAdminTier === "corporation_admin" || resolvedAdminTier === "store_admin");
  const readOnly = !canWrite;
  const apiMode: PharmacistNoticesApiMode = isStoreAdmin ? "store-admin" : "admin";

  const [storeId, setStoreId] = useState("");
  const [staffId, setStaffId] = useState("");
  const [selectedNoticeId, setSelectedNoticeId] = useState<string | null>(null);

  const storeOptions = useMemo<readonly SelectOption[] | undefined>(() => {
    if (isVendor) {
      return undefined;
    }
    const stores = storesLandingQuery.data?.stores ?? [];
    return stores
      .filter((store) => !isStoreAdmin || store.is_store_admin)
      .map((store) => ({
        value: store.id,
        label: store.pharmacy_name ?? store.name,
      }));
  }, [isStoreAdmin, isVendor, storesLandingQuery.data?.stores]);

  const { staffOptions, staffLabels } = useMemo<{
    staffOptions: readonly SelectOption[] | undefined;
    staffLabels: Record<string, string> | undefined;
  }>(() => {
    if (isVendor) {
      return { staffOptions: undefined, staffLabels: undefined };
    }
    const options: SelectOption[] = [];
    const labels: Record<string, string> = {};
    for (const account of accountsQuery.data ?? []) {
      if (!account.staff_id) continue;
      const fullName = `${account.family_name ?? ""} ${account.given_name ?? ""}`.trim();
      const label =
        fullName && account.login_id
          ? `${fullName}（${account.login_id}）`
          : fullName || account.login_id || account.staff_id;
      options.push({ value: account.staff_id, label });
      labels[account.staff_id] = label;
    }
    return { staffOptions: options, staffLabels: labels };
  }, [accountsQuery.data, isVendor]);

  const noticesQuery = usePharmacistNotices(scope, storeId.trim(), staffId.trim(), auth.ready);
  const noticeDetailQuery = usePharmacistNotice(
    scope,
    selectedNoticeId ?? "",
    readOnly && selectedNoticeId !== null && auth.ready,
  );
  const draftMutation = useDraftPharmacistNotice(apiMode);
  const transitionMutation = useTransitionPharmacistNotice(apiMode);

  const mutationError =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : null;
  const listError =
    storesLandingQuery.error instanceof Error
      ? storesLandingQuery.error.message
      : accountsQuery.error instanceof Error
        ? accountsQuery.error.message
        : noticesQuery.error instanceof Error
          ? noticesQuery.error.message
          : noticeDetailQuery.error instanceof Error
            ? noticeDetailQuery.error.message
            : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking = draftMutation.isPending || transitionMutation.isPending;

  function resetMutations() {
    draftMutation.reset();
    transitionMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PharmacistNoticesWorkspace
      storeId={storeId}
      staffId={staffId}
      storeOptions={storeOptions}
      staffOptions={staffOptions}
      staffLabels={staffLabels}
      isLoadingOptions={storesLandingQuery.isLoading || accountsQuery.isLoading}
      viewerNotice={isViewer ? VIEWER_NOTICE : null}
      notices={noticesQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={noticesQuery.isLoading}
      readOnly={readOnly}
      selectedNotice={noticeDetailQuery.data ?? null}
      isLoadingNoticeDetail={noticeDetailQuery.isLoading}
      onSelectNotice={readOnly ? setSelectedNoticeId : undefined}
      onStoreIdChange={(value) => {
        setStoreId(value);
        // 絞り込みを変更したら選択中の届出詳細を残さない（別条件の詳細が残るのを防ぐ）。
        setSelectedNoticeId(null);
      }}
      onStaffIdChange={(value) => {
        setStaffId(value);
        setSelectedNoticeId(null);
      }}
      onDraft={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              draftMutation.mutate(input);
            }
      }
      onTransition={
        readOnly
          ? undefined
          : (noticeId, action, body) => {
              resetMutations();
              transitionMutation.mutate({ noticeId, action, body });
            }
      }
    />
  );
}

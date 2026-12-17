"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import type { AuthUser } from "@/features/auth/schemas";
import { useAuthLogout, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { VendorManagementShell } from "@/features/auth/VendorManagementShell";
import { fetchCorporationAt, fetchCorporations } from "@/features/corporations/api";
import { formatCorporationOptionLabel } from "@/features/corporations/formatCorporationLabel";
import { useCorporationStoreBrands } from "@/features/corporations/useCorporationStoreBrands";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  createStore,
  fetchStore,
  fetchStoreBrandAt,
  fetchStoreClosedViewOption,
  fetchStoreForEdit,
  fetchStoreLocationHistory,
  fetchStoreLocations,
  fetchStores,
  saveStoreEdit,
  updateStoreClosedViewOption,
} from "./api";
import { StoreClosedViewOptionPanel } from "./StoreClosedViewOptionPanel";
import { StoreDetailTabs } from "./StoreDetailTabs";
import { StoreCreateForm, StoreEditForm } from "./StoreForms";
import { StoreList } from "./StoreList";
import { storesStyles as s } from "./Stores.styles";
import type { StoreEditAction } from "./store-model";
import { useRedirectOnSessionExpiry } from "./useStoreSession";

const storeQueryKey = (userId: string) => ["auth", "stores", userId] as const;

function StoresContainer({
  title,
  children,
  activeSection,
  breadcrumbs,
}: {
  title: string;
  children: (user: AuthUser) => ReactNode;
  activeSection?: "corporations";
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
}) {
  const router = useRouter();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const session = useCurrentAuthUser({ enabled: !isManagedSession });
  const logout = useAuthLogout(() => router.replace("/vendor/login"));
  const expired = useRedirectOnSessionExpiry(...(isManagedSession ? [] : [session.error]));
  const isNonVendorUser =
    !isManagedSession && Boolean(session.data && session.data.affiliation_type !== "vendor");
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(session.data?.affiliation_type === "vendor" && session.data.must_change_password);

  useEffect(() => {
    if (isManagedSession) {
      return;
    }
    if (isNonVendorUser) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Fstores");
    }
  }, [isManagedSession, isNonVendorUser, requiresPasswordChange, router]);

  if (isManagedSession) {
    return (
      <VendorManagementShell
        title={title}
        activeSection={activeSection}
        breadcrumbs={breadcrumbs}
        currentUser={vendorConsole.currentUser}
        isLoggingOut={vendorConsole.isLoggingOut}
        onLogout={vendorConsole.onLogout}
      >
        <div key={vendorConsole.currentUser.id}>{children(vendorConsole.currentUser)}</div>
      </VendorManagementShell>
    );
  }

  return (
    <div data-vendor-console>
      {session.isLoading || expired || isNonVendorUser || requiresPasswordChange ? (
        <div {...stylex.props(layout.page)}>
          <div {...stylex.props(layout.container)}>
            <Spinner size="lg" label="認証状態を確認中…" showLabel />
          </div>
        </div>
      ) : session.error || !session.data ? (
        <div {...stylex.props(layout.page)}>
          <div {...stylex.props(layout.container)}>
            <Alert
              tone="error"
              action={<Button onClick={() => void session.refetch()}>再試行</Button>}
            >
              {session.errorMessage ?? "認証情報を取得できませんでした。"}
            </Alert>
          </div>
        </div>
      ) : (
        <VendorManagementShell
          title={title}
          activeSection={activeSection}
          breadcrumbs={breadcrumbs}
          currentUser={session.data}
          isLoggingOut={logout.isPending}
          onLogout={() => logout.mutate()}
        >
          {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
          <div key={session.data.id}>{children(session.data)}</div>
        </VendorManagementShell>
      )}
    </div>
  );
}

export function StoresListContent({
  userId,
  corporationId,
}: {
  userId: string;
  corporationId: string;
}) {
  const [q, setQuery] = useState("");
  const query = useAppQuery({
    queryKey: [...storeQueryKey(userId), "list", corporationId, q],
    queryFn: ({ signal }) => fetchStores(q, signal, corporationId),
    retainPreviousData: true,
    retry: false,
  });
  const expired = useRedirectOnSessionExpiry(query.error);
  if (expired) return null;
  return (
    <StoreList
      embedded
      stores={query.data?.items ?? []}
      total={query.data?.total ?? 0}
      loading={query.isFetching}
      error={query.errorMessage}
      onSearch={setQuery}
      onRetry={() => void query.refetch()}
    />
  );
}

function useStoreOperators(userId: string) {
  const query = useAppQuery({
    queryKey: [...storeQueryKey(userId), "operators"],
    queryFn: ({ signal }) => fetchCorporations({}, signal),
    retry: false,
  });
  const choices = (query.data?.items ?? []).map((item) => ({
    value: item.id,
    label: formatCorporationOptionLabel(item),
    disabled: item.status !== "active",
  }));
  return { query, choices };
}

function StoreCreateContent({ corporationId, userId }: { corporationId: string; userId: string }) {
  const router = useRouter();
  const query = useAppQuery({
    queryKey: [...storeQueryKey(userId), "registration", corporationId],
    queryFn: ({ signal }) => fetchCorporationAt(corporationId, {}, signal),
    retry: false,
  });
  const create = useAppMutation({
    mutationFn: createStore,
    invalidateKeys: [storeQueryKey(userId)],
    onSuccess: (store) => router.push(`/vendor/stores/${encodeURIComponent(store.id)}/edit`),
  });
  const brands = useCorporationStoreBrands(userId, corporationId);
  const expired = useRedirectOnSessionExpiry(query.error, brands.error, create.error);
  if (expired) return null;
  if (query.isLoading || brands.isLoading)
    return <Spinner label="店舗登録情報を読み込み中…" showLabel />;
  if (query.errorMessage || !query.data || brands.errorMessage || !brands.data) {
    return (
      <Alert
        tone="error"
        action={
          <Button
            onClick={() => {
              query.refetch();
              brands.refetch();
            }}
          >
            再試行
          </Button>
        }
      >
        {query.errorMessage ?? brands.errorMessage ?? "店舗登録情報を取得できませんでした。"}
      </Alert>
    );
  }
  return (
    <StoreCreateForm
      corporation={query.data}
      brands={brands.data.map((brand) => ({ value: brand.id, label: brand.name }))}
      pending={create.isPending}
      error={create.errorMessage}
      onCreate={(input) => create.mutate(input)}
    />
  );
}

function StoreEditContent({
  id,
  userId,
  onMetaChange,
}: {
  id: string;
  userId: string;
  onMetaChange?: (meta: {
    corporationId: string;
    corporationName: string;
    storeName: string;
  }) => void;
}) {
  const day = formatBusinessDateInTokyo();
  const [brandDate, setBrandDate] = useState("");
  const [revisionError, setRevisionError] = useState<unknown>(null);
  const { query: operators, choices } = useStoreOperators(userId);
  const query = useAppQuery({
    queryKey: [...storeQueryKey(userId), "detail", id, day],
    queryFn: ({ signal }) => fetchStoreForEdit(id, day, signal),
    retry: false,
  });
  const locationsQuery = useAppQuery({
    queryKey: [...storeQueryKey(userId), "locations", id],
    queryFn: ({ signal }) => fetchStoreLocations(id, signal),
    retry: false,
  });
  const closedViewOptionQuery = useAppQuery({
    queryKey: [...storeQueryKey(userId), "closed-view-option", id],
    queryFn: ({ signal }) => fetchStoreClosedViewOption(id, signal),
    retry: false,
  });
  const historicalBrand = useAppQuery({
    queryKey: [...storeQueryKey(userId), "brand-date", id, brandDate],
    queryFn: async ({ signal }) => {
      const [store, brand] = await Promise.all([
        fetchStore(id, signal, brandDate),
        fetchStoreBrandAt(id, brandDate, signal),
      ]);
      return { store, brand };
    },
    enabled: Boolean(brandDate),
    retry: false,
  });
  const brandContext = brandDate ? historicalBrand.data : query.data;
  const brandCatalog = useCorporationStoreBrands(userId, brandContext?.store.corporation_id ?? "");
  const save = useAppMutation({
    mutationFn: async (input: StoreEditAction) => {
      await saveStoreEdit(id, input);
      return true;
    },
    invalidateKeys: [storeQueryKey(userId)],
    onSuccess: (_, action) => {
      if (
        action.kind === "register-brand" ||
        action.kind === "switch-brand" ||
        action.kind === "end-brand"
      )
        setBrandDate("");
    },
  });
  const closedViewOptionMutation = useAppMutation({
    mutationFn: (enabled: boolean) => updateStoreClosedViewOption(id, enabled),
    invalidateKeys: [storeQueryKey(userId)],
  });
  const expired = useRedirectOnSessionExpiry(
    query.error,
    locationsQuery.error,
    closedViewOptionQuery.error,
    operators.error,
    historicalBrand.error,
    brandCatalog.error,
    save.error,
    closedViewOptionMutation.error,
    revisionError,
  );
  const loadedStore = query.data?.store;
  const loadedOperatorName = loadedStore
    ? (choices.find((item) => item.value === loadedStore.corporation_id)?.label ??
      "所属法人名を取得できませんでした")
    : null;
  useEffect(() => {
    if (!loadedStore || !loadedOperatorName) return;
    onMetaChange?.({
      corporationId: loadedStore.corporation_id,
      corporationName: loadedOperatorName,
      storeName: loadedStore.name,
    });
  }, [loadedOperatorName, loadedStore, onMetaChange]);
  if (expired) return null;
  if (query.isLoading || operators.isLoading)
    return <Spinner label="店舗情報を読み込み中…" showLabel />;
  const error = query.errorMessage ?? operators.errorMessage;
  const failure = (message: string) => (
    <Alert
      tone="error"
      action={
        <Button
          onClick={() => {
            void query.refetch();
            void operators.refetch();
          }}
        >
          再試行
        </Button>
      }
    >
      {message}
    </Alert>
  );
  if (!query.data || !operators.data) {
    return failure(error ?? "店舗情報を取得できませんでした。");
  }
  const storeForEdit = query.data;
  const store = storeForEdit.store;
  const editPanel = (section: "settings" | "corporation" | "location" | "brand") => (
    <StoreEditForm
      {...storeForEdit}
      section={section}
      locationHistoryList={locationsQuery.data ?? []}
      isLoadingLocations={locationsQuery.isLoading}
      locationsError={locationsQuery.errorMessage}
      onRetryLocations={() => void locationsQuery.refetch()}
      onLoadRevisionHistory={async (locationId) => {
        try {
          setRevisionError(null);
          return await fetchStoreLocationHistory(id, locationId);
        } catch (err) {
          setRevisionError(err);
          throw err;
        }
      }}
      corporations={choices}
      brand={section === "brand" ? (brandContext?.brand ?? null) : storeForEdit.brand}
      brandOptions={brandCatalog.data?.map((brand) => ({ value: brand.id, label: brand.name }))}
      brandDate={brandDate}
      onBrandDateChange={setBrandDate}
      brandCatalogLoading={historicalBrand.isFetching || brandCatalog.isFetching}
      brandCatalogError={historicalBrand.errorMessage ?? brandCatalog.errorMessage}
      pending={save.isPending || query.isFetching || Boolean(error)}
      onSave={(input) => save.mutate(input)}
    />
  );
  return (
    <>
      {error && failure(error)}
      {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
      {save.data && !save.isPending && !save.error && (
        <Alert tone="success" role="status">
          変更を保存しました。
        </Alert>
      )}
      <StoreDetailTabs
        storeId={id}
        userId={userId}
        storeName={store.name}
        operator={{
          id: store.corporation_id,
          name:
            choices.find((item) => item.value === store.corporation_id)?.label ??
            "所属法人名を取得できませんでした",
        }}
        corporationNames={new Map(choices.map((item) => [item.value, item.label]))}
        editPanels={{
          settings: (
            <div {...stylex.props(s.form)}>
              {editPanel("settings")}
              {editPanel("brand")}
              <StoreClosedViewOptionPanel
                store={store}
                option={closedViewOptionQuery.data}
                loading={closedViewOptionQuery.isLoading}
                error={closedViewOptionQuery.errorMessage}
                onRetry={() => void closedViewOptionQuery.refetch()}
                saving={closedViewOptionMutation.isPending}
                saveError={closedViewOptionMutation.errorMessage}
                onToggle={(enabled) => closedViewOptionMutation.mutate(enabled)}
              />
            </div>
          ),
          corporation: editPanel("corporation"),
          location: editPanel("location"),
        }}
      />
    </>
  );
}

export function VendorStoreCreate({ corporationId }: { corporationId: string }) {
  return (
    <StoresContainer title="店舗登録" activeSection="corporations">
      {(user) => <StoreCreateContent corporationId={corporationId} userId={user.id} />}
    </StoresContainer>
  );
}

export function VendorStoreEdit({ id }: { id: string }) {
  const [meta, setMeta] = useState<{
    corporationId: string;
    corporationName: string;
    storeName: string;
  } | null>(null);
  const breadcrumbs: readonly ManagementShellBreadcrumb[] = meta
    ? [
        { label: "法人一覧", href: "/vendor/corporations" },
        {
          label: meta.corporationName,
          href: `/vendor/corporations/${encodeURIComponent(meta.corporationId)}/edit`,
        },
        { label: meta.storeName },
      ]
    : [{ label: "法人一覧", href: "/vendor/corporations" }, { label: "店舗詳細" }];

  return (
    <StoresContainer title="店舗管理" activeSection="corporations" breadcrumbs={breadcrumbs}>
      {(user) => <StoreEditContent key={id} id={id} userId={user.id} onMetaChange={setMeta} />}
    </StoresContainer>
  );
}

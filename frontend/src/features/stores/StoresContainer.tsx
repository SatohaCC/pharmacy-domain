"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import type { AuthUser } from "@/features/auth/schemas";
import { useAuthLogout, useCurrentAuthUser } from "@/features/auth/useAuth";
import { VendorConsoleHeader } from "@/features/auth/VendorConsoleHeader";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { fetchCorporationAt, fetchCorporations } from "@/features/corporations/api";
import { formatCorporationOptionLabel } from "@/features/corporations/formatCorporationLabel";
import { useCorporationStoreBrands } from "@/features/corporations/useCorporationStoreBrands";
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
  fetchStoreForEdit,
  fetchStores,
  saveStoreEdit,
} from "./api";
import { StoreDetailTabs } from "./StoreDetailTabs";
import { StoreCreateForm, StoreEditForm } from "./StoreForms";
import { StoreList } from "./StoreList";
import { storesStyles as s } from "./Stores.styles";
import type { StoreEditAction } from "./store-model";
import { useRedirectOnSessionExpiry } from "./useStoreSession";

const storeQueryKey = (userId: string) => ["auth", "stores", userId] as const;

export function StoresContainer({
  title,
  children,
  activeSection,
}: {
  title: string;
  children: (user: AuthUser) => ReactNode;
  activeSection?: "corporations";
}) {
  const router = useRouter();
  const session = useCurrentAuthUser();
  const logout = useAuthLogout(() => router.replace("/vendor/login"));
  const expired = useRedirectOnSessionExpiry(session.error);
  const isNonVendorUser = Boolean(session.data && session.data.affiliation_type !== "vendor");
  const requiresPasswordChange = Boolean(
    session.data?.affiliation_type === "vendor" && session.data.must_change_password,
  );

  useEffect(() => {
    if (isNonVendorUser) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Fstores");
    }
  }, [isNonVendorUser, requiresPasswordChange, router]);

  return (
    <div data-vendor-console {...stylex.props(layout.page)}>
      <div {...stylex.props(layout.container)}>
        {session.isLoading || expired || isNonVendorUser || requiresPasswordChange ? (
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        ) : session.error || !session.data ? (
          <Alert
            tone="error"
            action={<Button onClick={() => void session.refetch()}>再試行</Button>}
          >
            {session.errorMessage ?? "認証情報を取得できませんでした。"}
          </Alert>
        ) : (
          <>
            <VendorConsoleHeader
              title={title}
              activeSection={activeSection}
              currentUser={session.data}
              isLoggingOut={logout.isPending}
              onLogout={() => logout.mutate()}
            />
            {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
            <div key={session.data.id}>{children(session.data)}</div>
          </>
        )}
      </div>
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

function StoreEditContent({ id, userId }: { id: string; userId: string }) {
  const day = formatBusinessDateInTokyo();
  const [brandDate, setBrandDate] = useState("");
  const { query: operators, choices } = useStoreOperators(userId);
  const query = useAppQuery({
    queryKey: [...storeQueryKey(userId), "detail", id, day],
    queryFn: ({ signal }) => fetchStoreForEdit(id, day, signal),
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
      if (action.kind === "register-brand" || action.kind === "switch-brand") setBrandDate("");
    },
  });
  const expired = useRedirectOnSessionExpiry(
    query.error,
    operators.error,
    historicalBrand.error,
    brandCatalog.error,
    save.error,
  );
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
        editPanels={{
          settings: (
            <div {...stylex.props(s.form)}>
              {editPanel("settings")}
              {editPanel("brand")}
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
  return (
    <StoresContainer title="店舗管理">
      {(user) => <StoreEditContent key={id} id={id} userId={user.id} />}
    </StoresContainer>
  );
}

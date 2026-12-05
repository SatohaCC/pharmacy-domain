"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { type ReactNode, useState } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { fetchCorporationAt } from "@/features/corporations/api";
import {
  CorporationUserRegistration,
  type CreatedCorporationUser,
} from "@/features/corporations/CorporationUserRegistration";
import { formatCorporationOptionLabel } from "@/features/corporations/formatCorporationLabel";
import { fetchVendorTenantUsers } from "@/features/staff/api";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Tabs } from "@/shared/ui/tabs/Tabs";
import { TextField } from "@/shared/ui/text-field/TextField";
import { fetchStores } from "./api";
import {
  type DetailMutation,
  fetchFacilityLicenses,
  fetchInsuranceDesignations,
  fetchStoreOperations,
  fetchStoreSnapshot,
  saveStoreDetail,
} from "./detail-api";
import {
  type SnapshotQuery,
  StoreDesignationForms,
  StoreLicenseForms,
  StoreSnapshotView,
} from "./StoreComplianceForms";
import { value } from "./StoreForms";
import { StoreOperatingHours, StorePostingForm } from "./StoreOperationForms";
import { storesStyles as s } from "./Stores.styles";
import { useRedirectOnSessionExpiry } from "./useStoreSession";

function QueryContent({
  loading,
  error,
  onRetry,
  children,
}: {
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  children: ReactNode;
}) {
  if (loading) return <Spinner label="店舗設定を読み込み中…" showLabel />;
  return (
    <>
      {error && (
        <Alert tone="error" action={<Button onClick={onRetry}>再試行</Button>}>
          {error}
        </Alert>
      )}
      {children}
    </>
  );
}

export function StoreDetailTabs({
  storeId,
  userId,
  storeName,
  editPanels,
  operator,
}: {
  storeId: string;
  userId: string;
  storeName: string;
  editPanels: Record<"settings" | "corporation" | "location", ReactNode>;
  operator: { id: string; name: string };
}) {
  const today = formatBusinessDateInTokyo();
  const [tab, setTab] = useState("basic");
  const [day, setDay] = useState<string | null>(null);
  const [snapshotQuery, setSnapshotQuery] = useState<SnapshotQuery | null>(null);
  const [predecessorStore, setPredecessorStore] = useState<string | null>(null);
  const effective = day ?? today;
  const baseKey = ["auth", "stores", userId, "details", storeId] as const;
  const showOperations = tab === "basic" || tab === "postings";

  const operations = useAppQuery({
    queryKey: [...baseKey, "operations", effective],
    queryFn: ({ signal }) => fetchStoreOperations(storeId, effective, signal),
    enabled: showOperations,
    retry: false,
  });
  const licenses = useAppQuery({
    queryKey: [...baseKey, "licenses", today],
    queryFn: ({ signal }) => fetchFacilityLicenses(storeId, today, signal),
    enabled: tab === "licenses",
    retry: false,
  });
  const designations = useAppQuery({
    queryKey: [...baseKey, "insurance"],
    queryFn: ({ signal }) => fetchInsuranceDesignations(storeId, signal),
    enabled: tab === "insurance",
    retry: false,
  });
  const stores = useAppQuery({
    queryKey: [...baseKey, "predecessor-stores"],
    queryFn: ({ signal }) => fetchStores("", signal),
    enabled: tab === "insurance",
    retry: false,
  });
  const otherDesignations = useAppQuery({
    queryKey: [...baseKey, "predecessors", predecessorStore],
    queryFn: ({ signal }) => fetchInsuranceDesignations(predecessorStore ?? storeId, signal),
    enabled: tab === "insurance" && predecessorStore !== null && predecessorStore !== storeId,
    retry: false,
  });
  const snapshot = useAppQuery({
    queryKey: [...baseKey, "snapshot", snapshotQuery],
    queryFn: ({ signal }) => fetchStoreSnapshot(storeId, snapshotQuery ?? { as_of: today }, signal),
    enabled: tab === "snapshot" && snapshotQuery !== null,
    retry: false,
  });
  const [createdUsers, setCreatedUsers] = useState<CreatedCorporationUser[]>([]);
  const storeUsers = useAppQuery({
    queryKey: [...baseKey, "users", operator.id, storeId],
    queryFn: ({ signal }) =>
      fetchVendorTenantUsers({ corporation_id: operator.id, store_id: storeId }, signal),
    enabled: tab === "users",
    retry: false,
  });
  const snapshotData = snapshot.data;
  const historicalOperator = useAppQuery({
    queryKey: [
      ...baseKey,
      "snapshot-operator",
      snapshotData?.store.corporation_id,
      snapshotData?.as_of,
      snapshotData?.recorded_as_of,
    ],
    queryFn: ({ signal }) =>
      fetchCorporationAt(
        snapshotData?.store.corporation_id ?? "",
        {
          as_of: snapshotData?.as_of,
          recorded_as_of: snapshotData?.recorded_as_of ?? undefined,
        },
        signal,
      ),
    enabled: tab === "snapshot" && snapshotData !== null,
    retry: false,
  });
  const mutation = useAppMutation({
    mutationFn: async (action: DetailMutation) => {
      await saveStoreDetail(storeId, action);
      return true;
    },
    invalidateKeys: [baseKey],
  });
  const expired = useRedirectOnSessionExpiry(
    operations.error,
    licenses.error,
    designations.error,
    stores.error,
    otherDesignations.error,
    snapshot.error,
    historicalOperator.error,
    mutation.error,
  );
  if (expired) return null;
  const operationsDay = (
    <form
      key={effective}
      {...stylex.props(s.row)}
      onSubmit={(event) => {
        event.preventDefault();
        setDay(value(new FormData(event.currentTarget), "effective_on"));
        mutation.reset();
      }}
    >
      <TextField
        style={formFieldWidths.date}
        name="effective_on"
        type="date"
        label="運用設定の基準日"
        defaultValue={effective}
        required
      />
      <Button type="submit" variant="outlined" disabled={mutation.isPending}>
        設定を表示
      </Button>
    </form>
  );
  const operationPanel = (kind: "hours" | "postings") => (
    <div {...stylex.props(s.form)}>
      {operationsDay}
      <QueryContent
        loading={operations.isLoading}
        error={operations.errorMessage}
        onRetry={operations.refetch}
      >
        {operations.data &&
          (kind === "hours" ? (
            <StoreOperatingHours
              key={effective}
              operations={operations.data}
              pending={mutation.isPending || operations.isFetching || Boolean(operations.error)}
              onSave={mutation.mutateAsync}
            />
          ) : (
            <StorePostingForm
              key={effective}
              operations={operations.data}
              pending={mutation.isPending || operations.isFetching || Boolean(operations.error)}
              onSave={mutation.mutate}
            />
          ))}
      </QueryContent>
    </div>
  );
  return (
    <div {...stylex.props(s.form)}>
      <Link
        href={`/vendor/corporations/${encodeURIComponent(operator.id)}/edit`}
        {...stylex.props(s.link)}
      >
        所属法人の管理に戻る
      </Link>
      <h2 {...stylex.props(layout.panelHeading)}>{storeName}</h2>
      {mutation.errorMessage && <Alert tone="error">{mutation.errorMessage}</Alert>}
      {mutation.isPending && <Spinner label="変更を保存中…" showLabel />}
      {mutation.data && (
        <Alert tone="success" role="status">
          店舗設定を保存しました。
        </Alert>
      )}
      <Tabs
        aria-label="店舗編集"
        value={tab}
        activation="manual"
        keepMounted
        onValueChange={(next) => {
          if (next) {
            setTab(next);
            if (!mutation.isPending) mutation.reset();
          }
        }}
        items={[
          { value: "basic", label: "基本情報", content: operationPanel("hours") },
          { value: "settings", label: "店舗設定", content: editPanels.settings },
          { value: "location", label: "所在地", content: editPanels.location },
          { value: "corporation", label: "所属法人", content: editPanels.corporation },
          { value: "postings", label: "掲示・ウェブ掲載", content: operationPanel("postings") },
          {
            value: "licenses",
            label: "行政許可",
            content: (
              <QueryContent
                loading={licenses.isLoading}
                error={licenses.errorMessage}
                onRetry={licenses.refetch}
              >
                {licenses.data && (
                  <StoreLicenseForms
                    {...licenses.data}
                    pending={mutation.isPending || licenses.isFetching || Boolean(licenses.error)}
                    onSave={mutation.mutate}
                  />
                )}
              </QueryContent>
            ),
          },
          {
            value: "insurance",
            label: "保険薬局指定",
            content: (
              <QueryContent
                loading={designations.isLoading}
                error={designations.errorMessage}
                onRetry={designations.refetch}
              >
                {designations.data && (
                  <StoreDesignationForms
                    items={designations.data}
                    operator={operator}
                    predecessorStore={predecessorStore}
                    storeChoices={(stores.data?.items ?? []).map((item) => ({
                      value: item.id,
                      label: item.name,
                    }))}
                    predecessors={
                      predecessorStore === storeId
                        ? designations.data
                        : (otherDesignations.data ?? [])
                    }
                    predecessorLoading={
                      predecessorStore !== null &&
                      predecessorStore !== storeId &&
                      otherDesignations.isFetching
                    }
                    predecessorError={stores.errorMessage ?? otherDesignations.errorMessage}
                    onPredecessorStoreChange={setPredecessorStore}
                    onPredecessorRetry={() => {
                      if (stores.errorMessage) stores.refetch();
                      else otherDesignations.refetch();
                    }}
                    pending={
                      mutation.isPending || designations.isFetching || Boolean(designations.error)
                    }
                    onSave={mutation.mutate}
                  />
                )}
              </QueryContent>
            ),
          },
          {
            value: "users",
            label: "この店舗のユーザー",
            content: (
              <QueryContent
                loading={storeUsers.isLoading}
                error={storeUsers.errorMessage}
                onRetry={storeUsers.refetch}
              >
                <div {...stylex.props(s.form)}>
                  <CorporationUserRegistration
                    key={operator.id}
                    corporationId={operator.id}
                    corporationName={operator.name}
                    onUserCreated={(user) => {
                      setCreatedUsers((prev) =>
                        prev.some((item) => item.id === user.id) ? prev : [...prev, user],
                      );
                      storeUsers.refetch();
                    }}
                  />
                  {createdUsers.length > 0 && (
                    <Alert tone="info">
                      <div>
                        <p>登録したユーザーは店舗配属・権限の設定後に下の一覧へ表示されます。</p>
                        <ul>
                          {createdUsers.map((u) => (
                            <li key={u.id}>
                              <Link
                                href={`/vendor/corporations/${encodeURIComponent(operator.id)}/users/${encodeURIComponent(u.id)}?from=store&storeId=${encodeURIComponent(storeId)}&storeName=${encodeURIComponent(storeName)}`}
                              >
                                {u.family_name} {u.given_name} の詳細画面（店舗配属・権限設定）へ
                              </Link>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </Alert>
                  )}
                  <p>この店舗に所属・権限を持つユーザーから詳細画面へ遷移できます。</p>
                  {storeUsers.data && storeUsers.data.length === 0 && (
                    <p>この店舗に紐づくユーザーは登録されていません。</p>
                  )}
                  {storeUsers.data && storeUsers.data.length > 0 && (
                    <ul>
                      {storeUsers.data.map((u) => (
                        <li key={u.staff_id}>
                          <Link
                            href={`/vendor/corporations/${encodeURIComponent(operator.id)}/users/${encodeURIComponent(u.staff_id)}?from=store&storeId=${encodeURIComponent(storeId)}&storeName=${encodeURIComponent(storeName)}`}
                          >
                            {u.family_name} {u.given_name}
                            {u.login_id ? `（${u.login_id}）` : ""}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </QueryContent>
            ),
          },
          {
            value: "snapshot",
            label: "時点照会",
            content: (
              <StoreSnapshotView
                snapshot={snapshot.data}
                operatorName={
                  historicalOperator.data
                    ? formatCorporationOptionLabel(historicalOperator.data)
                    : null
                }
                operatorError={historicalOperator.errorMessage}
                onOperatorRetry={historicalOperator.refetch}
                pending={snapshot.isFetching}
                error={snapshot.errorMessage}
                day={today}
                onLookup={(query) => {
                  if (
                    query.as_of === snapshotQuery?.as_of &&
                    query.recorded_as_of === snapshotQuery?.recorded_as_of
                  ) {
                    snapshot.refetch();
                  } else setSnapshotQuery(query);
                }}
              />
            ),
          },
        ]}
      />
    </div>
  );
}

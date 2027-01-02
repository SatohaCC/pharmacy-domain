"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import {
  type AccessibleStore,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
} from "@/features/tenant-home/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PatientList } from "./PatientList";
import type { PatientListFilters } from "./PatientListFilterBar";
import { PatientRegisterForm } from "./PatientRegisterForm";
import { savePatientSelection } from "./patientSelection";
import { usePatientList, useRegisterPatient } from "./useMedicationHistory";

const PATIENTS_PATH = "/tenant/patients";
const DEFAULT_FILTERS: PatientListFilters = {
  patient_query: "",
  drug_query: "",
  history_text_query: "",
  today_only: false,
  unfinalized_only: false,
  sort: "recent_visit_desc",
};

function storeQuery(storeId: string) {
  return `?${new URLSearchParams({ storeId })}`;
}

function canWrite(store: AccessibleStore) {
  return store.access_mode === "full" && store.permissions.includes("medication_history_write");
}

/** URL の店舗指定と利用者の店舗権限を解決し、一覧または登録を表示する。 */
export function PatientDirectoryContainer({ mode }: { mode: "list" | "register" }) {
  const tenantConsole = useTenantConsoleContext();
  const auth = useScopeAuthGuard("tenant");
  const router = useRouter();
  const params = useSearchParams();
  const requested = params.getAll("storeId");
  const userId = auth.user?.id ?? "";
  const landing = useAppQuery({
    queryKey: ["tenant", "stores", "landing", userId],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled: auth.ready && Boolean(userId),
    retry: false,
  });

  if (!auth.ready || landing.isLoading) {
    return <Spinner size="lg" label="利用可能な店舗を確認中…" showLabel />;
  }
  if (landing.error || !landing.data) {
    return (
      <Alert tone="error" role="alert">
        {landing.errorMessage ?? "店舗情報を取得できませんでした。"}
      </Alert>
    );
  }

  const { recommended_route: recommendedRoute } = landing.data;
  const stores = landing.data.stores.filter(
    (candidate) =>
      candidate.permissions.includes("medication_history_read") ||
      (mode === "register" && canWrite(candidate)),
  );
  const recommended = stores.find(
    (candidate) => recommendedRoute === `/tenant/stores/${encodeURIComponent(candidate.id)}`,
  );
  if (
    (mode === "list" && requested.length === 0) ||
    (tenantConsole !== null &&
      (!tenantConsole.activeStoreId || requested[0] !== tenantConsole.activeStoreId))
  ) {
    return <Alert tone="info">トップページで店舗を選択してください。</Alert>;
  }
  const store =
    requested.length > 0
      ? stores.find((candidate) => requested.length === 1 && candidate.id === requested[0])
      : (recommended ?? stores[0]);

  return (
    <div>
      {mode === "register" && tenantConsole === null && (
        <Select
          label="店舗"
          placeholder="利用可能な店舗を選択"
          items={stores.map((candidate) => ({
            value: candidate.id,
            label: candidate.pharmacy_name ?? candidate.name,
          }))}
          value={store?.id ?? null}
          disabled={stores.length === 0}
          onValueChange={(value) => {
            if (!value || value === store?.id) return;
            const next = new URLSearchParams(params.toString());
            next.set("storeId", value);
            router.replace(`?${next.toString()}${window.location.hash}`, { scroll: false });
          }}
        />
      )}
      {!store ? (
        <Alert tone="error" role="alert">
          {requested.length > 0
            ? "指定された店舗の患者情報を利用する権限がありません。"
            : "患者情報を利用できる店舗がありません。"}
        </Alert>
      ) : mode === "register" ? (
        <StorePatientRegistration key={`${userId}:${store.id}`} store={store} />
      ) : (
        <StorePatientList key={userId} storeId={store.id} userId={userId} />
      )}
    </div>
  );
}

function StorePatientList({ storeId, userId }: { storeId: string; userId: string }) {
  const router = useRouter();
  const [draft, setDraft] = useState({ filters: DEFAULT_FILTERS, revision: 0 });
  const [applied, setApplied] = useState(draft);
  const [page, setPage] = useState(1);
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const awaitingFilters = draft !== applied;
  const query = usePatientList(
    { ...applied.filters, store_id: storeId, page },
    applied.revision,
    !awaitingFilters,
  );

  useEffect(() => {
    if (!awaitingFilters) return;
    const timer = window.setTimeout(() => setApplied(draft), 250);
    return () => window.clearTimeout(timer);
  }, [awaitingFilters, draft]);

  return (
    <>
      {selectionError && (
        <Alert tone="error" role="alert">
          {selectionError}
        </Alert>
      )}
      <PatientList
        filters={draft.filters}
        data={awaitingFilters || query.error ? undefined : (query.data ?? undefined)}
        isLoading={awaitingFilters || query.isLoading}
        errorMessage={awaitingFilters ? null : query.errorMessage}
        onFiltersChange={(filters) => {
          setPage(1);
          setDraft((current) => ({ filters, revision: current.revision + 1 }));
        }}
        onPageChange={setPage}
        onRegister={() => router.push(`${PATIENTS_PATH}/new${storeQuery(storeId)}`)}
        onSelectPatient={(item) => {
          try {
            savePatientSelection(userId, storeId, item.patient_id);
          } catch {
            setSelectionError(
              "患者の選択を引き継げませんでした。ブラウザーの設定を確認してください。",
            );
            return;
          }
          setSelectionError(null);
          router.push(
            `/tenant/patients/${encodeURIComponent(
              (item.patient as unknown as { public_ref?: string }).public_ref ?? "",
            )}${storeQuery(storeId)}`,
          );
        }}
      />
    </>
  );
}

function StorePatientRegistration({ store }: { store: AccessibleStore }) {
  const router = useRouter();
  const registration = useRegisterPatient(store.id);
  const listHref = `${PATIENTS_PATH}${storeQuery(store.id)}`;

  return (
    <PatientRegisterForm
      canRegister={canWrite(store)}
      isSubmitting={registration.isPending}
      errorMessage={registration.errorMessage}
      onSubmit={(input) =>
        registration.mutate(input, { onSuccess: () => router.replace(listHref) })
      }
      onBack={() => router.push(listHref)}
    />
  );
}

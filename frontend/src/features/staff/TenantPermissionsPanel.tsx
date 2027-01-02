"use client";

import * as stylex from "@stylexjs/stylex";
import { useEffect, useMemo, useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import {
  type AppointmentStoreOption,
  type DirectPermissionInput,
  fetchAccountsAccess,
  fetchPermissionAuditLogs,
  grantStoreAdmin,
  type JobTitle,
  type PermissionAuditLog,
  revokeStoreAdmin,
  setAccountJobTitle,
  syncAccountPermissions,
  type TenantAccountAccess,
  type TenantOperation,
} from "./api";
import { staffStyles as s } from "./StaffWorkspace.styles";

const STORE_OPERATION_LABELS: readonly { value: TenantOperation; label: string }[] = [
  { value: "medication_history_read", label: "薬歴閲覧" },
  { value: "medication_history_write", label: "薬歴記載" },
  { value: "medication_history_confirm", label: "薬歴確定（要保険薬剤師）" },
  { value: "store_settings_manage", label: "店舗設定変更" },
];

const PERMISSION_LABELS: Record<PermissionAuditLog["permission"], string> = {
  medication_history_read: "薬歴閲覧",
  medication_history_write: "薬歴記載",
  medication_history_confirm: "薬歴確定",
  store_settings_manage: "店舗設定変更",
  personal_settings_manage: "個人設定変更",
  corporation_admin: "法人管理者",
  corporation_viewer: "法人一般者（閲覧専用）",
  store_admin: "店舗管理者",
};

const TIER_LABELS: Record<TenantAccountAccess["admin_tier"], string> = {
  corporation_admin: "法人管理者",
  corporation_viewer: "法人一般者（閲覧専用）",
  store_admin: "店舗管理者",
  store_user: "店舗一般利用者",
};

function buildStoreOpsMap(account: TenantAccountAccess): Record<string, TenantOperation[]> {
  const map: Record<string, TenantOperation[]> = {};
  for (const perm of account.permissions) {
    if (perm.target_scope === "store" && perm.store_id) {
      map[perm.store_id] = [...(map[perm.store_id] ?? []), perm.operation];
    }
  }
  return map;
}

function AccountAccessRow({
  account,
  actorAccess,
  stores,
  storesReady,
  jobTitles,
  invalidateKeys,
}: {
  account: TenantAccountAccess;
  actorAccess: TenantAccountAccess;
  stores: readonly AppointmentStoreOption[];
  storesReady: boolean;
  jobTitles: readonly JobTitle[];
  invalidateKeys: readonly (readonly unknown[])[];
}) {
  const isCorpAdmin = actorAccess.is_corporation_admin;
  const editableStores = useMemo(
    () => (isCorpAdmin ? stores : actorAccess.managed_stores),
    [actorAccess.managed_stores, isCorpAdmin, stores],
  );

  const [selectedJobTitleId, setSelectedJobTitleId] = useState<string>(account.job_title_id ?? "");
  const [checkedStoreOps, setCheckedStoreOps] = useState<Record<string, TenantOperation[]>>(() =>
    buildStoreOpsMap(account),
  );
  const [personalSettings, setPersonalSettings] = useState<boolean>(() =>
    account.permissions.some((perm) => perm.operation === "personal_settings_manage"),
  );

  useEffect(() => {
    setSelectedJobTitleId(account.job_title_id ?? "");
    setCheckedStoreOps(buildStoreOpsMap(account));
    setPersonalSettings(
      account.permissions.some((perm) => perm.operation === "personal_settings_manage"),
    );
  }, [account]);

  const saveJobTitle = useAppMutation({
    mutationFn: () => setAccountJobTitle(account.user_id, selectedJobTitleId || null),
    invalidateKeys,
  });

  const toggleStoreAdmin = useAppMutation({
    mutationFn: ({ storeId, enable }: { storeId: string; enable: boolean }) =>
      enable
        ? grantStoreAdmin(account.user_id, storeId)
        : revokeStoreAdmin(account.user_id, storeId),
    invalidateKeys,
  });

  const savePermissions = useAppMutation({
    mutationFn: (scopeStoreId: string | null) => {
      if (!storesReady) {
        return Promise.reject(new Error("店舗一覧の読み込み完了後に保存してください。"));
      }
      const findPermDates = (storeId: string | null, operation: TenantOperation) => {
        const existing = account.permissions.find(
          (perm) => perm.operation === operation && (perm.store_id ?? null) === storeId,
        );
        if (!existing) return {};
        return {
          ...(existing.valid_from !== undefined ? { valid_from: existing.valid_from } : {}),
          ...(existing.valid_to !== undefined ? { valid_to: existing.valid_to } : {}),
        };
      };
      const permissions: DirectPermissionInput[] = [];
      for (const store of editableStores) {
        if (scopeStoreId && store.id !== scopeStoreId) continue;
        const canManageStoreSettings = isCorpAdmin && account.managed_store_ids.includes(store.id);
        for (const op of checkedStoreOps[store.id] ?? []) {
          if (op === "store_settings_manage" && !canManageStoreSettings) continue;
          permissions.push({
            operation: op,
            target_scope: "store",
            store_id: store.id,
            ...findPermDates(store.id, op),
          });
        }
      }
      if (isCorpAdmin && !scopeStoreId && personalSettings) {
        permissions.push({
          operation: "personal_settings_manage",
          target_scope: "self",
          ...findPermDates(null, "personal_settings_manage"),
        });
      }
      return syncAccountPermissions(account.user_id, {
        permissions,
        scope_store_id: scopeStoreId,
      });
    },
    invalidateKeys,
  });

  function loadJobTitleDefaults() {
    const jt = jobTitles.find((item) => item.id === selectedJobTitleId);
    if (!jt) return;
    const storeOps: TenantOperation[] = jt.default_operations.filter(
      (op) => op !== "personal_settings_manage",
    );
    const nextMap: Record<string, TenantOperation[]> = { ...checkedStoreOps };
    for (const store of editableStores) {
      const canManageStoreSettings = isCorpAdmin && account.managed_store_ids.includes(store.id);
      const existingSettings =
        canManageStoreSettings && (nextMap[store.id] ?? []).includes("store_settings_manage")
          ? (["store_settings_manage"] as TenantOperation[])
          : [];
      nextMap[store.id] = [...storeOps, ...existingSettings];
    }
    setCheckedStoreOps(nextMap);
    if (isCorpAdmin) {
      setPersonalSettings(jt.default_operations.includes("personal_settings_manage"));
    }
  }

  const displayName =
    account.family_name && account.given_name
      ? `${account.family_name} ${account.given_name}`
      : (account.login_id ?? account.user_id);

  const errorMessage =
    saveJobTitle.errorMessage ?? toggleStoreAdmin.errorMessage ?? savePermissions.errorMessage;

  return (
    <li>
      <details>
        <summary {...stylex.props(s.summary)}>
          {displayName}（{TIER_LABELS[account.admin_tier]}
          {account.job_title_name ? `・${account.job_title_name}` : ""}）
        </summary>
        <div {...stylex.props(s.form)}>
          {errorMessage && <Alert tone="error">{errorMessage}</Alert>}
          {savePermissions.data && (
            <Alert tone="success">操作権限を保存しました（監査記録に保存済み）。</Alert>
          )}

          {isCorpAdmin && jobTitles.length > 0 && (
            <fieldset {...stylex.props(s.fieldset)}>
              <legend>職種設定（変更しても保存済み権限は維持）</legend>
              <Select
                label="職種"
                items={[
                  { value: "", label: "未設定" },
                  ...jobTitles.map((jt) => ({ value: jt.id, label: jt.name })),
                ]}
                value={selectedJobTitleId}
                onValueChange={(val) => setSelectedJobTitleId(val ?? "")}
              />
              <div {...stylex.props(s.actions)}>
                <Button
                  type="button"
                  variant="outlined"
                  disabled={saveJobTitle.isPending || !account.active}
                  onClick={() => saveJobTitle.mutate()}
                >
                  職種を保存
                </Button>
                <Button
                  type="button"
                  variant="outlined"
                  disabled={!selectedJobTitleId}
                  onClick={loadJobTitleDefaults}
                >
                  職種既定値を初期選択に読込
                </Button>
              </div>
            </fieldset>
          )}

          {editableStores.map((store) => {
            const isTargetStoreAdmin = account.managed_store_ids.includes(store.id);
            const selectedOps = checkedStoreOps[store.id] ?? [];
            return (
              <fieldset key={store.id} {...stylex.props(s.fieldset)}>
                <legend>{store.name}</legend>
                {isCorpAdmin && (
                  <Checkbox
                    label="店舗管理者として指定"
                    checked={isTargetStoreAdmin}
                    disabled={!account.active || toggleStoreAdmin.isPending}
                    onCheckedChange={(checked) =>
                      toggleStoreAdmin.mutate({ storeId: store.id, enable: checked === true })
                    }
                  />
                )}
                <div {...stylex.props(s.checkboxRow)}>
                  {STORE_OPERATION_LABELS.filter(
                    (item) =>
                      item.value !== "store_settings_manage" || (isCorpAdmin && isTargetStoreAdmin),
                  ).map((item) => {
                    const existingPerm = account.permissions.find(
                      (perm) => perm.operation === item.value && perm.store_id === store.id,
                    );
                    const dateSuffix =
                      existingPerm && (existingPerm.valid_from || existingPerm.valid_to)
                        ? `（${existingPerm.valid_from ?? ""}〜${existingPerm.valid_to ?? ""}）`
                        : "";
                    return (
                      <Checkbox
                        key={item.value}
                        label={`${item.label}${dateSuffix}`}
                        checked={selectedOps.includes(item.value)}
                        disabled={!account.active}
                        onCheckedChange={(checked) =>
                          setCheckedStoreOps((prev) => {
                            const current = prev[store.id] ?? [];
                            const next = checked
                              ? current.includes(item.value)
                                ? current
                                : [...current, item.value]
                              : current.filter((op) => op !== item.value);
                            return { ...prev, [store.id]: next };
                          })
                        }
                      />
                    );
                  })}
                </div>
                {!isCorpAdmin && (
                  <div>
                    <Button
                      type="button"
                      disabled={!account.active || savePermissions.isPending}
                      onClick={() => savePermissions.mutate(store.id)}
                    >
                      {store.name}の権限を保存
                    </Button>
                  </div>
                )}
              </fieldset>
            );
          })}

          {isCorpAdmin && (
            <>
              <Checkbox
                label="個人設定変更（本人範囲）"
                checked={personalSettings}
                disabled={!account.active}
                onCheckedChange={(checked) => setPersonalSettings(checked === true)}
              />
              <div>
                <Button
                  type="button"
                  disabled={!account.active || !storesReady || savePermissions.isPending}
                  onClick={() => savePermissions.mutate(null)}
                >
                  確認して操作権限を保存
                </Button>
              </div>
            </>
          )}
        </div>
      </details>
    </li>
  );
}

export function TenantPermissionsPanel({
  tenantId,
  actorAccess,
  stores,
  storesReady = true,
  storesErrorMessage = null,
  jobTitles,
}: {
  tenantId: string;
  actorAccess: TenantAccountAccess;
  stores: readonly AppointmentStoreOption[];
  storesReady?: boolean;
  storesErrorMessage?: string | null;
  jobTitles: readonly JobTitle[];
}) {
  const invalidateKeys = [
    ["auth", "access", "accounts", tenantId],
    ["auth", "access", "audit-logs", tenantId],
    ["auth", "access", "me"],
    ["tenant", "stores", "landing"],
  ] as const;

  const accounts = useAppQuery({
    queryKey: ["auth", "access", "accounts", tenantId],
    queryFn: ({ signal }) => fetchAccountsAccess(signal),
    retry: false,
  });

  const auditLogs = useAppQuery({
    queryKey: ["auth", "access", "audit-logs", tenantId],
    queryFn: ({ signal }) => fetchPermissionAuditLogs(signal),
    retry: false,
  });

  return (
    <>
      <section aria-labelledby="permissions-heading">
        <h2 id="permissions-heading">操作権限・店舗管理者管理</h2>
        {storesErrorMessage && <Alert tone="error">{storesErrorMessage}</Alert>}
        {accounts.errorMessage && <Alert tone="error">{accounts.errorMessage}</Alert>}
        {accounts.isLoading && <p role="status">アカウント権限を読み込み中…</p>}
        {accounts.data && (
          <ul {...stylex.props(s.cardList)}>
            {accounts.data.map((account) => (
              <AccountAccessRow
                key={account.user_id}
                account={account}
                actorAccess={actorAccess}
                stores={stores}
                storesReady={storesReady}
                jobTitles={jobTitles}
                invalidateKeys={invalidateKeys}
              />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="audit-logs-heading">
        <h2 id="audit-logs-heading">権限変更監査記録</h2>
        {auditLogs.errorMessage && <Alert tone="error">{auditLogs.errorMessage}</Alert>}
        {auditLogs.isLoading && <p role="status">監査記録を読み込み中…</p>}
        {auditLogs.data && auditLogs.data.length === 0 && <p>権限変更の監査記録はありません。</p>}
        {auditLogs.data && auditLogs.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {auditLogs.data.map((log) => (
              <li key={log.id}>
                {new Date(log.occurred_at).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo" })} /{" "}
                {log.action === "grant" ? "付与" : "取消"} / {PERMISSION_LABELS[log.permission]}
                {log.store_id ? `（店舗: ${log.store_id}）` : ""} / 実行者: {log.actor_user_id} →
                対象: {log.target_user_id}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

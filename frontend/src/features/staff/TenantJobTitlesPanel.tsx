"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useEffect, useState } from "react";
import { fetchStores } from "@/features/stores/api";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  type AppointmentStoreOption,
  applyJobTitleDefaults,
  applyVendorJobTitleDefaults,
  createJobTitle,
  createVendorJobTitle,
  fetchVendorJobTitles,
  type JobTitle,
  type JobTitleDefaultOperation,
  updateJobTitle,
  updateVendorJobTitle,
} from "./api";
import { staffStyles as s } from "./StaffWorkspace.styles";

export const TEMPLATE_OPERATION_OPTIONS: readonly {
  value: JobTitleDefaultOperation;
  label: string;
}[] = [
  { value: "medication_history_read", label: "薬歴閲覧" },
  { value: "medication_history_write", label: "薬歴記載" },
  { value: "medication_history_confirm", label: "薬歴確定" },
  { value: "personal_settings_manage", label: "個人設定変更" },
];

function toggleOp(
  current: readonly JobTitleDefaultOperation[],
  op: JobTitleDefaultOperation,
  checked: boolean,
): JobTitleDefaultOperation[] {
  if (checked) {
    return current.includes(op) ? [...current] : [...current, op];
  }
  return current.filter((item) => item !== op);
}

function JobTitleRow({
  corporationId,
  jobTitle,
  stores,
  invalidateKeys,
}: {
  corporationId?: string;
  jobTitle: JobTitle;
  stores: readonly AppointmentStoreOption[];
  invalidateKeys: readonly (readonly unknown[])[];
}) {
  const [name, setName] = useState(jobTitle.name);
  const [ops, setOps] = useState<JobTitleDefaultOperation[]>(jobTitle.default_operations);
  const [selectedStoreIds, setSelectedStoreIds] = useState<string[]>([]);

  useEffect(() => {
    setName(jobTitle.name);
    setOps(jobTitle.default_operations);
  }, [jobTitle]);

  const update = useAppMutation({
    mutationFn: () =>
      corporationId
        ? updateVendorJobTitle(corporationId, jobTitle.id, {
            name: name.trim(),
            default_operations: ops,
          })
        : updateJobTitle(jobTitle.id, { name: name.trim(), default_operations: ops }),
    invalidateKeys,
  });
  const apply = useAppMutation({
    mutationFn: () =>
      corporationId
        ? applyVendorJobTitleDefaults(corporationId, jobTitle.id, {
            target_user_ids: [],
            store_ids: stores.length > 0 ? selectedStoreIds : [],
          })
        : applyJobTitleDefaults(jobTitle.id, {
            target_user_ids: [],
            store_ids: stores.length > 0 ? selectedStoreIds : [],
          }),
    invalidateKeys,
  });

  return (
    <li>
      <details>
        <summary {...stylex.props(s.summary)}>
          {jobTitle.name}（既定:{" "}
          {jobTitle.default_operations.length > 0
            ? jobTitle.default_operations
                .map(
                  (op) => TEMPLATE_OPERATION_OPTIONS.find((item) => item.value === op)?.label ?? op,
                )
                .join("・")
            : "なし"}
          ）
        </summary>
        <div {...stylex.props(s.form)}>
          {update.errorMessage && <Alert tone="error">{update.errorMessage}</Alert>}
          {update.data && (
            <Alert tone="success">
              職種「{update.data.name}」の既定権限を保存しました（既存アカウント権限は維持）。
            </Alert>
          )}
          {apply.errorMessage && <Alert tone="error">{apply.errorMessage}</Alert>}
          {apply.data && (
            <Alert tone="success">
              既存アカウント {apply.data.updated_user_ids.length} 件へ反映しました（付与{" "}
              {apply.data.granted_count} 件・取消 {apply.data.revoked_count} 件）。
            </Alert>
          )}
          <TextField
            label="職種名"
            style={formFieldWidths.name}
            value={name}
            onValueChange={setName}
            maxLength={60}
            required
          />
          <fieldset {...stylex.props(s.fieldset)}>
            <legend>既定操作権限</legend>
            <div {...stylex.props(s.checkboxRow)}>
              {TEMPLATE_OPERATION_OPTIONS.map((opt) => (
                <Checkbox
                  key={opt.value}
                  label={opt.label}
                  checked={ops.includes(opt.value)}
                  onCheckedChange={(checked) =>
                    setOps((prev) => toggleOp(prev, opt.value, checked === true))
                  }
                />
              ))}
            </div>
          </fieldset>
          <div {...stylex.props(s.actions)}>
            <Button
              type="button"
              disabled={update.isPending || apply.isPending}
              onClick={() => update.mutate()}
            >
              既定権限を保存
            </Button>
          </div>
          <fieldset {...stylex.props(s.fieldset)}>
            <legend>既存アカウントへの既定権限反映（別操作）</legend>
            <p {...stylex.props(s.note)}>
              {stores.length > 0
                ? "未選択の場合は既存の付与店舗と個人設定に対して既定権限を反映します。"
                : "登録済み店舗がないため、対象職種の既存アカウントに対して個人設定変更の既定権限を反映します。"}
            </p>
            {stores.length > 0 && (
              <div {...stylex.props(s.checkboxRow)}>
                {stores.map((store) => (
                  <Checkbox
                    key={store.id}
                    label={store.name}
                    checked={selectedStoreIds.includes(store.id)}
                    onCheckedChange={(checked) =>
                      setSelectedStoreIds((prev) =>
                        checked
                          ? prev.includes(store.id)
                            ? prev
                            : [...prev, store.id]
                          : prev.filter((id) => id !== store.id),
                      )
                    }
                  />
                ))}
              </div>
            )}
            <div>
              <Button
                type="button"
                variant="outlined"
                disabled={update.isPending || apply.isPending}
                onClick={() => apply.mutate()}
              >
                既存アカウントへ既定権限を反映
              </Button>
            </div>
          </fieldset>
        </div>
      </details>
    </li>
  );
}

export function TenantJobTitlesPanel({
  tenantId,
  corporationId,
  jobTitles,
  stores,
}: {
  tenantId: string;
  corporationId?: string;
  jobTitles: readonly JobTitle[];
  stores: readonly AppointmentStoreOption[];
}) {
  const [newName, setNewName] = useState("");
  const [newOps, setNewOps] = useState<JobTitleDefaultOperation[]>(["medication_history_read"]);

  const invalidateKeys = corporationId
    ? ([
        ["vendor", "job-titles", corporationId],
        ["vendor", "account-access", corporationId],
      ] as const)
    : ([
        ["auth", "access", "job-titles", tenantId],
        ["auth", "access", "accounts", tenantId],
        ["auth", "access", "audit-logs", tenantId],
        ["auth", "access", "me"],
      ] as const);

  const create = useAppMutation({
    mutationFn: () =>
      corporationId
        ? createVendorJobTitle(corporationId, {
            name: newName.trim(),
            default_operations: newOps,
          })
        : createJobTitle({
            name: newName.trim(),
            default_operations: newOps,
          }),
    invalidateKeys,
    onSuccess: () => {
      setNewName("");
      setNewOps(["medication_history_read"]);
    },
  });

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!newName.trim()) return;
    create.mutate();
  }

  return (
    <section aria-labelledby="job-titles-heading">
      <h2 id="job-titles-heading">職種・既定権限管理</h2>
      <p {...stylex.props(s.note)}>
        職種の既定権限を変更しても既存アカウントの保存済み権限は維持され、必要に応じて別操作で反映します。
      </p>
      <form aria-label="職種追加" onSubmit={handleCreate} {...stylex.props(s.form)}>
        {create.errorMessage && <Alert tone="error">{create.errorMessage}</Alert>}
        {create.data && <Alert tone="success">職種「{create.data.name}」を追加しました。</Alert>}
        <TextField
          name="job_title_name"
          label="新規職種名"
          style={formFieldWidths.name}
          value={newName}
          onValueChange={setNewName}
          maxLength={60}
          required
        />
        <fieldset {...stylex.props(s.fieldset)}>
          <legend>新規職種の既定権限</legend>
          <div {...stylex.props(s.checkboxRow)}>
            {TEMPLATE_OPERATION_OPTIONS.map((opt) => (
              <Checkbox
                key={opt.value}
                label={opt.label}
                checked={newOps.includes(opt.value)}
                onCheckedChange={(checked) =>
                  setNewOps((prev) => toggleOp(prev, opt.value, checked === true))
                }
              />
            ))}
          </div>
        </fieldset>
        <div>
          <Button type="submit" disabled={create.isPending}>
            職種を追加
          </Button>
        </div>
      </form>

      <ul {...stylex.props(s.cardList)}>
        {jobTitles.map((jt) => (
          <JobTitleRow
            key={jt.id}
            corporationId={corporationId}
            jobTitle={jt}
            stores={stores}
            invalidateKeys={invalidateKeys}
          />
        ))}
      </ul>
    </section>
  );
}

/** ベンダー管理コンソールの法人詳細向け職種・既定権限パネル。 */
export function VendorCorporationJobTitlesPanel({ corporationId }: { corporationId: string }) {
  const jobTitlesQuery = useAppQuery({
    queryKey: ["vendor", "job-titles", corporationId],
    queryFn: ({ signal }) => fetchVendorJobTitles(corporationId, signal),
    retry: false,
  });
  const storesQuery = useAppQuery({
    queryKey: ["vendor", "corporation-stores", corporationId],
    queryFn: ({ signal }) => fetchStores("", signal, corporationId),
    retry: false,
  });

  if (jobTitlesQuery.isLoading || storesQuery.isLoading) {
    return <Spinner label="職種情報を読み込み中…" showLabel />;
  }
  if (jobTitlesQuery.errorMessage) {
    return <Alert tone="error">{jobTitlesQuery.errorMessage}</Alert>;
  }

  return (
    <TenantJobTitlesPanel
      tenantId={corporationId}
      corporationId={corporationId}
      jobTitles={jobTitlesQuery.data ?? []}
      stores={(storesQuery.data?.items ?? []).map((st) => ({ id: st.id, name: st.name }))}
    />
  );
}

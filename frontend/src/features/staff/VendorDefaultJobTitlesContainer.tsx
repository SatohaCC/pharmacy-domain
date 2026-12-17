"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { VendorManagementShell } from "@/features/auth/VendorManagementShell";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import {
  createVendorDefaultJobTitle,
  deleteVendorDefaultJobTitle,
  fetchVendorDefaultJobTitles,
  type JobTitle,
  type JobTitleDefaultOperation,
  updateVendorDefaultJobTitle,
} from "./api";

const s = stylex.create({
  panel: { display: "flex", flexDirection: "column", gap: "1rem" },
  form: { display: "flex", flexDirection: "column", gap: "0.75rem" },
  checkboxGroup: { display: "flex", flexWrap: "wrap", gap: "0.75rem" },
  list: { display: "flex", flexDirection: "column", gap: "0.75rem" },
  card: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    gap: "1rem",
    padding: "0.75rem 1rem",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: "8px",
  },
  actions: { display: "flex", gap: "0.5rem" },
});

const DEFAULT_OPERATION_OPTIONS: ReadonlyArray<{
  value: JobTitleDefaultOperation;
  label: string;
}> = [
  { value: "medication_history_read", label: "薬歴閲覧" },
  { value: "medication_history_write", label: "薬歴記入" },
  { value: "medication_history_confirm", label: "薬歴確定" },
  { value: "personal_settings_manage", label: "個人設定管理" },
];

/** ベンダーが法人作成時のデフォルト職種・既定権限を管理する画面。 */
export function VendorDefaultJobTitlesContainer() {
  const router = useRouter();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });
  const currentUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const listQuery = useAppQuery({
    queryKey: ["vendor-default-job-titles"],
    queryFn: ({ signal }) => fetchVendorDefaultJobTitles(signal),
    enabled: currentUser?.affiliation_type === "vendor",
  });

  const [newName, setNewName] = useState("");
  const [newOps, setNewOps] = useState<JobTitleDefaultOperation[]>([]);
  const [editing, setEditing] = useState<JobTitle | null>(null);
  const [editName, setEditName] = useState("");
  const [editOps, setEditOps] = useState<JobTitleDefaultOperation[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const createMutation = useAppMutation({
    mutationFn: () =>
      createVendorDefaultJobTitle({ name: newName.trim(), default_operations: newOps }),
    onSuccess: async () => {
      setNewName("");
      setNewOps([]);
      setNotice("デフォルト職種を追加しました。");
      setErrorMessage(null);
      await listQuery.refetch();
    },
    onError: (err) => setErrorMessage(err.message),
  });

  const updateMutation = useAppMutation({
    mutationFn: (target: JobTitle) =>
      updateVendorDefaultJobTitle(target.id, {
        name: editName.trim(),
        default_operations: editOps,
      }),
    onSuccess: async () => {
      setEditing(null);
      setNotice("デフォルト職種を更新しました。");
      setErrorMessage(null);
      await listQuery.refetch();
    },
    onError: (err) => setErrorMessage(err.message),
  });

  const deleteMutation = useAppMutation({
    mutationFn: (id: string) => deleteVendorDefaultJobTitle(id),
    onSuccess: async () => {
      setNotice("デフォルト職種を削除しました。");
      setErrorMessage(null);
      await listQuery.refetch();
    },
    onError: (err) => setErrorMessage(err.message),
  });

  function toggleOp(
    list: JobTitleDefaultOperation[],
    op: JobTitleDefaultOperation,
    setter: (next: JobTitleDefaultOperation[]) => void,
  ) {
    setter(list.includes(op) ? list.filter((item) => item !== op) : [...list, op]);
  }

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!newName.trim()) return;
    createMutation.mutate(undefined);
  }

  function handleUpdate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing || !editName.trim()) return;
    updateMutation.mutate(editing);
  }

  const hasChildAuthError =
    isAuthenticationError(listQuery.error) ||
    isAuthenticationError(createMutation.error) ||
    isAuthenticationError(updateMutation.error) ||
    isAuthenticationError(deleteMutation.error);

  useEffect(() => {
    if (isManagedSession && !vendorConsole.isLoggingOut && hasChildAuthError) {
      vendorConsole.handleSessionExpired();
    }
  }, [hasChildAuthError, isManagedSession, vendorConsole]);

  if (isManagedSession && hasChildAuthError) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  if (!currentUser) {
    if (currentUserQuery.isLoading) return <Spinner />;
    return (
      <Alert tone="error">
        {currentUserQuery.errorMessage ?? "ユーザー情報の取得に失敗しました。"}
      </Alert>
    );
  }

  return (
    <VendorManagementShell
      currentUser={currentUser}
      activeSection="default-job-titles"
      title="デフォルト職種・既定権限"
      breadcrumbs={[{ label: "デフォルト職種・既定権限" }]}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      onLogout={vendorConsole?.onLogout ?? (() => logoutMutation.mutate(undefined))}
    >
      <div {...stylex.props(s.panel)}>
        <p>
          ここで登録した職種・既定権限は、新規法人を作成したタイミングで自動的にその法人へ反映されます。
          （1件も登録されていない場合はシステム標準のテンプレートが適用されます。）
        </p>
        {notice && <Alert tone="success">{notice}</Alert>}
        {errorMessage && <Alert tone="error">{errorMessage}</Alert>}

        <form onSubmit={handleCreate} {...stylex.props(s.form)}>
          <h3>デフォルト職種を追加</h3>
          <TextField
            label="職種名"
            value={newName}
            onValueChange={setNewName}
            style={formFieldWidths.name}
            required
          />
          <div {...stylex.props(s.checkboxGroup)}>
            {DEFAULT_OPERATION_OPTIONS.map((opt) => (
              <Checkbox
                key={opt.value}
                label={opt.label}
                checked={newOps.includes(opt.value)}
                onCheckedChange={() => toggleOp(newOps, opt.value, setNewOps)}
              />
            ))}
          </div>
          <div>
            <Button type="submit" disabled={createMutation.isPending}>
              デフォルト職種を追加
            </Button>
          </div>
        </form>

        {listQuery.isLoading ? (
          <Spinner />
        ) : listQuery.errorMessage ? (
          <Alert tone="error">{listQuery.errorMessage}</Alert>
        ) : (
          <div {...stylex.props(s.list)}>
            {(listQuery.data ?? []).length === 0 ? (
              <p>登録済みのデフォルト職種はありません。</p>
            ) : (
              (listQuery.data ?? []).map((item) => (
                <div key={item.id} {...stylex.props(s.card)}>
                  {editing?.id === item.id ? (
                    <form onSubmit={handleUpdate} {...stylex.props(s.form)}>
                      <TextField
                        label="職種名"
                        value={editName}
                        onValueChange={setEditName}
                        style={formFieldWidths.name}
                        required
                      />
                      <div {...stylex.props(s.checkboxGroup)}>
                        {DEFAULT_OPERATION_OPTIONS.map((opt) => (
                          <Checkbox
                            key={opt.value}
                            label={opt.label}
                            checked={editOps.includes(opt.value)}
                            onCheckedChange={() => toggleOp(editOps, opt.value, setEditOps)}
                          />
                        ))}
                      </div>
                      <div {...stylex.props(s.actions)}>
                        <Button type="submit" disabled={updateMutation.isPending}>
                          保存
                        </Button>
                        <Button type="button" variant="outlined" onClick={() => setEditing(null)}>
                          キャンセル
                        </Button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <div>
                        <strong>{item.name}</strong>
                        <p>
                          既定権限:{" "}
                          {item.default_operations.length === 0
                            ? "なし"
                            : item.default_operations
                                .map(
                                  (op) =>
                                    DEFAULT_OPERATION_OPTIONS.find((o) => o.value === op)?.label ??
                                    op,
                                )
                                .join(" / ")}
                        </p>
                      </div>
                      <div {...stylex.props(s.actions)}>
                        <Button
                          type="button"
                          variant="outlined"
                          size="sm"
                          onClick={() => {
                            setEditing(item);
                            setEditName(item.name);
                            setEditOps([...item.default_operations]);
                          }}
                        >
                          編集
                        </Button>
                        <Button
                          type="button"
                          variant="outlined"
                          size="sm"
                          disabled={deleteMutation.isPending}
                          onClick={() => deleteMutation.mutate(item.id)}
                        >
                          削除
                        </Button>
                      </div>
                    </>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </VendorManagementShell>
  );
}

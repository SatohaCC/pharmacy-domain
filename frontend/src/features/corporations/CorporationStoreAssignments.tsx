"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import {
  fetchVendorAssignments,
  fetchVendorStaff,
  registerVendorAssignment,
  type VendorAssignmentRequest,
} from "@/features/staff/api";
import { fetchStores } from "@/features/stores/api";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";

const categories = [
  { value: "regular", label: "通常" },
  { value: "support", label: "応援" },
  { value: "other", label: "その他" },
];

function field(form: FormData, name: string) {
  return String(form.get(name) ?? "").trim();
}

export function CorporationStoreAssignments({
  corporationId,
  userId,
}: {
  corporationId: string;
  userId: string;
}) {
  const [staffId, setStaffId] = useState("");
  const [asOf, setAsOf] = useState("");
  const scope = ["auth", userId, "vendor-staff", corporationId] as const;
  const assignmentKey = [...scope, "assignments"] as const;
  const staff = useAppQuery({
    queryKey: scope,
    queryFn: ({ signal }) => fetchVendorStaff(corporationId, signal),
  });
  const stores = useAppQuery({
    queryKey: [...scope, "stores"],
    queryFn: ({ signal }) => fetchStores("", signal, corporationId),
  });
  const assignments = useAppQuery({
    queryKey: [...assignmentKey, staffId, asOf],
    queryFn: ({ signal }) => fetchVendorAssignments(corporationId, staffId, asOf, signal),
    enabled: Boolean(staffId && asOf),
  });
  const save = useAppMutation({
    mutationFn: (body: VendorAssignmentRequest) =>
      registerVendorAssignment(corporationId, staffId, body),
    invalidateKeys: [assignmentKey],
    onSuccess: (assignment) => setAsOf(assignment.valid_from),
  });
  const staffOptions = (staff.data ?? []).map((person) => ({
    value: person.id,
    label: `${person.family_name} ${person.given_name}（${person.id}）`,
  }));
  const storeOptions = (stores.data?.items ?? []).map((item) => ({
    value: item.id,
    label: item.name,
  }));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.isPending || !staffOptions.some((item) => item.value === staffId)) return;
    const form = new FormData(event.currentTarget);
    const storeId = field(form, "store_id");
    const category = field(form, "category");
    if (!storeOptions.some((item) => item.value === storeId)) return;
    if (category !== "regular" && category !== "support" && category !== "other") return;
    save.mutate({
      kind: "assignment",
      store_id: storeId,
      category,
      role: field(form, "role"),
      valid_from: field(form, "valid_from"),
      valid_to: field(form, "valid_to") || null,
    });
  }

  return (
    <div {...stylex.props(s.editPanel)}>
      <h2>店舗配属</h2>
      {(staff.isLoading || stores.isLoading) && <p role="status">スタッフと店舗を読み込み中…</p>}
      {staff.errorMessage && <Alert tone="error">{staff.errorMessage}</Alert>}
      {stores.errorMessage && <Alert tone="error">{stores.errorMessage}</Alert>}
      {staff.data?.length === 0 && <p>この法人に登録済みのスタッフはいません。</p>}
      {stores.data?.items.length === 0 && <p>この法人に配属先の店舗がありません。</p>}
      {staffOptions.length > 0 && (
        <Select
          label="配属するスタッフ"
          items={staffOptions}
          value={staffId}
          disabled={save.isPending}
          onValueChange={(value) => {
            setStaffId(value ?? "");
            save.reset();
          }}
        />
      )}
      {staffId && storeOptions.length > 0 && (
        <form aria-label="店舗配属の登録" onSubmit={submit} {...stylex.props(s.formStack)}>
          {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
          {save.data && <Alert tone="success">店舗配属を登録しました。</Alert>}
          <Select name="store_id" label="配属先の店舗" items={storeOptions} required />
          <Select
            name="category"
            label="配属区分"
            items={categories}
            defaultValue="regular"
            required
          />
          <TextField
            name="role"
            label="店舗での担当役割"
            style={formFieldWidths.name}
            maxLength={100}
            required
          />
          <TextField
            name="valid_from"
            label="配属開始日"
            style={formFieldWidths.date}
            type="date"
            required
          />
          <TextField
            name="valid_to"
            label="配属終了日（任意）"
            style={formFieldWidths.date}
            type="date"
          />
          <div>
            <Button type="submit" disabled={save.isPending}>
              配属を登録
            </Button>
          </div>
        </form>
      )}
      {staffId && (
        <section aria-label="登録済みの店舗配属" {...stylex.props(s.formStack)}>
          <h3>登録済みの店舗配属</h3>
          <TextField
            label="配属の基準日"
            type="date"
            style={formFieldWidths.date}
            value={asOf}
            onValueChange={setAsOf}
          />
          {assignments.isLoading && <p role="status">配属を読み込み中…</p>}
          {assignments.errorMessage && <Alert tone="error">{assignments.errorMessage}</Alert>}
          {assignments.data?.length === 0 && <p>基準日に有効な店舗配属はありません。</p>}
          {!!assignments.data?.length && (
            <ul>
              {assignments.data.map((item) => (
                <li key={item.id}>
                  {storeOptions.find((store) => store.value === item.store_id)?.label ??
                    item.store_id}{" "}
                  {item.role}（
                  {categories.find((category) => category.value === item.category)?.label ??
                    item.category}
                  ） {item.valid_from} 〜 {item.valid_to ?? "終了日未定"}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}

"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  fetchAppointmentStores,
  registerAppointment,
  type Staff,
  type StaffAppointmentRequest,
} from "./api";
import { staffStyles as s } from "./StaffWorkspace.styles";

function field(form: FormData, name: string) {
  return String(form.get(name) ?? "").trim();
}

export function StaffAppointmentForm({
  staff,
  tenantId,
}: {
  staff: readonly Staff[];
  tenantId: string;
}) {
  const stores = useAppQuery({
    queryKey: ["auth", "appointment-stores", tenantId],
    queryFn: ({ signal }) => fetchAppointmentStores(signal),
    retry: false,
  });
  const [staffId, setStaffId] = useState("");
  const [storeId, setStoreId] = useState("");
  const [grantStoreAdmin, setGrantStoreAdmin] = useState(false);
  const save = useAppMutation({
    mutationFn: ({ personId, data }: { personId: string; data: StaffAppointmentRequest }) =>
      registerAppointment(personId, data),
    onSuccess: () => {
      setStaffId("");
      setStoreId("");
      setGrantStoreAdmin(false);
    },
  });
  const staffOptions = staff
    .filter((person) => person.active)
    .map((person) => ({ value: person.id, label: `${person.family_name} ${person.given_name}` }));
  const storeOptions = (stores.data ?? []).map((store) => ({ value: store.id, label: store.name }));
  const hasStaff = staffOptions.some((item) => item.value === staffId);
  const hasStore = storeOptions.some((item) => item.value === storeId);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.isPending || !hasStaff || !hasStore) return;
    const values = new FormData(event.currentTarget);
    save.mutate({
      personId: staffId,
      data: {
        store_id: storeId,
        valid_from: field(values, "valid_from"),
        valid_to: field(values, "valid_to") || null,
        tenure_from: field(values, "tenure_from"),
        tenure_to: field(values, "tenure_to") || null,
        weekly_hours: field(values, "weekly_hours"),
        ...(grantStoreAdmin ? { grant_store_admin: true } : {}),
      },
    });
  }

  return (
    <section aria-labelledby="staff-appointment-heading">
      <h2 id="staff-appointment-heading">管理薬剤師の就任登録</h2>
      {stores.errorMessage && <Alert tone="error">{stores.errorMessage}</Alert>}
      {stores.isLoading && <p role="status">店舗を読み込み中…</p>}
      {stores.data?.length === 0 && <p>就任先に選べる店舗がありません。</p>}
      {staffOptions.length === 0 && <p>就任登録に選べるスタッフがいません。</p>}
      {staffOptions.length > 0 && storeOptions.length > 0 && (
        <form aria-label="管理薬剤師の就任登録" onSubmit={submit} {...stylex.props(s.form)}>
          {save.errorMessage && <Alert tone="error">{save.errorMessage}</Alert>}
          {save.data && <Alert tone="success">管理薬剤師の就任を登録しました。</Alert>}
          {save.data?.requirement_warning_messages &&
            save.data.requirement_warning_messages.length > 0 && (
              <Alert tone="info">
                施設基準要件のアラート: {save.data.requirement_warning_messages.join(" / ")}
              </Alert>
            )}
          <Select
            label="就任するスタッフ"
            items={staffOptions}
            value={staffId}
            onValueChange={(value) => setStaffId(value ?? "")}
            required
          />
          <Select
            label="就任先の店舗"
            items={storeOptions}
            value={storeId}
            onValueChange={(value) => setStoreId(value ?? "")}
            required
          />
          <TextField
            name="valid_from"
            label="就任開始日"
            type="date"
            style={formFieldWidths.date}
            required
          />
          <TextField
            name="valid_to"
            label="就任終了日（任意）"
            type="date"
            style={formFieldWidths.date}
          />
          <TextField
            name="tenure_from"
            label="在籍開始日"
            type="date"
            style={formFieldWidths.date}
            required
          />
          <TextField
            name="tenure_to"
            label="在籍終了日（任意）"
            type="date"
            style={formFieldWidths.date}
          />
          <TextField
            name="weekly_hours"
            label="週勤務時間"
            type="text"
            style={formFieldWidths.date}
            required
          />
          <Checkbox
            label="対象店舗の店舗管理者権限も同時に付与する"
            checked={grantStoreAdmin}
            onCheckedChange={(checked) => setGrantStoreAdmin(checked === true)}
          />
          <div>
            <Button type="submit" disabled={save.isPending || !hasStaff || !hasStore}>
              {save.isPending ? "登録中…" : "就任を登録"}
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}

"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useMemo, useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  fetchStaffLeave,
  fetchStaffTenureBasis,
  fetchVendorStaffLeave,
  fetchVendorStaffTenureBasis,
  recordStaffReturn,
  recordVendorStaffReturn,
  registerStaffLeave,
  registerVendorStaffLeave,
  type StaffLeaveRecord,
  type TenureBasis,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

type LeaveCategory = StaffLeaveRecord["category"];

export interface StaffLeavePanelProps {
  /** 対象スタッフ ID。 */
  staffId: string;
  /** ベンダー操作時の法人 ID。 */
  corporationId?: string;
  /** 休業・復職を登録できるか（法人管理者・ベンダーのみ真）。 */
  canEdit: boolean;
  /** 店舗選択肢（任意）。 */
  stores?: ReadonlyArray<{ id: string; name: string }>;
}

const CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "maternity", label: "産前産後休業" },
  { value: "childcare", label: "育児休業" },
  { value: "caregiving", label: "介護休業" },
];

function tenureSummary(tenure: TenureBasis): string {
  return (
    `合算在籍期間: ${tenure.combined_days}日（休業前${tenure.pre_leave_days}日・` +
    `復職後${tenure.post_return_days}日、${tenure.carried_over ? "合算あり" : "合算なし"}）`
  );
}

function categoryLabel(category: LeaveCategory): string {
  switch (category) {
    case "maternity":
      return "産前産後休業";
    case "childcare":
      return "育児休業";
    case "caregiving":
      return "介護休業";
  }
}

const EMPTY_STORES: ReadonlyArray<{ id: string; name: string }> = [];

/** スタッフの休業・復職を登録し、在籍期間の合算根拠を表示するパネル。 */
export function StaffLeavePanel({
  staffId,
  corporationId,
  canEdit,
  stores = EMPTY_STORES,
}: StaffLeavePanelProps) {
  const isVendor = Boolean(corporationId);
  const [category, setCategory] = useState<LeaveCategory>("childcare");
  const [storeId, setStoreId] = useState("");
  const [startDate, setStartDate] = useState(() => formatBusinessDateInTokyo());
  const [endDate, setEndDate] = useState("");
  const [returnRecordId, setReturnRecordId] = useState<string | null>(null);
  const [returnDate, setReturnDate] = useState(() => formatBusinessDateInTokyo());
  const [returnStoreId, setReturnStoreId] = useState("");
  const [tenureStoreId, setTenureStoreId] = useState("");
  const [feedback, setFeedback] = useState<{ tone: "success" | "error"; text: string } | null>(
    null,
  );

  const storeOptions: readonly SelectOption[] = useMemo(
    () => stores.map((store) => ({ value: store.id, label: store.name })),
    [stores],
  );

  const queryKey = useMemo(
    () => ["staff", "leave", corporationId ?? "", staffId] as const,
    [corporationId, staffId],
  );

  const listQuery = useAppQuery({
    queryKey,
    queryFn: ({ signal }) => {
      if (isVendor && corporationId) {
        return fetchVendorStaffLeave(corporationId, staffId, signal);
      }
      return fetchStaffLeave(staffId, signal);
    },
    enabled: Boolean(staffId),
    retry: false,
  });

  const tenureMutation = useAppMutation({
    mutationFn: (targetStoreId: string) => {
      if (isVendor && corporationId) {
        return fetchVendorStaffTenureBasis(corporationId, staffId, targetStoreId);
      }
      return fetchStaffTenureBasis(staffId, targetStoreId);
    },
  });

  const registerMutation = useAppMutation({
    mutationFn: (body: {
      category: LeaveCategory;
      store_id: string;
      start_date: string;
      end_date: string | null;
    }) => {
      if (isVendor && corporationId) {
        return registerVendorStaffLeave(corporationId, staffId, body);
      }
      return registerStaffLeave(staffId, body);
    },
    invalidateKeys: [queryKey],
    onSuccess: () => {
      setEndDate("");
      setFeedback({
        tone: "success",
        text: "休業を登録しました。権限・セッションは変更していません。",
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "休業の登録に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const returnMutation = useAppMutation({
    mutationFn: (args: { recordId: string; return_date: string; return_store_id: string }) => {
      if (isVendor && corporationId) {
        return recordVendorStaffReturn(corporationId, staffId, args.recordId, {
          return_date: args.return_date,
          return_store_id: args.return_store_id,
        });
      }
      return recordStaffReturn(staffId, args.recordId, {
        return_date: args.return_date,
        return_store_id: args.return_store_id,
      });
    },
    invalidateKeys: [queryKey],
    onSuccess: () => {
      setReturnRecordId(null);
      setFeedback({
        tone: "success",
        text: "復職を記録しました。権限・セッションは自動で復活しません。",
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "復職の記録に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const handleRegister = (event: FormEvent) => {
    event.preventDefault();
    setFeedback(null);
    registerMutation.mutate({
      category,
      store_id: storeId,
      start_date: startDate,
      end_date: endDate.trim() ? endDate.trim() : null,
    });
  };

  const handleReturn = (event: FormEvent) => {
    event.preventDefault();
    if (!returnRecordId) return;
    setFeedback(null);
    returnMutation.mutate({
      recordId: returnRecordId,
      return_date: returnDate,
      return_store_id: returnStoreId,
    });
  };

  const records = listQuery.data ?? [];
  const ongoingCount = records.filter((r) => r.return_date === null).length;

  return (
    <div {...stylex.props(s.pane)}>
      <div {...stylex.props(s.paneHeader)}>
        <h3 {...stylex.props(s.paneHeading)}>休業・復職</h3>
        <div {...stylex.props(s.summaryActions)}>
          <Badge tone="neutral">休業・復職記録: {records.length}件</Badge>
          {ongoingCount > 0 && <Badge tone="neutral">休業中: {ongoingCount}件</Badge>}
        </div>
      </div>

      {feedback && <Alert tone={feedback.tone}>{feedback.text}</Alert>}

      {canEdit && (
        <form aria-label="休業を登録" onSubmit={handleRegister} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>休業を登録</h4>
          <div {...stylex.props(s.formRow)}>
            <Select
              label="休業区分"
              items={CATEGORY_OPTIONS}
              value={category}
              onValueChange={(val) => {
                if (val === "maternity" || val === "childcare" || val === "caregiving") {
                  setCategory(val);
                }
              }}
              style={formFieldWidths.compactSelect}
            />
            {storeOptions.length > 0 ? (
              <Select
                label="休業時の店舗"
                items={storeOptions}
                value={storeId}
                onValueChange={(val) => {
                  if (typeof val === "string") setStoreId(val);
                }}
                style={formFieldWidths.compactSelect}
              />
            ) : (
              <TextField
                label="休業時の店舗ID"
                value={storeId}
                onValueChange={setStoreId}
                style={formFieldWidths.referenceCode}
                required
              />
            )}
            <TextField
              label="休業開始日"
              type="date"
              value={startDate}
              onValueChange={setStartDate}
              style={formFieldWidths.date}
              required
            />
            <TextField
              label="休業終了日（任意）"
              type="date"
              value={endDate}
              onValueChange={setEndDate}
              style={formFieldWidths.date}
            />
          </div>
          <div>
            <Button type="submit" disabled={registerMutation.isPending || !storeId || !startDate}>
              {registerMutation.isPending ? "登録中…" : "休業を登録"}
            </Button>
          </div>
        </form>
      )}

      {listQuery.isLoading ? (
        <Spinner label="休業・復職記録を読み込んでいます。" />
      ) : listQuery.errorMessage ? (
        <Alert tone="error">休業・復職記録の取得に失敗しました。</Alert>
      ) : records.length === 0 ? (
        <div {...stylex.props(s.emptyState)}>登録済みの休業・復職記録はありません。</div>
      ) : (
        <table {...stylex.props(s.table)}>
          <thead>
            <tr>
              <th {...stylex.props(s.th)}>区分</th>
              <th {...stylex.props(s.th)}>休業店舗</th>
              <th {...stylex.props(s.th)}>休業期間</th>
              <th {...stylex.props(s.th)}>復職</th>
              {canEdit && <th {...stylex.props(s.th)}>操作</th>}
            </tr>
          </thead>
          <tbody>
            {records.map((record) => (
              <tr key={record.id}>
                <td {...stylex.props(s.td)}>{categoryLabel(record.category)}</td>
                <td {...stylex.props(s.td)}>{record.store_id}</td>
                <td {...stylex.props(s.td)}>
                  {record.start_date} ～ {record.end_date ?? "継続中"}
                </td>
                <td {...stylex.props(s.td)}>
                  {record.return_date
                    ? `${record.return_date}（${record.return_store_id}）`
                    : "未復職"}
                </td>
                {canEdit && (
                  <td {...stylex.props(s.td)}>
                    {record.return_date ? (
                      "—"
                    ) : (
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        onClick={() => {
                          setReturnRecordId(record.id);
                          setReturnStoreId(record.store_id);
                        }}
                      >
                        復職を記録
                      </Button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {canEdit && returnRecordId && (
        <form aria-label="復職を記録" onSubmit={handleReturn} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>復職を記録</h4>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="復職日"
              type="date"
              value={returnDate}
              onValueChange={setReturnDate}
              style={formFieldWidths.date}
              required
            />
            {storeOptions.length > 0 ? (
              <Select
                label="復職先の店舗"
                items={storeOptions}
                value={returnStoreId}
                onValueChange={(val) => {
                  if (typeof val === "string") setReturnStoreId(val);
                }}
                style={formFieldWidths.compactSelect}
              />
            ) : (
              <TextField
                label="復職先の店舗ID"
                value={returnStoreId}
                onValueChange={setReturnStoreId}
                style={formFieldWidths.referenceCode}
                required
              />
            )}
          </div>
          <div {...stylex.props(s.formRow)}>
            <Button
              type="submit"
              disabled={returnMutation.isPending || !returnStoreId || !returnDate}
            >
              {returnMutation.isPending ? "記録中…" : "復職を記録"}
            </Button>
            <Button type="button" variant="outlined" onClick={() => setReturnRecordId(null)}>
              キャンセル
            </Button>
          </div>
        </form>
      )}

      <div {...stylex.props(s.sectionCard)}>
        <h4 {...stylex.props(s.sectionHeading)}>店舗在籍期間の合算根拠</h4>
        <div {...stylex.props(s.formRow)}>
          {storeOptions.length > 0 ? (
            <Select
              label="対象店舗"
              items={storeOptions}
              value={tenureStoreId}
              onValueChange={(val) => {
                if (typeof val === "string") setTenureStoreId(val);
              }}
              style={formFieldWidths.compactSelect}
            />
          ) : (
            <TextField
              label="対象店舗ID"
              value={tenureStoreId}
              onValueChange={setTenureStoreId}
              style={formFieldWidths.referenceCode}
            />
          )}
          <Button
            type="button"
            variant="outlined"
            disabled={!tenureStoreId || tenureMutation.isPending}
            onClick={() => tenureMutation.mutate(tenureStoreId)}
          >
            {tenureMutation.isPending ? "取得中…" : "算定根拠を表示"}
          </Button>
        </div>
        {tenureMutation.errorMessage && <Alert tone="error">合算根拠の取得に失敗しました。</Alert>}
        {tenureMutation.data && (
          <div>
            <p>{tenureSummary(tenureMutation.data)}</p>
            <p>{tenureMutation.data.basis}</p>
          </div>
        )}
      </div>
    </div>
  );
}

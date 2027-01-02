"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import type { StoreMasters } from "@/features/tenant-home/store-settings-api";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import type { LabResultItem } from "../schemas";
import {
  useCorrectPatientLabResult,
  usePatientLabResults,
  useRegisterPatientLabResult,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

const INITIAL_LAB_ITEMS = [
  { name: "eGFR", unit: "mL/min/1.73m2" },
  { name: "Cr", unit: "mg/dL" },
  { name: "HbA1c", unit: "%" },
] as const;

/** 検査値 API の失敗をフォーム向け文言へ変換する（構造化エラーはサーバー文言を優先し、detail の無い422はエラーコードで判別する）。 */
function labResultErrorMessage(error: Error | null): string | null {
  if (!error) return null;
  if (error instanceof ApiError) {
    if (error.detail) return error.detail;
    if (error.errorCode === "FUTURE_DATE_NOT_ALLOWED") return "未来日の検査値は登録できません。";
    if (error.status === 422) return "入力内容を確認してください。";
  }
  return error.message;
}

/** 検査値（閲覧権限のある店舗横断・有効値のみ）。記載権限を持つ通常店舗では登録・追記型訂正も行う。 */
export function PatientLabResultsPanel({
  storeId,
  patientRef,
  userId,
  sessionRevision,
  canWrite,
  isReadOnly,
  labItems,
  enabled,
}: {
  storeId: string;
  patientRef: string;
  userId: string;
  sessionRevision: string;
  canWrite: boolean;
  isReadOnly: boolean;
  labItems: StoreMasters["lab_items"];
  enabled: boolean;
}) {
  const [page, setPage] = useState(1);
  const query = usePatientLabResults(storeId, patientRef, page, enabled, userId, sessionRevision);
  const register = useRegisterPatientLabResult();
  const correct = useCorrectPatientLabResult();
  const writable = canWrite && !isReadOnly;

  const [itemName, setItemName] = useState("");
  const [labItemName, setLabItemName] = useState<string | null>(null);
  const [measuredValue, setMeasuredValue] = useState("");
  const [unit, setUnit] = useState("");
  const [measuredOn, setMeasuredOn] = useState("");
  const [source, setSource] = useState("");

  const [correcting, setCorrecting] = useState<LabResultItem | null>(null);
  const [correctionItemName, setCorrectionItemName] = useState("");
  const [correctionLabItemName, setCorrectionLabItemName] = useState<string | null>(null);
  const [correctionMeasuredValue, setCorrectionMeasuredValue] = useState("");
  const [correctionUnit, setCorrectionUnit] = useState("");
  const [correctionMeasuredOn, setCorrectionMeasuredOn] = useState("");
  const [correctionSource, setCorrectionSource] = useState("");
  const [correctionReason, setCorrectionReason] = useState("");

  const masterNames = new Set(labItems.map((item) => item.name));
  const initialChoices = INITIAL_LAB_ITEMS.filter((item) => !masterNames.has(item.name));

  function resetRegistrationForm() {
    setItemName("");
    setLabItemName(null);
    setMeasuredValue("");
    setUnit("");
    setMeasuredOn("");
    setSource("");
  }

  function submitRegistration() {
    register.mutate(
      {
        storeId,
        patientRef,
        input: {
          item_name: itemName,
          lab_item_name: labItemName,
          measured_value: measuredValue,
          unit,
          measured_on: measuredOn,
          source,
        },
      },
      {
        onSuccess: () => {
          resetRegistrationForm();
          setPage(1);
        },
      },
    );
  }

  function openCorrection(item: LabResultItem) {
    correct.reset();
    setCorrecting(item);
    setCorrectionItemName(item.item_name);
    setCorrectionLabItemName(item.lab_item_name);
    setCorrectionMeasuredValue(item.measured_value);
    setCorrectionUnit(item.unit);
    setCorrectionMeasuredOn(item.measured_on);
    setCorrectionSource(item.source);
    setCorrectionReason("");
  }

  function closeCorrection() {
    // 送信中はダイアログを閉じない（送信後の編集が成功時のクローズで黙って破棄されるため）。
    if (correct.isPending) return;
    setCorrecting(null);
    correct.reset();
  }

  function submitCorrection() {
    if (!correcting) return;
    correct.mutate(
      {
        storeId,
        patientRef,
        seriesId: correcting.series_id,
        input: {
          expected_revision: correcting.revision,
          item_name: correctionItemName,
          lab_item_name: correctionLabItemName,
          measured_value: correctionMeasuredValue,
          unit: correctionUnit,
          measured_on: correctionMeasuredOn,
          source: correctionSource,
          reason: correctionReason,
        },
      },
      {
        onSuccess: () => setCorrecting(null),
      },
    );
  }

  if (query.isLoading || (enabled && query.data === undefined)) {
    return <Spinner size="md" label="検査値を読み込み中…" showLabel />;
  }
  if (query.error || !query.data) {
    return (
      <>
        <Alert tone="error" role="alert" action={<Button onClick={query.refetch}>再試行</Button>}>
          {query.errorMessage ?? "検査値を取得できませんでした。"}
        </Alert>
        {page > 1 && (
          <div {...stylex.props(styles.actions)}>
            <Button variant="text" onClick={() => setPage((current) => Math.max(1, current - 1))}>
              前のページへ
            </Button>
          </div>
        )}
      </>
    );
  }
  const data = query.data;

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>検査値</h2>
      {writable && (
        <div {...stylex.props(styles.form)}>
          <div {...stylex.props(styles.actions)}>
            {initialChoices.map((item) => (
              <Button
                key={item.name}
                variant="text"
                disabled={register.isPending}
                onClick={() => {
                  setItemName(item.name);
                  setUnit(item.unit);
                  setLabItemName(null);
                }}
              >
                {item.name}
              </Button>
            ))}
            {labItems.map((item) => (
              <Button
                key={`master-${item.name}`}
                variant="text"
                disabled={register.isPending}
                onClick={() => {
                  setItemName(item.name);
                  setUnit(item.unit);
                  setLabItemName(item.name);
                }}
              >
                {item.name}
              </Button>
            ))}
          </div>
          <TextField
            label="検査項目"
            value={itemName}
            disabled={register.isPending}
            onValueChange={(value) => {
              setItemName(value);
              setLabItemName(null);
            }}
          />
          <TextField
            label="測定値"
            value={measuredValue}
            disabled={register.isPending}
            onValueChange={setMeasuredValue}
          />
          <TextField
            label="単位"
            value={unit}
            disabled={register.isPending}
            onValueChange={setUnit}
          />
          <TextField
            label="検査日"
            type="date"
            value={measuredOn}
            disabled={register.isPending}
            onValueChange={setMeasuredOn}
          />
          <TextField
            label="出典"
            value={source}
            disabled={register.isPending}
            onValueChange={setSource}
          />
          {register.error && (
            <Alert tone="error" role="alert">
              {labResultErrorMessage(register.error)}
            </Alert>
          )}
          <div {...stylex.props(styles.actions)}>
            <Button disabled={register.isPending} onClick={submitRegistration}>
              検査値を登録
            </Button>
          </div>
        </div>
      )}
      {data.total_count === 0 ? (
        <p {...stylex.props(styles.mutedText)}>検査値は登録されていません。</p>
      ) : (
        <>
          <p {...stylex.props(styles.mutedText)}>
            全{data.total_count}件中 {data.items.length}件を表示しています。
          </p>
          <div {...stylex.props(styles.matrixScroller)}>
            <table {...stylex.props(styles.dataTable)} aria-label="検査値">
              <thead>
                <tr>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    検査日
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    検査項目
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    測定値
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    単位
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    出典
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    記録元店舗名
                  </th>
                  {writable && (
                    <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                      操作
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={`${item.series_id}:${item.id}`}>
                    <td {...stylex.props(styles.dataTableCell)}>{item.measured_on}</td>
                    <td {...stylex.props(styles.dataTableCell)}>
                      <span {...stylex.props(styles.plainText)}>{item.item_name}</span>
                    </td>
                    <td {...stylex.props(styles.dataTableCell)}>{item.measured_value}</td>
                    <td {...stylex.props(styles.dataTableCell)}>{item.unit}</td>
                    <td {...stylex.props(styles.dataTableCell)}>{item.source}</td>
                    <td {...stylex.props(styles.dataTableCell)}>{item.store_name}</td>
                    {writable && (
                      <td {...stylex.props(styles.dataTableCell)}>
                        {item.store_id === storeId && (
                          <Button variant="text" onClick={() => openCorrection(item)}>
                            訂正
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {page > 1 && (
        <div {...stylex.props(styles.actions)}>
          <Button variant="text" onClick={() => setPage((current) => Math.max(1, current - 1))}>
            前のページへ
          </Button>
        </div>
      )}
      {data.has_next && (
        <div {...stylex.props(styles.actions)}>
          <Button variant="text" onClick={() => setPage((current) => current + 1)}>
            次のページへ
          </Button>
        </div>
      )}
      <Dialog
        title="検査値を訂正"
        open={correcting !== null}
        onOpenChange={(open) => {
          if (!open) closeCorrection();
        }}
        closeLabel="ダイアログを閉じる"
        actions={
          <>
            <DialogCloseButton variant="text" disabled={correct.isPending}>
              キャンセル
            </DialogCloseButton>
            <Button disabled={correct.isPending} onClick={submitCorrection}>
              訂正を保存
            </Button>
          </>
        }
      >
        <div {...stylex.props(styles.dialogBody)}>
          <TextField
            label="検査項目"
            value={correctionItemName}
            disabled={correct.isPending}
            onValueChange={setCorrectionItemName}
          />
          <TextField
            label="店舗マスタ紐付け"
            description="店舗マスタの検査項目名で紐付け、空欄で紐付けを解除します（マスタから削除された項目も据置いて訂正できます）。"
            value={correctionLabItemName ?? ""}
            disabled={correct.isPending}
            onValueChange={(value) => setCorrectionLabItemName(value.trim() === "" ? null : value)}
          />
          <TextField
            label="測定値"
            value={correctionMeasuredValue}
            disabled={correct.isPending}
            onValueChange={setCorrectionMeasuredValue}
          />
          <TextField
            label="単位"
            value={correctionUnit}
            disabled={correct.isPending}
            onValueChange={setCorrectionUnit}
          />
          <TextField
            label="検査日"
            type="date"
            value={correctionMeasuredOn}
            disabled={correct.isPending}
            onValueChange={setCorrectionMeasuredOn}
          />
          <TextField
            label="出典"
            value={correctionSource}
            disabled={correct.isPending}
            onValueChange={setCorrectionSource}
          />
          <TextField
            label="訂正理由"
            value={correctionReason}
            disabled={correct.isPending}
            onValueChange={setCorrectionReason}
          />
          {correct.error && (
            <Alert tone="error" role="alert">
              {labResultErrorMessage(correct.error)}
            </Alert>
          )}
        </div>
      </Dialog>
    </>
  );
}

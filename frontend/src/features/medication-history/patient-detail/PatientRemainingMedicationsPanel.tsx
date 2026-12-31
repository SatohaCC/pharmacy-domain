"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import {
  usePatientRemainingMedications,
  useRegisterPatientRemainingMedication,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";
import { formatJstDate } from "./PatientHistoryPanel";

/** 残薬確認 API の失敗をフォーム向け文言へ変換する（構造化エラーはサーバー文言を優先する）。 */
function remainingMedicationErrorMessage(error: Error | null): string | null {
  if (!error) return null;
  if (error instanceof ApiError) {
    if (error.detail) return error.detail;
    if (error.errorCode === "FUTURE_DATETIME_NOT_ALLOWED")
      return "未来日時の受付には残薬確認を登録できません。";
    if (error.status === 409) return "同一受付への残薬確認は登録済みです。";
    if (error.status === 422) return "入力内容を確認してください。";
  }
  return error.message;
}

/** 空白のみの任意入力を未入力として扱う。 */
function nonBlank(value: string): string | null {
  return value.trim() === "" ? null : value;
}

/** 残薬確認（閲覧権限のある店舗横断）。記載権限を持つ通常店舗では表示中受付へ登録も行う。 */
export function PatientRemainingMedicationsPanel({
  storeId,
  patientRef,
  userId,
  sessionRevision,
  canWrite,
  isReadOnly,
  selectedReceptionRef,
  selectedReceptionStoreId,
  enabled,
}: {
  storeId: string;
  patientRef: string;
  userId: string;
  sessionRevision: string;
  canWrite: boolean;
  isReadOnly: boolean;
  selectedReceptionRef: string | null;
  selectedReceptionStoreId: string | null;
  enabled: boolean;
}) {
  const [page, setPage] = useState(1);
  const query = usePatientRemainingMedications(
    storeId,
    patientRef,
    page,
    enabled,
    userId,
    sessionRevision,
  );
  const register = useRegisterPatientRemainingMedication();
  const canRegister =
    canWrite &&
    !isReadOnly &&
    selectedReceptionRef !== null &&
    selectedReceptionStoreId === storeId;

  const [confirmed, setConfirmed] = useState("true");
  const [hasRemaining, setHasRemaining] = useState("true");
  const [remainingQuantity, setRemainingQuantity] = useState("");
  const [reason, setReason] = useState("");
  const [nextConfirmationPlan, setNextConfirmationPlan] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  // 画面上の必須項目（サーバーの組み合わせ不変条件と同条件）。
  const needsRemainingQuantity = confirmed === "true" && hasRemaining === "true";
  const needsReason = confirmed !== "true" || needsRemainingQuantity;
  const needsNextConfirmationPlan = confirmed !== "true";

  // 登録フォームは表示中受付にひも付く。受付が切り替わったら下書きを破棄する。
  const [draftReceptionRef, setDraftReceptionRef] = useState(selectedReceptionRef);
  if (draftReceptionRef !== selectedReceptionRef) {
    setDraftReceptionRef(selectedReceptionRef);
    resetRegistrationForm();
  }

  function resetRegistrationForm() {
    setConfirmed("true");
    setHasRemaining("true");
    setRemainingQuantity("");
    setReason("");
    setNextConfirmationPlan("");
    setFormError(null);
  }

  function submitRegistration() {
    // 表示中受付と下書きの受付が一致する場合のみ送信する（受付切替時の誤保存を防ぐ）。
    if (!selectedReceptionRef || draftReceptionRef !== selectedReceptionRef) return;
    const isConfirmed = confirmed === "true";
    const hasRemainingValue = isConfirmed ? hasRemaining === "true" : null;
    // 必須項目が空のまま送信してサーバー拒否（422）に頼らないよう、送信前に止める。
    const missingLabels: string[] = [];
    if (needsRemainingQuantity && remainingQuantity.trim() === "") missingLabels.push("残薬数");
    if (needsReason && reason.trim() === "") missingLabels.push("理由");
    if (needsNextConfirmationPlan && nextConfirmationPlan.trim() === "")
      missingLabels.push("次回確認計画");
    if (missingLabels.length > 0) {
      setFormError(`${missingLabels.join("・")}を入力してください。`);
      return;
    }
    setFormError(null);
    register.mutate(
      {
        storeId,
        patientRef,
        input: {
          reception_ref: selectedReceptionRef,
          confirmed: isConfirmed,
          has_remaining: hasRemainingValue,
          remaining_quantity: isConfirmed && hasRemainingValue ? remainingQuantity : null,
          reason: nonBlank(reason),
          next_confirmation_plan: nonBlank(nextConfirmationPlan),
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

  if (query.isLoading || (enabled && query.data === undefined)) {
    return <Spinner size="md" label="残薬確認を読み込み中…" showLabel />;
  }
  if (query.error || !query.data) {
    return (
      <>
        <Alert tone="error" role="alert" action={<Button onClick={query.refetch}>再試行</Button>}>
          {query.errorMessage ?? "残薬確認を取得できませんでした。"}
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
      <h2 {...stylex.props(styles.panelTitle)}>残薬確認</h2>
      {canRegister && (
        <div {...stylex.props(styles.form)}>
          <Select
            label="確認有無"
            items={[
              { value: "true", label: "確認済み" },
              { value: "false", label: "未確認" },
            ]}
            value={confirmed}
            disabled={register.isPending}
            onValueChange={(value) => {
              setConfirmed(value ?? "true");
              setFormError(null);
            }}
          />
          {confirmed === "true" && (
            <>
              <Select
                label="残薬有無"
                items={[
                  { value: "true", label: "残薬あり" },
                  { value: "false", label: "残薬なし" },
                ]}
                value={hasRemaining}
                disabled={register.isPending}
                onValueChange={(value) => {
                  setHasRemaining(value ?? "true");
                  setFormError(null);
                }}
              />
              {hasRemaining === "true" && (
                <TextField
                  label="残薬数"
                  value={remainingQuantity}
                  disabled={register.isPending}
                  required
                  onValueChange={(value) => {
                    setRemainingQuantity(value);
                    setFormError(null);
                  }}
                />
              )}
            </>
          )}
          <Textarea
            label="理由"
            value={reason}
            disabled={register.isPending}
            required={needsReason}
            onValueChange={(value) => {
              setReason(value);
              setFormError(null);
            }}
          />
          <Textarea
            label="次回確認計画"
            value={nextConfirmationPlan}
            disabled={register.isPending}
            required={needsNextConfirmationPlan}
            onValueChange={(value) => {
              setNextConfirmationPlan(value);
              setFormError(null);
            }}
          />
          {formError && (
            <Alert tone="error" role="alert">
              {formError}
            </Alert>
          )}
          {register.error && (
            <Alert tone="error" role="alert">
              {remainingMedicationErrorMessage(register.error)}
            </Alert>
          )}
          <div {...stylex.props(styles.actions)}>
            <Button disabled={register.isPending} onClick={submitRegistration}>
              残薬確認を登録
            </Button>
          </div>
        </div>
      )}
      {data.total_count === 0 ? (
        <p {...stylex.props(styles.mutedText)}>残薬確認は登録されていません。</p>
      ) : (
        <>
          <p {...stylex.props(styles.mutedText)}>
            全{data.total_count}件中 {data.items.length}件を表示しています。
          </p>
          <div {...stylex.props(styles.matrixScroller)}>
            <table {...stylex.props(styles.matrixTable)} aria-label="残薬確認履歴">
              <thead>
                <tr>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    受付日
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    確認有無
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    残薬有無
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    残薬数
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    理由
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    次回確認計画
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    記録元店舗名
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id}>
                    <td {...stylex.props(styles.matrixCell)}>{formatJstDate(item.reception_at)}</td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {item.confirmed ? "確認済み" : "未確認"}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {item.has_remaining === null
                        ? "-"
                        : item.has_remaining
                          ? "残薬あり"
                          : "残薬なし"}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>{item.remaining_quantity ?? "-"}</td>
                    <td {...stylex.props(styles.matrixCell)}>
                      <span {...stylex.props(styles.plainText)}>{item.reason ?? "-"}</span>
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      <span {...stylex.props(styles.plainText)}>
                        {item.next_confirmation_plan ?? "-"}
                      </span>
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>{item.store_name}</td>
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
    </>
  );
}

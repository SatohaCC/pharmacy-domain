"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import type { AuditCheckStatus, PrescriptionAuditItem } from "../schemas";
import {
  usePatientPrescriptionAudits,
  useRecordPatientPrescriptionInquiry,
  useRegisterPatientPrescriptionAudit,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";
import { datetimeLocalToJstIso, formatJstDate } from "./PatientHistoryPanel";

const STATUS_ITEMS: { value: AuditCheckStatus; label: string }[] = [
  { value: "no_issue", label: "問題なし" },
  { value: "needs_caution", label: "要注意（確認済）" },
  { value: "concern", label: "疑義あり" },
];

const STATUS_LABELS: Record<AuditCheckStatus, string> = {
  no_issue: "問題なし",
  needs_caution: "要注意（確認済）",
  concern: "疑義あり",
};

/** 処方監査 API の失敗をフォーム向け文言へ変換する（構造化エラーはサーバー文言を優先する）。 */
function prescriptionAuditErrorMessage(error: Error | null): string | null {
  if (!error) return null;
  if (error instanceof ApiError) {
    if (error.detail) return error.detail;
    if (error.errorCode === "FUTURE_DATETIME_NOT_ALLOWED")
      return "未来日時の記録は登録できません。";
    if (error.status === 409) return "同一受付への処方監査は登録済みです。";
    if (error.status === 422) return "入力内容を確認してください。";
  }
  return error.message;
}

/** 処方監査（閲覧権限のある店舗横断）。記載権限を持つ通常店舗では登録・疑義照会連動も行う。 */
export function PatientPrescriptionAuditsPanel({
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
  // 表示件数は十進文字列のまま保持する（Number化による丸め・指数表記化を防ぐ）。
  const [pageSize, setPageSize] = useState("50");
  const [pageSizeInput, setPageSizeInput] = useState("50");
  const [pageSizeError, setPageSizeError] = useState<string | null>(null);
  const [registrationNotice, setRegistrationNotice] = useState<string | null>(null);
  const query = usePatientPrescriptionAudits(
    storeId,
    patientRef,
    page,
    pageSize,
    enabled,
    userId,
    sessionRevision,
  );
  const register = useRegisterPatientPrescriptionAudit();
  const recordInquiry = useRecordPatientPrescriptionInquiry();
  const writable = canWrite && !isReadOnly;
  const canRegister =
    writable && selectedReceptionRef !== null && selectedReceptionStoreId === storeId;

  const [auditedAt, setAuditedAt] = useState("");
  const [interactionStatus, setInteractionStatus] = useState<AuditCheckStatus>("no_issue");
  const [duplicationStatus, setDuplicationStatus] = useState<AuditCheckStatus>("no_issue");
  const [contraindicationStatus, setContraindicationStatus] =
    useState<AuditCheckStatus>("no_issue");
  const [confirmationSummary, setConfirmationSummary] = useState("");
  const [simultaneousInquiredAt, setSimultaneousInquiredAt] = useState("");
  const [simultaneousInquiryContent, setSimultaneousInquiryContent] = useState("");
  const [simultaneousResponseContent, setSimultaneousResponseContent] = useState("");
  const [simultaneousPrescriptionChanged, setSimultaneousPrescriptionChanged] = useState(false);

  const [inquiryTarget, setInquiryTarget] = useState<PrescriptionAuditItem | null>(null);
  const [inquiredAt, setInquiredAt] = useState("");
  const [inquiryContent, setInquiryContent] = useState("");
  const [responseContent, setResponseContent] = useState("");
  const [prescriptionChanged, setPrescriptionChanged] = useState(false);

  // 登録フォームは表示中受付にひも付く。受付が切り替わったら下書きを破棄する。
  const [draftReceptionRef, setDraftReceptionRef] = useState(selectedReceptionRef);
  if (draftReceptionRef !== selectedReceptionRef) {
    setDraftReceptionRef(selectedReceptionRef);
    resetRegistrationForm();
  }

  function resetRegistrationForm() {
    setRegistrationNotice(null);
    setAuditedAt("");
    setInteractionStatus("no_issue");
    setDuplicationStatus("no_issue");
    setContraindicationStatus("no_issue");
    setConfirmationSummary("");
    setSimultaneousInquiredAt("");
    setSimultaneousInquiryContent("");
    setSimultaneousResponseContent("");
    setSimultaneousPrescriptionChanged(false);
  }

  function submitRegistration() {
    // 表示中受付と下書きの受付が一致する場合のみ送信する（受付切替時の誤保存を防ぐ）。
    if (!selectedReceptionRef || draftReceptionRef !== selectedReceptionRef) return;
    const hasSimultaneousInput =
      simultaneousInquiredAt !== "" ||
      simultaneousInquiryContent.trim() !== "" ||
      simultaneousResponseContent.trim() !== "" ||
      simultaneousPrescriptionChanged;
    if (
      hasSimultaneousInput &&
      (simultaneousInquiredAt === "" || simultaneousInquiryContent.trim() === "")
    ) {
      setRegistrationNotice(
        "同時照会を記録する場合は、同時照会日時と同時照会内容の両方を入力してください。",
      );
      return;
    }
    const inquiry = hasSimultaneousInput
      ? {
          inquired_at: datetimeLocalToJstIso(simultaneousInquiredAt),
          inquiry_content: simultaneousInquiryContent,
          response_content:
            simultaneousResponseContent.trim() !== "" ? simultaneousResponseContent : null,
          prescription_changed: simultaneousPrescriptionChanged,
        }
      : undefined;
    register.mutate(
      {
        storeId,
        patientRef,
        input: {
          reception_ref: selectedReceptionRef,
          audited_at: datetimeLocalToJstIso(auditedAt),
          interaction_status: interactionStatus,
          duplication_status: duplicationStatus,
          contraindication_status: contraindicationStatus,
          confirmation_summary: confirmationSummary,
          ...(inquiry ? { inquiry } : {}),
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

  function openInquiry(item: PrescriptionAuditItem) {
    recordInquiry.reset();
    setInquiryTarget(item);
    setInquiredAt("");
    setInquiryContent("");
    setResponseContent("");
    setPrescriptionChanged(false);
  }

  function closeInquiry() {
    // 送信中はダイアログを閉じない（送信後の編集が成功時のクローズで黙って破棄されるため）。
    if (recordInquiry.isPending) return;
    setInquiryTarget(null);
    recordInquiry.reset();
  }

  function submitInquiry() {
    if (!inquiryTarget) return;
    recordInquiry.mutate(
      {
        storeId,
        patientRef,
        auditId: inquiryTarget.id,
        input: {
          inquired_at: datetimeLocalToJstIso(inquiredAt),
          inquiry_content: inquiryContent,
          response_content: responseContent.trim() !== "" ? responseContent : null,
          prescription_changed: prescriptionChanged,
        },
      },
      {
        onSuccess: () => setInquiryTarget(null),
      },
    );
  }

  function applyPageSize() {
    // 入力全体が正の十進整数である場合のみ適用し、十進文字列のまま保持する。
    const normalized = pageSizeInput.replace(/^0+/, "");
    if (!/^[0-9]+$/.test(pageSizeInput) || normalized === "") {
      setPageSizeError("表示件数は正の整数で入力してください。");
      return;
    }
    setPageSizeError(null);
    setPageSize(normalized);
    setPage(1);
  }

  if (query.isLoading || (enabled && query.data === undefined)) {
    return <Spinner size="md" label="処方監査を読み込み中…" showLabel />;
  }
  if (query.error || !query.data) {
    return (
      <>
        <Alert tone="error" role="alert" action={<Button onClick={query.refetch}>再試行</Button>}>
          {query.errorMessage ?? "処方監査を取得できませんでした。"}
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
      <h2 {...stylex.props(styles.panelTitle)}>処方監査</h2>
      {canRegister && (
        <div {...stylex.props(styles.form)}>
          <TextField
            label="監査日時"
            type="datetime-local"
            value={auditedAt}
            disabled={register.isPending}
            onValueChange={setAuditedAt}
          />
          <Select
            label="相互作用の確認結果"
            items={STATUS_ITEMS}
            value={interactionStatus}
            disabled={register.isPending}
            onValueChange={(value) =>
              setInteractionStatus((value as AuditCheckStatus | null) ?? "no_issue")
            }
          />
          <Select
            label="重複の確認結果"
            items={STATUS_ITEMS}
            value={duplicationStatus}
            disabled={register.isPending}
            onValueChange={(value) =>
              setDuplicationStatus((value as AuditCheckStatus | null) ?? "no_issue")
            }
          />
          <Select
            label="禁忌の確認結果"
            items={STATUS_ITEMS}
            value={contraindicationStatus}
            disabled={register.isPending}
            onValueChange={(value) =>
              setContraindicationStatus((value as AuditCheckStatus | null) ?? "no_issue")
            }
          />
          <TextField
            label="確認内容"
            value={confirmationSummary}
            disabled={register.isPending}
            onValueChange={setConfirmationSummary}
          />
          <TextField
            label="同時照会日時"
            type="datetime-local"
            value={simultaneousInquiredAt}
            disabled={register.isPending}
            onValueChange={setSimultaneousInquiredAt}
          />
          <TextField
            label="同時照会内容"
            value={simultaneousInquiryContent}
            disabled={register.isPending}
            onValueChange={setSimultaneousInquiryContent}
          />
          <TextField
            label="同時回答内容"
            value={simultaneousResponseContent}
            disabled={register.isPending}
            onValueChange={setSimultaneousResponseContent}
          />
          <Select
            label="処方箋の変更（同時照会）"
            items={[
              { value: "false", label: "変更なし" },
              { value: "true", label: "変更あり" },
            ]}
            value={simultaneousPrescriptionChanged ? "true" : "false"}
            disabled={register.isPending}
            onValueChange={(value) => setSimultaneousPrescriptionChanged(value === "true")}
          />
          {register.error && (
            <Alert tone="error" role="alert">
              {prescriptionAuditErrorMessage(register.error)}
            </Alert>
          )}
          {registrationNotice && (
            <Alert tone="error" role="alert">
              {registrationNotice}
            </Alert>
          )}
          <div {...stylex.props(styles.actions)}>
            <Button disabled={register.isPending} onClick={submitRegistration}>
              処方監査を登録
            </Button>
          </div>
        </div>
      )}
      {data.total_count === 0 ? (
        <p {...stylex.props(styles.mutedText)}>処方監査は登録されていません。</p>
      ) : (
        <>
          <p {...stylex.props(styles.mutedText)}>
            全{data.total_count}件中 {data.items.length}件を表示しています。
          </p>
          <div {...stylex.props(styles.matrixScroller)}>
            <table {...stylex.props(styles.matrixTable)} aria-label="処方監査履歴">
              <thead>
                <tr>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    監査日
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    確認内容
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    相互作用
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    重複
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    禁忌
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    疑義照会
                  </th>
                  <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                    記録元店舗名
                  </th>
                  {writable && (
                    <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                      操作
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id}>
                    <td {...stylex.props(styles.matrixCell)}>{formatJstDate(item.audited_at)}</td>
                    <td {...stylex.props(styles.matrixCell)}>
                      <span {...stylex.props(styles.plainText)}>{item.confirmation_summary}</span>
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {STATUS_LABELS[item.interaction_status]}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {STATUS_LABELS[item.duplication_status]}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {STATUS_LABELS[item.contraindication_status]}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>
                      {(item.inquiries ?? []).map((inquiry) => (
                        <div key={inquiry.id}>
                          <span {...stylex.props(styles.plainText)}>{inquiry.inquiry_content}</span>
                          {inquiry.response_content && (
                            <span {...stylex.props(styles.plainText)}>
                              {" "}
                              {inquiry.response_content}
                            </span>
                          )}
                        </div>
                      ))}
                    </td>
                    <td {...stylex.props(styles.matrixCell)}>{item.store_name}</td>
                    {writable && (
                      <td {...stylex.props(styles.matrixCell)}>
                        {item.store_id === storeId && (
                          <Button variant="text" onClick={() => openInquiry(item)}>
                            疑義照会を記録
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
      <div {...stylex.props(styles.actions)}>
        <TextField label="表示件数" value={pageSizeInput} onValueChange={setPageSizeInput} />
        <Button variant="text" onClick={applyPageSize}>
          件数を適用
        </Button>
      </div>
      {pageSizeError && (
        <Alert tone="error" role="alert">
          {pageSizeError}
        </Alert>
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
        title="疑義照会を連動記録"
        open={inquiryTarget !== null}
        onOpenChange={(open) => {
          if (!open) closeInquiry();
        }}
        closeLabel="ダイアログを閉じる"
        actions={
          <>
            <DialogCloseButton variant="text" disabled={recordInquiry.isPending}>
              キャンセル
            </DialogCloseButton>
            <Button disabled={recordInquiry.isPending} onClick={submitInquiry}>
              疑義照会を保存
            </Button>
          </>
        }
      >
        <div {...stylex.props(styles.dialogBody)}>
          <TextField
            label="照会日時"
            type="datetime-local"
            value={inquiredAt}
            disabled={recordInquiry.isPending}
            onValueChange={setInquiredAt}
          />
          <TextField
            label="照会内容"
            value={inquiryContent}
            disabled={recordInquiry.isPending}
            onValueChange={setInquiryContent}
          />
          <TextField
            label="回答内容"
            value={responseContent}
            disabled={recordInquiry.isPending}
            onValueChange={setResponseContent}
          />
          <Select
            label="処方箋の変更"
            items={[
              { value: "false", label: "変更なし" },
              { value: "true", label: "変更あり" },
            ]}
            value={prescriptionChanged ? "true" : "false"}
            disabled={recordInquiry.isPending}
            onValueChange={(value) => setPrescriptionChanged(value === "true")}
          />
          {recordInquiry.error && (
            <Alert tone="error" role="alert">
              {prescriptionAuditErrorMessage(recordInquiry.error)}
            </Alert>
          )}
        </div>
      </Dialog>
    </>
  );
}

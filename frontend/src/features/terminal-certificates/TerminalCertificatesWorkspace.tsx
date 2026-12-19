"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import type { IssueTerminalCertificatePayload, RenewTerminalCertificatePayload } from "./api";
import type { TerminalCertificate } from "./schemas";
import { terminalCertificatesWorkspaceStyles as s } from "./TerminalCertificatesWorkspace.styles";

const FINGERPRINT_PATTERN = /^[0-9a-f]{64}$/i;

export interface TerminalCertificatesWorkspaceProps {
  certificates: readonly TerminalCertificate[];
  isLoadingCertificates: boolean;
  certificatesErrorMessage: string | null;
  isIssuing: boolean;
  issueErrorMessage: string | null;
  isRenewing: boolean;
  renewErrorMessage: string | null;
  isRevoking: boolean;
  revokeErrorMessage: string | null;
  notice: string | null;
  onDismissNotice: () => void;
  onIssue: (input: IssueTerminalCertificatePayload) => Promise<boolean>;
  onRenew: (certificateId: string, input: RenewTerminalCertificatePayload) => Promise<boolean>;
  onRevoke: (certificateId: string, reason: string | null) => Promise<boolean>;
  onResetRenewError?: () => void;
  onResetRevokeError?: () => void;
}

function formatDateTime(value: string): string {
  return formatBusinessDateInTokyo(new Date(value));
}

function isExpired(certificate: TerminalCertificate): boolean {
  return (
    Number.isFinite(Date.parse(certificate.valid_to)) &&
    Date.parse(certificate.valid_to) <= Date.now()
  );
}

function statusBadge(certificate: TerminalCertificate): {
  label: string;
  tone: "success" | "neutral" | "danger";
} {
  if (certificate.status === "revoked") {
    return { label: "失効済み", tone: "neutral" };
  }
  if (isExpired(certificate)) {
    return { label: "期限切れ", tone: "danger" };
  }
  return { label: "有効", tone: "success" };
}

function toValidToIso(dateInput: string): string {
  const [year, month, day] = dateInput.split("-").map(Number);
  const nextDay = new Date(
    Date.UTC(year ?? Number.NaN, (month ?? Number.NaN) - 1, (day ?? Number.NaN) + 1),
  );
  const formatted = `${nextDay.getUTCFullYear()}-${String(nextDay.getUTCMonth() + 1).padStart(2, "0")}-${String(nextDay.getUTCDate()).padStart(2, "0")}`;
  return `${formatted}T00:00:00+09:00`;
}

/** 端末証明書の発行・更新・失効と切替履歴確認のワークスペース。 */
export function TerminalCertificatesWorkspace({
  certificates,
  isLoadingCertificates,
  certificatesErrorMessage,
  isIssuing,
  issueErrorMessage,
  isRenewing,
  renewErrorMessage,
  isRevoking,
  revokeErrorMessage,
  notice,
  onDismissNotice,
  onIssue,
  onRenew,
  onRevoke,
  onResetRenewError,
  onResetRevokeError,
}: TerminalCertificatesWorkspaceProps) {
  const [terminalLabel, setTerminalLabel] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [serial, setSerial] = useState("");
  const [validTo, setValidTo] = useState("");
  const [issuer, setIssuer] = useState("");
  const [subject, setSubject] = useState("");
  const [notes, setNotes] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{
    terminalLabel?: string;
    fingerprint?: string;
    serial?: string;
    validTo?: string;
  }>({});

  const [renewTarget, setRenewTarget] = useState<TerminalCertificate | null>(null);
  const [renewFingerprint, setRenewFingerprint] = useState("");
  const [renewSerial, setRenewSerial] = useState("");
  const [renewValidTo, setRenewValidTo] = useState("");
  const [renewReason, setRenewReason] = useState("");
  const [renewError, setRenewError] = useState<string | null>(null);

  const [revokeTarget, setRevokeTarget] = useState<TerminalCertificate | null>(null);
  const [revokeReason, setRevokeReason] = useState("");

  // ダイアログを開閉するたびに前回の入力とエラーを残さない。
  function resetRenewForm() {
    setRenewFingerprint("");
    setRenewSerial("");
    setRenewValidTo("");
    setRenewReason("");
    setRenewError(null);
  }

  function openRenewDialog(certificate: TerminalCertificate) {
    resetRenewForm();
    onResetRenewError?.();
    setRenewTarget(certificate);
  }

  function closeRenewDialog() {
    setRenewTarget(null);
    resetRenewForm();
  }

  function openRevokeDialog(certificate: TerminalCertificate) {
    setRevokeReason("");
    onResetRevokeError?.();
    setRevokeTarget(certificate);
  }

  function closeRevokeDialog() {
    setRevokeTarget(null);
    setRevokeReason("");
  }

  const replacedByLabel = new Map(certificates.map((item) => [item.id, item.terminal_label]));

  async function handleIssue(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextErrors: typeof fieldErrors = {};
    if (!terminalLabel.trim()) {
      nextErrors.terminalLabel = "端末名を入力してください。";
    }
    if (!FINGERPRINT_PATTERN.test(fingerprint.trim())) {
      nextErrors.fingerprint = "フィンガープリントは16進数64文字で入力してください。";
    }
    if (!serial.trim()) {
      nextErrors.serial = "シリアル番号を入力してください。";
    }
    if (!validTo) {
      nextErrors.validTo = "有効期限を入力してください。";
    }
    setFieldErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      return;
    }
    const created = await onIssue({
      terminal_label: terminalLabel.trim(),
      fingerprint: fingerprint.trim(),
      serial: serial.trim(),
      valid_to: toValidToIso(validTo),
      issuer: issuer.trim() || null,
      subject: subject.trim() || null,
      notes: notes.trim() || null,
    });
    if (created) {
      setTerminalLabel("");
      setFingerprint("");
      setSerial("");
      setValidTo("");
      setIssuer("");
      setSubject("");
      setNotes("");
      setFieldErrors({});
    }
  }

  async function handleRenew(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!renewTarget) {
      return;
    }
    if (!FINGERPRINT_PATTERN.test(renewFingerprint.trim())) {
      setRenewError("フィンガープリントは16進数64文字で入力してください。");
      return;
    }
    if (!renewSerial.trim() || !renewValidTo) {
      setRenewError("シリアル番号と有効期限を入力してください。");
      return;
    }
    setRenewError(null);
    const renewed = await onRenew(renewTarget.id, {
      fingerprint: renewFingerprint.trim(),
      serial: renewSerial.trim(),
      valid_to: toValidToIso(renewValidTo),
      revocation_reason: renewReason.trim() || null,
    });
    if (renewed) {
      setRenewTarget(null);
      setRenewFingerprint("");
      setRenewSerial("");
      setRenewValidTo("");
      setRenewReason("");
    }
  }

  async function handleRevoke(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!revokeTarget) {
      return;
    }
    const revoked = await onRevoke(revokeTarget.id, revokeReason.trim() || null);
    if (revoked) {
      setRevokeTarget(null);
      setRevokeReason("");
    }
  }

  return (
    <div {...stylex.props(s.page)}>
      <p {...stylex.props(s.description)}>
        薬局業務端末の端末クライアント証明書を発行・更新・失効します。秘密鍵は登録しません。
      </p>

      {notice ? (
        <Alert tone="success" title="完了" onDismiss={onDismissNotice} dismissLabel="通知を閉じる">
          {notice}
        </Alert>
      ) : null}

      <section aria-labelledby="issue-certificate-heading" {...stylex.props(s.panel)}>
        <h2 id="issue-certificate-heading" {...stylex.props(s.panelHeading)}>
          端末証明書の発行
        </h2>
        <p {...stylex.props(s.description)}>
          プライベートCAで発行した証明書の情報を台帳へ登録します。フィンガープリントはSHA-256の16進数64文字です。有効期限に選択した日の終わりまで有効です。
        </p>
        {issueErrorMessage ? (
          <Alert tone="error" title="発行できませんでした">
            {issueErrorMessage}
          </Alert>
        ) : null}
        <form
          id="issue-terminal-certificate-form"
          aria-label="端末証明書の発行"
          noValidate
          onSubmit={handleIssue}
          {...stylex.props(s.formGrid)}
        >
          <TextField
            label="端末名"
            name="terminal_label"
            required
            maxLength={100}
            value={terminalLabel}
            onValueChange={setTerminalLabel}
            errorMessage={fieldErrors.terminalLabel}
            invalid={Boolean(fieldErrors.terminalLabel)}
          />
          <TextField
            label="フィンガープリント"
            name="fingerprint"
            required
            maxLength={64}
            description="SHA-256の16進数64文字"
            value={fingerprint}
            onValueChange={setFingerprint}
            errorMessage={fieldErrors.fingerprint}
            invalid={Boolean(fieldErrors.fingerprint)}
          />
          <TextField
            label="シリアル番号"
            name="serial"
            required
            maxLength={128}
            value={serial}
            onValueChange={setSerial}
            errorMessage={fieldErrors.serial}
            invalid={Boolean(fieldErrors.serial)}
          />
          <TextField
            label="有効期限"
            name="valid_to"
            type="date"
            required
            value={validTo}
            onValueChange={setValidTo}
            errorMessage={fieldErrors.validTo}
            invalid={Boolean(fieldErrors.validTo)}
          />
          <TextField
            label="発行者"
            name="issuer"
            maxLength={500}
            value={issuer}
            onValueChange={setIssuer}
          />
          <TextField
            label="主体者"
            name="subject"
            maxLength={500}
            value={subject}
            onValueChange={setSubject}
          />
          <Textarea
            label="備考"
            name="notes"
            maxLength={500}
            value={notes}
            onValueChange={setNotes}
          />
          <div {...stylex.props(s.formActions)}>
            <Button type="submit" variant="filled" disabled={isIssuing}>
              {isIssuing ? "発行中…" : "証明書を発行"}
            </Button>
          </div>
        </form>
      </section>

      <section aria-labelledby="certificate-history-heading" {...stylex.props(s.panel)}>
        <h2 id="certificate-history-heading" {...stylex.props(s.panelHeading)}>
          証明書一覧・切替履歴
        </h2>
        {isLoadingCertificates ? (
          <Spinner size="md" label="証明書一覧を読み込み中…" showLabel />
        ) : certificatesErrorMessage ? (
          <Alert tone="error" title="一覧を取得できませんでした">
            {certificatesErrorMessage}
          </Alert>
        ) : certificates.length === 0 ? (
          <p {...stylex.props(s.emptyText)}>登録された証明書はありません。</p>
        ) : (
          <ul {...stylex.props(s.cardList)}>
            {certificates.map((certificate) => {
              const badge = statusBadge(certificate);
              const replacedLabel = certificate.replaced_by_certificate_id
                ? (replacedByLabel.get(certificate.replaced_by_certificate_id) ?? "不明な証明書")
                : null;
              return (
                <li key={certificate.id} {...stylex.props(s.card)}>
                  <div {...stylex.props(s.cardHeader)}>
                    <h3 {...stylex.props(s.cardTitle)}>{certificate.terminal_label}</h3>
                    <Badge tone={badge.tone}>{badge.label}</Badge>
                  </div>
                  <dl {...stylex.props(s.detailList)}>
                    <div {...stylex.props(s.detailRow)}>
                      <dt {...stylex.props(s.detailTerm)}>フィンガープリント</dt>
                      <dd {...stylex.props(s.detailValue)}>
                        <code {...stylex.props(s.fingerprint)}>{certificate.fingerprint}</code>
                      </dd>
                    </div>
                    <div {...stylex.props(s.detailRow)}>
                      <dt {...stylex.props(s.detailTerm)}>シリアル番号</dt>
                      <dd {...stylex.props(s.detailValue)}>{certificate.serial}</dd>
                    </div>
                    <div {...stylex.props(s.detailRow)}>
                      <dt {...stylex.props(s.detailTerm)}>有効期間</dt>
                      <dd {...stylex.props(s.detailValue)}>
                        {formatDateTime(certificate.valid_from)} 〜{" "}
                        {formatDateTime(certificate.valid_to)}
                      </dd>
                    </div>
                    {certificate.issuer ? (
                      <div {...stylex.props(s.detailRow)}>
                        <dt {...stylex.props(s.detailTerm)}>発行者</dt>
                        <dd {...stylex.props(s.detailValue)}>{certificate.issuer}</dd>
                      </div>
                    ) : null}
                    {certificate.status === "revoked" ? (
                      <>
                        <div {...stylex.props(s.detailRow)}>
                          <dt {...stylex.props(s.detailTerm)}>失効日時</dt>
                          <dd {...stylex.props(s.detailValue)}>
                            {certificate.revoked_at ? formatDateTime(certificate.revoked_at) : "—"}
                          </dd>
                        </div>
                        {certificate.revocation_reason ? (
                          <div {...stylex.props(s.detailRow)}>
                            <dt {...stylex.props(s.detailTerm)}>失効理由</dt>
                            <dd {...stylex.props(s.detailValue)}>
                              {certificate.revocation_reason}
                            </dd>
                          </div>
                        ) : null}
                        {replacedLabel ? (
                          <div {...stylex.props(s.detailRow)}>
                            <dt {...stylex.props(s.detailTerm)}>切替先</dt>
                            <dd {...stylex.props(s.detailValue)}>
                              {`「${replacedLabel}」の証明書へ切替済み`}
                            </dd>
                          </div>
                        ) : null}
                      </>
                    ) : null}
                    {certificate.notes ? (
                      <div {...stylex.props(s.detailRow)}>
                        <dt {...stylex.props(s.detailTerm)}>備考</dt>
                        <dd {...stylex.props(s.detailValue)}>{certificate.notes}</dd>
                      </div>
                    ) : null}
                  </dl>
                  {certificate.status === "active" ? (
                    <div {...stylex.props(s.cardActions)}>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isRenewing || isRevoking}
                        onClick={() => openRenewDialog(certificate)}
                        aria-label={`${certificate.terminal_label}の証明書を更新する`}
                      >
                        更新する
                      </Button>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isRenewing || isRevoking}
                        onClick={() => openRevokeDialog(certificate)}
                        aria-label={`${certificate.terminal_label}の証明書を失効させる`}
                      >
                        失効させる
                      </Button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </section>
      <Dialog
        open={renewTarget !== null}
        onOpenChange={(open) => {
          if (!open && !isRenewing) {
            closeRenewDialog();
          }
        }}
        title="端末証明書を更新する"
        description={
          renewTarget
            ? `「${renewTarget.terminal_label}」の新しい証明書を登録し、現在の証明書を失効させます。`
            : undefined
        }
        closeLabel="閉じる"
      >
        <form
          aria-label="端末証明書の更新"
          noValidate
          onSubmit={handleRenew}
          {...stylex.props(s.formGrid)}
        >
          {renewError || renewErrorMessage ? (
            <Alert tone="error" title="更新できませんでした">
              {renewError ?? renewErrorMessage}
            </Alert>
          ) : null}
          <TextField
            label="新しいフィンガープリント"
            name="renew_fingerprint"
            required
            maxLength={64}
            value={renewFingerprint}
            onValueChange={setRenewFingerprint}
          />
          <TextField
            label="新しいシリアル番号"
            name="renew_serial"
            required
            maxLength={128}
            value={renewSerial}
            onValueChange={setRenewSerial}
          />
          <TextField
            label="新しい有効期限"
            name="renew_valid_to"
            type="date"
            required
            value={renewValidTo}
            onValueChange={setRenewValidTo}
          />
          <TextField
            label="旧証明書の失効理由"
            name="renew_revocation_reason"
            maxLength={500}
            placeholder="更新による切替"
            value={renewReason}
            onValueChange={setRenewReason}
          />
          <div {...stylex.props(s.formActions)}>
            <DialogCloseButton variant="text" disabled={isRenewing}>
              キャンセル
            </DialogCloseButton>
            <Button type="submit" variant="filled" disabled={isRenewing}>
              {isRenewing ? "更新中…" : "更新して切り替える"}
            </Button>
          </div>
        </form>
      </Dialog>
      <Dialog
        open={revokeTarget !== null}
        onOpenChange={(open) => {
          if (!open && !isRevoking) {
            closeRevokeDialog();
          }
        }}
        title="端末証明書を失効させる"
        description={
          revokeTarget
            ? `「${revokeTarget.terminal_label}」の証明書を失効させます。この操作は取り消せません。`
            : undefined
        }
        closeLabel="閉じる"
      >
        <form
          aria-label="端末証明書の失効"
          noValidate
          onSubmit={handleRevoke}
          {...stylex.props(s.formGrid)}
        >
          {revokeErrorMessage ? (
            <Alert tone="error" title="失効できませんでした">
              {revokeErrorMessage}
            </Alert>
          ) : null}
          <Textarea
            label="失効理由"
            name="revoke_reason"
            maxLength={500}
            value={revokeReason}
            onValueChange={setRevokeReason}
          />
          <div {...stylex.props(s.formActions)}>
            <DialogCloseButton variant="text" disabled={isRevoking}>
              キャンセル
            </DialogCloseButton>
            <Button type="submit" variant="filled" disabled={isRevoking}>
              {isRevoking ? "失効中…" : "失効させる"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}

"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { type ReactNode, useState } from "react";
import type { AuthUser } from "@/features/auth/schemas";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { VendorManagementShell } from "@/features/auth/VendorManagementShell";
import { FormErrorAlert } from "@/features/form-error/FormErrorAlert";
import { VendorCorporationJobTitlesPanel } from "@/features/staff/TenantJobTitlesPanel";
import type { ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { RadioGroup, type RadioOption } from "@/shared/ui/radio-group/RadioGroup";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { type TabItem, Tabs } from "@/shared/ui/tabs/Tabs";
import { TextField } from "@/shared/ui/text-field/TextField";
import { CorporationHistoryPanel } from "./CorporationHistoryPanel";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";
import type {
  Corporation,
  CorporationCategory,
  CorporationHistoryRecord,
  CorporationStatus,
  CorporationUsageStatus,
} from "./schemas";

const CATEGORY_RADIO_ITEMS: readonly RadioOption[] = [
  { value: "corporation", label: "法人（株式会社・有限会社等）" },
  { value: "individual", label: "個人開設者" },
];

const USAGE_STATUS_OPTIONS: readonly SelectOption[] = [
  { value: "not_started", label: "未利用（参照専用）" },
  { value: "active", label: "利用中" },
  { value: "suspended", label: "利用停止" },
];

function categoryLabel(category: CorporationCategory): string {
  return category === "corporation" ? "法人" : "個人開設者";
}

function statusLabel(status: CorporationStatus): string {
  switch (status) {
    case "active":
      return "存続";
    case "dissolved":
      return "解散";
    case "merged_out":
      return "合併消滅";
  }
}

function statusTone(status: CorporationStatus): "success" | "neutral" | "danger" {
  switch (status) {
    case "active":
      return "success";
    case "dissolved":
      return "neutral";
    case "merged_out":
      return "danger";
  }
}

function usageStatusLabel(status: CorporationUsageStatus): string {
  switch (status) {
    case "not_started":
      return "未利用";
    case "active":
      return "利用中";
    case "suspended":
      return "利用停止";
  }
}

function usageStatusTone(status: CorporationUsageStatus): "success" | "neutral" | "danger" {
  switch (status) {
    case "active":
      return "success";
    case "not_started":
      return "neutral";
    case "suspended":
      return "danger";
  }
}

function validateCorporateNumber(
  category: CorporationCategory,
  rawValue: string,
): string | undefined {
  const trimmed = rawValue.trim();
  if (!trimmed) {
    return undefined;
  }
  if (category === "individual") {
    return "個人開設者には法人番号を設定できません。";
  }
  if (!/^\d{13}$/.test(trimmed)) {
    return "法人番号は半角数字13桁で入力してください。";
  }
  return undefined;
}

function validateValidTo(validFrom: string, validTo: string): string | undefined {
  const trimmedTo = validTo.trim();
  if (!trimmedTo) {
    return undefined;
  }
  const trimmedFrom = validFrom.trim();
  if (trimmedFrom && trimmedTo <= trimmedFrom) {
    return "有効終了日は有効開始日より後の日付を指定してください。";
  }
  return undefined;
}

export interface CorporationFormPageProps {
  mode: "create" | "edit";
  currentUser: AuthUser;
  initialCorporation?: Corporation;
  brandManagement?: ReactNode;
  storeManagement?: ReactNode;
  isSubmitting: boolean;
  submitErrorMessage: string | null;
  submitUserFacingError: ApiUserFacingError | null;
  onCreateCorporation?: (input: {
    category: CorporationCategory;
    corporation_key?: string | null;
    name: string;
    representative_name: string;
    corporate_number?: string | null;
    address?: string;
    valid_from?: string | null;
    valid_to?: string | null;
    evidence?: string | null;
    usage_status?: CorporationUsageStatus;
  }) => Promise<boolean>;
  onUpdateCorporation?: (
    corporationId: string,
    input: {
      name?: string | null;
      representative_name?: string | null;
      corporate_number?: string | null;
      address?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
      evidence?: string | null;
    },
  ) => Promise<boolean>;
  isChangingUsageStatus?: boolean;
  usageStatusErrorMessage?: string | null;
  onChangeUsageStatus?: (
    corporationId: string,
    usageStatus: CorporationUsageStatus,
  ) => Promise<boolean>;
  activeCorporations?: readonly Corporation[];
  historyRecords?: readonly CorporationHistoryRecord[];
  isLoadingHistory?: boolean;
  historyErrorMessage?: string | null;
  snapshotParams?: { as_of?: string; recorded_as_of?: string } | null;
  onLookupSnapshot?: (params: { as_of?: string; recorded_as_of?: string } | null) => void;
  snapshotCorporation?: Corporation | null;
  isLoadingSnapshot?: boolean;
  snapshotErrorMessage?: string | null;
  isChangingStatus?: boolean;
  statusErrorMessage?: string | null;
  onChangeStatus?: (
    corporationId: string,
    input: {
      status: "dissolved" | "merged_out";
      effective_date?: string | null;
      surviving_corporation_id?: string | null;
      evidence?: string | null;
    },
  ) => Promise<boolean>;
  isCorrectingHistory?: boolean;
  correctHistoryErrorMessage?: string | null;
  onResetCorrectHistoryError?: () => void;
  onCorrectHistory?: (
    corporationId: string,
    input: {
      as_of: string;
      name?: string | null;
      representative_name?: string | null;
      corporate_number?: string | null;
      address?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
      evidence: string;
    },
  ) => Promise<boolean>;
  isLoggingOut: boolean;
  onLogout: () => void;
  backHref?: string;
}

/** 企業の登録・基本情報編集・利用状態管理・履歴管理を共通で扱う画面。 */
export function CorporationFormPage({
  mode,
  currentUser,
  initialCorporation,
  brandManagement,
  storeManagement,
  isSubmitting,
  submitErrorMessage,
  submitUserFacingError,
  onCreateCorporation,
  onUpdateCorporation,
  isChangingUsageStatus = false,
  usageStatusErrorMessage = null,
  onChangeUsageStatus,
  activeCorporations = [],
  historyRecords = [],
  isLoadingHistory = false,
  historyErrorMessage = null,
  snapshotParams = null,
  onLookupSnapshot,
  snapshotCorporation = null,
  isLoadingSnapshot = false,
  snapshotErrorMessage = null,
  isChangingStatus = false,
  statusErrorMessage = null,
  onChangeStatus,
  isCorrectingHistory = false,
  correctHistoryErrorMessage = null,
  onResetCorrectHistoryError,
  onCorrectHistory,
  isLoggingOut,
  onLogout,
  backHref = "/vendor/corporations",
}: CorporationFormPageProps) {
  const isEdit = mode === "edit";
  const isVendorAdmin = currentUser.roles.includes("vendor_admin");
  const [category, setCategory] = useState<CorporationCategory>(
    initialCorporation?.category ?? "corporation",
  );
  const [corporationKey, setCorporationKey] = useState(initialCorporation?.corporation_key ?? "");
  const [name, setName] = useState(initialCorporation?.name ?? "");
  const [representativeName, setRepresentativeName] = useState(
    initialCorporation?.representative_name ?? "",
  );
  const [corporateNumber, setCorporateNumber] = useState(
    initialCorporation?.corporate_number ?? "",
  );
  const [address, setAddress] = useState(initialCorporation?.address ?? "");
  const [validFrom, setValidFrom] = useState("");
  const [validTo, setValidTo] = useState(initialCorporation?.valid_to ?? "");
  const [evidence, setEvidence] = useState("");
  const [usageStatus, setUsageStatus] = useState<CorporationUsageStatus>("not_started");
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [isUsageDialogOpen, setIsUsageDialogOpen] = useState(false);
  const [baselineCorp, setBaselineCorp] = useState<Corporation | undefined>(initialCorporation);

  if (
    isEdit &&
    initialCorporation &&
    (!baselineCorp ||
      baselineCorp.id !== initialCorporation.id ||
      baselineCorp.updated_at !== initialCorporation.updated_at ||
      baselineCorp.name !== initialCorporation.name ||
      baselineCorp.representative_name !== initialCorporation.representative_name ||
      (baselineCorp.corporate_number ?? "") !== (initialCorporation.corporate_number ?? "") ||
      baselineCorp.address !== initialCorporation.address ||
      (baselineCorp.valid_to ?? "") !== (initialCorporation.valid_to ?? ""))
  ) {
    if (!baselineCorp || baselineCorp.id !== initialCorporation.id) {
      setCategory(initialCorporation.category);
      setName(initialCorporation.name);
      setRepresentativeName(initialCorporation.representative_name);
      setCorporateNumber(initialCorporation.corporate_number ?? "");
      setAddress(initialCorporation.address);
      setValidTo(initialCorporation.valid_to ?? "");
    } else {
      if (name === baselineCorp.name) setName(initialCorporation.name);
      if (representativeName === baselineCorp.representative_name) {
        setRepresentativeName(initialCorporation.representative_name);
      }
      if (corporateNumber === (baselineCorp.corporate_number ?? "")) {
        setCorporateNumber(initialCorporation.corporate_number ?? "");
      }
      if (address === baselineCorp.address) setAddress(initialCorporation.address);
      if (validTo === (baselineCorp.valid_to ?? "")) {
        setValidTo(initialCorporation.valid_to ?? "");
      }
    }
    setBaselineCorp(initialCorporation);
  }

  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const [corporationKeyError, setCorporationKeyError] = useState<string | undefined>(undefined);
  const [representativeNameError, setRepresentativeNameError] = useState<string | undefined>(
    undefined,
  );
  const [corporateNumberError, setCorporateNumberError] = useState<string | undefined>(undefined);
  const [validToError, setValidToError] = useState<string | undefined>(undefined);
  const [formError, setFormError] = useState<string | undefined>(undefined);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;

    const trimmedName = name.trim();
    const trimmedCorporationKey = corporationKey.trim().toUpperCase();
    const trimmedRepresentativeName = representativeName.trim();
    const trimmedNumber = corporateNumber.trim();
    const trimmedAddress = address.trim();
    const trimmedValidFrom = validFrom.trim();
    const trimmedValidTo = validTo.trim();
    const trimmedEvidence = evidence.trim();

    const nextNameError = trimmedName
      ? undefined
      : isEdit
        ? "変更後の名称を入力してください。"
        : "法人名（または個人開設者の氏名・屋号）を入力してください。";
    const nextRepresentativeNameError = trimmedRepresentativeName
      ? undefined
      : category === "individual"
        ? isEdit
          ? "変更後の開設者氏名を入力してください。"
          : "開設者氏名を入力してください。"
        : isEdit
          ? "変更後の代表者名を入力してください。"
          : "代表者名を入力してください。";
    const nextCorporationKeyError = isEdit
      ? undefined
      : !trimmedCorporationKey
        ? "法人Keyを入力してください。"
        : /^[A-Z0-9]{6}$/.test(trimmedCorporationKey)
          ? undefined
          : "法人Keyは半角英数字6文字で入力してください。";
    const nextNumberError = validateCorporateNumber(category, trimmedNumber);
    const nextValidToError = validateValidTo(trimmedValidFrom, trimmedValidTo);

    setCorporationKeyError(nextCorporationKeyError);
    setNameError(nextNameError);
    setRepresentativeNameError(nextRepresentativeNameError);
    setCorporateNumberError(nextNumberError);
    setValidToError(nextValidToError);

    if (nextValidToError) {
      setIsDetailsOpen(true);
    }

    if (
      nextCorporationKeyError ||
      nextNameError ||
      nextRepresentativeNameError ||
      nextNumberError ||
      nextValidToError
    ) {
      return;
    }

    if (!isEdit) {
      if (!onCreateCorporation) return;
      await onCreateCorporation({
        category,
        corporation_key: trimmedCorporationKey,
        name: trimmedName,
        representative_name: trimmedRepresentativeName,
        corporate_number: category === "corporation" && trimmedNumber ? trimmedNumber : null,
        address: trimmedAddress,
        valid_from: trimmedValidFrom || null,
        valid_to: trimmedValidTo || null,
        evidence: trimmedEvidence || null,
        usage_status: usageStatus,
      });
      return;
    }

    if (!initialCorporation || !onUpdateCorporation) return;

    const payload: {
      name?: string | null;
      representative_name?: string | null;
      corporate_number?: string | null;
      address?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
      evidence?: string | null;
    } = {};

    if (trimmedName !== initialCorporation.name) {
      payload.name = trimmedName;
    }
    if (trimmedRepresentativeName !== initialCorporation.representative_name) {
      payload.representative_name = trimmedRepresentativeName;
    }
    if (
      initialCorporation.category === "corporation" &&
      trimmedNumber !== (initialCorporation.corporate_number ?? "")
    ) {
      payload.corporate_number = trimmedNumber || null;
    }
    if (trimmedAddress !== initialCorporation.address) {
      payload.address = trimmedAddress;
    }
    if (trimmedValidTo !== (initialCorporation.valid_to ?? "")) {
      payload.valid_to = trimmedValidTo || null;
    }

    if (Object.keys(payload).length === 0) {
      setFormError(
        "変更された項目がありません。名称・代表者名・法人番号・所在地・有効終了日のいずれかを変更してください。",
      );
      return;
    }

    if (trimmedValidFrom) {
      payload.valid_from = trimmedValidFrom;
    }
    if (trimmedEvidence) {
      payload.evidence = trimmedEvidence;
    }

    setFormError(undefined);
    await onUpdateCorporation(initialCorporation.id, payload);
  }

  const pageTitle = isEdit
    ? "導入企業（法人・個人開設者）の編集・管理"
    : "新規企業（法人・個人開設者）の登録";
  const currentUsage = initialCorporation?.usage_status ?? "not_started";
  const nextUsage: CorporationUsageStatus = currentUsage === "active" ? "suspended" : "active";
  const isStoppingUsage = currentUsage === "active";

  const basicFormContent =
    isEdit && initialCorporation && initialCorporation.status !== "active" ? (
      <div {...stylex.props(s.formStack)}>
        <Alert tone="warning" title="基本情報は編集できません">
          <p>
            解散または合併消滅した法人の基本情報は変更できません。変更履歴の参照は「変更履歴」タブから行えます。
          </p>
        </Alert>
        <p {...stylex.props(s.metaGrid)}>
          <span>
            {initialCorporation.category === "individual" ? "開設者" : "代表者"}:{" "}
            {initialCorporation.representative_name || "未設定"}
          </span>
          <span>法人番号: {initialCorporation.corporate_number ?? "未設定"}</span>
          <span>所在地: {initialCorporation.address || "未設定"}</span>
          <span>
            法人ID: <code {...stylex.props(s.metaCode)}>{initialCorporation.id}</code>
          </span>
        </p>
      </div>
    ) : (
      <div {...stylex.props(s.formStack)}>
        {formError ? (
          <Alert tone="error" title="変更内容を確認してください" role="alert">
            <p>{formError}</p>
          </Alert>
        ) : null}

        {submitErrorMessage ? (
          <FormErrorAlert
            message={submitErrorMessage}
            fallbackTitle={isEdit ? "基本情報を更新できませんでした" : "企業を登録できませんでした"}
            error={submitUserFacingError}
            formId="corporation-profile-form"
            backHref="/vendor/corporations"
            isPending={isSubmitting}
          />
        ) : null}

        <form
          id="corporation-profile-form"
          aria-label={isEdit ? "基本情報の編集フォーム" : "新規企業登録フォーム"}
          onSubmit={(e) => void handleSubmit(e)}
          noValidate
          {...stylex.props(s.formStack)}
        >
          <fieldset {...stylex.props(s.fieldset)}>
            <legend {...stylex.props(s.legend)}>基本情報</legend>

            <RadioGroup
              label="開設主体区分"
              name="category"
              orientation="horizontal"
              items={CATEGORY_RADIO_ITEMS}
              value={category}
              onValueChange={(value) => {
                if (isEdit) return;
                if (value === "corporation" || value === "individual") {
                  setCategory(value);
                  if (value === "individual") {
                    setCorporateNumber("");
                    setCorporateNumberError(undefined);
                  }
                }
              }}
              disabled={isEdit || isSubmitting}
            />

            <div {...stylex.props(s.formGrid)}>
              <TextField
                style={formFieldWidths.referenceCode}
                label="法人Key（英数字6文字）"
                name="corporation_key"
                autoCorrect="off"
                autoCapitalize="characters"
                spellCheck={false}
                maxLength={6}
                placeholder="A7K3P9"
                description={
                  isEdit
                    ? "ログイン用法人Key（発行後は変更不可）"
                    : "ログイン時に使用する半角英数字6文字の識別キー"
                }
                value={isEdit ? (initialCorporation?.corporation_key ?? "") : corporationKey}
                onValueChange={(value) => {
                  if (isEdit) return;
                  setCorporationKey(value.toUpperCase());
                  if (corporationKeyError) setCorporationKeyError(undefined);
                  if (formError) setFormError(undefined);
                }}
                errorMessage={corporationKeyError}
                required={!isEdit}
                disabled={isEdit || isSubmitting}
              />

              <TextField
                style={formFieldWidths.name}
                label="法人名（個人の場合は氏名・屋号）"
                name="name"
                placeholder="株式会社さくら薬局"
                value={name}
                onValueChange={(value) => {
                  setName(value);
                  if (nameError) setNameError(undefined);
                  if (formError) setFormError(undefined);
                }}
                errorMessage={nameError}
                required
                disabled={isSubmitting}
              />

              <TextField
                style={formFieldWidths.name}
                label={category === "individual" ? "開設者氏名" : "代表者名"}
                name="representative_name"
                placeholder="山田 太郎"
                value={representativeName}
                onValueChange={(value) => {
                  setRepresentativeName(value);
                  if (representativeNameError) setRepresentativeNameError(undefined);
                  if (formError) setFormError(undefined);
                }}
                errorMessage={representativeNameError}
                required
                disabled={isSubmitting}
              />

              <TextField
                style={formFieldWidths.referenceCode}
                label="法人番号（13桁）"
                name="corporate_number"
                inputMode="numeric"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={13}
                placeholder="1234567890123"
                description={
                  category === "individual"
                    ? "個人開設者は法人番号を入力できません"
                    : "半角数字13桁（任意・確認前の場合は空欄可）"
                }
                value={corporateNumber}
                onValueChange={(value) => {
                  setCorporateNumber(value);
                  if (corporateNumberError) setCorporateNumberError(undefined);
                  if (formError) setFormError(undefined);
                }}
                errorMessage={corporateNumberError}
                disabled={category === "individual" || isSubmitting}
              />

              <TextField
                style={formFieldWidths.longText}
                label="本店または主たる事務所の所在地"
                name="address"
                autoComplete="street-address"
                placeholder="東京都新宿区1-2-3"
                value={address}
                onValueChange={(value) => {
                  setAddress(value);
                  if (formError) setFormError(undefined);
                }}
                disabled={isSubmitting}
              />
            </div>
          </fieldset>

          <details
            open={isDetailsOpen}
            onToggle={(e) => setIsDetailsOpen(e.currentTarget.open)}
            {...stylex.props(s.detailsBox)}
          >
            <summary {...stylex.props(s.detailsSummary, s.formDetailsSummary)}>
              {isEdit
                ? "有効期間・確認根拠・識別情報（任意）"
                : "詳細設定（有効期間・確認根拠・初期利用状態）"}
            </summary>
            <div {...stylex.props(s.detailsBody)}>
              <div {...stylex.props(s.formGrid)}>
                <TextField
                  style={formFieldWidths.date}
                  label={isEdit ? "変更の有効開始日（任意）" : "有効開始日（任意）"}
                  name="valid_from"
                  type="date"
                  description={isEdit ? undefined : "設立日または確認できた基準日"}
                  value={validFrom}
                  onValueChange={(value) => {
                    setValidFrom(value);
                    if (validToError) setValidToError(undefined);
                  }}
                  disabled={isSubmitting}
                />

                <TextField
                  style={formFieldWidths.date}
                  label={isEdit ? "変更後の有効終了日（任意）" : "有効終了日（任意）"}
                  name="valid_to"
                  type="date"
                  description={
                    isEdit
                      ? "空欄にすると終了未定になります"
                      : "終了日が未定の場合は空欄のままにしてください"
                  }
                  value={validTo}
                  onValueChange={(value) => {
                    setValidTo(value);
                    if (validToError) setValidToError(undefined);
                    if (formError) setFormError(undefined);
                  }}
                  errorMessage={validToError}
                  disabled={isSubmitting}
                />

                <TextField
                  style={formFieldWidths.longText}
                  label={isEdit ? "変更の確認根拠（任意）" : "確認根拠（任意）"}
                  name="evidence"
                  placeholder={isEdit ? "変更登記簿を確認" : "履歴事項全部証明書・開設許可証を確認"}
                  value={evidence}
                  onValueChange={setEvidence}
                  disabled={isSubmitting}
                />

                {!isEdit ? (
                  <Select
                    style={formFieldWidths.compactSelect}
                    label="初期システム利用状態"
                    name="usage_status"
                    items={USAGE_STATUS_OPTIONS}
                    value={usageStatus}
                    onValueChange={(value) => {
                      if (value === "not_started" || value === "active" || value === "suspended") {
                        setUsageStatus(value);
                      }
                    }}
                    disabled={isSubmitting}
                  />
                ) : null}
              </div>

              {isEdit && initialCorporation ? (
                <p {...stylex.props(s.metaGrid)}>
                  <span>
                    法人ID（テナントID）:{" "}
                    <code {...stylex.props(s.metaCode)}>{initialCorporation.id}</code>
                  </span>
                </p>
              ) : null}
            </div>
          </details>

          <div {...stylex.props(s.submitRow)}>
            <Link href={backHref} {...stylex.props(s.textLinkButton)}>
              キャンセル
            </Link>
            <Button type="submit" variant="filled" disabled={isSubmitting}>
              {isEdit
                ? isSubmitting
                  ? "保存中…"
                  : "基本情報を保存"
                : isSubmitting
                  ? "登録中…"
                  : "企業（法人・個人）を登録"}
            </Button>
          </div>
        </form>
      </div>
    );

  const editTabs: readonly TabItem[] =
    isEdit && initialCorporation
      ? [
          {
            value: "basic",
            label: "基本情報",
            content: basicFormContent,
          },
          ...(brandManagement
            ? [{ value: "brands", label: "屋号", content: brandManagement }]
            : []),
          {
            value: "history",
            label: "変更履歴",
            content:
              onLookupSnapshot && onChangeStatus ? (
                <CorporationHistoryPanel
                  section="history"
                  corporation={initialCorporation}
                  activeCorporations={activeCorporations}
                  historyRecords={historyRecords}
                  isLoadingHistory={isLoadingHistory}
                  historyErrorMessage={historyErrorMessage}
                  snapshotParams={snapshotParams}
                  onLookupSnapshot={onLookupSnapshot}
                  snapshotCorporation={snapshotCorporation}
                  isLoadingSnapshot={isLoadingSnapshot}
                  snapshotErrorMessage={snapshotErrorMessage}
                  isChangingStatus={isChangingStatus}
                  statusErrorMessage={statusErrorMessage}
                  onChangeStatus={onChangeStatus}
                  canCorrectHistory={isVendorAdmin}
                  isCorrectingHistory={isCorrectingHistory}
                  correctHistoryErrorMessage={correctHistoryErrorMessage}
                  onResetCorrectHistoryError={onResetCorrectHistoryError}
                  onCorrectHistory={onCorrectHistory}
                />
              ) : (
                <p {...stylex.props(s.sectionDescription)}>履歴機能は利用できません。</p>
              ),
          },
          ...(storeManagement
            ? [{ value: "stores", label: "店舗管理", content: storeManagement }]
            : []),
          {
            value: "job-titles",
            label: "職種・既定権限",
            content: (
              <VendorCorporationJobTitlesPanel
                key={initialCorporation.id}
                corporationId={initialCorporation.id}
              />
            ),
          },
          {
            value: "operations",
            label: "利用状態・解散/合併",
            content: !isVendorAdmin ? (
              <div {...stylex.props(s.formStack)}>
                <Alert tone="info" title="ベンダー管理者のみ操作できます">
                  <p>
                    システム利用状態の変更・解散・合併はベンダー管理者（vendor_admin）のみ実行できます。
                  </p>
                </Alert>
                <div {...stylex.props(s.corpTitleRow)}>
                  <Badge tone={statusTone(initialCorporation.status)}>
                    存続状態: {statusLabel(initialCorporation.status)}
                  </Badge>
                  <Badge tone={usageStatusTone(currentUsage)}>
                    利用: {usageStatusLabel(currentUsage)}
                  </Badge>
                </div>
              </div>
            ) : (
              <div {...stylex.props(s.formStack)}>
                {initialCorporation.status === "active" && onChangeUsageStatus ? (
                  <div {...stylex.props(s.editPanel)}>
                    <div {...stylex.props(s.listHeaderRow)}>
                      <div {...stylex.props(s.sectionHeader)}>
                        <div {...stylex.props(s.corpTitleRow)}>
                          <h3 {...stylex.props(s.subSectionTitle)}>システム利用状態</h3>
                          <Badge tone={usageStatusTone(currentUsage)}>
                            利用: {usageStatusLabel(currentUsage)}
                          </Badge>
                        </div>
                        <p {...stylex.props(s.sectionDescription)}>
                          {isStoppingUsage
                            ? "現在システムを利用中です。利用を停止するとテナントとしての新規稼働を停止します。"
                            : "現在は参照専用（または利用停止）です。利用を開始すると本システムをテナントとして稼働できます。"}
                        </p>
                      </div>
                      <Button
                        variant="outlined"
                        disabled={isChangingUsageStatus}
                        onClick={() => setIsUsageDialogOpen(true)}
                      >
                        {isStoppingUsage ? "利用停止" : "利用開始"}
                      </Button>
                    </div>

                    <Dialog
                      open={isUsageDialogOpen}
                      onOpenChange={(open) => {
                        if (!isChangingUsageStatus) {
                          setIsUsageDialogOpen(open);
                        }
                      }}
                      title={
                        isStoppingUsage
                          ? "システム利用を停止しますか？"
                          : "システム利用を開始しますか？"
                      }
                      description={
                        isStoppingUsage
                          ? `「${initialCorporation.name}」のシステム利用状態を「利用停止」に変更します。`
                          : `「${initialCorporation.name}」のシステム利用状態を「利用中」に変更します。`
                      }
                      closeLabel="閉じる"
                      actions={
                        <>
                          <DialogCloseButton variant="text" disabled={isChangingUsageStatus}>
                            キャンセル
                          </DialogCloseButton>
                          <Button
                            variant="filled"
                            disabled={isChangingUsageStatus}
                            onClick={async () => {
                              const ok = await onChangeUsageStatus(
                                initialCorporation.id,
                                nextUsage,
                              );
                              if (ok) {
                                setIsUsageDialogOpen(false);
                              }
                            }}
                          >
                            {isChangingUsageStatus
                              ? "処理中…"
                              : isStoppingUsage
                                ? "利用を停止する"
                                : "利用を開始する"}
                          </Button>
                        </>
                      }
                    >
                      <p>
                        {isStoppingUsage
                          ? "利用停止へ切り替えると、この法人のシステム利用状態が「利用停止」になります。実行してもよろしいですか？"
                          : "利用開始へ切り替えると、この法人のシステム利用状態が「利用中」になります。実行してもよろしいですか？"}
                      </p>
                      {usageStatusErrorMessage ? (
                        <Alert tone="error" title="利用状態を変更できませんでした" role="alert">
                          <p>{usageStatusErrorMessage}</p>
                        </Alert>
                      ) : null}
                    </Dialog>
                  </div>
                ) : null}

                {initialCorporation.status === "active" && onLookupSnapshot && onChangeStatus ? (
                  <CorporationHistoryPanel
                    section="status"
                    corporation={initialCorporation}
                    activeCorporations={activeCorporations}
                    historyRecords={historyRecords}
                    isLoadingHistory={isLoadingHistory}
                    historyErrorMessage={historyErrorMessage}
                    snapshotParams={snapshotParams}
                    onLookupSnapshot={onLookupSnapshot}
                    snapshotCorporation={snapshotCorporation}
                    isLoadingSnapshot={isLoadingSnapshot}
                    snapshotErrorMessage={snapshotErrorMessage}
                    isChangingStatus={isChangingStatus}
                    statusErrorMessage={statusErrorMessage}
                    onChangeStatus={onChangeStatus}
                  />
                ) : (
                  <Alert tone="info" title="状態変更は不要です">
                    <p>この法人はすでに解散または合併消滅済みです。</p>
                  </Alert>
                )}
              </div>
            ),
          },
        ]
      : [];

  return (
    <div data-vendor-console="">
      <VendorManagementShell
        title={pageTitle}
        activeSection="corporations"
        breadcrumbs={
          isEdit && initialCorporation
            ? [
                { label: "法人一覧", href: "/vendor/corporations" },
                { label: initialCorporation.name },
              ]
            : [{ label: "法人一覧", href: "/vendor/corporations" }, { label: "新規登録" }]
        }
        currentUser={currentUser}
        isLoggingOut={isLoggingOut}
        onLogout={onLogout}
      >
        <section aria-labelledby="corporation-form-heading" {...stylex.props(layout.panel)}>
          <div {...stylex.props(s.listHeaderRow)}>
            <div {...stylex.props(s.sectionHeader)}>
              {isEdit && initialCorporation ? (
                <div {...stylex.props(s.corpTitleRow)}>
                  <h2 id="corporation-form-heading" {...stylex.props(layout.panelHeading)}>
                    {initialCorporation.name}
                  </h2>
                  <Badge tone="neutral">{categoryLabel(initialCorporation.category)}</Badge>
                  <Badge tone={statusTone(initialCorporation.status)}>
                    {statusLabel(initialCorporation.status)}
                  </Badge>
                  <Badge tone={usageStatusTone(currentUsage)}>
                    利用: {usageStatusLabel(currentUsage)}
                  </Badge>
                  <Link
                    href={`/vendor/corporations/${encodeURIComponent(initialCorporation.id)}/stores/new`}
                    {...stylex.props(s.outlinedLinkButton)}
                  >
                    新規店舗登録
                  </Link>
                </div>
              ) : (
                <p id="corporation-form-heading" {...stylex.props(s.sectionDescription)}>
                  薬局を開設する法人または個人開設者を登録します。1法人（または1個人開設者）＝1テナントとして管理されます。
                </p>
              )}
            </div>
            <Link href={backHref} {...stylex.props(s.outlinedLinkButton)}>
              法人一覧へ戻る
            </Link>
          </div>

          {isEdit && initialCorporation ? (
            <Tabs
              aria-label="企業管理セクション"
              defaultValue="basic"
              variant="primary"
              items={editTabs}
            />
          ) : (
            basicFormContent
          )}
        </section>
      </VendorManagementShell>
    </div>
  );
}

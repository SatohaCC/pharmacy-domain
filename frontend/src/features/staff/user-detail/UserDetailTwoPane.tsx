"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { SecurePasswordField } from "@/features/auth/SecurePasswordField";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { ApiError } from "../../../shared/lib/api/apiClient";
import { formatBusinessDateInTokyo } from "../../../shared/lib/date/businessDate";
import { Alert } from "../../../shared/ui/alert/Alert";
import { Badge } from "../../../shared/ui/badge/Badge";
import { Button } from "../../../shared/ui/button/Button";
import { Checkbox } from "../../../shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import { Spinner } from "../../../shared/ui/spinner/Spinner";
import { type TabItem, Tabs } from "../../../shared/ui/tabs/Tabs";
import { TextField } from "../../../shared/ui/text-field/TextField";
import {
  assignStatutoryPost,
  assignVendorStatutoryPost,
  clearStatutoryPost,
  clearVendorStatutoryPost,
  correctStaffQualification,
  correctVendorStaffQualification,
  type DirectPermissionInput,
  deactivateStaff,
  fetchStaffQualifications,
  fetchStaffRelations,
  fetchVendorStaffQualifications,
  grantStoreAdmin,
  type JobTitle,
  type PermissionAuditLog,
  type Qualification,
  registerStaffQualification,
  registerStaffRelation,
  registerVendorStaffQualification,
  resetStaffPassword,
  revokeStoreAdmin,
  type StaffAppointment,
  type StaffAppointmentHistory,
  type StaffRelation,
  type StaffRelationHistory,
  type StatutoryPostAssignment,
  setAccountJobTitle,
  setCorporationRole,
  setVendorAccountJobTitle,
  syncAccountPermissions,
  type TenantAccountAccess,
  type TenantOperation,
} from "../api";
import { formatValidityPeriod } from "./assignmentHistory";
import { FamilyPharmacistPanel } from "./FamilyPharmacistPanel";
import { ProfessionalDevelopmentPanel } from "./ProfessionalDevelopmentPanel";
import { StaffLeavePanel } from "./StaffLeavePanel";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";
import { UserEmploymentContractSection } from "./UserEmploymentContractSection";
import { UserManagingPharmacistSection } from "./UserManagingPharmacistSection";
import { UserStoreAssignmentHistoryTab } from "./UserStoreAssignmentHistoryTab";

export type UserDetailActorMode =
  | "vendor"
  | "corporation_admin"
  | "corporation_viewer"
  | "store_admin";

type DetailTabKey = "stores" | "assignments" | "profile" | "qualifications" | "history";

export interface UserDetailStoreItem {
  store_id: string;
  store_name: string;
  store_key?: string | null;
  relationCategory: string | null;
  isStoreAdmin: boolean;
  isManagingPharmacist: boolean;
  isManageable: boolean;
}

export interface UserDetailTwoPaneProps {
  mode: UserDetailActorMode;
  corporationId?: string;
  userId: string;
  staffId: string;
  fullName: string;
  loginId: string | null;
  email: string | null;
  active: boolean;
  validUntil: string | null;
  corporationRole: "admin" | "viewer" | null;
  jobTitleName: string | null;
  jobTitles?: readonly JobTitle[];
  initialStoreId: string | null;
  targetAccess?: TenantAccountAccess;
  availableStores?: ReadonlyArray<{ id: string; name: string; store_key?: string | null }>;
  affiliatedStoreIds?: readonly string[];
  managedStoreIds?: readonly string[];
  qualifications?: readonly Qualification[];
  appointments?: readonly StaffAppointment[];
  relations?: readonly StaffRelation[];
  /** 配属履歴。 */
  assignmentHistory?: readonly StaffRelationHistory[];
  assignmentHistoryError?: string | null;
  /** 管理薬剤師就任履歴（配属履歴タブに読み取り専用で併記する）。 */
  appointmentHistory?: readonly StaffAppointmentHistory[];
  appointmentHistoryStatus?: "loading" | "error";
  securityOfficer?: StatutoryPostAssignment | null;
  auditLogs?: readonly PermissionAuditLog[];
  isSubDataLoading?: boolean;
  subDataError?: string | null;
  onMutated?: () => void;
}

type StoreScopedOperation = Exclude<TenantOperation, "personal_settings_manage">;

const STORE_OPERATION_LABELS: Record<StoreScopedOperation, string> = {
  medication_history_read: "薬歴閲覧",
  medication_history_write: "薬歴記載",
  medication_history_confirm: "薬歴確定",
  store_settings_manage: "店舗設定管理",
};

const STORE_OPERATIONS = Object.keys(STORE_OPERATION_LABELS) as StoreScopedOperation[];

const RELATION_CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "regular", label: "通常配属" },
  { value: "support", label: "応援" },
  { value: "intern", label: "実習・研修" },
  { value: "other", label: "その他" },
];

const QUALIFICATION_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "薬剤師", label: "薬剤師" },
  { value: "保険薬剤師", label: "保険薬剤師" },
  { value: "登録販売者", label: "登録販売者" },
  { value: "管理栄養士", label: "管理栄養士" },
  { value: "栄養士", label: "栄養士" },
  { value: "その他", label: "その他（自由入力）" },
];

const STANDARD_QUALIFICATION_KINDS = new Set([
  "薬剤師",
  "保険薬剤師",
  "登録販売者",
  "管理栄養士",
  "栄養士",
]);

function formatDatetimeLocalToTokyoIso(raw: string): string | undefined {
  const trimmed = raw.trim();
  if (!trimmed) return undefined;
  if (/[+-]\d{2}:\d{2}|Z$/i.test(trimmed)) return trimmed;
  return trimmed.length === 16 ? `${trimmed}:00+09:00` : `${trimmed}+09:00`;
}

const CORP_ROLE_OPTIONS: readonly SelectOption[] = [
  { value: "none", label: "法人権限なし" },
  { value: "corporation_admin", label: "法人管理者" },
  { value: "corporation_viewer", label: "法人一般者（閲覧専用）" },
];

function todayIsoDate(): string {
  return formatBusinessDateInTokyo();
}

function formatApiError(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function formatRelationCategory(category: string | null): string {
  switch (category) {
    case "regular":
      return "通常配属";
    case "support":
      return "応援";
    case "intern":
      return "実習";
    case "other":
      return "その他";
    default:
      return category ?? "所属";
  }
}

function formatQualificationKind(kind: string): string {
  switch (kind) {
    case "pharmacist":
      return "薬剤師";
    case "registered_seller":
      return "登録販売者";
    default:
      return kind;
  }
}

function formatCorpRoleLabel(role: "admin" | "viewer" | null): string {
  if (role === "admin") return "法人管理者";
  if (role === "viewer") return "法人一般者（閲覧専用）";
  return "法人権限なし";
}

function buildStoreItems(props: UserDetailTwoPaneProps): UserDetailStoreItem[] {
  const {
    mode,
    targetAccess,
    availableStores = [],
    affiliatedStoreIds = [],
    managedStoreIds = [],
    appointments = [],
    relations = [],
  } = props;

  const storeMetaMap = new Map<string, { name: string; store_key?: string | null }>();
  for (const store of availableStores) {
    storeMetaMap.set(store.id, { name: store.name, store_key: store.store_key });
  }
  for (const affiliated of targetAccess?.affiliated_stores ?? []) {
    if (!storeMetaMap.has(affiliated.id)) {
      storeMetaMap.set(affiliated.id, { name: affiliated.name });
    }
  }
  for (const perm of targetAccess?.permissions ?? []) {
    if (perm.store_id && !storeMetaMap.has(perm.store_id)) {
      storeMetaMap.set(perm.store_id, { name: perm.store_name ?? perm.store_id });
    }
  }

  const adminStoreIds = new Set(targetAccess?.managed_store_ids ?? []);
  const managingPharmacistStoreIds = new Set(appointments.map((appt) => appt.data.store_id));
  const relationByStore = new Map<string, StaffRelation>();
  for (const rel of relations) {
    if (rel.store_id) {
      relationByStore.set(rel.store_id, rel);
    }
  }
  const affiliatedByStore = new Map<
    string,
    NonNullable<TenantAccountAccess["affiliated_stores"]>[number]
  >();
  for (const affiliated of targetAccess?.affiliated_stores ?? []) {
    affiliatedByStore.set(affiliated.id, affiliated);
  }

  const orderedStoreIds: string[] = [];
  const pushId = (id: string | null | undefined) => {
    if (id && !orderedStoreIds.includes(id)) {
      orderedStoreIds.push(id);
    }
  };

  for (const affiliated of targetAccess?.affiliated_stores ?? []) pushId(affiliated.id);
  for (const id of affiliatedStoreIds) pushId(id);
  for (const perm of targetAccess?.permissions ?? []) pushId(perm.store_id);
  for (const id of targetAccess?.managed_store_ids ?? []) pushId(id);
  for (const rel of relations) pushId(rel.store_id);
  for (const appt of appointments) pushId(appt.data.store_id);
  if (props.initialStoreId) pushId(props.initialStoreId);

  const managedSet = new Set(managedStoreIds);

  return orderedStoreIds.map((storeId) => {
    const meta = storeMetaMap.get(storeId);
    const rel = relationByStore.get(storeId);
    const affiliated = affiliatedByStore.get(storeId);
    const isManageable =
      mode === "corporation_admin" ||
      mode === "vendor" ||
      (mode === "store_admin" && (affiliated?.editable ?? managedSet.has(storeId)));

    return {
      store_id: storeId,
      store_name: meta?.name ?? storeId,
      store_key: meta?.store_key ?? null,
      relationCategory: rel?.category ?? affiliated?.assignment_categories?.[0] ?? null,
      isStoreAdmin: adminStoreIds.has(storeId),
      isManagingPharmacist: managingPharmacistStoreIds.has(storeId),
      isManageable,
    };
  });
}

/** ユーザー詳細の2ペイン設定画面骨格（所属店舗一覧×選択店舗設定）。 */
export function UserDetailTwoPane(props: UserDetailTwoPaneProps) {
  const {
    mode,
    corporationId,
    userId,
    staffId,
    fullName,
    loginId,
    email,
    active,
    validUntil,
    corporationRole,
    jobTitleName,
    jobTitles = [],
    initialStoreId,
    targetAccess,
    availableStores = [],
    qualifications = [],
    appointments = [],
    relations = [],
    assignmentHistory,
    assignmentHistoryError,
    appointmentHistory,
    appointmentHistoryStatus,
    securityOfficer,
    auditLogs = [],
    isSubDataLoading = false,
    subDataError = null,
    onMutated,
  } = props;

  const isCorpAdmin = mode === "corporation_admin";
  const isVendor = mode === "vendor";
  const isViewer = mode === "corporation_viewer";
  const isStoreAdmin = mode === "store_admin";
  const canViewQualifications = isCorpAdmin || isViewer || isVendor;
  const canManageVendorOrCorp = isCorpAdmin || isVendor;
  const vendorCorporationId = isVendor ? corporationId : undefined;
  const showAssignmentHistory = Boolean(vendorCorporationId) || assignmentHistory !== undefined;
  const showAssignmentAddEntry = isCorpAdmin && !showAssignmentHistory;

  const [activeTab, setActiveTab] = useState<DetailTabKey>("stores");

  // 配属履歴タブが存在しない状態では選択タブを戻す（対象切替直後など）。
  useEffect(() => {
    if (activeTab === "assignments" && !showAssignmentHistory) {
      setActiveTab("stores");
    }
  }, [activeTab, showAssignmentHistory]);
  const [selectedStoreId, setSelectedStoreId] = useState<string | null>(initialStoreId);

  useEffect(() => {
    setSelectedStoreId(initialStoreId);
  }, [initialStoreId]);

  const handleSelectStore = (storeId: string) => {
    setSelectedStoreId(storeId);
    setWarningMessages([]);
    setActionMessage(null);
    setActionError(null);
  };

  const storeItems = useMemo(() => buildStoreItems(props), [props]);

  const selectedStore = useMemo(
    () => storeItems.find((item) => item.store_id === selectedStoreId) ?? null,
    [storeItems, selectedStoreId],
  );

  const hasPharmacistQualification = useMemo(
    () => qualifications.some((q) => q.kind === "薬剤師" || q.kind === "pharmacist"),
    [qualifications],
  );
  const hasInsurancePharmacistQualification = useMemo(
    () => qualifications.some((q) => q.kind === "保険薬剤師" || q.kind === "insurance_pharmacist"),
    [qualifications],
  );

  const isSecurityOfficer = Boolean(securityOfficer?.active && securityOfficer.user_id === userId);

  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [warningMessages, setWarningMessages] = useState<string[]>([]);
  const [isMutating, setIsMutating] = useState(false);

  // パスワード再設定フォーム
  const [showResetPassword, setShowResetPassword] = useState(false);
  const [newPassword, setNewPassword] = useState("");

  // 所属・応援追加フォーム
  const [showAddStore, setShowAddStore] = useState(false);
  const [addStoreId, setAddStoreId] = useState<string>(availableStores[0]?.id ?? "");
  const [addCategory, setAddCategory] = useState<"regular" | "support" | "intern" | "other">(
    "support",
  );
  const [addValidFrom, setAddValidFrom] = useState(todayIsoDate);
  const [addValidTo, setAddValidTo] = useState("");

  useEffect(() => {
    if (!addStoreId && availableStores.length > 0) {
      setAddStoreId(availableStores[0].id);
    }
  }, [addStoreId, availableStores]);

  // 店舗権限編集フォーム（権限ごとの有効期間を保持・変更分のみ更新）
  const [selectedOps, setSelectedOps] = useState<TenantOperation[]>([]);
  const [opDates, setOpDates] = useState<
    Partial<Record<StoreScopedOperation, { valid_from: string; valid_to: string }>>
  >({});
  const [dirtyDateOps, setDirtyDateOps] = useState<Set<StoreScopedOperation>>(() => new Set());

  useEffect(() => {
    if (!selectedStoreId || !targetAccess) {
      setSelectedOps([]);
      setOpDates({});
      setDirtyDateOps(new Set());
      return;
    }
    const existing = targetAccess.permissions.filter((p) => p.store_id === selectedStoreId);
    setSelectedOps(existing.map((p) => p.operation));
    const nextDates: Partial<
      Record<StoreScopedOperation, { valid_from: string; valid_to: string }>
    > = {};
    for (const perm of existing) {
      if (perm.operation !== "personal_settings_manage") {
        nextDates[perm.operation] = {
          valid_from: perm.valid_from ?? "",
          valid_to: perm.valid_to ?? "",
        };
      }
    }
    setOpDates(nextDates);
    setDirtyDateOps(new Set());
  }, [selectedStoreId, targetAccess]);

  // 法人権限変更
  const [nextCorpRole, setNextCorpRole] = useState<
    "corporation_admin" | "corporation_viewer" | "none"
  >(
    corporationRole === "admin"
      ? "corporation_admin"
      : corporationRole === "viewer"
        ? "corporation_viewer"
        : "none",
  );
  useEffect(() => {
    setNextCorpRole(
      corporationRole === "admin"
        ? "corporation_admin"
        : corporationRole === "viewer"
          ? "corporation_viewer"
          : "none",
    );
  }, [corporationRole]);

  // 職種変更
  const [nextJobTitleId, setNextJobTitleId] = useState<string>(targetAccess?.job_title_id ?? "");
  useEffect(() => {
    setNextJobTitleId(targetAccess?.job_title_id ?? "");
  }, [targetAccess?.job_title_id]);

  // 資格・免許登録フォーム
  const [qualKind, setQualKind] = useState("薬剤師");
  const [qualCustomKind, setQualCustomKind] = useState("");
  const [qualIdentifier, setQualIdentifier] = useState("");
  const [qualExpYears, setQualExpYears] = useState("0");
  const [qualValidFrom, setQualValidFrom] = useState(todayIsoDate);
  const [qualValidTo, setQualValidTo] = useState("");

  // 資格・免許訂正フォーム
  const [editingQualId, setEditingQualId] = useState<string | null>(null);
  const [editQualKind, setEditQualKind] = useState("薬剤師");
  const [editQualCustomKind, setEditQualCustomKind] = useState("");
  const [editQualIdentifier, setEditQualIdentifier] = useState("");
  const [editQualExpYears, setEditQualExpYears] = useState("0");
  const [editQualValidFrom, setEditQualValidFrom] = useState(todayIsoDate);
  const [editQualValidTo, setEditQualValidTo] = useState("");

  // 履歴タブ 記録時点照会（recorded_as_of）
  const [auditAsOf, setAuditAsOf] = useState(todayIsoDate);
  const [auditRecordedAsOf, setAuditRecordedAsOf] = useState("");
  const [auditQualifications, setAuditQualifications] = useState<Qualification[] | null>(null);
  const [auditRelations, setAuditRelations] = useState<StaffRelation[] | null>(null);
  const [isAuditLoading, setIsAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const runMutation = async (fn: () => Promise<void>, successText: string) => {
    setActionError(null);
    setActionMessage(null);
    setIsMutating(true);
    try {
      await fn();
      setActionMessage(successText);
      onMutated?.();
    } catch (error) {
      setActionError(formatApiError(error, "更新処理に失敗しました。"));
    } finally {
      setIsMutating(false);
    }
  };

  const handleDeactivate = async () => {
    if (!staffId) return;
    await runMutation(async () => {
      await deactivateStaff(staffId);
    }, "ユーザーを利用停止にしました。");
  };

  const handleResetPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (!staffId || !newPassword.trim()) {
      setActionError("新しいパスワードを入力してください。");
      return;
    }
    await runMutation(async () => {
      await resetStaffPassword(staffId, newPassword);
      setNewPassword("");
      setShowResetPassword(false);
    }, "パスワードを再設定しました。");
  };

  const handleAddStoreRelation = async (e: FormEvent) => {
    e.preventDefault();
    if (!staffId || !addStoreId) {
      setActionError("追加する店舗を選択してください。");
      return;
    }
    await runMutation(async () => {
      await registerStaffRelation(staffId, {
        kind: "assignment",
        store_id: addStoreId,
        category: addCategory,
        valid_from: addValidFrom,
        valid_to: addValidTo.trim() || null,
      });
      setSelectedStoreId(addStoreId);
      setShowAddStore(false);
    }, "店舗・応援を追加しました。");
  };

  const handleToggleStoreAdmin = async () => {
    if (!selectedStore) return;
    if (selectedStore.isStoreAdmin) {
      await runMutation(async () => {
        await revokeStoreAdmin(userId, selectedStore.store_id);
      }, `${selectedStore.store_name}の店舗管理者権限を剥奪しました。`);
    } else {
      await runMutation(async () => {
        await grantStoreAdmin(userId, selectedStore.store_id);
      }, `${selectedStore.store_name}の店舗管理者権限を付与しました。`);
    }
  };

  const handleSyncStorePermissions = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedStore || !targetAccess) return;
    await runMutation(async () => {
      const storeScopedOps = selectedOps.filter(
        (op): op is StoreScopedOperation =>
          op !== "personal_settings_manage" && (isCorpAdmin || op !== "store_settings_manage"),
      );
      const existingByOp = new Map(
        targetAccess.permissions
          .filter((p) => p.store_id === selectedStore.store_id)
          .map((p) => [p.operation, p] as const),
      );
      const nextStorePermissions: DirectPermissionInput[] = storeScopedOps.map((op) => {
        if (dirtyDateOps.has(op)) {
          const edited = opDates[op];
          return {
            target_scope: "store",
            store_id: selectedStore.store_id,
            operation: op,
            valid_from: edited?.valid_from.trim() || null,
            valid_to: edited?.valid_to.trim() || null,
          };
        }
        const existing = existingByOp.get(op);
        return {
          target_scope: "store",
          store_id: selectedStore.store_id,
          operation: op,
          ...(existing?.valid_from !== undefined ? { valid_from: existing.valid_from } : {}),
          ...(existing?.valid_to !== undefined ? { valid_to: existing.valid_to } : {}),
        };
      });
      await syncAccountPermissions(userId, {
        scope_store_id: selectedStore.store_id,
        permissions: nextStorePermissions,
      });
    }, `${selectedStore.store_name}の店舗権限を同期保存しました。`);
  };

  const handleUpdateCorpRole = async (e: FormEvent) => {
    e.preventDefault();
    await runMutation(async () => {
      await setCorporationRole(userId, nextCorpRole);
    }, "法人権限を更新しました。");
  };

  const handleUpdateJobTitle = async (e: FormEvent) => {
    e.preventDefault();
    await runMutation(async () => {
      const value = nextJobTitleId || null;
      if (isVendor) {
        if (!corporationId) {
          throw new Error("法人IDが不明なため職種を更新できません。");
        }
        await setVendorAccountJobTitle(corporationId, userId, value);
      } else {
        await setAccountJobTitle(userId, value);
      }
    }, "職種を更新しました。");
  };

  const handleToggleSecurityOfficer = async () => {
    if (!staffId) return;
    if (isSecurityOfficer) {
      await runMutation(async () => {
        if (isVendor) {
          if (!corporationId) {
            throw new Error("法人IDが不明なため情報セキュリティ責任者を解除できません。");
          }
          await clearVendorStatutoryPost(corporationId, "security_officer");
        } else {
          await clearStatutoryPost("security_officer");
        }
      }, "情報セキュリティ責任者の任命を解除しました。");
    } else {
      await runMutation(async () => {
        if (isVendor) {
          if (!corporationId) {
            throw new Error("法人IDが不明なため情報セキュリティ責任者を任命できません。");
          }
          await assignVendorStatutoryPost(corporationId, "security_officer", { staff_id: staffId });
        } else {
          await assignStatutoryPost("security_officer", { staff_id: staffId });
        }
      }, "情報セキュリティ責任者に任命しました。");
    }
  };

  const handleRegisterQualification = async (e: FormEvent) => {
    e.preventDefault();
    const resolvedKind = qualKind === "その他" ? qualCustomKind.trim() : qualKind;
    if (!resolvedKind) {
      setActionError("資格名を入力してください。");
      return;
    }
    if (!staffId || !qualIdentifier.trim()) {
      setActionError("登録番号を入力してください。");
      return;
    }
    await runMutation(async () => {
      const payload = {
        kind: resolvedKind,
        identifier: qualIdentifier.trim(),
        experience_years: Number(qualExpYears) || 0,
        valid_from: qualValidFrom,
        valid_to: qualValidTo.trim() || null,
      };
      if (isVendor) {
        if (!corporationId) {
          throw new Error("法人IDが不明なため資格・免許を登録できません。");
        }
        await registerVendorStaffQualification(corporationId, staffId, payload);
      } else {
        await registerStaffQualification(staffId, payload);
      }
      setQualCustomKind("");
      setQualIdentifier("");
      setQualValidTo("");
    }, "資格・免許を登録しました。");
  };

  const openEditQualification = (q: Qualification) => {
    setEditingQualId(q.id);
    if (STANDARD_QUALIFICATION_KINDS.has(q.kind)) {
      setEditQualKind(q.kind);
      setEditQualCustomKind("");
    } else {
      setEditQualKind("その他");
      setEditQualCustomKind(q.kind);
    }
    setEditQualIdentifier(q.identifier);
    setEditQualExpYears(String(q.experience_years));
    setEditQualValidFrom(q.valid_from);
    setEditQualValidTo(q.valid_to ?? "");
  };

  const handleCorrectQualification = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingQualId) return;
    const resolvedKind = editQualKind === "その他" ? editQualCustomKind.trim() : editQualKind;
    if (!resolvedKind) {
      setActionError("資格名を入力してください。");
      return;
    }
    if (!staffId || !editQualIdentifier.trim()) {
      setActionError("登録番号を入力してください。");
      return;
    }
    await runMutation(async () => {
      const payload = {
        kind: resolvedKind,
        identifier: editQualIdentifier.trim(),
        experience_years: Number(editQualExpYears) || 0,
        valid_from: editQualValidFrom,
        valid_to: editQualValidTo.trim() || null,
      };
      if (isVendor) {
        if (!corporationId) {
          throw new Error("法人IDが不明なため資格・免許を訂正できません。");
        }
        await correctVendorStaffQualification(corporationId, staffId, editingQualId, payload);
      } else {
        await correctStaffQualification(staffId, editingQualId, payload);
      }
      setEditingQualId(null);
    }, "資格・免許を訂正しました。");
  };

  const handleLookupAuditHistory = async (e: FormEvent) => {
    e.preventDefault();
    if (!staffId || !auditAsOf) return;
    if (isVendor && !corporationId) {
      setAuditError("法人IDが不明なため記録時点履歴を照会できません。");
      return;
    }
    setAuditError(null);
    setIsAuditLoading(true);
    try {
      const recordedAsOfIso = formatDatetimeLocalToTokyoIso(auditRecordedAsOf);
      if (isVendor) {
        const items = await fetchVendorStaffQualifications(
          corporationId ?? "",
          staffId,
          auditAsOf,
          undefined,
          recordedAsOfIso,
        );
        setAuditQualifications(items);
        setAuditRelations(null);
      } else {
        const [qualItems, relItems] = await Promise.all([
          fetchStaffQualifications(staffId, auditAsOf, undefined, recordedAsOfIso),
          fetchStaffRelations(staffId, auditAsOf, undefined, recordedAsOfIso),
        ]);
        setAuditQualifications(qualItems);
        setAuditRelations(relItems);
      }
    } catch (error) {
      setAuditError(formatApiError(error, "記録時点履歴の取得に失敗しました。"));
    } finally {
      setIsAuditLoading(false);
    }
  };

  const canManageSelectedStore = Boolean(
    selectedStore?.isManageable && (isCorpAdmin || isStoreAdmin),
  );

  const availableStoreOptions: SelectOption[] = availableStores.map((st) => ({
    value: st.id,
    label: st.store_key ? `${st.name}（${st.store_key}）` : st.name,
  }));

  const storeNameById = useMemo(
    () => new Map(availableStores.map((st) => [st.id, st.name])),
    [availableStores],
  );
  const contractRelations = useMemo(
    () => relations.filter((rel) => rel.store_id === null),
    [relations],
  );
  const currentEmploymentCategory =
    contractRelations.length > 0 ? contractRelations[contractRelations.length - 1].category : null;
  const selectedStoreAssignments = useMemo(
    () => (selectedStore ? relations.filter((rel) => rel.store_id === selectedStore.store_id) : []),
    [relations, selectedStore],
  );
  const assignmentHistoryById = useMemo(
    () => new Map((assignmentHistory ?? []).map((history) => [history.id, history])),
    [assignmentHistory],
  );
  const selectedStoreAppointments = useMemo(
    () =>
      selectedStore
        ? appointments.filter((appt) => appt.data.store_id === selectedStore.store_id)
        : [],
    [appointments, selectedStore],
  );

  const userAuditLogs = useMemo(
    () => auditLogs.filter((log) => log.target_user_id === userId),
    [auditLogs, userId],
  );

  const storesTabContent = (
    <div {...stylex.props(s.twoPaneGrid)}>
      {/* 左ペイン: 所属・利用店舗一覧 */}
      <section aria-labelledby="user-stores-pane-heading" {...stylex.props(s.pane)}>
        <div {...stylex.props(s.paneHeader)}>
          <h3 id="user-stores-pane-heading" {...stylex.props(s.paneHeading)}>
            所属・利用店舗一覧
          </h3>
          {vendorCorporationId && (
            <Button
              type="button"
              variant="outlined"
              size="sm"
              onClick={() => setActiveTab("assignments")}
            >
              配属履歴タブを開く
            </Button>
          )}
          {showAssignmentAddEntry && availableStoreOptions.length > 0 && (
            <Button variant="outlined" size="sm" onClick={() => setShowAddStore((prev) => !prev)}>
              {showAddStore ? "閉じる" : "店舗・応援を追加"}
            </Button>
          )}
        </div>

        {showAddStore && showAssignmentAddEntry && (
          <form onSubmit={handleAddStoreRelation} {...stylex.props(s.sectionCard)}>
            <h4 {...stylex.props(s.sectionHeading)}>所属・応援の追加</h4>
            <Select
              label="対象店舗"
              items={availableStoreOptions}
              value={addStoreId}
              onValueChange={(val) => {
                if (typeof val === "string") setAddStoreId(val);
              }}
            />
            <Select
              label="区分"
              items={RELATION_CATEGORY_OPTIONS}
              value={addCategory}
              onValueChange={(val) => {
                if (val === "regular" || val === "support" || val === "intern" || val === "other") {
                  setAddCategory(val);
                }
              }}
            />
            <div {...stylex.props(s.formRow)}>
              <TextField
                label="開始日"
                type="date"
                value={addValidFrom}
                onValueChange={setAddValidFrom}
                required
              />
              <TextField
                label="終了日（任意）"
                type="date"
                value={addValidTo}
                onValueChange={setAddValidTo}
              />
            </div>
            <Button type="submit" disabled={isMutating}>
              追加を保存
            </Button>
          </form>
        )}

        {storeItems.length === 0 ? (
          <div {...stylex.props(s.emptyState)}>所属・利用店舗がまだ登録されていません。</div>
        ) : (
          <ul {...stylex.props(s.storeList)}>
            {storeItems.map((item) => {
              const isSelected = item.store_id === selectedStoreId;
              return (
                <li key={item.store_id}>
                  <button
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleSelectStore(item.store_id)}
                    {...stylex.props(s.storeButton, isSelected && s.storeButtonSelected)}
                  >
                    <div {...stylex.props(s.storeTitleRow)}>
                      <span>{item.store_name}</span>
                      {item.store_key && <span>{item.store_key}</span>}
                    </div>
                    <div {...stylex.props(s.badgeRow)}>
                      {item.relationCategory && (
                        <Badge tone="neutral">
                          {formatRelationCategory(item.relationCategory)}
                        </Badge>
                      )}
                      {item.isStoreAdmin && <Badge tone="success">店舗管理者</Badge>}
                      {item.isManagingPharmacist && <Badge tone="success">管理薬剤師</Badge>}
                      {!item.isManageable && (
                        <Badge tone="neutral">
                          {isStoreAdmin ? "管理対象外（閲覧のみ）" : "閲覧のみ"}
                        </Badge>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* 右ペイン: 選択中店舗の設定 */}
      <section aria-labelledby="selected-store-pane-heading" {...stylex.props(s.pane)}>
        <h3 id="selected-store-pane-heading" {...stylex.props(s.paneHeading)}>
          選択中店舗の設定
        </h3>

        {!selectedStore ? (
          <div {...stylex.props(s.emptyState)}>
            左の一覧から店舗を選択すると、対象店舗の権限・役職を設定できます。
          </div>
        ) : (
          <>
            <div {...stylex.props(s.paneHeader)}>
              <div>
                <strong>{selectedStore.store_name}</strong>{" "}
                <span {...stylex.props(s.mutedText)}>（{selectedStore.store_id}）</span>
              </div>
              <div {...stylex.props(s.badgeRow)}>
                {selectedStore.isStoreAdmin && <Badge tone="success">店舗管理者</Badge>}
                {selectedStore.isManagingPharmacist && <Badge tone="success">管理薬剤師</Badge>}
              </div>
            </div>

            {isViewer && (
              <Alert tone="info">
                法人一般者（閲覧専用）のため、対象店舗の設定変更は行えません。
              </Alert>
            )}

            {isStoreAdmin && !selectedStore.isManageable && (
              <Alert tone="info">
                この店舗は管理対象外のため閲覧のみです。権限や役職の変更はできません。
              </Alert>
            )}

            {/* 選択中店舗の現在配属と配属履歴への導線 */}
            {(isCorpAdmin || isViewer || vendorCorporationId) && staffId && (
              <div {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.sectionHeading)}>現在配属</h4>
                <p {...stylex.props(s.mutedText)}>
                  配属の登録・訂正・終了・異動・取消は「配属履歴」タブで行います。
                </p>
                {vendorCorporationId &&
                props.relations === undefined ? null : selectedStoreAssignments.length === 0 ? (
                  <p {...stylex.props(s.mutedText)}>この店舗への有効な配属記録はありません。</p>
                ) : (
                  <ul {...stylex.props(s.storeList)}>
                    {selectedStoreAssignments.map((rel) => (
                      <li key={rel.id}>
                        {formatRelationCategory(rel.category)} /{" "}
                        {formatValidityPeriod(
                          rel.valid_from,
                          assignmentHistoryById.get(rel.id)?.effective_valid_to ?? rel.valid_to,
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {!isVendor && showAssignmentHistory && (
                  <div>
                    <Button
                      type="button"
                      variant="outlined"
                      size="sm"
                      onClick={() => setActiveTab("assignments")}
                    >
                      配属履歴タブを開く
                    </Button>
                  </div>
                )}
              </div>
            )}

            {/* 店舗管理者権限 */}
            <div {...stylex.props(s.sectionCard)}>
              <h4 {...stylex.props(s.sectionHeading)}>店舗管理者権限</h4>
              <p {...stylex.props(s.mutedText)}>
                現在の状態: {selectedStore.isStoreAdmin ? "付与済み" : "未付与"}
              </p>
              {isCorpAdmin && (
                <div>
                  <Button
                    variant={selectedStore.isStoreAdmin ? "outlined" : "filled"}
                    disabled={isMutating}
                    onClick={handleToggleStoreAdmin}
                  >
                    {selectedStore.isStoreAdmin ? "店舗管理者を剥奪" : "店舗管理者を付与"}
                  </Button>
                </div>
              )}
            </div>

            {/* 管理薬剤師・要件評価（法人管理者・法人一般者） */}
            {warningMessages.length > 0 && (
              <Alert tone="info">要件警告: {warningMessages.join(" / ")}</Alert>
            )}
            {(isCorpAdmin || isViewer) && staffId && (
              <UserManagingPharmacistSection
                key={`managing-${selectedStore.store_id}`}
                staffId={staffId}
                storeId={selectedStore.store_id}
                storeName={selectedStore.store_name}
                canEdit={isCorpAdmin}
                isMutating={isMutating}
                today={todayIsoDate()}
                hasPharmacistQualification={hasPharmacistQualification}
                appointments={selectedStoreAppointments}
                onOpenQualificationsTab={() => setActiveTab("qualifications")}
                onWarnings={setWarningMessages}
                runMutation={runMutation}
              />
            )}

            {/* 店舗権限設定 */}
            {targetAccess && (
              <form onSubmit={handleSyncStorePermissions} {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.sectionHeading)}>店舗権限設定</h4>
                {canViewQualifications && !hasInsurancePharmacistQualification && (
                  <Alert tone="info">
                    「薬歴確定」など保険薬剤師資格が必要な業務権限には有効な保険薬剤師の資格登録が必要です。{" "}
                    <Button variant="text" size="sm" onClick={() => setActiveTab("qualifications")}>
                      資格・免許タブを開く
                    </Button>
                  </Alert>
                )}
                <div {...stylex.props(s.checkboxGrid)}>
                  {STORE_OPERATIONS.map((op) => {
                    const checked = selectedOps.includes(op);
                    const opDisabled =
                      !canManageSelectedStore ||
                      isMutating ||
                      (op === "store_settings_manage" &&
                        (!isCorpAdmin || !selectedStore.isStoreAdmin));
                    const range = opDates[op] ?? { valid_from: "", valid_to: "" };
                    return (
                      <div key={op} {...stylex.props(s.sectionCard)}>
                        <Checkbox
                          label={STORE_OPERATION_LABELS[op]}
                          checked={checked}
                          disabled={opDisabled}
                          onCheckedChange={(next) => {
                            setSelectedOps((prev) =>
                              next
                                ? prev.includes(op)
                                  ? prev
                                  : [...prev, op]
                                : prev.filter((item) => item !== op),
                            );
                          }}
                        />
                        {checked && (
                          <div {...stylex.props(s.formRow)}>
                            <TextField
                              label={`${STORE_OPERATION_LABELS[op]} 開始日`}
                              type="date"
                              value={range.valid_from}
                              disabled={opDisabled}
                              onValueChange={(value) => {
                                setOpDates((prev) => ({
                                  ...prev,
                                  [op]: { ...range, valid_from: value },
                                }));
                                setDirtyDateOps((prev) => new Set(prev).add(op));
                              }}
                            />
                            <TextField
                              label={`${STORE_OPERATION_LABELS[op]} 終了日（任意）`}
                              type="date"
                              value={range.valid_to}
                              disabled={opDisabled}
                              onValueChange={(value) => {
                                setOpDates((prev) => ({
                                  ...prev,
                                  [op]: { ...range, valid_to: value },
                                }));
                                setDirtyDateOps((prev) => new Set(prev).add(op));
                              }}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                {canManageSelectedStore && (
                  <div>
                    <Button type="submit" disabled={isMutating}>
                      店舗権限を同期保存
                    </Button>
                  </div>
                )}
              </form>
            )}
          </>
        )}
      </section>
    </div>
  );

  const profileTabContent = (
    <div {...stylex.props(s.pane)}>
      <h3 {...stylex.props(s.paneHeading)}>基本情報・法人権限</h3>
      <dl>
        <dt>ユーザーID</dt>
        <dd>{userId}</dd>
        <dt>職員ID</dt>
        <dd>{staffId || "未連携"}</dd>
        <dt>ログインID / メールアドレス</dt>
        <dd>
          {loginId ?? "未設定"} / {email ?? "未設定"}
        </dd>
        <dt>職種</dt>
        <dd>{jobTitleName ?? "未設定"}</dd>
        <dt>雇用区分</dt>
        <dd>{currentEmploymentCategory ?? "未登録"}</dd>
        <dt>情報セキュリティ責任者</dt>
        <dd>{isSecurityOfficer ? "任命済み" : "未任命"}</dd>
      </dl>

      {(isCorpAdmin || isViewer) && staffId && (
        <UserEmploymentContractSection
          staffId={staffId}
          canEdit={isCorpAdmin}
          isMutating={isMutating}
          today={todayIsoDate()}
          contracts={contractRelations}
          onValidationError={setActionError}
          runMutation={runMutation}
        />
      )}

      {canManageVendorOrCorp && jobTitles.length > 0 && (
        <form onSubmit={handleUpdateJobTitle} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>職種設定</h4>
          <Select
            label="職種"
            items={[
              { value: "", label: "未設定" },
              ...jobTitles.map((jt) => ({ value: jt.id, label: jt.name })),
            ]}
            value={nextJobTitleId}
            onValueChange={(val) => {
              if (typeof val === "string") setNextJobTitleId(val);
            }}
          />
          <div>
            <Button type="submit" disabled={isMutating}>
              職種を更新
            </Button>
          </div>
        </form>
      )}

      {canManageVendorOrCorp && staffId && (
        <div {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>情報セキュリティ責任者</h4>
          <p {...stylex.props(s.mutedText)}>
            現在の状態: {isSecurityOfficer ? "任命済み" : "未任命"}
          </p>
          <div>
            <Button
              type="button"
              variant={isSecurityOfficer ? "outlined" : "filled"}
              disabled={isMutating}
              onClick={handleToggleSecurityOfficer}
            >
              {isSecurityOfficer ? "情報セキュリティ責任者を解除" : "情報セキュリティ責任者に任命"}
            </Button>
          </div>
        </div>
      )}

      {isCorpAdmin && (
        <form onSubmit={handleUpdateCorpRole} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>法人権限設定</h4>
          <Select
            label="法人ロール"
            items={CORP_ROLE_OPTIONS}
            value={nextCorpRole}
            onValueChange={(val) => {
              if (val === "corporation_admin" || val === "corporation_viewer" || val === "none") {
                setNextCorpRole(val);
              }
            }}
          />
          <div>
            <Button type="submit" disabled={isMutating}>
              法人権限を更新
            </Button>
          </div>
        </form>
      )}
    </div>
  );

  const qualificationsTabContent = (
    <div {...stylex.props(s.root)}>
      <div {...stylex.props(s.pane)}>
        <h3 {...stylex.props(s.paneHeading)}>資格・免許</h3>
        {isStoreAdmin ? (
          <Alert tone="info">
            資格・免許の詳細管理は法人管理者またはベンダー権限で参照できます。
          </Alert>
        ) : (
          <>
            {canManageVendorOrCorp && staffId && (
              <form onSubmit={handleRegisterQualification} {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.sectionHeading)}>資格・免許を登録</h4>
                <div {...stylex.props(s.formRow)}>
                  <Select
                    label="資格種別"
                    items={QUALIFICATION_KIND_OPTIONS}
                    value={qualKind}
                    onValueChange={(val) => {
                      if (typeof val === "string") setQualKind(val);
                    }}
                    style={formFieldWidths.compactSelect}
                  />
                  {qualKind === "その他" && (
                    <TextField
                      label="資格名（自由入力）"
                      value={qualCustomKind}
                      onValueChange={setQualCustomKind}
                      style={formFieldWidths.referenceCode}
                      required
                    />
                  )}
                  <TextField
                    label="登録番号"
                    value={qualIdentifier}
                    onValueChange={setQualIdentifier}
                    style={formFieldWidths.referenceCode}
                    required
                  />
                  <TextField
                    label="経験年数"
                    type="number"
                    value={qualExpYears}
                    onValueChange={setQualExpYears}
                    style={formFieldWidths.twoDigitsNumber}
                    required
                  />
                </div>
                <div {...stylex.props(s.formRow)}>
                  <TextField
                    label="有効開始日"
                    type="date"
                    value={qualValidFrom}
                    onValueChange={setQualValidFrom}
                    style={formFieldWidths.date}
                    required
                  />
                  <TextField
                    label="有効終了日（任意）"
                    type="date"
                    value={qualValidTo}
                    onValueChange={setQualValidTo}
                    style={formFieldWidths.date}
                  />
                </div>
                <div>
                  <Button type="submit" disabled={isMutating}>
                    資格・免許を登録
                  </Button>
                </div>
              </form>
            )}
            {canManageVendorOrCorp && staffId && editingQualId && (
              <form onSubmit={handleCorrectQualification} {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.sectionHeading)}>資格・免許の訂正</h4>
                <div {...stylex.props(s.formRow)}>
                  <Select
                    label="訂正後の資格種別"
                    items={QUALIFICATION_KIND_OPTIONS}
                    value={editQualKind}
                    onValueChange={(val) => {
                      if (typeof val === "string") setEditQualKind(val);
                    }}
                    style={formFieldWidths.compactSelect}
                  />
                  {editQualKind === "その他" && (
                    <TextField
                      label="訂正後の資格名（自由入力）"
                      value={editQualCustomKind}
                      onValueChange={setEditQualCustomKind}
                      style={formFieldWidths.referenceCode}
                      required
                    />
                  )}
                  <TextField
                    label="訂正後の登録番号"
                    value={editQualIdentifier}
                    onValueChange={setEditQualIdentifier}
                    style={formFieldWidths.referenceCode}
                    required
                  />
                  <TextField
                    label="訂正後の経験年数"
                    type="number"
                    value={editQualExpYears}
                    onValueChange={setEditQualExpYears}
                    style={formFieldWidths.twoDigitsNumber}
                    required
                  />
                </div>
                <div {...stylex.props(s.formRow)}>
                  <TextField
                    label="訂正後の有効開始日"
                    type="date"
                    value={editQualValidFrom}
                    onValueChange={setEditQualValidFrom}
                    style={formFieldWidths.date}
                    required
                  />
                  <TextField
                    label="訂正後の有効終了日（任意）"
                    type="date"
                    value={editQualValidTo}
                    onValueChange={setEditQualValidTo}
                    style={formFieldWidths.date}
                  />
                </div>
                <div {...stylex.props(s.formRow)}>
                  <Button type="submit" disabled={isMutating}>
                    訂正を保存
                  </Button>
                  <Button
                    type="button"
                    variant="outlined"
                    disabled={isMutating}
                    onClick={() => setEditingQualId(null)}
                  >
                    キャンセル
                  </Button>
                </div>
              </form>
            )}
            {qualifications.length === 0 ? (
              <div {...stylex.props(s.emptyState)}>登録済みの資格・免許はありません。</div>
            ) : (
              <table {...stylex.props(s.table)}>
                <thead>
                  <tr>
                    <th {...stylex.props(s.th)}>種別</th>
                    <th {...stylex.props(s.th)}>登録番号</th>
                    <th {...stylex.props(s.th)}>経験年数</th>
                    <th {...stylex.props(s.th)}>有効期間</th>
                    {canManageVendorOrCorp && staffId && <th {...stylex.props(s.th)}>操作</th>}
                  </tr>
                </thead>
                <tbody>
                  {qualifications.map((q) => (
                    <tr key={q.id}>
                      <td {...stylex.props(s.td)}>{formatQualificationKind(q.kind)}</td>
                      <td {...stylex.props(s.td)}>{q.identifier}</td>
                      <td {...stylex.props(s.td)}>{q.experience_years}年</td>
                      <td {...stylex.props(s.td)}>
                        {q.valid_from} ～ {q.valid_to ?? "無期限"}
                      </td>
                      {canManageVendorOrCorp && staffId && (
                        <td {...stylex.props(s.td)}>
                          <Button
                            type="button"
                            variant="outlined"
                            size="sm"
                            disabled={isMutating}
                            onClick={() => openEditQualification(q)}
                          >
                            訂正
                          </Button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}
      </div>
      {staffId && (
        <ProfessionalDevelopmentPanel
          mode={mode === "corporation_viewer" ? "readonly" : "staff_manage"}
          staffId={staffId}
          corporationId={mode === "vendor" ? corporationId : undefined}
        />
      )}
      {staffId && canManageVendorOrCorp && (
        <StaffLeavePanel
          staffId={staffId}
          corporationId={mode === "vendor" ? corporationId : undefined}
          canEdit={canManageVendorOrCorp}
          stores={availableStores}
        />
      )}
      {staffId && (canManageVendorOrCorp || isViewer || isStoreAdmin) && (
        <FamilyPharmacistPanel
          key={`family-pharmacist-${corporationId ?? ""}-${staffId}`}
          staffId={staffId}
          corporationId={mode === "vendor" ? corporationId : undefined}
          assessMode={isCorpAdmin ? "admin" : isStoreAdmin ? "store-admin" : "readonly"}
          stores={availableStores}
        />
      )}
    </div>
  );

  const historyTabContent = (
    <div {...stylex.props(s.pane)}>
      <h3 {...stylex.props(s.paneHeading)}>履歴</h3>
      {relations.length > 0 && (
        <div {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>所属・応援履歴</h4>
          <table {...stylex.props(s.table)}>
            <thead>
              <tr>
                <th {...stylex.props(s.th)}>区分</th>
                <th {...stylex.props(s.th)}>店舗名</th>
                <th {...stylex.props(s.th)}>有効期間</th>
              </tr>
            </thead>
            <tbody>
              {relations.map((rel) => (
                <tr key={rel.id}>
                  <td {...stylex.props(s.td)}>{formatRelationCategory(rel.category)}</td>
                  <td {...stylex.props(s.td)}>
                    {rel.store_id ? (storeNameById.get(rel.store_id) ?? rel.store_id) : "未指定"}
                  </td>
                  <td {...stylex.props(s.td)}>
                    {rel.valid_from} ～ {rel.valid_to ?? "無期限"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {appointments.length > 0 && (
        <div {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>管理薬剤師任命履歴</h4>
          <table {...stylex.props(s.table)}>
            <thead>
              <tr>
                <th {...stylex.props(s.th)}>店舗名</th>
                <th {...stylex.props(s.th)}>有効期間</th>
                <th {...stylex.props(s.th)}>記録日時</th>
              </tr>
            </thead>
            <tbody>
              {appointments.map((appt) => (
                <tr key={appt.id}>
                  <td {...stylex.props(s.td)}>
                    {storeNameById.get(appt.data.store_id) ?? appt.data.store_id}
                  </td>
                  <td {...stylex.props(s.td)}>
                    {appt.data.valid_from} ～ {appt.data.valid_to ?? "無期限"}
                  </td>
                  <td {...stylex.props(s.td)}>{appt.recorded_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {canViewQualifications && staffId && (
        <form onSubmit={handleLookupAuditHistory} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>監査用 記録時点照会（recorded_as_of）</h4>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="有効基準日"
              type="date"
              value={auditAsOf}
              onValueChange={setAuditAsOf}
              style={formFieldWidths.date}
              required
            />
            <TextField
              label="記録時点（任意）"
              type="datetime-local"
              value={auditRecordedAsOf}
              onValueChange={setAuditRecordedAsOf}
              style={formFieldWidths.dateTime}
            />
          </div>
          <div {...stylex.props(s.formRow)}>
            <Button type="submit" variant="outlined" size="sm" disabled={isAuditLoading}>
              {isAuditLoading ? "照会中…" : "指定時点で照会"}
            </Button>
            {(auditQualifications !== null || auditRelations !== null) && (
              <Button
                type="button"
                variant="text"
                size="sm"
                onClick={() => {
                  setAuditQualifications(null);
                  setAuditRelations(null);
                  setAuditError(null);
                }}
              >
                条件をクリア
              </Button>
            )}
          </div>
          {auditError && <Alert tone="error">{auditError}</Alert>}
          {auditQualifications !== null &&
            (auditQualifications.length === 0 ? (
              <p {...stylex.props(s.mutedText)}>指定時点の資格記録はありません。</p>
            ) : (
              <table {...stylex.props(s.table)}>
                <thead>
                  <tr>
                    <th {...stylex.props(s.th)}>種別</th>
                    <th {...stylex.props(s.th)}>登録番号</th>
                    <th {...stylex.props(s.th)}>有効期間</th>
                    <th {...stylex.props(s.th)}>記録日時</th>
                  </tr>
                </thead>
                <tbody>
                  {auditQualifications.map((q) => (
                    <tr key={`${q.id}-${q.recorded_at}`}>
                      <td {...stylex.props(s.td)}>{formatQualificationKind(q.kind)}</td>
                      <td {...stylex.props(s.td)}>{q.identifier}</td>
                      <td {...stylex.props(s.td)}>
                        {q.valid_from} ～ {q.valid_to ?? "無期限"}
                      </td>
                      <td {...stylex.props(s.td)}>{q.recorded_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
          {auditRelations !== null &&
            (auditRelations.length === 0 ? (
              <p {...stylex.props(s.mutedText)}>指定時点の所属・配属記録はありません。</p>
            ) : (
              <table {...stylex.props(s.table)}>
                <thead>
                  <tr>
                    <th {...stylex.props(s.th)}>種別</th>
                    <th {...stylex.props(s.th)}>区分</th>
                    <th {...stylex.props(s.th)}>対象店舗</th>
                    <th {...stylex.props(s.th)}>有効期間</th>
                    <th {...stylex.props(s.th)}>記録日時</th>
                  </tr>
                </thead>
                <tbody>
                  {auditRelations.map((rel) => (
                    <tr key={`${rel.id}-${rel.recorded_at}`}>
                      <td {...stylex.props(s.td)}>
                        {rel.store_id === null ? "雇用契約" : "店舗配属"}
                      </td>
                      <td {...stylex.props(s.td)}>
                        {rel.store_id === null
                          ? rel.category
                          : formatRelationCategory(rel.category)}
                      </td>
                      <td {...stylex.props(s.td)}>
                        {rel.store_id
                          ? (storeNameById.get(rel.store_id) ?? rel.store_id)
                          : "法人全体"}
                      </td>
                      <td {...stylex.props(s.td)}>
                        {rel.valid_from} ～ {rel.valid_to ?? "無期限"}
                      </td>
                      <td {...stylex.props(s.td)}>{rel.recorded_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
        </form>
      )}

      <div {...stylex.props(s.sectionCard)}>
        <h4 {...stylex.props(s.sectionHeading)}>権限変更監査ログ</h4>
        {userAuditLogs.length === 0 ? (
          <p {...stylex.props(s.mutedText)}>該当ユーザーの監査ログはありません。</p>
        ) : (
          <table {...stylex.props(s.table)}>
            <thead>
              <tr>
                <th {...stylex.props(s.th)}>操作</th>
                <th {...stylex.props(s.th)}>権限</th>
                <th {...stylex.props(s.th)}>対象店舗</th>
                <th {...stylex.props(s.th)}>日時</th>
              </tr>
            </thead>
            <tbody>
              {userAuditLogs.map((log) => (
                <tr key={log.id}>
                  <td {...stylex.props(s.td)}>{log.action}</td>
                  <td {...stylex.props(s.td)}>{log.permission}</td>
                  <td {...stylex.props(s.td)}>
                    {log.store_id ? (storeNameById.get(log.store_id) ?? log.store_id) : "法人全体"}
                  </td>
                  <td {...stylex.props(s.td)}>{log.occurred_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );

  const assignmentsTabContent =
    assignmentHistory !== undefined ? (
      <UserStoreAssignmentHistoryTab
        key={JSON.stringify([corporationId, staffId])}
        staffId={staffId}
        vendorCorporationId={vendorCorporationId}
        assignmentHistory={assignmentHistory}
        appointmentHistory={appointmentHistory ?? []}
        appointmentHistoryStatus={appointmentHistoryStatus}
        availableStoreOptions={availableStoreOptions}
        storeNameById={storeNameById}
        canEdit={isCorpAdmin || Boolean(vendorCorporationId)}
        isMutating={isMutating}
        today={todayIsoDate()}
        runMutation={runMutation}
      />
    ) : assignmentHistoryError ? (
      <Alert tone="error">{assignmentHistoryError}</Alert>
    ) : (
      <Spinner label="配属履歴を読み込み中…" showLabel />
    );

  const tabItems: readonly TabItem[] = [
    { value: "stores", label: "所属・店舗設定", content: storesTabContent },
    ...(showAssignmentHistory
      ? [
          {
            value: "assignments",
            label: "配属履歴",
            content: assignmentsTabContent,
          } as TabItem,
        ]
      : []),
    { value: "profile", label: "基本情報・法人権限", content: profileTabContent },
    { value: "qualifications", label: "資格・免許", content: qualificationsTabContent },
    { value: "history", label: "履歴", content: historyTabContent },
  ];

  return (
    <div {...stylex.props(s.root)}>
      {/* 上部サマリー */}
      <section aria-labelledby="user-summary-heading" {...stylex.props(s.summaryCard)}>
        <div {...stylex.props(s.summaryHeader)}>
          <div {...stylex.props(s.summaryTitleGroup)}>
            <h2 id="user-summary-heading" {...stylex.props(s.summaryName)}>
              {fullName}
            </h2>
            <Badge tone={active ? "success" : "danger"}>{active ? "有効" : "無効"}</Badge>
            <Badge tone="neutral">{formatCorpRoleLabel(corporationRole)}</Badge>
            {isSecurityOfficer && <Badge tone="success">情報セキュリティ責任者</Badge>}
            {canViewQualifications && (
              <>
                {hasPharmacistQualification && <Badge tone="success">薬剤師資格あり</Badge>}
                {hasInsurancePharmacistQualification && (
                  <Badge tone="success">保険薬剤師資格あり</Badge>
                )}
                {!hasPharmacistQualification && !hasInsurancePharmacistQualification && (
                  <Badge tone="neutral">資格未登録/未取得</Badge>
                )}
              </>
            )}
          </div>
          {isCorpAdmin && staffId && (
            <div {...stylex.props(s.summaryActions)}>
              <Button
                variant="outlined"
                size="sm"
                onClick={() => setShowResetPassword((prev) => !prev)}
              >
                パスワード再設定
              </Button>
              {active && (
                <Button
                  variant="outlined"
                  size="sm"
                  disabled={isMutating}
                  onClick={handleDeactivate}
                >
                  利用停止
                </Button>
              )}
            </div>
          )}
        </div>

        <div {...stylex.props(s.summaryMeta)}>
          <span>ログインID: {loginId ?? "未設定"}</span>
          <span>メール: {email ?? "未設定"}</span>
          <span>有効期限: {validUntil ?? "無期限"}</span>
          <span>職種: {jobTitleName ?? "未設定"}</span>
          <span>雇用区分: {currentEmploymentCategory ?? "未登録"}</span>
        </div>

        {showResetPassword && isCorpAdmin && staffId && (
          <form onSubmit={handleResetPassword} {...stylex.props(s.formRow)}>
            <SecurePasswordField
              name="new_password"
              label="新しいパスワード"
              value={newPassword}
              onValueChange={setNewPassword}
              description="13文字以上128文字以下。設定後、対象アカウントの既存セッションは失効します。"
              disabled={isMutating}
              required
            />
            <Button type="submit" disabled={isMutating}>
              再設定を実行
            </Button>
          </form>
        )}
      </section>

      {isSubDataLoading && <Spinner label="詳細情報を読み込み中…" showLabel />}
      {subDataError && <Alert tone="error">{subDataError}</Alert>}
      {actionError && <Alert tone="error">{actionError}</Alert>}
      {actionMessage && <Alert tone="success">{actionMessage}</Alert>}

      <Tabs
        aria-label="ユーザー詳細設定タブ"
        items={tabItems}
        value={activeTab}
        onValueChange={(next) => {
          if (typeof next === "string") {
            setActiveTab(next as DetailTabKey);
          }
        }}
      />
    </div>
  );
}

"""法人アクセス管理コンテキストのエンティティと不変条件。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta, timezone
from types import MappingProxyType

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.exceptions import InvalidPermissionTargetError
from app.domain.tenant_access.identifiers import (
    AuditLogId,
    AuditReviewRecordId,
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.value_objects import (
    AUDIT_PERMISSION_VALUES,
    JOB_TITLE_TEMPLATE_OPERATIONS,
    AuditAction,
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    JobTitleName,
    PermissionTargetScope,
    SystemJobTitleKey,
    TenantOperation,
)

_JAPAN_TIME = timezone(timedelta(hours=9))


def _normalize_template_operations(
    operations: Sequence[TenantOperation],
) -> tuple[TenantOperation, ...]:
    seen: list[TenantOperation] = []
    for op in operations:
        if op not in JOB_TITLE_TEMPLATE_OPERATIONS:
            raise InvalidPermissionTargetError(
                f"操作 {op.value} は職種の既定権限テンプレートには設定できません。",
                code="INVALID_PERMISSION_TARGET",
            )
        if op not in seen:
            seen.append(op)
    return tuple(seen)


def normalize_permission_conditions(
    operation: TenantOperation,
    conditions: Mapping[str, bool | str] | None,
) -> Mapping[str, bool | str]:
    """操作種別ごとの必須既定条件を含めて適用条件を正規化する。"""
    return _freeze_conditions(
        conditions,
        defaults=operation.default_conditions(),
    )


def _freeze_conditions(
    conditions: Mapping[str, bool | str] | None,
    *,
    defaults: Mapping[str, bool | str] | None = None,
) -> Mapping[str, bool | str]:
    merged: dict[str, bool | str] = dict(defaults or {})
    if conditions:
        for key, value in conditions.items():
            if not isinstance(key, str) or not key.strip() or not isinstance(value, bool | str):
                raise InvalidPermissionTargetError(
                    "適用条件は文字列キーと真偽値または文字列値で指定してください。",
                    code="INVALID_PERMISSION_TARGET",
                )
            merged[key.strip()] = value
    # 必須既定条件（例: requires_valid_insurance_pharmacist=True）は上書きで無効化させない。
    if defaults:
        merged.update(defaults)
    return MappingProxyType(merged)


@dataclass(frozen=True, slots=True)
class JobTitle:
    """法人ごとに管理する職種と既定権限テンプレート。"""

    id: JobTitleId
    tenant_id: TenantId
    name: JobTitleName
    system_key: SystemJobTitleKey | None
    default_operations: tuple[TenantOperation, ...]
    created_at: AwareDatetime
    updated_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.system_key not in (
            None,
            "pharmacist",
            "clerk",
            "dietitian",
            "dispensing_assistant",
        ):
            raise InvalidPermissionTargetError(
                "既定職種キーの指定が不正です。",
                code="INVALID_PERMISSION_TARGET",
            )
        normalized = _normalize_template_operations(self.default_operations)
        object.__setattr__(self, "default_operations", normalized)

    def update(
        self,
        *,
        name: JobTitleName,
        default_operations: Sequence[TenantOperation],
        now: AwareDatetime,
    ) -> JobTitle:
        """職種名と既定権限テンプレートを更新する（既存アカウント権限は変更しない）。"""
        return replace(
            self,
            name=name,
            default_operations=_normalize_template_operations(default_operations),
            updated_at=now,
        )


@dataclass(frozen=True, slots=True)
class StoreAdminGrant:
    """法人アカウントへの店舗単位の店舗管理者権限付与。"""

    id: StoreAdminGrantId
    tenant_id: TenantId
    user_id: UserId
    store_id: StoreId
    granted_by: UserId
    granted_at: AwareDatetime
    revoked_by: UserId | None = None
    revoked_at: AwareDatetime | None = None

    def is_active(self) -> bool:
        """未取消で有効な店舗管理者付与かどうかを返す。"""
        return self.revoked_at is None

    def revoke(self, *, actor_id: UserId, at: AwareDatetime) -> StoreAdminGrant:
        """店舗管理者権限を取消済みに遷移する。"""
        if self.revoked_at is not None:
            return self
        return replace(self, revoked_by=actor_id, revoked_at=at)


@dataclass(frozen=True, slots=True)
class OperationPermission:
    """個人アカウントに直接付与する操作権限（アカウント・操作・対象範囲・適用条件）。"""

    id: OperationPermissionId
    tenant_id: TenantId
    user_id: UserId
    operation: TenantOperation
    target_scope: PermissionTargetScope
    store_id: StoreId | None
    granted_by: UserId
    granted_at: AwareDatetime
    conditions: Mapping[str, bool | str] = field(default_factory=lambda: MappingProxyType({}))
    valid_from: date | None = None
    valid_to: date | None = None
    revoked_by: UserId | None = None
    revoked_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from > self.valid_to
        ):
            raise InvalidPermissionTargetError(
                "有効期間の終了日は開始日以降で指定してください。",
                code="INVALID_PERMISSION_TARGET",
            )
        expected_scope = self.operation.allowed_target_scope()
        if self.target_scope != expected_scope:
            raise InvalidPermissionTargetError(
                f"操作 {self.operation.value} に対して"
                f"対象範囲 {self.target_scope.value} は指定できません。",
                code="INVALID_PERMISSION_TARGET",
            )
        if self.target_scope == PermissionTargetScope.STORE and self.store_id is None:
            raise InvalidPermissionTargetError(
                "店舗範囲の操作権限には対象店舗の指定が必須です。",
                code="INVALID_PERMISSION_TARGET",
            )
        if self.target_scope != PermissionTargetScope.STORE and self.store_id is not None:
            raise InvalidPermissionTargetError(
                "本人または法人範囲の操作権限には店舗を指定できません。",
                code="INVALID_PERMISSION_TARGET",
            )
        frozen_conditions = _freeze_conditions(
            self.conditions,
            defaults=self.operation.default_conditions(),
        )
        object.__setattr__(self, "conditions", frozen_conditions)

    def is_active(self) -> bool:
        """未取消で有効な操作権限かどうかを返す。"""
        return self.revoked_at is None

    def is_effective_on(self, day: date) -> bool:
        """未取消かつ指定暦日に有効期間内（両端含む）かを返す。"""
        if self.revoked_at is not None:
            return False
        if self.valid_from is not None and day < self.valid_from:
            return False
        return self.valid_to is None or day <= self.valid_to

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        """日本標準時の暦日基準で指定時点に有効かを返す。"""
        return self.is_effective_on(as_of.value.astimezone(_JAPAN_TIME).date())

    def revoke(self, *, actor_id: UserId, at: AwareDatetime) -> OperationPermission:
        """直接付与された操作権限を取消済みに遷移する。"""
        if self.revoked_at is not None:
            return self
        return replace(self, revoked_by=actor_id, revoked_at=at)


@dataclass(frozen=True, slots=True)
class PermissionAuditLog:
    """権限付与・取消の Append-only 監査記録。"""

    id: PermissionAuditLogId
    tenant_id: TenantId
    actor_user_id: UserId
    target_user_id: UserId
    action: AuditAction
    permission: str
    target_scope: PermissionTargetScope
    store_id: StoreId | None
    occurred_at: AwareDatetime
    conditions: Mapping[str, bool | str] = field(default_factory=lambda: MappingProxyType({}))
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.permission not in AUDIT_PERMISSION_VALUES:
            raise InvalidPermissionTargetError(
                "監査対象の権限種別が不正です。",
                code="INVALID_PERMISSION_TARGET",
            )
        if self.permission in ("corporation_admin", "corporation_viewer"):
            if self.target_scope != PermissionTargetScope.CORPORATION or self.store_id is not None:
                raise InvalidPermissionTargetError(
                    "法人管理者・法人一般者権限の監査範囲が不正です。",
                    code="INVALID_PERMISSION_TARGET",
                )
        elif self.permission == "store_admin":
            if self.target_scope != PermissionTargetScope.STORE or self.store_id is None:
                raise InvalidPermissionTargetError(
                    "店舗管理者権限の監査範囲が不正です。",
                    code="INVALID_PERMISSION_TARGET",
                )
        else:
            op = TenantOperation(self.permission)
            if self.target_scope != op.allowed_target_scope():
                raise InvalidPermissionTargetError(
                    "操作権限の監査範囲が不正です。",
                    code="INVALID_PERMISSION_TARGET",
                )
            if self.target_scope == PermissionTargetScope.STORE and self.store_id is None:
                raise InvalidPermissionTargetError(
                    "店舗範囲の監査ログには店舗IDが必須です。",
                    code="INVALID_PERMISSION_TARGET",
                )
            if self.target_scope != PermissionTargetScope.STORE and self.store_id is not None:
                raise InvalidPermissionTargetError(
                    "本人範囲の監査ログには店舗IDを指定できません。",
                    code="INVALID_PERMISSION_TARGET",
                )
        frozen_conditions = _freeze_conditions(self.conditions)
        object.__setattr__(self, "conditions", frozen_conditions)


# 営業時間外アクセス判定の既定時間帯（日本標準時 22:00〜翌 05:59）。
OFF_HOURS_START_HOUR_JST = 22
OFF_HOURS_END_HOUR_JST = 6


def is_off_hours_jst(at: AwareDatetime) -> bool:
    """指定日時が日本標準時の深夜帯（営業時間外）に該当するかを返す。"""
    jst_hour = at.value.astimezone(_JAPAN_TIME).hour
    return jst_hour >= OFF_HOURS_START_HOUR_JST or jst_hour < OFF_HOURS_END_HOUR_JST


def _freeze_summary(summary: Mapping[str, object] | None) -> Mapping[str, object] | None:
    if summary is None:
        return None
    return MappingProxyType(dict(summary))


@dataclass(frozen=True, slots=True)
class AuditLog:
    """医療情報安全管理ガイドライン準拠の Append-only 包括的監査ログ。"""

    id: AuditLogId
    tenant_id: TenantId
    actor_user_id: UserId
    operation_type: AuditOperationType
    resource_type: str
    outcome: AuditOutcome
    occurred_at: AwareDatetime
    on_behalf_of_user_id: UserId | None = None
    resource_id: str | None = None
    store_id: StoreId | None = None
    patient_id: str | None = None
    before_summary: Mapping[str, object] | None = None
    after_summary: Mapping[str, object] | None = None
    anomaly_flags: tuple[AuditAnomalyType, ...] = ()

    def __post_init__(self) -> None:
        if not self.resource_type.strip() or len(self.resource_type) > 64:
            raise InvalidPermissionTargetError(
                "監査対象のリソース種別は 1〜64 文字で指定してください。",
                code="INVALID_AUDIT_RESOURCE",
            )
        if (
            self.on_behalf_of_user_id is not None
            and self.on_behalf_of_user_id == self.actor_user_id
        ):
            raise InvalidPermissionTargetError(
                "代行入力の被代行者には実行者本人以外を指定してください。",
                code="INVALID_PROXY_ACTOR",
            )
        object.__setattr__(self, "resource_type", self.resource_type.strip())
        object.__setattr__(self, "before_summary", _freeze_summary(self.before_summary))
        object.__setattr__(self, "after_summary", _freeze_summary(self.after_summary))
        deduped_flags: list[AuditAnomalyType] = []
        for flag in self.anomaly_flags:
            if flag not in deduped_flags:
                deduped_flags.append(flag)
        object.__setattr__(self, "anomaly_flags", tuple(deduped_flags))


@dataclass(frozen=True, slots=True)
class AuditReviewRecord:
    """法人管理者・情報セキュリティ責任者による不審アクセス定期レビュー記録。"""

    id: AuditReviewRecordId
    tenant_id: TenantId
    reviewer_user_id: UserId
    period_from: date
    period_to: date
    summary_note: str
    reviewed_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.period_from > self.period_to:
            raise InvalidPermissionTargetError(
                "レビュー対象期間の開始日は終了日以前で指定してください。",
                code="INVALID_REVIEW_PERIOD",
            )
        trimmed = self.summary_note.strip()
        if not trimmed or len(trimmed) > 2000:
            raise InvalidPermissionTargetError(
                "レビュー確認メモは 1〜2000 文字で入力してください。",
                code="INVALID_REVIEW_NOTE",
            )
        object.__setattr__(self, "summary_note", trimmed)

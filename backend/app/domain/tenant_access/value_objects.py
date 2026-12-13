"""法人アクセス管理コンテキストの値オブジェクトと定数定義。"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString

_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


class PermissionTargetScope(StrEnum):
    """権限の対象範囲。"""

    CORPORATION = "corporation"
    STORE = "store"
    SELF = "self"


class AdminTier(StrEnum):
    """法人テナント内の管理者区分。"""

    CORPORATION_ADMIN = "corporation_admin"
    CORPORATION_VIEWER = "corporation_viewer"
    STORE_ADMIN = "store_admin"
    STORE_USER = "store_user"


class AuditAction(StrEnum):
    """権限監査ログの操作種別。"""

    GRANT = "grant"
    REVOKE = "revoke"


class AuditOperationType(StrEnum):
    """包括的監査ログの操作種別。"""

    LOGIN = "login"
    LOGOUT = "logout"
    READ = "read"
    SEARCH = "search"
    CREATE = "create"
    UPDATE = "update"
    CONFIRM = "confirm"
    EXPORT = "export"
    PERMISSION_CHANGE = "permission_change"
    MAINTENANCE = "maintenance"


class AuditOutcome(StrEnum):
    """包括的監査ログの実行結果。"""

    SUCCESS = "success"
    DENIED = "denied"
    FAILURE = "failure"


class DelegatedSupportStatus(StrEnum):
    """保守代行セッションの状態（承認・開始・終了・取消の遷移を表す）。"""

    REQUESTED = "requested"
    APPROVED = "approved"
    ACTIVE = "active"
    ENDED = "ended"
    REVOKED = "revoked"


class DelegatedSupportOperation(StrEnum):
    """保守代行セッションで許可できる操作種別（対象範囲内の操作のみ）。"""

    READ = "read"
    SEARCH = "search"
    MAINTENANCE = "maintenance"


class AuditAnomalyType(StrEnum):
    """不審アクセス検知の異常分類。"""

    OFF_HOURS_ACCESS = "off_hours_access"
    INACTIVE_ACCOUNT_ACCESS = "inactive_account_access"
    UNCONFIRMED_PROXY_DRAFT = "unconfirmed_proxy_draft"
    BULK_PATIENT_READ = "bulk_patient_read"
    REPEATED_DENIED_ACCESS = "repeated_denied_access"


class StoreBusinessState(StrEnum):
    """店舗の営業状態（法人アクセス制御での評価用）。"""

    PREPARING = "preparing"
    PREPARATION_CANCELLED = "preparation_cancelled"
    OPEN = "open"
    SUSPENDED = "suspended"
    CLOSED = "closed"


class StoreSystemInputState(StrEnum):
    """店舗マスタのシステム入力状態（店舗コンテキストとの結合を避ける値）。"""

    ENABLED = "enabled"
    READ_ONLY = "read_only"


class StoreAccessMode(StrEnum):
    """営業状態・システム入力状態と閲覧オプションに基づく店舗へのアクセス許可モード。"""

    FULL = "full"
    READ_ONLY = "read_only"
    DENIED = "denied"


def evaluate_store_access_mode(
    business_status: StoreBusinessState,
    *,
    closed_view_option_enabled: bool,
    system_input_status: StoreSystemInputState = StoreSystemInputState.ENABLED,
) -> StoreAccessMode:
    """営業状態・システム入力状態と閉店・休止店舗閲覧オプションからアクセス許可モードを判定する。"""
    if business_status in (StoreBusinessState.OPEN, StoreBusinessState.PREPARING):
        if system_input_status == StoreSystemInputState.READ_ONLY:
            return StoreAccessMode.READ_ONLY
        return StoreAccessMode.FULL
    if business_status in (StoreBusinessState.CLOSED, StoreBusinessState.SUSPENDED):
        return StoreAccessMode.READ_ONLY if closed_view_option_enabled else StoreAccessMode.DENIED
    return StoreAccessMode.DENIED


class TenantOperation(StrEnum):
    """アカウント単位で直接付与する業務・設定操作権限。"""

    MEDICATION_HISTORY_READ = "medication_history_read"
    MEDICATION_HISTORY_WRITE = "medication_history_write"
    MEDICATION_HISTORY_CONFIRM = "medication_history_confirm"
    STORE_SETTINGS_MANAGE = "store_settings_manage"
    PERSONAL_SETTINGS_MANAGE = "personal_settings_manage"

    def allowed_target_scope(self) -> PermissionTargetScope:
        """この操作に許可される対象範囲を返す。"""
        if self == TenantOperation.PERSONAL_SETTINGS_MANAGE:
            return PermissionTargetScope.SELF
        return PermissionTargetScope.STORE

    def default_conditions(self) -> dict[str, bool | str]:
        """操作種別ごとに必須となる適用条件の既定値を返す。"""
        if self == TenantOperation.MEDICATION_HISTORY_CONFIRM:
            return {"requires_valid_insurance_pharmacist": True}
        return {}

    def is_allowed_in_store_mode(self, mode: StoreAccessMode) -> bool:
        """指定された店舗アクセスモードでこの操作が許可されるかを返す。"""
        if mode == StoreAccessMode.FULL:
            return True
        if mode == StoreAccessMode.READ_ONLY:
            return self == TenantOperation.MEDICATION_HISTORY_READ
        return False


# 職種既定権限テンプレートに含められる操作（店舗設定変更権限は法人管理者からの個別付与専用）。
JOB_TITLE_TEMPLATE_OPERATIONS: frozenset[TenantOperation] = frozenset(
    {
        TenantOperation.MEDICATION_HISTORY_READ,
        TenantOperation.MEDICATION_HISTORY_WRITE,
        TenantOperation.MEDICATION_HISTORY_CONFIRM,
        TenantOperation.PERSONAL_SETTINGS_MANAGE,
    }
)

# 法人作成直後または初回参照時に用意する初期職種テンプレート。
type SystemJobTitleKey = Literal["pharmacist", "clerk", "dietitian", "dispensing_assistant"]

INITIAL_JOB_TITLE_TEMPLATES: tuple[
    tuple[SystemJobTitleKey, str, tuple[TenantOperation, ...]], ...
] = (
    (
        "pharmacist",
        "薬剤師",
        (
            TenantOperation.MEDICATION_HISTORY_READ,
            TenantOperation.MEDICATION_HISTORY_WRITE,
            TenantOperation.PERSONAL_SETTINGS_MANAGE,
        ),
    ),
    (
        "clerk",
        "事務",
        (TenantOperation.MEDICATION_HISTORY_READ,),
    ),
    (
        "dietitian",
        "栄養士",
        (
            TenantOperation.MEDICATION_HISTORY_READ,
            TenantOperation.PERSONAL_SETTINGS_MANAGE,
        ),
    ),
    (
        "dispensing_assistant",
        "調剤アシスタント",
        (TenantOperation.MEDICATION_HISTORY_READ,),
    ),
)

AUDIT_PERMISSION_VALUES: frozenset[str] = frozenset(
    {
        *(operation.value for operation in TenantOperation),
        "corporation_admin",
        "corporation_viewer",
        "store_admin",
    }
)


@dataclass(frozen=True, slots=True)
class JobTitleName(NonEmptyString):
    """法人内の職種名（1〜60 文字・制御文字禁止）。"""

    def validate(self) -> None:
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "職種名に制御文字を含めることはできません。",
                code="INVALID_JOB_TITLE_NAME",
            )
        if len(self.value) > 60:
            raise DomainValidationError(
                "職種名は 60 文字以内で入力してください。",
                code="INVALID_JOB_TITLE_NAME",
            )

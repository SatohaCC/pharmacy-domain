"""法定・責任者ポスト就任の汎用ドメインモデルと不変条件。"""

from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId


class StatutoryPostScope(StrEnum):
    """法定・責任者ポストの任命スコープ。"""

    CORPORATION = "corporation"
    STORE = "store"


class StatutoryPostType(StrEnum):
    """法定・責任者ポスト種別（将来の店舗/法人ポスト追加に対応）。"""

    SECURITY_OFFICER = "security_officer"

    def allowed_scope(self) -> StatutoryPostScope:
        """このポストが許容する任命スコープを返す。"""
        if self == StatutoryPostType.SECURITY_OFFICER:
            return StatutoryPostScope.CORPORATION
        return StatutoryPostScope.STORE


@dataclass(frozen=True, slots=True)
class StatutoryPostAssignment:
    """法人または店舗単位の法定・責任者ポスト就任記録。"""

    id: str
    tenant_id: TenantId
    post_type: StatutoryPostType
    scope_type: StatutoryPostScope
    store_id: StoreId | None
    staff_id: StaffId
    user_id: UserId
    valid_from: date
    valid_to: date | None
    appointed_by: UserId
    appointed_at: AwareDatetime
    ended_by: UserId | None = None
    ended_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        if self.scope_type != self.post_type.allowed_scope():
            raise DomainValidationError(
                f"ポスト {self.post_type.value} は "
                f"{self.scope_type.value} スコープで設定できません。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.scope_type == StatutoryPostScope.CORPORATION and self.store_id is not None:
            raise DomainValidationError(
                "法人単位の法定ポストには店舗IDを指定できません。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.scope_type == StatutoryPostScope.STORE and self.store_id is None:
            raise DomainValidationError(
                "店舗単位の法定ポストには店舗IDが必須です。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.valid_to is not None and self.valid_from > self.valid_to:
            raise DomainValidationError(
                "就任期間の終了日は開始日以降で指定してください。",
                code="INVALID_STATUTORY_POST_PERIOD",
            )

    def is_active(self) -> bool:
        """未終了で現在有効な就任かどうかを返す。"""
        return self.ended_at is None

    def end(
        self,
        *,
        actor_id: UserId,
        at: AwareDatetime,
        end_date: date | None = None,
    ) -> StatutoryPostAssignment:
        """就任を終了済みに遷移させる。"""
        if self.ended_at is not None:
            return self
        next_valid_to = max(self.valid_from, end_date) if end_date is not None else self.valid_to
        return replace(
            self,
            valid_to=next_valid_to,
            ended_by=actor_id,
            ended_at=at,
        )

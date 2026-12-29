"""法人テナントに属するスタッフの基本情報。"""

import itertools
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart, StaffRelationLabel
from app.domain.staff.value_objects import (
    DeclarationState,
    StatutoryPostScope,
    StatutoryPostType,
    WorkKind,
    WorkSpan,
)
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class Staff:
    """ログイン主体と区別してスタッフの人物情報を保持する。"""

    id: StaffId
    corporation_id: CorporationId
    user_id: UserId
    family_name: StaffNamePart
    given_name: StaffNamePart
    contact: StaffContact | None
    active: bool = True

    def change_profile(
        self, family_name: StaffNamePart, given_name: StaffNamePart, contact: StaffContact | None
    ) -> Staff:
        """所属と対応するアカウントを維持したまま基本情報を更新する。"""
        return replace(self, family_name=family_name, given_name=given_name, contact=contact)

    def deactivate(self) -> Staff:
        """過去記録からの参照を維持したまま利用停止にする。"""
        return replace(self, active=False)


# 以下は `appointments.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class StaffAppointment:
    """許可の世代をまたいで、同じ店舗への就任を保持する。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    period: EffectiveDateRange
    tenure: EffectiveDateRange
    weekly_hours: Decimal
    declaration: DeclarationState
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if not self.weekly_hours.is_finite() or self.weekly_hours < 0 or self.weekly_hours > 168:
            raise DomainValidationError(
                "週勤務時間は0時間以上168時間以下で指定してください。",
                details={"field": "weekly_hours"},
            )
        if not self.tenure.contains(self.period.valid_from) or (
            self.tenure.valid_to is not None
            and (self.period.valid_to is None or self.period.valid_to > self.tenure.valid_to)
        ):
            raise DomainValidationError(
                "就任期間は在籍期間内で指定してください。",
                details={"field": "valid_from"},
            )

    def conflicts_with(self, other: StaffAppointment) -> bool:
        """同じスタッフの別店舗への兼務に該当するかを判定する。"""
        return (
            self.staff_id == other.staff_id
            and self.store_id != other.store_id
            and self.period.overlaps(other.period)
        )

    def conflicts_on_store(self, other: StaffAppointment) -> bool:
        """同じ店舗での重複就任（1店舗1名専任違反）に該当するかを判定する。"""
        return (
            self.id != other.id
            and self.store_id == other.store_id
            and self.period.overlaps(other.period)
        )


# 以下は `attendance.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class WorkRecord:
    """一つの勤務予定・実績の改訂。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    kind: WorkKind
    span: WorkSpan
    breaks: tuple[WorkSpan, ...]
    confirmed: bool
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.kind == WorkKind.PLANNED and self.confirmed:
            raise DomainValidationError("勤務予定を実績として確認することはできません。")
        ordered = tuple(sorted(self.breaks, key=lambda span: span.start))
        if any(item.start < self.span.start or item.end > self.span.end for item in ordered):
            raise DomainValidationError("休憩は勤務時間内で指定してください。")
        if any(a.overlaps(b) for a, b in itertools.pairwise(ordered)):
            raise DomainValidationError("休憩時間が重複しています。")
        object.__setattr__(self, "breaks", ordered)


# 以下は `relations.py` からの逐語移設である。
STANDARD_EMPLOYMENT_CATEGORIES: tuple[str, ...] = (
    "full_time",
    "part_time",
    "dispatch",
    "outsourced",
    "intern",
)
ASSIGNMENT_CATEGORIES: tuple[str, ...] = ("regular", "support", "intern", "other")


@dataclass(frozen=True, slots=True)
class StaffRelation:
    """一つの所属契約または配属の有効期間と内容。"""

    id: str
    staff_id: StaffId
    category: StaffRelationLabel
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    store_id: StoreId | None = None
    cancelled: bool = False

    def __post_init__(self) -> None:
        if type(self.cancelled) is not bool:
            raise DomainValidationError(
                "取消状態は真偽値で指定してください。", details={"field": "cancelled"}
            )
        if self.store_id is not None and self.category.value in {"主配属", "副配属", "主", "副"}:
            raise DomainValidationError(
                "店舗配属に主・副の区分はありません。", details={"field": "category"}
            )

    def end(self, end_date: date, recorded_at: AwareDatetime) -> StaffRelation:
        """過去の改訂を保ったまま有効期間を終了する。"""
        if self.cancelled:
            raise DomainConflictError("取消済みの所属・配属は終了できません。")
        return replace(self, period=self.period.close_at(end_date), recorded_at=recorded_at)

    def cancel(self, recorded_at: AwareDatetime) -> StaffRelation:
        """誤登録として取消を表す新しい改訂を返す。有効期間は変更しない。"""
        if self.cancelled:
            raise DomainConflictError("取消済みの所属・配属は再度取り消せません。")
        return replace(self, cancelled=True, recorded_at=recorded_at)


# 以下は `statutory_posts.py` からの逐語移設である。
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

"""スタッフ管理の公開契約。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

type StaffRole = Literal["tenant_admin", "pharmacist", "clerk"]


@dataclass(frozen=True, slots=True)
class StaffProfileInput:
    """編集できるスタッフ基本情報。"""

    family_name: str
    given_name: str
    contact: str | None = field(repr=False)


@dataclass(frozen=True, slots=True)
class RegisterStaffInput:
    """スタッフとログインアカウントの登録入力。"""

    profile: StaffProfileInput
    email: str = field(repr=False)
    password: str = field(repr=False)
    role: StaffRole


@dataclass(frozen=True, slots=True)
class StaffView:
    """スタッフ管理画面に公開する情報。"""

    id: str
    user_id: str
    family_name: str
    given_name: str
    contact: str | None
    active: bool


class StaffPort(Protocol):
    """法人管理者向けスタッフ操作。"""

    def bootstrap_admin(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView: ...

    def list_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]: ...
    def register(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView: ...
    def update(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffProfileInput
    ) -> StaffView: ...
    def deactivate(self, actor_id: str, tenant_id: str, staff_id: str) -> StaffView: ...


@dataclass(frozen=True, slots=True)
class StaffRelationInput:
    """所属契約または店舗配属の登録・訂正入力。"""

    category: str
    valid_from: date
    valid_to: date | None
    store_id: str | None
    role: str | None


@dataclass(frozen=True, slots=True)
class StaffRelationView:
    """指定記録時点における所属契約または店舗配属。"""

    id: str
    category: str
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None
    store_id: str | None
    role: str | None


class StaffRelationsPort(Protocol):
    """スタッフの所属契約と店舗配属を操作する。"""

    def list_relations(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationView, ...]: ...

    def add(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffRelationInput
    ) -> StaffRelationView: ...

    def correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...

    def end(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str, end_date: date
    ) -> StaffRelationView: ...

    def change(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...


@dataclass(frozen=True, slots=True)
class QualificationInput:
    """資格の登録・訂正入力。"""

    kind: str
    identifier: str = field(repr=False)
    experience_years: Decimal
    valid_from: date
    valid_to: date | None


@dataclass(frozen=True, slots=True)
class QualificationView:
    """指定時点の資格情報。"""

    id: str
    kind: str
    identifier: str = field(repr=False)
    experience_years: Decimal
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None


class StaffQualificationsPort(Protocol):
    """スタッフの資格を操作する。"""

    def list_qualifications(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]: ...

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView: ...

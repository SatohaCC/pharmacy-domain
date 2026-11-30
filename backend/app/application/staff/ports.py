"""スタッフの永続化と認証を同時に確定する境界。"""

from collections.abc import Callable
from typing import Protocol, Self

from app.application.auth.ports import AuthUnitOfWork
from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.qualifications import StaffQualification
from app.domain.staff.relations import StaffRelation
from app.domain.store.identifiers import StoreId


class StaffRepository(Protocol):
    """テナントに限定したスタッフの読み書き。"""

    def has_tenant_accounts(self, corporation_id: CorporationId) -> bool: ...
    def corporation_status(self, corporation_id: CorporationId) -> str | None: ...
    def list_for(self, corporation_id: CorporationId) -> tuple[Staff, ...]: ...
    def get(self, corporation_id: CorporationId, staff_id: StaffId) -> Staff | None: ...
    def get_by_user(self, corporation_id: CorporationId, user_id: UserId) -> Staff | None: ...
    def add(self, staff: Staff) -> None: ...
    def save(self, staff: Staff) -> None: ...


class StaffUnitOfWork(AuthUnitOfWork, Protocol):
    """認証とスタッフを同一トランザクションで扱う。"""

    @property
    def staff(self) -> StaffRepository: ...

    def __enter__(self) -> Self: ...


type StaffUnitOfWorkFactory = Callable[[], StaffUnitOfWork]


class StaffRelationsRepository(Protocol):
    """追記専用の所属契約・配属履歴。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[StaffRelation, AuditMetadata], ...]: ...

    def append(self, relation: StaffRelation, audit: AuditMetadata) -> None: ...

    def ownership_periods(
        self, store_id: StoreId, corporation_id: CorporationId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[EffectiveDateRange, AwareDatetime], ...]: ...


class StaffRelationsUnitOfWork(StaffUnitOfWork, Protocol):
    """スタッフ照会と配属履歴を同一接続で扱う。"""

    @property
    def relations(self) -> StaffRelationsRepository: ...


type StaffRelationsUnitOfWorkFactory = Callable[[], StaffRelationsUnitOfWork]


class StaffQualificationsRepository(Protocol):
    """追記専用の資格情報の保管先。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffQualification], ...]: ...

    def append(self, item: StaffQualification) -> None: ...


class StaffQualificationsUnitOfWork(StaffUnitOfWork, Protocol):
    """スタッフと資格を同じトランザクションで扱う。"""

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffQualificationsFactory = Callable[[], StaffQualificationsUnitOfWork]

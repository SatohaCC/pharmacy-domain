"""スタッフの永続化と認証を同時に確定する境界。"""

from collections.abc import Callable
from typing import Protocol, Self

from app.application.auth.ports import AuthUnitOfWork
from app.domain.corporate.identifiers import CorporationId
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId


class StaffRepository(Protocol):
    """テナントに限定したスタッフの読み書き。"""

    def has_tenant_accounts(self, corporation_id: CorporationId) -> bool: ...
    def corporation_status(self, corporation_id: CorporationId) -> str | None: ...
    def list_for(self, corporation_id: CorporationId) -> tuple[Staff, ...]: ...
    def get(self, corporation_id: CorporationId, staff_id: StaffId) -> Staff | None: ...
    def add(self, staff: Staff) -> None: ...
    def save(self, staff: Staff) -> None: ...


class StaffUnitOfWork(AuthUnitOfWork, Protocol):
    """認証とスタッフを同一トランザクションで扱う。"""

    @property
    def staff(self) -> StaffRepository: ...

    def __enter__(self) -> Self: ...


type StaffUnitOfWorkFactory = Callable[[], StaffUnitOfWork]

"""公費負担医療・労災・介護指定の登録・更新・照会の外部ポート。"""

from types import TracebackType
from typing import Protocol

from app.application.foundation.audit import AuditMetadata
from app.application.store.authorization_ports import (
    StoreAuthUserRepository,
    StoreRoleAssignmentRepository,
    StoreTenantAccessRepository,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PublicProgramDesignation
from app.domain.store.identifiers import PublicProgramDesignationId, StoreId
from app.domain.store.repositories import StoreRepository

type AuditedPublicProgramDesignation = tuple[PublicProgramDesignation, AuditMetadata]


class PublicProgramDesignationRepository(Protocol):
    """指定の最新改訂の取得と追記を担う。"""

    def get(
        self, designation_id: PublicProgramDesignationId
    ) -> AuditedPublicProgramDesignation | None: ...

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedPublicProgramDesignation, ...]: ...

    def append(self, item: PublicProgramDesignation, audit: AuditMetadata) -> None: ...


class PublicProgramDesignationUnitOfWork(Protocol):
    """指定の追記と包括監査ログを同じ書込境界に置く。"""

    @property
    def stores(self) -> StoreRepository: ...

    @property
    def designations(self) -> PublicProgramDesignationRepository: ...

    @property
    def users(self) -> StoreAuthUserRepository: ...

    @property
    def role_assignments(self) -> StoreRoleAssignmentRepository: ...

    @property
    def tenant_access(self) -> StoreTenantAccessRepository: ...

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
        audit_id: str,
    ) -> None: ...

    def commit(self) -> None: ...

    def __enter__(self) -> PublicProgramDesignationUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class PublicProgramDesignationUnitOfWorkFactory(Protocol):
    """操作ごとの公費指定 Unit of Work を生成する。"""

    def __call__(self) -> PublicProgramDesignationUnitOfWork: ...


class PublicProgramDesignationQueryGateway(Protocol):
    """公費指定の読取を担う。店舗が存在しない場合は None を返す。"""

    def get_designation(
        self, designation_id: PublicProgramDesignationId
    ) -> AuditedPublicProgramDesignation | None: ...

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedPublicProgramDesignation, ...] | None: ...

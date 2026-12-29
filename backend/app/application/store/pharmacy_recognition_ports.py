"""薬局認定の登録・更新・認定確認・照会の外部ポート。"""

from types import TracebackType
from typing import Protocol

from app.application.foundation.audit import AuditMetadata
from app.application.store.authorization_ports import (
    StoreAuthUserRepository,
    StoreRoleAssignmentRepository,
    StoreTenantAccessRepository,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PharmacyRecognition
from app.domain.store.identifiers import PharmacyRecognitionId, StoreId
from app.domain.store.repositories import StoreRepository

type AuditedPharmacyRecognition = tuple[PharmacyRecognition, AuditMetadata]


class PharmacyRecognitionRepository(Protocol):
    """薬局認定の最新改訂の取得と追記を担う。"""

    def get(self, recognition_id: PharmacyRecognitionId) -> AuditedPharmacyRecognition | None: ...

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedPharmacyRecognition, ...]: ...

    def append(self, item: PharmacyRecognition, audit: AuditMetadata) -> None: ...


class PharmacyRecognitionUnitOfWork(Protocol):
    """薬局認定の追記と包括監査ログを同じ書込境界に置く。"""

    @property
    def stores(self) -> StoreRepository: ...

    @property
    def recognitions(self) -> PharmacyRecognitionRepository: ...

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

    def __enter__(self) -> PharmacyRecognitionUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class PharmacyRecognitionUnitOfWorkFactory(Protocol):
    """操作ごとの薬局認定 Unit of Work を生成する。"""

    def __call__(self) -> PharmacyRecognitionUnitOfWork: ...


class PharmacyRecognitionQueryGateway(Protocol):
    """薬局認定の読取を担う。店舗が存在しない場合は None を返す。"""

    def get_recognition(
        self, recognition_id: PharmacyRecognitionId
    ) -> AuditedPharmacyRecognition | None: ...

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedPharmacyRecognition, ...] | None: ...

"""算定用マスタ配信・店舗別適用確認の外部ポート。"""

from types import TracebackType
from typing import Protocol

from app.domain.auth.repositories import AuthUserRepository
from app.domain.corporate.entities import (
    ReimbursementMasterRollout,
    StoreMasterApplication,
)
from app.domain.corporate.identifiers import (
    CorporationId,
    ReimbursementMasterRolloutId,
    StoreMasterApplicationId,
)
from app.domain.corporate.value_objects import ReimbursementMasterKind
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

type AuditedRollout = tuple[ReimbursementMasterRollout, str | None, str | None]
type AuditedStoreApplication = tuple[StoreMasterApplication, str | None]


class ReimbursementMasterRolloutRepository(Protocol):
    """算定用マスタ配信版の登録と取得を担う。"""

    def add(
        self,
        rollout: ReimbursementMasterRollout,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None: ...

    def get(
        self, rollout_id: ReimbursementMasterRolloutId
    ) -> ReimbursementMasterRollout | None: ...

    def list_all(self) -> tuple[ReimbursementMasterRollout, ...]: ...


class StoreMasterApplicationRepository(Protocol):
    """店舗別適用記録の改訂追記と取得を担う。"""

    def append(self, item: StoreMasterApplication, *, recorded_by: str | None) -> None: ...

    def get(self, application_id: StoreMasterApplicationId) -> StoreMasterApplication | None: ...


class ReimbursementMasterUnitOfWork(Protocol):
    """配信登録・適用結果記録と包括監査ログを同じ書込境界に置く。"""

    @property
    def rollouts(self) -> ReimbursementMasterRolloutRepository: ...

    @property
    def applications(self) -> StoreMasterApplicationRepository: ...

    def get_store_corporation_id(self, store_id: StoreId) -> CorporationId | None: ...

    @property
    def users(self) -> AuthUserRepository: ...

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

    def __enter__(self) -> ReimbursementMasterUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class ReimbursementMasterUnitOfWorkFactory(Protocol):
    """操作ごとの算定用マスタ配信 Unit of Work を生成する。"""

    def __call__(self) -> ReimbursementMasterUnitOfWork: ...


class ReimbursementMasterQueryGateway(Protocol):
    """算定用マスタ配信と店舗別適用の読取を担う。"""

    def get_rollout(self, rollout_id: ReimbursementMasterRolloutId) -> AuditedRollout | None: ...

    def list_rollouts(self) -> tuple[AuditedRollout, ...]: ...

    def list_rollouts_filtered(
        self, *, kind: ReimbursementMasterKind | None, region: str | None
    ) -> tuple[AuditedRollout, ...]: ...

    def list_applications_for_rollout(
        self, rollout_id: ReimbursementMasterRolloutId
    ) -> tuple[AuditedStoreApplication, ...]: ...

    def list_applications_for_rollouts(
        self, rollout_ids: tuple[ReimbursementMasterRolloutId, ...]
    ) -> tuple[AuditedStoreApplication, ...]: ...

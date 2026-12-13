"""同一グループ判定の保存・参照ポート。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.facility_compliance.contracts import FourPointSetView
from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.history import DispensingPointInTime
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.foundation.primitives import AwareDatetime


class GroupAssessmentUnitOfWork(Protocol):
    """判定の追記と監査ログを同じ書込境界に置く。"""

    @property
    def assessments(self) -> GroupAssessmentRepositoryPort:
        """同一トランザクション内の判定リポジトリを返す。"""
        ...

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        on_behalf_of_user_id: str | None,
        operation_type: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        outcome: str,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
    ) -> None:
        """包括監査ログを追記する。"""
        ...

    def find_active_delegated_session(
        self, *, vendor_user_id: str, tenant_id: str, at: AwareDatetime
    ) -> str | None:
        """有効な保守代行セッションの代行元ユーザーIDを返す。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def __enter__(self) -> GroupAssessmentUnitOfWork:
        """トランザクションを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄する。"""
        ...


class GroupAssessmentUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成する。"""

    def __call__(self) -> GroupAssessmentUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class GroupAssessmentRepositoryPort(Protocol):
    """判定集約の追記・取得を担う。"""

    def add(self, assessment: GroupAssessment, *, recorded_by: str | None) -> None: ...

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None: ...

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]: ...


class GroupAssessmentQueryGateway(Protocol):
    """判定履歴の読取と4点セット復元を担う。"""

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None: ...

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]: ...

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: AwareDatetime | None,
    ) -> DispensingPointInTime | FourPointSetView | None: ...

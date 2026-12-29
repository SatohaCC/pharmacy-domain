"""法人ユースケースが所有する Outbound Port 定義。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.corporate.contracts import (
    CorporationItem,
    CorporationListResult,
    ListCorporationsQuery,
)
from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.entities import (
    CorporateRelation,
    CorporationHistory,
    DataSuccession,
    RetentionExportJob,
)
from app.domain.corporate.identifiers import (
    CorporateRelationId,
    CorporationId,
    DataSuccessionId,
    RetentionExportId,
)
from app.domain.corporate.repositories import CorporateRelationRepository, CorporationRepository
from app.domain.corporate.value_objects import (
    CorporateRelationRevision,
    CorporateRelationType,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


class TenantTemplateInitializer(Protocol):
    """法人作成時に初期職種・標準操作権限テンプレートを自動適用するポート。"""

    def initialize_for_corporation(self, corporation_id: str, now: AwareDatetime) -> None: ...


class CorporationUnitOfWork(Protocol):
    """法人更新の原子性境界を表す Unit of Work 契約。"""

    @property
    def corporations(self) -> CorporationRepository:
        """同一トランザクション内の法人集約リポジトリを返す。"""
        ...

    def __enter__(self) -> CorporationUnitOfWork:
        """トランザクションスコープを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄して資源を解放する。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def rollback(self) -> None:
        """変更を破棄する。"""
        ...

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
        ...


class CorporationUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成するファクトリ。"""

    def __call__(self) -> CorporationUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class CorporationQueryGateway(Protocol):
    """法人の参照・検索を担う永続化クエリポート。"""

    def get_corporation(self, corporation_id: str) -> CorporationItem | None:
        """ID に一致する法人投影を返す。"""
        ...

    def list_corporations(self, query: ListCorporationsQuery) -> CorporationListResult:
        """条件に一致する法人投影一覧を返す。"""
        ...

    def get_corporation_history(
        self, corporation_id: CorporationId
    ) -> AuditedAggregate[CorporationHistory] | None:
        """法人が存在すれば履歴を含む集約と監査メタデータ、存在しなければ None を返す。"""
        ...


class CorporateRelationUnitOfWork(CorporationUnitOfWork, Protocol):
    """法人の存在確認と関係の検証・変更を同じ書き込み境界に置く。"""

    @property
    def relations(self) -> CorporateRelationRepository:
        """同一トランザクションに属する法人間関係リポジトリを返す。"""
        ...

    def __enter__(self) -> CorporateRelationUnitOfWork:
        """DB の書き込み権を取得して操作を開始する。"""
        ...

    def latest_relation_audit(self, relation_id: CorporateRelationId) -> AuditMetadata | None:
        """関係の最新改訂に紐づく監査メタデータを返す。"""
        ...


class CorporateRelationUnitOfWorkFactory(Protocol):
    """書き込み操作ごとに法人間関係のトランザクションを生成する。"""

    def __call__(self) -> CorporateRelationUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class CorporateRelationQueryGateway(Protocol):
    """読み取り側の法人間関係の取得条件を定義する。"""

    def get(
        self, relation_id: CorporateRelationId, cutoff: AwareDatetime | None = None
    ) -> AuditedAggregate[CorporateRelation] | None:
        """記録時点での最新状態と監査メタデータを取得する。"""
        ...

    def list_revisions(
        self, relation_id: CorporateRelationId
    ) -> tuple[tuple[CorporateRelationRevision, AuditMetadata], ...]:
        """改訂履歴と監査メタデータを取得する。"""
        ...

    def list_relations(
        self,
        corporation_id: CorporationId | None,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
        relation_type: CorporateRelationType | None = None,
    ) -> tuple[AuditedAggregate[CorporateRelation], ...]:
        """有効日・記録日時・関係する法人・種別で絞り込む。"""
        ...


class DataSuccessionRepository(Protocol):
    """承継集約の保存・復元を担うリポジトリ契約。"""

    def add(
        self,
        succession: DataSuccession,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None: ...

    def save(
        self,
        succession: DataSuccession,
        *,
        evidence: str | None = None,
        recorded_by: str | None = None,
    ) -> None: ...

    def get(self, succession_id: DataSuccessionId) -> DataSuccession | None: ...

    def list_by_corporation(
        self,
        corporation_id: CorporationId | None = None,
    ) -> tuple[DataSuccession, ...]: ...

    def get_audit_fields(
        self,
        succession_id: DataSuccessionId,
    ) -> tuple[str | None, str | None]: ...

    def list_audit_fields(
        self,
        succession_ids: tuple[DataSuccessionId, ...],
    ) -> dict[DataSuccessionId, tuple[str | None, str | None]]: ...

    def get_store_corporation_id(self, store_id: str) -> str | None: ...


class DataSuccessionUnitOfWork(Protocol):
    """承継更新の原子性境界を表す Unit of Work 契約。"""

    @property
    def successions(self) -> DataSuccessionRepository:
        """同一トランザクション内の承継リポジトリを返す。"""
        ...

    @property
    def corporations(self) -> CorporationRepository:
        """同一トランザクション内の法人リポジトリを返す。"""
        ...

    @property
    def relations(self) -> CorporateRelationRepository:
        """同一トランザクション内の法人関係リポジトリを返す。"""
        ...

    def transfer_store_corporation(
        self,
        store_id: StoreId,
        *,
        surviving_corporation_id: CorporationId,
        effective_date: date,
        recorded_at: AwareDatetime,
        as_of_today: date,
    ) -> None:
        """同一トランザクション内で店舗の所属法人を切替日で切り替える。"""
        ...

    def list_active_relation_ids(
        self,
        corporation_id: CorporationId,
        effective_date: date,
    ) -> tuple[CorporateRelationId, ...]:
        """合併効力日時点で終了対象となる法人関係 ID 一覧を返す。"""
        ...

    def list_store_ids_by_corporation(
        self,
        corporation_id: CorporationId,
    ) -> tuple[str, ...]:
        """法人に所属する店舗 ID 一覧を返す。"""
        ...

    def __enter__(self) -> DataSuccessionUnitOfWork:
        """トランザクションスコープを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄して資源を解放する。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def rollback(self) -> None:
        """変更を破棄する。"""
        ...

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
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
        """包括監査ログへ追記する。"""
        ...

    def find_active_delegated_session(
        self,
        *,
        vendor_user_id: str,
        tenant_id: str,
        at: AwareDatetime,
    ) -> str | None:
        """有効な保守代行セッションの代行元を返す。"""
        ...


class DataSuccessionUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成するファクトリ。"""

    def __call__(self) -> DataSuccessionUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class DataSuccessionQueryGateway(Protocol):
    """承継の参照・検索を担う永続化クエリポート。"""

    def get(self, succession_id: DataSuccessionId) -> DataSuccession | None:
        """ID に一致する承継を返す。"""
        ...

    def list_history(
        self,
        *,
        corporation_id: CorporationId | None = None,
        status: str | None = None,
    ) -> tuple[DataSuccession, ...]:
        """条件に一致する承継を追記順に返す。"""
        ...

    def get_audit_fields(
        self,
        succession_id: DataSuccessionId,
    ) -> tuple[str | None, str | None]:
        """承継に記録された根拠と記録者を返す。"""
        ...

    def list_audit_fields(
        self,
        succession_ids: tuple[DataSuccessionId, ...],
    ) -> dict[DataSuccessionId, tuple[str | None, str | None]]:
        """承継ID一覧の根拠と記録者を一括で返す。"""
        ...


class RetentionExportRepository(Protocol):
    """法定保存出力集約の保存・復元を担うリポジトリ契約。"""

    def add(
        self,
        job: RetentionExportJob,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None: ...

    def save(
        self,
        job: RetentionExportJob,
        *,
        evidence: str | None = None,
        recorded_by: str | None = None,
    ) -> None: ...

    def get(self, export_id: RetentionExportId) -> RetentionExportJob | None: ...

    def list_by_corporation(
        self,
        corporation_id: CorporationId | None = None,
    ) -> tuple[RetentionExportJob, ...]: ...

    def get_audit_fields(
        self,
        export_id: RetentionExportId,
    ) -> tuple[str | None, str | None]: ...

    def get_store_corporation_id(self, store_id: str) -> str | None: ...


class RetentionExportUnitOfWork(Protocol):
    """法定保存出力更新の原子性境界を表す Unit of Work 契約。"""

    @property
    def retention_exports(self) -> RetentionExportRepository:
        """同一トランザクション内の法定保存出力リポジトリを返す。"""
        ...

    def __enter__(self) -> RetentionExportUnitOfWork:
        """トランザクションスコープを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄して資源を解放する。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def rollback(self) -> None:
        """変更を破棄する。"""
        ...

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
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
        """包括監査ログへ追記する。"""
        ...

    def find_active_delegated_session(
        self,
        *,
        vendor_user_id: str,
        tenant_id: str,
        at: AwareDatetime,
    ) -> str | None:
        """有効な保守代行セッションの代行元を返す。"""
        ...


class RetentionExportUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成するファクトリ。"""

    def __call__(self) -> RetentionExportUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class RetentionExportQueryGateway(Protocol):
    """法定保存出力の参照・検索を担う永続化クエリポート。"""

    def get(self, export_id: RetentionExportId) -> RetentionExportJob | None:
        """ID に一致する出力手続を返す。"""
        ...

    def list_history(
        self,
        *,
        corporation_id: CorporationId | None = None,
        status: str | None = None,
    ) -> tuple[RetentionExportJob, ...]:
        """条件に一致する出力手続を作成順に返す。"""
        ...

    def get_audit_fields(
        self,
        export_id: RetentionExportId,
    ) -> tuple[str | None, str | None]:
        """出力手続に記録された根拠と記録者を返す。"""
        ...

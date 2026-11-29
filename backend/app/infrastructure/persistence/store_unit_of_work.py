"""SQLAlchemy を用いた店舗 Unit of Work 実装。"""

from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.corporation_store_brand_repository import (
    SqlAlchemyCorporationStoreBrandRepository,
)
from app.infrastructure.persistence.database import (
    STORE_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
)
from app.infrastructure.persistence.facility_license_repository import (
    SqlAlchemyFacilityLicenseRepository,
)
from app.infrastructure.persistence.insurance_designation_repository import (
    SqlAlchemyInsuranceDesignationRepository,
)
from app.infrastructure.persistence.store_brand_repository import (
    SqlAlchemyStoreBrandAssignmentRepository,
)
from app.infrastructure.persistence.store_location_repository import (
    SqlAlchemyStoreLocationRepository,
)
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
)
from app.infrastructure.persistence.store_repository import (
    SqlAlchemyOperatorCorporationLookup,
    SqlAlchemyStoreRepository,
)


class SqlAlchemyStoreUnitOfWork:
    """1 操作ごとに独立したトランザクションを提供する店舗 Unit of Work。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._audit_context = AuditContext()
        self._stores: SqlAlchemyStoreRepository
        self._corporation_lookup: SqlAlchemyOperatorCorporationLookup
        self._locations: SqlAlchemyStoreLocationRepository
        self._brands: SqlAlchemyStoreBrandAssignmentRepository
        self._brand_catalog: SqlAlchemyCorporationStoreBrandRepository
        self._operations: SqlAlchemyStoreOperationRepository
        self._licenses: SqlAlchemyFacilityLicenseRepository
        self._designations: SqlAlchemyInsuranceDesignationRepository

    @property
    def stores(self) -> SqlAlchemyStoreRepository:
        """同一トランザクション内の店舗リポジトリを返す。"""
        return self._stores

    @property
    def corporation_lookup(self) -> SqlAlchemyOperatorCorporationLookup:
        """同一トランザクション内の所属法人照会ポートを返す。"""
        return self._corporation_lookup

    @property
    def locations(self) -> SqlAlchemyStoreLocationRepository:
        """同一トランザクション内の物理拠点リポジトリを返す。"""
        return self._locations

    @property
    def brands(self) -> SqlAlchemyStoreBrandAssignmentRepository:
        """同一トランザクション内の屋号割当リポジトリを返す。"""
        return self._brands

    @property
    def brand_catalog(self) -> SqlAlchemyCorporationStoreBrandRepository:
        """同一トランザクション内の法人別屋号リポジトリを返す。"""
        return self._brand_catalog

    @property
    def operations(self) -> SqlAlchemyStoreOperationRepository:
        """同一トランザクション内の店舗運用情報リポジトリを返す。"""
        return self._operations

    @property
    def licenses(self) -> SqlAlchemyFacilityLicenseRepository:
        """同一トランザクション内の店舗行政許可リポジトリを返す。"""
        return self._licenses

    @property
    def designations(self) -> SqlAlchemyInsuranceDesignationRepository:
        """同一トランザクション内の保険薬局指定リポジトリを返す。"""
        return self._designations

    def __enter__(self) -> SqlAlchemyStoreUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=STORE_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "店舗データの書き込みが競合しました。再試行してください。",
                    code="STORE_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._audit_context = AuditContext()
        self._stores = SqlAlchemyStoreRepository(connection, self._audit_context)
        self._corporation_lookup = SqlAlchemyOperatorCorporationLookup(connection)
        self._locations = SqlAlchemyStoreLocationRepository(connection, self._audit_context)
        self._brands = SqlAlchemyStoreBrandAssignmentRepository(connection, self._audit_context)
        self._brand_catalog = SqlAlchemyCorporationStoreBrandRepository(connection)
        self._operations = SqlAlchemyStoreOperationRepository(connection)
        self._licenses = SqlAlchemyFacilityLicenseRepository(connection)
        self._designations = SqlAlchemyInsuranceDesignationRepository(connection)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        try:
            if (
                not self._committed
                and self._transaction is not None
                and self._transaction.is_active
            ):
                self._transaction.rollback()
        finally:
            if self._connection is not None:
                self._connection.close()
            self._transaction = None
            self._connection = None

    def commit(self) -> None:
        """現在のトランザクションを確定する。"""
        if self._transaction is None:
            raise RuntimeError("トランザクションが開始されていません。")
        self._transaction.commit()
        self._committed = True

    def rollback(self) -> None:
        """現在のトランザクションを破棄する。"""
        if self._transaction is not None and self._transaction.is_active:
            self._transaction.rollback()

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
        self._audit_context.current = audit


class SqlAlchemyStoreUnitOfWorkFactory:
    """操作ごとの SqlAlchemyStoreUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyStoreUnitOfWork:
        return SqlAlchemyStoreUnitOfWork(self._engine)

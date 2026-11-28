"""SQLAlchemy を用いた店舗 Unit of Work 実装。"""

from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction

from app.application.foundation.errors import ApplicationConflictError
from app.infrastructure.persistence.database import (
    STORE_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
)
from app.infrastructure.persistence.store_repository import (
    SqlAlchemyOperatorCorporationLookup,
    SqlAlchemyStoreOperatorAssignmentRepository,
    SqlAlchemyStoreRepository,
)


class SqlAlchemyStoreUnitOfWork:
    """1 操作ごとに独立したトランザクションを提供する店舗 Unit of Work。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._stores: SqlAlchemyStoreRepository
        self._operators: SqlAlchemyStoreOperatorAssignmentRepository
        self._corporation_lookup: SqlAlchemyOperatorCorporationLookup

    @property
    def stores(self) -> SqlAlchemyStoreRepository:
        """同一トランザクション内の店舗リポジトリを返す。"""
        return self._stores

    @property
    def operators(self) -> SqlAlchemyStoreOperatorAssignmentRepository:
        """同一トランザクション内の開設者関係リポジトリを返す。"""
        return self._operators

    @property
    def corporation_lookup(self) -> SqlAlchemyOperatorCorporationLookup:
        """同一トランザクション内の開設者法人照会ポートを返す。"""
        return self._corporation_lookup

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
        self._stores = SqlAlchemyStoreRepository(connection)
        self._operators = SqlAlchemyStoreOperatorAssignmentRepository(connection)
        self._corporation_lookup = SqlAlchemyOperatorCorporationLookup(connection)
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


class SqlAlchemyStoreUnitOfWorkFactory:
    """操作ごとの SqlAlchemyStoreUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyStoreUnitOfWork:
        return SqlAlchemyStoreUnitOfWork(self._engine)

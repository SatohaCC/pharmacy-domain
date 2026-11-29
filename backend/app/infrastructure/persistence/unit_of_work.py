"""SQLAlchemy を用いた Unit of Work 実装。"""

from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError
from app.domain.corporate import CorporateRelationId
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.corporate_relation_repository import (
    SqlAlchemyCorporateRelationRepository,
)
from app.infrastructure.persistence.corporation_repository import (
    SqlAlchemyCorporationRepository,
)
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
)


class SqlAlchemyCorporationUnitOfWork:
    """1 操作ごとに独立したトランザクションを提供する法人 Unit of Work。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._audit_context = AuditContext()
        self._corporations: SqlAlchemyCorporationRepository
        self._relations: SqlAlchemyCorporateRelationRepository

    @property
    def corporations(self) -> SqlAlchemyCorporationRepository:
        """同一トランザクション内の法人集約リポジトリを返す。"""
        return self._corporations

    @property
    def relations(self) -> SqlAlchemyCorporateRelationRepository:
        """同一トランザクション内の法人間関係リポジトリを返す。"""
        return self._relations

    def __enter__(self) -> SqlAlchemyCorporationUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=CORPORATION_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "法人データの書き込みが競合しました。再試行してください。",
                    code="CORPORATION_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._audit_context = AuditContext()
        self._corporations = SqlAlchemyCorporationRepository(connection, self._audit_context)
        self._relations = SqlAlchemyCorporateRelationRepository(connection, self._audit_context)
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

    def latest_relation_audit(self, relation_id: CorporateRelationId) -> AuditMetadata | None:
        """関係の最新改訂に紐づく監査メタデータを返す。"""
        return self._relations.latest_audit(relation_id)


class SqlAlchemyCorporationUnitOfWorkFactory:
    """操作ごとの SqlAlchemyCorporationUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyCorporationUnitOfWork:
        return SqlAlchemyCorporationUnitOfWork(self._engine)

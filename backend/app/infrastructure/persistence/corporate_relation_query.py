"""読み取り専用接続から法人間関係を参照する。"""

from datetime import date

from sqlalchemy import Engine

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate import (
    CorporateRelation,
    CorporateRelationId,
    CorporateRelationRevision,
    CorporateRelationType,
    CorporationId,
)
from app.domain.foundation import AwareDatetime
from app.infrastructure.persistence.corporate_relation_repository import (
    SqlAlchemyCorporateRelationRepository,
)


class SqlAlchemyCorporateRelationQueryPort:
    """読み取り操作ごとに独立した接続を使用する。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get(
        self, relation_id: CorporateRelationId, cutoff: AwareDatetime | None = None
    ) -> AuditedAggregate[CorporateRelation] | None:
        """記録時点での最新状態と監査メタデータを取得する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyCorporateRelationRepository(connection).get_with_audit(
                relation_id, cutoff
            )

    def list_revisions(
        self, relation_id: CorporateRelationId
    ) -> tuple[tuple[CorporateRelationRevision, AuditMetadata], ...]:
        """改訂履歴と監査メタデータを取得する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyCorporateRelationRepository(connection).list_revisions(relation_id)

    def list_relations(
        self,
        corporation_id: CorporationId | None,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
        relation_type: CorporateRelationType | None = None,
    ) -> tuple[AuditedAggregate[CorporateRelation], ...]:
        """両端の法人 ID、有効日、記録日時および種別で絞り込む。"""
        with self._engine.connect() as connection:
            return SqlAlchemyCorporateRelationRepository(connection).list_relations_with_audit(
                corporation_id,
                as_of,
                recorded_as_of,
                relation_type,
            )

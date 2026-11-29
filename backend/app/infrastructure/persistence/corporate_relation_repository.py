"""SQLAlchemy を用いて法人間関係と改訂を永続化する。"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Connection, RowMapping, Select, func, insert, or_, select
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate import (
    CorporateRelation,
    CorporateRelationId,
    CorporateRelationRevision,
    CorporateRelationType,
    CorporationId,
)
from app.domain.foundation import AwareDatetime, DomainConflictError, EffectiveDateRange
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    corporate_relation_revisions_table as revisions,
)
from app.infrastructure.persistence.database import corporate_relations_table as relations


def _stored_time(value: AwareDatetime) -> str:
    return value.value.astimezone(UTC).isoformat(timespec="microseconds")


def _revision(row: RowMapping) -> CorporateRelationRevision:
    return CorporateRelationRevision(
        EffectiveDateRange(row["valid_from"], row["valid_to"]),
        AwareDatetime.parse(row["recorded_at"]),
    )


def _row_to_audit(row: RowMapping) -> tuple[datetime, AuditMetadata]:
    recorded_by = row["recorded_by"]
    recorded_at = AwareDatetime.parse(row["recorded_at"]).value.astimezone(UTC)
    return recorded_at, AuditMetadata(
        evidence=str(row["evidence"]),
        recorded_by=str(recorded_by) if recorded_by is not None else None,
    )


def _relation(row: RowMapping) -> CorporateRelation:
    return CorporateRelation(
        CorporateRelationId(row["id"]),
        CorporationId(row["source_corporation_id"]),
        CorporationId(row["target_corporation_id"]),
        CorporateRelationType(row["relation_type"]),
        EffectiveDateRange(row["valid_from"], row["valid_to"]),
        AwareDatetime.parse(row["recorded_at"]),
    )


def _get_statement(
    relation_id: CorporateRelationId, cutoff: AwareDatetime | None = None
) -> Select[Any]:
    statement = (
        select(relations, revisions)
        .join(revisions, revisions.c.relation_id == relations.c.id)
        .where(relations.c.id == relation_id.value)
    )
    if cutoff is not None:
        statement = statement.where(revisions.c.recorded_at <= _stored_time(cutoff))
    return statement.order_by(revisions.c.recorded_at.desc()).limit(1)


def _latest_revisions(cutoff: AwareDatetime | None = None) -> Select[Any]:
    latest = select(
        revisions.c.relation_id, func.max(revisions.c.recorded_at).label("recorded_at")
    ).group_by(revisions.c.relation_id)
    if cutoff is not None:
        latest = latest.where(revisions.c.recorded_at <= _stored_time(cutoff))
    ranked = latest.subquery()
    return (
        select(relations, revisions)
        .join(revisions, revisions.c.relation_id == relations.c.id)
        .join(
            ranked,
            (ranked.c.relation_id == revisions.c.relation_id)
            & (ranked.c.recorded_at == revisions.c.recorded_at),
        )
    )


class SqlAlchemyCorporateRelationRepository:
    """操作単位の SQL 接続を使い、関係の改訂を追記する。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def add(self, relation: CorporateRelation) -> None:
        """関係と最初の改訂を永続化する。"""
        try:
            self._connection.execute(
                insert(relations).values(
                    id=relation.id.value,
                    source_corporation_id=relation.source_corporation_id.value,
                    target_corporation_id=relation.target_corporation_id.value,
                    relation_type=relation.relation_type.value,
                )
            )
            self._append(relation)
        except IntegrityError as exc:
            raise DomainConflictError(
                "法人間関係の登録が競合しました。", code="CORPORATE_RELATION_CONFLICT"
            ) from exc

    def get(self, relation_id: CorporateRelationId) -> CorporateRelation | None:
        """最新の改訂から関係を取得する。"""
        row = self._connection.execute(_get_statement(relation_id)).mappings().first()
        return _relation(row) if row is not None else None

    def get_with_audit(
        self, relation_id: CorporateRelationId, cutoff: AwareDatetime | None = None
    ) -> AuditedAggregate[CorporateRelation] | None:
        """指定の記録時点での最新状態と監査メタデータを取得する。"""
        row = self._connection.execute(_get_statement(relation_id, cutoff)).mappings().first()
        if row is None:
            return None
        recorded_at, audit = _row_to_audit(row)
        return AuditedAggregate(_relation(row), {recorded_at: audit})

    def list_revisions(
        self, relation_id: CorporateRelationId
    ) -> tuple[tuple[CorporateRelationRevision, AuditMetadata], ...]:
        """全改訂と監査メタデータを記録日時順に取得する。"""
        statement = (
            select(revisions)
            .where(revisions.c.relation_id == relation_id.value)
            .order_by(revisions.c.recorded_at)
        )
        rows = self._connection.execute(statement).mappings()
        return tuple((_revision(row), _row_to_audit(row)[1]) for row in rows)

    def latest_audit(self, relation_id: CorporateRelationId) -> AuditMetadata | None:
        """関係の最新改訂に紐づく監査メタデータを返す。"""
        statement = (
            select(revisions.c.evidence, revisions.c.recorded_by)
            .where(revisions.c.relation_id == relation_id.value)
            .order_by(revisions.c.recorded_at.desc())
            .limit(1)
        )
        row = self._connection.execute(statement).mappings().first()
        if row is None:
            return None
        recorded_by = row["recorded_by"]
        return AuditMetadata(
            evidence=str(row["evidence"]),
            recorded_by=str(recorded_by) if recorded_by is not None else None,
        )

    def list_overlapping(self, period: EffectiveDateRange) -> tuple[CorporateRelation, ...]:
        """最新の改訂の中から候補と有効期間が重複する関係を読み取る。"""
        statement = _latest_revisions().where(
            or_(revisions.c.valid_to.is_(None), revisions.c.valid_to > period.valid_from)
        )
        if period.valid_to is not None:
            statement = statement.where(revisions.c.valid_from < period.valid_to)
        return self._list(statement)

    def list_relations(
        self,
        corporation_id: CorporationId | None,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
        relation_type: CorporateRelationType | None = None,
    ) -> tuple[CorporateRelation, ...]:
        """指定の記録時点から見た有効な関係を取得する。"""
        statement = self._list_relations_statement(
            corporation_id, as_of, recorded_as_of, relation_type
        )
        return self._list(statement)

    def list_relations_with_audit(
        self,
        corporation_id: CorporationId | None,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
        relation_type: CorporateRelationType | None = None,
    ) -> tuple[AuditedAggregate[CorporateRelation], ...]:
        """指定の記録時点から見た有効な関係と監査メタデータを取得する。"""
        statement = self._list_relations_statement(
            corporation_id, as_of, recorded_as_of, relation_type
        )
        rows = self._connection.execute(statement.order_by(relations.c.id)).mappings()
        return tuple(
            AuditedAggregate(
                aggregate=_relation(row),
                audit_by_recorded_at=dict([_row_to_audit(row)]),
            )
            for row in rows
        )

    def _list_relations_statement(
        self,
        corporation_id: CorporationId | None,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
        relation_type: CorporateRelationType | None,
    ) -> Select[Any]:
        statement = _latest_revisions(recorded_as_of)
        if corporation_id is not None:
            statement = statement.where(
                or_(
                    relations.c.source_corporation_id == corporation_id.value,
                    relations.c.target_corporation_id == corporation_id.value,
                )
            )
        if as_of is not None:
            statement = statement.where(
                revisions.c.valid_from <= as_of,
                or_(revisions.c.valid_to.is_(None), revisions.c.valid_to > as_of),
            )
        if relation_type is not None:
            statement = statement.where(relations.c.relation_type == relation_type.value)
        return statement

    def save(self, relation: CorporateRelation) -> None:
        """最新の訂正・終了記録を追加する。"""
        try:
            self._append(relation)
        except IntegrityError as exc:
            raise DomainConflictError(
                "法人間関係の更新が競合しました。", code="CORPORATE_RELATION_CONFLICT"
            ) from exc

    def _append(self, relation: CorporateRelation) -> None:
        audit = self._audit_context.current
        self._connection.execute(
            insert(revisions).values(
                relation_id=relation.id.value,
                recorded_at=_stored_time(relation.recorded_at),
                valid_from=relation.period.valid_from,
                valid_to=relation.period.valid_to,
                evidence=audit.evidence or "",
                recorded_by=audit.recorded_by,
            )
        )

    def _list(self, statement: Select[Any]) -> tuple[CorporateRelation, ...]:
        rows = self._connection.execute(statement.order_by(relations.c.id)).mappings()
        return tuple(_relation(row) for row in rows)

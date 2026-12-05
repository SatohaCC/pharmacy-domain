"""法人間関係の有効日時と記録時点を SQLite から復元する。"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import insert

from app.application.foundation.audit import EMPTY_AUDIT, AuditMetadata
from app.domain.corporate import (
    CorporateRelation,
    CorporateRelationId,
    CorporateRelationType,
    CorporationId,
)
from app.domain.foundation import AwareDatetime, EffectiveDateRange
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.corporate_relation_query import (
    SqlAlchemyCorporateRelationQueryPort,
)
from app.infrastructure.persistence.corporate_relation_repository import (
    SqlAlchemyCorporateRelationRepository,
)
from app.infrastructure.persistence.database import corporations_table, create_app_engine, metadata


def test_revisions_are_read_from_a_new_engine_after_commit(tmp_path: Path) -> None:
    database_path = str(tmp_path / "relations.db")
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    start = date(2025, 1, 1)
    end = date(2025, 2, 1)
    original = CorporateRelation(
        CorporateRelationId("relation"),
        CorporationId("a"),
        CorporationId("b"),
        CorporateRelationType.FC_VC,
        EffectiveDateRange(start),
        AwareDatetime(timestamp),
    )
    ended = original.end(end_date=end, recorded_at=AwareDatetime(timestamp + timedelta(seconds=1)))
    engine = create_app_engine(database_path)
    try:
        metadata.create_all(engine)
        with engine.begin() as connection:
            for identifier in ("a", "b"):
                connection.execute(
                    insert(corporations_table).values(
                        id=identifier,
                        corporation_key=f"KEY00{identifier.upper()}",
                        category="corporation",
                        name=identifier,
                        address="",
                        status="active",
                        created_at=timestamp.isoformat(),
                        updated_at=timestamp.isoformat(),
                    )
                )
            audit_context = AuditContext(
                current=AuditMetadata(evidence="契約書", recorded_by="user-1")
            )
            repository = SqlAlchemyCorporateRelationRepository(connection, audit_context)
            repository.add(original)
            audit_context.current = AuditMetadata(evidence="契約書", recorded_by="user-2")
            repository.save(ended)
    finally:
        engine.dispose()

    reader = create_app_engine(database_path)
    try:
        queries = SqlAlchemyCorporateRelationQueryPort(reader)
        saved = queries.get(original.id)
        before = queries.get(original.id, AwareDatetime(timestamp))
        history = queries.list_revisions(original.id)
        old_view = queries.list_relations(CorporationId("b"), end, AwareDatetime(timestamp))
        new_view = queries.list_relations(CorporationId("b"), end, None)
    finally:
        reader.dispose()

    assert saved is not None
    assert saved.aggregate == ended
    assert saved.audit_for(original.recorded_at) == EMPTY_AUDIT
    assert before is not None
    assert before.aggregate == original
    assert [revision.recorded_at for revision, _ in history] == [
        original.recorded_at,
        ended.recorded_at,
    ]
    assert before.audit_for(original.recorded_at) == AuditMetadata(
        evidence="契約書", recorded_by="user-1"
    )
    assert saved.audit_for(ended.recorded_at) == AuditMetadata(
        evidence="契約書", recorded_by="user-2"
    )
    assert len(old_view) == 1
    assert old_view[0].aggregate == original
    assert old_view[0].audit_for(original.recorded_at) == AuditMetadata(
        evidence="契約書", recorded_by="user-1"
    )
    assert new_view == ()

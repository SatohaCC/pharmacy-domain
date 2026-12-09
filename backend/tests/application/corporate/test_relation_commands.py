"""法人間関係の訂正ユースケースが記録順を維持することを検証する。"""

from datetime import UTC, date, datetime, timedelta
from types import TracebackType

from app.application.corporate.contracts import CorrectCorporateRelationInput
from app.application.corporate.relation_commands import CorporateRelationCommandService
from app.application.foundation.audit import AuditMetadata
from app.domain.corporate import (
    CorporateNumber,
    CorporateRelation,
    CorporateRelationId,
    CorporateRelationType,
    Corporation,
    CorporationId,
    CorporationRevision,
    CorporationSnapshot,
)
from app.domain.corporate.primitives import CorporationKey
from app.domain.foundation import AwareDatetime, EffectiveDateRange
from tests.application.corporate.test_use_cases import _FixedClock, _SequentialIdGenerator


class _FakeCorporationRepo:
    def add(self, corporation: Corporation, revision: CorporationRevision) -> CorporationSnapshot:
        raise NotImplementedError

    def get(self, corporation_id: CorporationId) -> Corporation | None:
        return None

    def get_at(self, corporation: Corporation, as_of: date) -> CorporationSnapshot | None:
        return None

    def exists_by_corporate_number(
        self,
        corporate_number: CorporateNumber,
        *,
        exclude_id: CorporationId | None = None,
    ) -> bool:
        return False

    def exists_by_corporation_key(
        self,
        corporation_key: CorporationKey,
        *,
        exclude_id: CorporationId | None = None,
    ) -> bool:
        return False

    def save(
        self,
        corporation: Corporation,
        *,
        as_of_today: date,
        revision: CorporationRevision | None = None,
    ) -> CorporationSnapshot:
        raise NotImplementedError


class _FakeCorporateRelationRepo:
    def __init__(self, initial: tuple[CorporateRelation, ...] = ()) -> None:
        self.items: dict[CorporateRelationId, CorporateRelation] = {
            item.id: item for item in initial
        }

    def add(self, relation: CorporateRelation) -> None:
        self.items[relation.id] = relation

    def get(self, relation_id: CorporateRelationId) -> CorporateRelation | None:
        return self.items.get(relation_id)

    def save(self, relation: CorporateRelation) -> None:
        self.items[relation.id] = relation

    def list_overlapping(self, period: EffectiveDateRange) -> tuple[CorporateRelation, ...]:
        return tuple(item for item in self.items.values() if item.period.overlaps(period))


class _FakeCorporateRelationUoW:
    def __init__(
        self,
        relations: _FakeCorporateRelationRepo,
        audits: dict[CorporateRelationId, AuditMetadata],
    ) -> None:
        self.corporations = _FakeCorporationRepo()
        self.relations = relations
        self.audits = audits
        self.last_audit: AuditMetadata | None = None
        self.committed = False

    def __enter__(self) -> _FakeCorporateRelationUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        pass

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        pass

    def set_audit(self, audit: AuditMetadata) -> None:
        self.last_audit = audit

    def latest_relation_audit(self, relation_id: CorporateRelationId) -> AuditMetadata | None:
        return self.audits.get(relation_id)


def test_evidence_correction_gets_a_later_timestamp_even_with_a_fixed_clock() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    period = EffectiveDateRange(date(2025, 1, 1))
    original = CorporateRelation(
        CorporateRelationId("relation-id"),
        CorporationId("a"),
        CorporationId("b"),
        CorporateRelationType.AFFILIATE,
        period,
        AwareDatetime(now),
    )
    relations = _FakeCorporateRelationRepo(initial=(original,))
    uow = _FakeCorporateRelationUoW(
        relations=relations,
        audits={original.id: AuditMetadata(evidence="初回")},
    )
    service = CorporateRelationCommandService(
        uow_factory=lambda: uow, clock=_FixedClock(now), id_generator=_SequentialIdGenerator()
    )

    result = service.correct_relation(
        original.id.value, CorrectCorporateRelationInput(evidence="訂正")
    )

    assert result.evidence == "訂正"
    assert result.recorded_at == now + timedelta(microseconds=1)
    saved = relations.get(original.id)
    assert saved is not None
    assert saved.period == period
    assert saved.recorded_at.value == now + timedelta(microseconds=1)
    assert uow.last_audit == AuditMetadata(evidence="訂正")
    assert uow.committed is True

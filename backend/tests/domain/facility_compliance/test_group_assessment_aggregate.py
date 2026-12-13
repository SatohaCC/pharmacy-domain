"""同一グループ判定集約の不変条件とグラフ走査の単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.corporate.value_objects import CorporateRelationType
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.exceptions import InvalidGroupAssessmentError
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.services import resolve_same_group
from app.domain.facility_compliance.value_objects import CorporateRelationEvidence
from app.domain.foundation.primitives import AwareDatetime


def _at(raw: str) -> AwareDatetime:
    return AwareDatetime(datetime.fromisoformat(raw))


def _evidence(
    relation_id: str,
    source: str,
    target: str,
    valid_from: date = date(2026, 1, 1),
    valid_to: date | None = None,
) -> CorporateRelationEvidence:
    return CorporateRelationEvidence(
        relation_id=CorporateRelationId(relation_id),
        source_corporation_id=CorporationId(source),
        target_corporation_id=CorporationId(target),
        relation_type=CorporateRelationType.PARENT_CHILD,
        valid_from=valid_from,
        valid_to=valid_to,
        recorded_at=_at("2026-01-02T00:00:00+00:00"),
    )


def test_resolve_same_group_traverses_only_effective_relations() -> None:
    targets = frozenset({CorporationId("a")})
    evidences = (
        _evidence("r1", "a", "b"),
        _evidence("r2", "b", "c", valid_from=date(2026, 6, 1)),
    )
    before = resolve_same_group(targets, evidences, basis_date=date(2026, 3, 1))
    after = resolve_same_group(targets, evidences, basis_date=date(2026, 7, 1))
    assert before == frozenset({CorporationId("a"), CorporationId("b")})
    assert after == frozenset({CorporationId("a"), CorporationId("b"), CorporationId("c")})


def test_draft_and_confirm_freezes_result() -> None:
    draft = GroupAssessment.draft(
        id=GroupAssessmentId("ga-001"),
        regime_version=ReimbursementRegimeVersion("2026-04"),
        basis_date=date(2026, 4, 1),
        targets=frozenset({CorporationId("a"), CorporationId("b")}),
        evidences=(_evidence("r1", "a", "b"),),
        created_at=_at("2026-04-02T00:00:00+00:00"),
    )
    assert draft.members == frozenset({CorporationId("a"), CorporationId("b")})
    confirmed = draft.confirm(
        confirmed_by="vendor-admin-1",
        confirmed_at=_at("2026-04-03T00:00:00+00:00"),
    )
    assert confirmed.status.value == "confirmed"
    with pytest.raises(InvalidGroupAssessmentError):
        confirmed.confirm(
            confirmed_by="vendor-admin-1",
            confirmed_at=_at("2026-04-04T00:00:00+00:00"),
        )


def test_draft_rejects_missing_targets_and_missing_evidence() -> None:
    with pytest.raises(InvalidGroupAssessmentError):
        GroupAssessment.draft(
            id=GroupAssessmentId("ga-002"),
            regime_version=ReimbursementRegimeVersion("2026-04"),
            basis_date=date(2026, 4, 1),
            targets=frozenset(),
            evidences=(),
            created_at=_at("2026-04-02T00:00:00+00:00"),
        )
    with pytest.raises(InvalidGroupAssessmentError):
        GroupAssessment.draft(
            id=GroupAssessmentId("ga-003"),
            regime_version=ReimbursementRegimeVersion("2026-04"),
            basis_date=date(2026, 4, 1),
            targets=frozenset({CorporationId("a"), CorporationId("b")}),
            evidences=(),
            created_at=_at("2026-04-02T00:00:00+00:00"),
        )


def test_singleton_group_without_relations_is_allowed() -> None:
    draft = GroupAssessment.draft(
        id=GroupAssessmentId("ga-004"),
        regime_version=ReimbursementRegimeVersion("2026-04"),
        basis_date=date(2026, 4, 1),
        targets=frozenset({CorporationId("solo")}),
        evidences=(),
        created_at=AwareDatetime(datetime(2026, 4, 2, tzinfo=UTC)),
    )
    assert draft.members == frozenset({CorporationId("solo")})


def test_draft_rejects_disconnected_targets_and_excludes_unrelated_evidences() -> None:
    unrelated_evidence = CorporateRelationEvidence(
        relation_id=CorporateRelationId("rel-unrelated"),
        source_corporation_id=CorporationId("x"),
        target_corporation_id=CorporationId("y"),
        relation_type=CorporateRelationType.PARENT_CHILD,
        valid_from=date(2026, 1, 1),
        valid_to=None,
        recorded_at=_at("2026-01-01T00:00:00+00:00"),
    )
    related_evidence = CorporateRelationEvidence(
        relation_id=CorporateRelationId("rel-related"),
        source_corporation_id=CorporationId("a"),
        target_corporation_id=CorporationId("b"),
        relation_type=CorporateRelationType.PARENT_CHILD,
        valid_from=date(2026, 1, 1),
        valid_to=None,
        recorded_at=_at("2026-01-01T00:00:00+00:00"),
    )

    with pytest.raises(InvalidGroupAssessmentError):
        GroupAssessment.draft(
            id=GroupAssessmentId("ga-005"),
            regime_version=ReimbursementRegimeVersion("2026-04"),
            basis_date=date(2026, 4, 1),
            targets=frozenset({CorporationId("a"), CorporationId("b")}),
            evidences=(unrelated_evidence,),
            created_at=_at("2026-04-02T00:00:00+00:00"),
        )

    draft = GroupAssessment.draft(
        id=GroupAssessmentId("ga-006"),
        regime_version=ReimbursementRegimeVersion("2026-04"),
        basis_date=date(2026, 4, 1),
        targets=frozenset({CorporationId("a")}),
        evidences=(related_evidence, unrelated_evidence),
        created_at=_at("2026-04-02T00:00:00+00:00"),
    )
    assert draft.members == frozenset({CorporationId("a"), CorporationId("b")})
    assert draft.evidences == (related_evidence,)

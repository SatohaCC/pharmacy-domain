"""法人間関係グラフの基準日走査による同一グループ導出。"""

from datetime import date

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.exceptions import InvalidGroupAssessmentError
from app.domain.facility_compliance.value_objects import CorporateRelationEvidence


def resolve_same_group(
    targets: frozenset[CorporationId],
    evidences: tuple[CorporateRelationEvidence, ...],
    *,
    basis_date: date,
) -> frozenset[CorporationId]:
    """対象法人から基準日に有効な関係のみをたどって到達可能な法人集合を返す。"""
    members, _ = resolve_same_group_with_evidences(targets, evidences, basis_date=basis_date)
    return members


def resolve_same_group_with_evidences(
    targets: frozenset[CorporationId],
    evidences: tuple[CorporateRelationEvidence, ...],
    *,
    basis_date: date,
) -> tuple[frozenset[CorporationId], tuple[CorporateRelationEvidence, ...]]:
    """基準日に有効な関係から対象法人の連結成分と使用した根拠のみを返す。"""
    if not targets:
        raise InvalidGroupAssessmentError(
            "対象法人を1件以上指定してください。",
            details={"field": "targets"},
        )
    active = [evidence for evidence in evidences if evidence.is_effective_on(basis_date)]
    adjacency: dict[CorporationId, set[CorporationId]] = {}
    for evidence in active:
        adjacency.setdefault(evidence.source_corporation_id, set()).add(
            evidence.target_corporation_id
        )
        adjacency.setdefault(evidence.target_corporation_id, set()).add(
            evidence.source_corporation_id
        )
    seed = min(targets, key=lambda corp: corp.value)
    visited: set[CorporationId] = set()
    frontier = [seed]
    while frontier:
        current = frontier.pop()
        if current in visited:
            continue
        visited.add(current)
        for neighbor in adjacency.get(current, ()):
            if neighbor not in visited:
                frontier.append(neighbor)
    reachable = frozenset(visited)
    if not targets.issubset(reachable):
        raise InvalidGroupAssessmentError(
            "根拠となる法人間関係が不足しているため同一グループとして確定できません。",
            details={"field": "evidences"},
        )
    used_evidences = tuple(
        evidence
        for evidence in active
        if evidence.source_corporation_id in reachable
        and evidence.target_corporation_id in reachable
    )
    return reachable, used_evidences

"""法人間関係グラフの基準日走査による同一グループ導出。"""

from datetime import date
from fractions import Fraction

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.exceptions import InvalidGroupAssessmentError
from app.domain.facility_compliance.value_objects import (
    AddOnBillingDecision,
    CorporateRelationEvidence,
    SpecialDispensingBasicCategory,
    TargetAddOn,
)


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


# 特別Bでは対象加算をすべて算定不可とする（`standards.py` から逐語移設）。
_SPECIAL_B_UNBILLABLE: frozenset[TargetAddOn] = frozenset(TargetAddOn)

# 特別Aでは所定点数の 10/100 とする加算（`standards.py` から逐語移設）。
_SPECIAL_A_TENTH_RATE: frozenset[TargetAddOn] = frozenset(
    {
        TargetAddOn.REGIONAL_SUPPORT_4,
        TargetAddOn.REGIONAL_SUPPORT_5,
        TargetAddOn.BIOSIMILAR,
        TargetAddOn.HOME_CARE_1,
        TargetAddOn.HOME_CARE_2,
    }
)


def evaluate_r8_special_basic_add_on_linkage(
    category: SpecialDispensingBasicCategory,
    add_on: TargetAddOn,
    *,
    related_institution_filed_infection_control: bool = False,
) -> AddOnBillingDecision:
    """令和8年度改定の特別調剤基本料A/Bと対象加算の連動を純粋判定する。

    - 特別B: 対象加算はすべて算定不可。
    - 特別A: 地域支援・医薬品供給対応体制加算4/5、バイオ後続品調剤体制加算、
      在宅薬学総合体制加算1/2は所定点数の 10/100。連携強化加算は、特定の関係
      医療機関が外来感染対策向上加算または感染対策向上加算を届出している場合に算定不可。
    - その他: 対象加算は通常どおり算定可能。
    """
    if category is SpecialDispensingBasicCategory.SPECIAL_B and add_on in _SPECIAL_B_UNBILLABLE:
        return AddOnBillingDecision(add_on=add_on, billable=False, rate=Fraction(0, 1))
    if category is SpecialDispensingBasicCategory.SPECIAL_A:
        if add_on in _SPECIAL_A_TENTH_RATE:
            return AddOnBillingDecision(add_on=add_on, billable=True, rate=Fraction(10, 100))
        if (
            add_on is TargetAddOn.COLLABORATION_STRENGTHENING
            and related_institution_filed_infection_control
        ):
            return AddOnBillingDecision(add_on=add_on, billable=False, rate=Fraction(0, 1))
    return AddOnBillingDecision(add_on=add_on, billable=True, rate=Fraction(1, 1))


def evaluate_r8_special_basic_linkages(
    category: SpecialDispensingBasicCategory,
    add_ons: tuple[TargetAddOn, ...],
    *,
    related_institution_filed_infection_control: bool = False,
) -> tuple[AddOnBillingDecision, ...]:
    """複数対象加算について令和8年度改定の連動判定をまとめて返す。"""
    return tuple(
        evaluate_r8_special_basic_add_on_linkage(
            category,
            add_on,
            related_institution_filed_infection_control=(
                related_institution_filed_infection_control
            ),
        )
        for add_on in add_ons
    )

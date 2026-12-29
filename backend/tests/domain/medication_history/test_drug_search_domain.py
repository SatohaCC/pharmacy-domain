"""薬品名横断検索のドメインモデル・正規化・有効本文解決のテスト。"""

from datetime import UTC, datetime
from types import MappingProxyType

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import CareEvent, MedicationRevision
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
    MedicationRevisionId,
)
from app.domain.medication_history.primitives import CheckItem, RevisionReason
from app.domain.medication_history.services import resolve_effective_entries
from app.domain.medication_history.value_objects import (
    DrugNameQuery,
    MedicationDraft,
    MedicationEntry,
    NsipsChangePolicy,
    ResolvedCareSettings,
    RevisionKind,
    is_concomitant_note_key,
)
from app.domain.store.identifiers import StoreId


def _event(entries: dict[str, str]) -> CareEvent:
    now = AwareDatetime(datetime(2027, 1, 10, 1, 0, tzinfo=UTC))
    return CareEvent(
        id=CareEventId("ev-1"),
        tenant_id=TenantId("corp-a"),
        patient_id=CarePatientId("p-1"),
        store_id=StoreId("store-a"),
        event_type_id="prescription",
        event_type_name="処方箋受付",
        occurred_at=now,
        created_at=now,
        created_by=UserId("u-1"),
        settings=ResolvedCareSettings(None, None, (), NsipsChangePolicy.REOPEN),
        version=3,
        draft=MedicationDraft(
            UserId("u-1"),
            MappingProxyType({CheckItem(k): v for k, v in entries.items()}),
        ),
        confirmed_by=UserId("u-1"),
        confirmed_at=now,
    )


def _revision(
    rev_id: str,
    kind: RevisionKind,
    before_entries: dict[str, str],
    entries: dict[str, str],
    *,
    recorded_at: datetime,
    confirmed: bool,
) -> MedicationRevision:
    at = AwareDatetime(recorded_at)
    return MedicationRevision(
        id=MedicationRevisionId(rev_id),
        event_id=CareEventId("ev-1"),
        tenant_id=TenantId("corp-a"),
        patient_id=CarePatientId("p-1"),
        store_id=StoreId("store-a"),
        author_id=UserId("u-1"),
        kind=kind,
        reason=RevisionReason("テスト理由"),
        before_entries={CheckItem(k): v for k, v in before_entries.items()},
        entries={CheckItem(k): v for k, v in entries.items()},
        recorded_at=at,
        base_event_version=3,
        confirmed_by=UserId("u-1") if confirmed else None,
        confirmed_at=at if confirmed else None,
    )


def test_medication_entry_validation_and_matching() -> None:
    with pytest.raises(DomainValidationError):
        MedicationEntry()
    with pytest.raises(DomainValidationError):
        MedicationEntry(brand_name="   ", generic_name="", ingredient_name="　")
    with pytest.raises(DomainValidationError):
        MedicationEntry(brand_name="あ" * 121)

    entry = MedicationEntry(
        brand_name="ロキソニン錠60mg",
        generic_name="ロキソプロフェンNa錠",
        ingredient_name="ロキソプロフェンナトリウム水和物",
    )
    assert entry.display_name == "ロキソニン錠60mg"
    assert DrugNameQuery.parse("ろきそにん").matches_entry(entry)
    assert DrugNameQuery.parse("ﾛｷｿﾌﾟﾛﾌｪﾝ").matches_entry(entry)
    assert DrugNameQuery.parse("ナトリウム水和物").matches_entry(entry)
    assert not DrugNameQuery.parse("アセトアミノフェン").matches_entry(entry)

    generic_only = MedicationEntry(generic_name="アムロジピン錠")
    assert generic_only.display_name == "アムロジピン錠"
    ingredient_only = MedicationEntry(ingredient_name="エナラプリル")
    assert ingredient_only.display_name == "エナラプリル"


def test_drug_name_query_boundaries() -> None:
    assert DrugNameQuery.parse("ロキ").normalized == "ロキ"
    assert len(DrugNameQuery.parse("あ" * 100).normalized) == 100
    for short in ("", "   ", "薬", "　薬　"):
        with pytest.raises(DomainValidationError) as exc:
            DrugNameQuery.parse(short)
        assert exc.value.code == "SEARCH_QUERY_TOO_SHORT"
    with pytest.raises(DomainValidationError):
        DrugNameQuery.parse("あ" * 101)


def test_concomitant_note_key_detection() -> None:
    assert is_concomitant_note_key("併用薬")
    assert is_concomitant_note_key("OTC相談")
    assert is_concomitant_note_key("otc薬")
    assert is_concomitant_note_key("市販薬メモ")
    assert not is_concomitant_note_key("SOAP")
    assert not is_concomitant_note_key("残薬")


def test_resolve_effective_entries_excludes_superseded_correction_and_unconfirmed() -> None:
    event = _event({"併用薬": "旧薬A", "OTC": "初期市販薬"})
    confirmed_corr = _revision(
        "rev-1",
        RevisionKind.CORRECTION,
        {"併用薬": "旧薬A"},
        {"併用薬": "新薬B"},
        recorded_at=datetime(2027, 1, 11, 1, 0, tzinfo=UTC),
        confirmed=True,
    )
    confirmed_add = _revision(
        "rev-2",
        RevisionKind.ADDENDUM,
        {"OTC": "初期市販薬"},
        {"OTC": "追加市販薬C"},
        recorded_at=datetime(2027, 1, 12, 1, 0, tzinfo=UTC),
        confirmed=True,
    )
    unconfirmed_corr = _revision(
        "rev-3",
        RevisionKind.CORRECTION,
        {"併用薬": "新薬B"},
        {"併用薬": "未確定薬D"},
        recorded_at=datetime(2027, 1, 13, 1, 0, tzinfo=UTC),
        confirmed=False,
    )

    resolved = resolve_effective_entries(event, [unconfirmed_corr, confirmed_add, confirmed_corr])

    assert resolved["併用薬"] == "新薬B"
    assert "旧薬A" not in resolved["併用薬"]
    assert "未確定薬D" not in resolved["併用薬"]
    assert "初期市販薬" in resolved["OTC"]
    assert "追加市販薬C" in resolved["OTC"]


@given(text=st.text(alphabet=st.characters(categories=("L", "N", "Zs")), min_size=2, max_size=30))
def test_drug_query_whitespace_invariance(text: str) -> None:
    compact = "".join(ch for ch in text if not ch.isspace())
    if len(compact) < 2:
        return
    q1 = DrugNameQuery.parse(text)
    q2 = DrugNameQuery.parse(f"  {text}　")
    assert q1.normalized == q2.normalized

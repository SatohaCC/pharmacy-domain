"""データ承継の状態遷移・冪等実行・遡及修正禁止ガードを検証する。"""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import DataSuccession
from app.domain.corporate.exceptions import (
    DuplicateSuccessionCopyError,
    InvalidSuccessionTransitionError,
    RetroactiveModificationError,
)
from app.domain.corporate.identifiers import CorporationId, DataSuccessionId
from app.domain.corporate.primitives import SuccessionIdempotencyKey
from app.domain.corporate.services import guard_no_retroactive_modification
from app.domain.corporate.value_objects import (
    ConsentPolicy,
    StoreIdContinuity,
    SuccessionKind,
    SuccessionRecordType,
    SuccessionScope,
    SuccessionStatus,
)
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_MIGRATION_DATE = date(2026, 4, 1)
_APPROVED_BY = UserId("approver-1")
_APPROVED_AT = AwareDatetime(datetime(2026, 3, 1, 9, 0, tzinfo=UTC))
_EXECUTED_AT = AwareDatetime(datetime(2026, 4, 1, 9, 0, tzinfo=UTC))
_IDEMPOTENCY_KEY = SuccessionIdempotencyKey("succession-execute-1")


def _scope(
    *,
    store_ids: frozenset[StoreId] | None = None,
    record_types: frozenset[SuccessionRecordType] | None = None,
) -> SuccessionScope:
    return SuccessionScope(
        store_ids=store_ids if store_ids is not None else frozenset({StoreId("store-1")}),
        record_types=(
            record_types
            if record_types is not None
            else frozenset({SuccessionRecordType.DISPENSING, SuccessionRecordType.BILLING})
        ),
        consent_policy=ConsentPolicy.PATIENT_CONSENT,
    )


def _draft(
    *,
    source: str = "source-corp",
    target: str = "target-corp",
    scope: SuccessionScope | None = None,
    status: SuccessionStatus = SuccessionStatus.DRAFT,
) -> DataSuccession:
    return DataSuccession(
        id=DataSuccessionId("succession-1"),
        kind=SuccessionKind.BUSINESS_TRANSFER,
        source_corporation_id=CorporationId(source),
        target_corporation_id=CorporationId(target),
        migration_date=_MIGRATION_DATE,
        store_id_continuity=StoreIdContinuity.CONTINUE_EXISTING,
        scope=scope if scope is not None else _scope(),
        status=status,
    )


def _approved() -> DataSuccession:
    return _draft().approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)


def _executed() -> DataSuccession:
    return _approved().execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=_EXECUTED_AT)


def test_enum_values_match_the_specified_vocabulary() -> None:
    assert [kind.value for kind in SuccessionKind] == [
        "business_transfer",
        "absorption_merger",
        "incorporation",
    ]
    assert [continuity.value for continuity in StoreIdContinuity] == [
        "continue_existing",
        "issue_new",
    ]
    assert [status.value for status in SuccessionStatus] == [
        "draft",
        "approved",
        "executed",
    ]


def test_approve_then_execute_preserves_the_approved_scope() -> None:
    draft = _draft()
    approved = draft.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)
    executed = approved.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=_EXECUTED_AT)

    assert draft.status == SuccessionStatus.DRAFT
    assert draft.approved_at is None
    assert approved.status == SuccessionStatus.APPROVED
    assert approved.approved_by == _APPROVED_BY
    assert approved.approved_at == _APPROVED_AT
    assert approved.executed_at is None
    assert executed.status == SuccessionStatus.EXECUTED
    assert executed.idempotency_key == _IDEMPOTENCY_KEY
    assert executed.executed_at == _EXECUTED_AT
    assert executed.scope == draft.scope
    assert executed.scope.store_ids == frozenset({StoreId("store-1")})
    assert executed.scope.record_types == frozenset(
        {SuccessionRecordType.DISPENSING, SuccessionRecordType.BILLING}
    )
    assert executed.scope.consent_policy == ConsentPolicy.PATIENT_CONSENT


def test_approve_rejects_same_source_and_target_corporation() -> None:
    draft = _draft(source="same-corp", target="same-corp")

    with pytest.raises(DomainValidationError, match="異なる法人"):
        draft.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)

    assert draft.status == SuccessionStatus.DRAFT


@pytest.mark.parametrize(
    "scope",
    [
        _scope(store_ids=frozenset()),
        _scope(record_types=frozenset()),
        _scope(store_ids=frozenset(), record_types=frozenset()),
    ],
)
def test_approve_rejects_an_empty_scope(scope: SuccessionScope) -> None:
    draft = _draft(scope=scope)

    with pytest.raises(DomainValidationError, match="承継範囲"):
        draft.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)

    assert draft.status == SuccessionStatus.DRAFT
    assert draft.approved_by is None


@pytest.mark.parametrize("succession", [_approved(), _executed()])
def test_approve_rejects_a_non_draft_succession(succession: DataSuccession) -> None:
    with pytest.raises(InvalidSuccessionTransitionError, match="未承認の下書き"):
        succession.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)


def test_execute_rejects_an_unapproved_draft() -> None:
    draft = _draft()

    with pytest.raises(InvalidSuccessionTransitionError, match="承認済み状態"):
        draft.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=_EXECUTED_AT)

    assert draft.status == SuccessionStatus.DRAFT
    assert draft.executed_at is None


def test_execute_replay_with_same_idempotency_key_is_idempotent() -> None:
    executed = _executed()
    later = AwareDatetime(_EXECUTED_AT.value + timedelta(days=1))

    replayed = executed.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=later)

    assert replayed == executed
    assert replayed.executed_at == _EXECUTED_AT
    assert replayed.idempotency_key == _IDEMPOTENCY_KEY


def test_execute_rejects_a_different_idempotency_key_after_execution() -> None:
    executed = _executed()

    with pytest.raises(InvalidSuccessionTransitionError, match="同じ冪等キー"):
        executed.execute(
            idempotency_key=SuccessionIdempotencyKey("succession-execute-2"),
            executed_at=_EXECUTED_AT,
        )

    assert executed.idempotency_key == _IDEMPOTENCY_KEY


def test_execute_rejects_an_execution_before_approval_time() -> None:
    approved = _approved()
    before_approval = AwareDatetime(_APPROVED_AT.value - timedelta(seconds=1))

    with pytest.raises(DomainValidationError, match="承認日時以降"):
        approved.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=before_approval)

    assert approved.status == SuccessionStatus.APPROVED


def test_guard_rejects_modifying_a_confirmed_record_before_migration_date() -> None:
    day_before_migration = _MIGRATION_DATE - timedelta(days=1)

    with pytest.raises(RetroactiveModificationError) as exc_info:
        guard_no_retroactive_modification(
            day_before_migration,
            _MIGRATION_DATE,
            confirmed=True,
        )

    assert isinstance(exc_info.value, DomainError)


@pytest.mark.parametrize(
    ("record_date", "confirmed"),
    [
        (_MIGRATION_DATE, True),
        (_MIGRATION_DATE + timedelta(days=1), True),
        (_MIGRATION_DATE - timedelta(days=1), False),
        (_MIGRATION_DATE, False),
    ],
)
def test_guard_allows_records_on_or_after_migration_date_and_unconfirmed_records(
    record_date: date,
    confirmed: bool,
) -> None:
    guard_no_retroactive_modification(record_date, _MIGRATION_DATE, confirmed=confirmed)


def test_initiate_validates_scope_and_parties() -> None:
    initiated = DataSuccession.initiate(
        id=DataSuccessionId("succession-2"),
        kind=SuccessionKind.ABSORPTION_MERGER,
        source_corporation_id=CorporationId("source-corp"),
        target_corporation_id=CorporationId("target-corp"),
        migration_date=_MIGRATION_DATE,
        store_id_continuity=StoreIdContinuity.CONTINUE_EXISTING,
        scope=_scope(),
    )

    assert initiated.status == SuccessionStatus.DRAFT

    with pytest.raises(DomainValidationError, match="異なる法人"):
        DataSuccession.initiate(
            id=DataSuccessionId("succession-3"),
            kind=SuccessionKind.BUSINESS_TRANSFER,
            source_corporation_id=CorporationId("same-corp"),
            target_corporation_id=CorporationId("same-corp"),
            migration_date=_MIGRATION_DATE,
            store_id_continuity=StoreIdContinuity.CONTINUE_EXISTING,
            scope=_scope(),
        )


@pytest.mark.parametrize("succession", [_draft(), _approved()])
def test_record_store_copy_rejects_non_executed_succession(
    succession: DataSuccession,
) -> None:
    """AC-03 / TC-03: EXECUTED以外の状態ではコピー結果を記録できない。"""
    with pytest.raises(InvalidSuccessionTransitionError, match="実行済み"):
        succession.record_store_copy(StoreId("store-1"), StoreId("store-1"))


def test_record_store_copy_rejects_out_of_scope_and_duplicates() -> None:
    executed = _executed()

    updated = executed.record_store_copy(StoreId("store-1"), StoreId("store-1"))

    assert updated.id_mapping.get(StoreId("store-1")) == StoreId("store-1")
    assert updated.pending_store_ids == frozenset()

    with pytest.raises(DuplicateSuccessionCopyError, match="重複コピー"):
        updated.record_store_copy(StoreId("store-1"), StoreId("store-1"))

    with pytest.raises(DuplicateSuccessionCopyError, match="承認範囲外"):
        executed.record_store_copy(StoreId("store-9"), StoreId("store-9"))


def test_record_store_copy_enforces_continuity_policy() -> None:
    scope = _scope(
        store_ids=frozenset({StoreId("store-1"), StoreId("store-2")}),
    )
    draft = _draft(scope=scope)
    approved = draft.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)
    executed = approved.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=_EXECUTED_AT)

    with pytest.raises(DuplicateSuccessionCopyError, match="同一ID"):
        executed.record_store_copy(StoreId("store-1"), StoreId("store-1-new"))

    assert executed.pending_store_ids == frozenset({StoreId("store-1"), StoreId("store-2")})


def test_issue_new_continuity_requires_new_store_ids() -> None:
    scope = _scope(store_ids=frozenset({StoreId("store-1")}))
    draft = DataSuccession.initiate(
        id=DataSuccessionId("succession-new"),
        kind=SuccessionKind.BUSINESS_TRANSFER,
        source_corporation_id=CorporationId("source-corp"),
        target_corporation_id=CorporationId("target-corp"),
        migration_date=_MIGRATION_DATE,
        store_id_continuity=StoreIdContinuity.ISSUE_NEW,
        scope=scope,
    )
    approved = draft.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)
    executed = approved.execute(idempotency_key=_IDEMPOTENCY_KEY, executed_at=_EXECUTED_AT)

    with pytest.raises(DuplicateSuccessionCopyError, match="異なるID"):
        executed.record_store_copy(StoreId("store-1"), StoreId("store-1"))

    updated = executed.record_store_copy(StoreId("store-1"), StoreId("store-1-new"))

    assert updated.id_mapping.get(StoreId("store-1")) == StoreId("store-1-new")
    assert updated.pending_store_ids == frozenset()

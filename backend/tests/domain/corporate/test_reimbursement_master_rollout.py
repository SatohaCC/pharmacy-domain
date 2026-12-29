"""算定用マスタ配信版と店舗別適用記録のドメインテスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.corporate.entities import (
    ReimbursementMasterRollout,
    StoreMasterApplication,
)
from app.domain.corporate.exceptions import InvalidStoreMasterApplicationTransitionError
from app.domain.corporate.identifiers import (
    CorporationId,
    ReimbursementMasterRolloutId,
    StoreMasterApplicationId,
)
from app.domain.corporate.primitives import (
    MasterFailureReason,
    MasterRegion,
    MasterVersion,
)
from app.domain.corporate.services import validate_rollout_not_duplicated
from app.domain.corporate.value_objects import (
    ReimbursementMasterKind,
    StoreMasterApplicationStatus,
)
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_RECORDED = AwareDatetime(datetime(2026, 3, 1, tzinfo=UTC))
_LATER = AwareDatetime(datetime(2026, 3, 2, tzinfo=UTC))
_EVEN_LATER = AwareDatetime(datetime(2026, 3, 3, tzinfo=UTC))


def _rollout(
    rollout_id: str = "rollout-1",
    *,
    kind: ReimbursementMasterKind = ReimbursementMasterKind.DRUG_PRICE,
    version: str = "2026-04",
    region: str = "東京都",
    effective_date: date = date(2026, 4, 1),
) -> ReimbursementMasterRollout:
    return ReimbursementMasterRollout(
        id=ReimbursementMasterRolloutId(rollout_id),
        kind=kind,
        version=MasterVersion(version),
        region=MasterRegion(region),
        effective_date=effective_date,
        recorded_at=_RECORDED,
        source_reference="薬価基準収載資料",
    )


def _application(
    application_id: str = "application-1",
    *,
    store_id: str = "store-1",
    status: StoreMasterApplicationStatus = StoreMasterApplicationStatus.PENDING,
    failure_reason: MasterFailureReason | None = None,
    applied_at: AwareDatetime | None = None,
) -> StoreMasterApplication:
    return StoreMasterApplication(
        id=StoreMasterApplicationId(application_id),
        rollout_id=ReimbursementMasterRolloutId("rollout-1"),
        store_id=StoreId(store_id),
        corporation_id=CorporationId("corp-a"),
        status=status,
        recorded_at=_RECORDED,
        failure_reason=failure_reason,
        applied_at=applied_at,
    )


# 対応ユースケース: roll-out-reimbursement-master-data.md (AC-01〜AC-03)


def test_rollout_version_key_distinguishes_region_and_effective_date() -> None:
    """AC-01: 地域・適用日の異なる版は独立し、同一種別・地域・版だけ重複として拒否する。"""
    # Arrange
    existing = _rollout()

    # Act / Assert: 地域が異なれば同版でも別版として許可する。
    validate_rollout_not_duplicated(_rollout("rollout-2", region="大阪府"), (existing,))
    # 種別が異なれば許可する。
    validate_rollout_not_duplicated(
        _rollout("rollout-3", kind=ReimbursementMasterKind.DISPENSING_FEE), (existing,)
    )
    # バージョンが異なれば許可する。
    validate_rollout_not_duplicated(_rollout("rollout-4", version="2026-10"), (existing,))
    # 同一キーは拒否する。
    with pytest.raises(DomainConflictError, match="既に存在"):
        validate_rollout_not_duplicated(_rollout("rollout-5"), (existing,))

    # 適用日前は有効ではなく、適用日以降に有効になる。
    assert not existing.is_effective_on(date(2026, 3, 31))
    assert existing.is_effective_on(date(2026, 4, 1))


def test_store_application_transitions_only_failed_can_retry() -> None:
    """AC-03: 失敗店舗だけ再配信でき、適用済みへの遷移は適用予定からだけ進む。"""
    # Arrange
    pending = _application()

    # Act: 適用予定から配信失敗へ進める。
    failed = pending.mark_failed(
        failure_reason=MasterFailureReason("端末がオフラインでした"),
        recorded_at=_LATER,
    )
    assert failed.status is StoreMasterApplicationStatus.FAILED
    assert failed.failure_reason is not None
    assert failed.failure_reason.value == "端末がオフラインでした"

    # Assert: 配信失敗から直接適用済みには進めない。
    with pytest.raises(InvalidStoreMasterApplicationTransitionError):
        failed.mark_applied(applied_at=_EVEN_LATER, recorded_at=_EVEN_LATER)

    # Act: 再配信で適用予定へ戻り、失敗理由は消える。
    retried = failed.retry(recorded_at=_EVEN_LATER)
    assert retried.status is StoreMasterApplicationStatus.PENDING
    assert retried.failure_reason is None

    # Act: 再配信後に適用済みへ進められる。
    applied = retried.mark_applied(
        applied_at=_EVEN_LATER,
        recorded_at=AwareDatetime(_EVEN_LATER.value + timedelta(hours=1)),
    )
    assert applied.status is StoreMasterApplicationStatus.APPLIED
    assert applied.applied_at is not None
    assert applied.failure_reason is None

    # Assert: 適用済みからの再遷移は拒否する。
    with pytest.raises(InvalidStoreMasterApplicationTransitionError):
        applied.mark_failed(
            failure_reason=MasterFailureReason("後から失敗にはできない"),
            recorded_at=applied.recorded_at,
        )
    with pytest.raises(InvalidStoreMasterApplicationTransitionError):
        pending.retry(recorded_at=_LATER)


def test_store_application_invariants() -> None:
    """失敗理由なしの失敗・理由付き適用済み・適用日時付き適用予定は拒否する。"""
    with pytest.raises(DomainValidationError, match="失敗理由"):
        _application(status=StoreMasterApplicationStatus.FAILED)
    with pytest.raises(DomainValidationError, match="失敗理由"):
        _application(
            status=StoreMasterApplicationStatus.APPLIED,
            applied_at=_RECORDED,
            failure_reason=MasterFailureReason("理由"),
        )
    with pytest.raises(DomainValidationError, match="適用予定"):
        _application(applied_at=_RECORDED)
    with pytest.raises(DomainValidationError, match="未来"):
        _application(
            status=StoreMasterApplicationStatus.APPLIED,
            applied_at=_LATER,
        )


def test_version_and_region_validation() -> None:
    """空白を含むバージョンと空の地域は拒否する。"""
    with pytest.raises(DomainValidationError):
        MasterVersion("2026 04")
    with pytest.raises(DomainValidationError):
        MasterRegion("   ")
    with pytest.raises(DomainValidationError):
        replace(_rollout(), source_reference="   ")

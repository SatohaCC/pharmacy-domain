"""店舗コンテキストの Domain ⇔ Application Contract 変換とエラーマッピング。"""

from datetime import UTC, date

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationError, StateImpact
from app.application.store.contracts import (
    StoreHistoryItem,
    StoreItem,
    StoreOperatorAssignmentItem,
)
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.history import StoreHistoryRecord
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreOperatorAssignmentRevision,
    StoreSystemInputStatus,
)


def to_application_error(
    exc: DomainError,
    *,
    state_impact: StateImpact = "unchanged",
) -> ApplicationError:
    """店舗ドメイン例外をアプリケーション層の公開例外へ変換する。"""
    return from_domain_error(exc, state_impact=state_impact)


def parse_business_status(raw: str) -> StoreBusinessStatus:
    """営業状態文字列を検証して Enum へ変換する。"""
    try:
        return StoreBusinessStatus(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "営業状態の値が不正です。",
            details={"field": "business_status"},
        ) from exc


def parse_system_input_status(raw: str) -> StoreSystemInputStatus:
    """システム入力状態文字列を検証して Enum へ変換する。"""
    try:
        return StoreSystemInputStatus(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "システム入力状態の値が不正です。",
            details={"field": "system_input_status"},
        ) from exc


def to_store_item(
    store: PharmacyStore,
    *,
    current_operator_corporation_id: str | None = None,
    valid_from: date | None = None,
    valid_to: date | None = None,
) -> StoreItem:
    """PharmacyStore エンティティを StoreItem DTO へ変換する。"""
    return StoreItem(
        id=store.id.value,
        name=store.name.value,
        business_status=store.business_status.value,
        system_input_status=store.system_input_status.value,
        created_at=store.created_at.value.astimezone(UTC),
        updated_at=store.updated_at.value.astimezone(UTC),
        current_operator_corporation_id=current_operator_corporation_id,
        valid_from=valid_from,
        valid_to=valid_to,
    )


def to_store_history_item(
    record: StoreHistoryRecord,
    *,
    current_operator_corporation_id: str | None = None,
) -> StoreHistoryItem:
    """StoreHistoryRecord を StoreHistoryItem DTO へ変換する。"""
    return StoreHistoryItem(
        store=to_store_item(
            record.store,
            current_operator_corporation_id=current_operator_corporation_id,
            valid_from=record.period.valid_from,
            valid_to=record.period.valid_to,
        ),
        valid_from=record.period.valid_from,
        valid_to=record.period.valid_to,
        recorded_at=record.recorded_at.value.astimezone(UTC),
        kind=record.kind.value,
        evidence=record.evidence.value if record.evidence is not None else None,
        recorded_by=record.recorded_by,
    )


def to_operator_assignment_item(
    assignment: StoreOperatorAssignment,
    *,
    revision: StoreOperatorAssignmentRevision | None = None,
) -> StoreOperatorAssignmentItem:
    """StoreOperatorAssignment を StoreOperatorAssignmentItem DTO へ変換する。"""
    target = revision if revision is not None else assignment.current
    return StoreOperatorAssignmentItem(
        id=assignment.id.value,
        store_id=assignment.store_id.value,
        operator_corporation_id=assignment.operator_corporation_id.value,
        valid_from=target.period.valid_from,
        valid_to=target.period.valid_to,
        evidence=target.evidence.value if target.evidence is not None else None,
        recorded_at=target.recorded_at.value.astimezone(UTC),
        recorded_by=target.recorded_by,
    )

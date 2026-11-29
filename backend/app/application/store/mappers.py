"""店舗コンテキストの Domain ⇔ Application Contract 変換とエラーマッピング。"""

from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import EMPTY_AUDIT, AuditMetadata, normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationError, StateImpact
from app.application.store.contracts import (
    StoreCorporationPeriodItem,
    StoreHistoryItem,
    StoreItem,
)
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreCorporationPeriod,
    StoreSnapshot,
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


def to_store_item(snapshot: StoreSnapshot) -> StoreItem:
    """StoreSnapshot を StoreItem DTO へ変換する。"""
    return StoreItem(
        id=snapshot.store_id.value,
        corporation_id=snapshot.corporation_id.value,
        name=snapshot.name.value,
        business_status=snapshot.business_status.value,
        system_input_status=snapshot.system_input_status.value,
        created_at=snapshot.created_at.value.astimezone(UTC),
        updated_at=snapshot.updated_at.value.astimezone(UTC),
        valid_from=snapshot.period.valid_from,
        valid_to=snapshot.period.valid_to,
    )


def to_store_history_item(
    snapshot: StoreSnapshot,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreHistoryItem:
    """StoreSnapshot を StoreHistoryItem DTO へ変換する。"""
    return StoreHistoryItem(
        store=to_store_item(snapshot),
        valid_from=snapshot.period.valid_from,
        valid_to=snapshot.period.valid_to,
        recorded_at=snapshot.event_recorded_at.value.astimezone(UTC),
        kind=snapshot.kind.value,
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


def to_store_corporation_period_item(
    period: StoreCorporationPeriod,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreCorporationPeriodItem:
    """StoreCorporationPeriod を StoreCorporationPeriodItem DTO へ変換する。"""
    return StoreCorporationPeriodItem(
        store_id=period.store_id.value,
        corporation_id=period.corporation_id.value,
        valid_from=period.period.valid_from,
        valid_to=period.period.valid_to,
        evidence=audit.evidence,
        recorded_at=period.recorded_at.value.astimezone(UTC),
        recorded_by=audit.recorded_by,
    )


def effective_date_not_future(
    requested: date | None, today: date, *, field: str = "effective_date"
) -> date:
    """効力日が未来日でないことを検証して日付を返す。未指定時は today を返す。"""
    if requested is None:
        return today
    if requested > today:
        raise DomainValidationError(
            "将来の効力日は指定できません。",
            details={"field": field},
        )
    return requested


def store_audit_metadata(evidence: str | None, recorded_by: str | None) -> AuditMetadata:
    """店舗操作用の監査メタデータを正規化して生成する。"""
    return AuditMetadata(
        evidence=normalize_evidence(evidence, max_length=500, allow_multiline=False),
        recorded_by=recorded_by,
    )


def next_recorded_at(clock_time: AwareDatetime, previous: AwareDatetime) -> AwareDatetime:
    """直前の記録日時より必ず後になる記録日時（UTC）を返す。"""
    prev_utc = previous.value.astimezone(UTC)
    actual_utc = clock_time.value.astimezone(UTC)
    return AwareDatetime(
        actual_utc if actual_utc > prev_utc else prev_utc + timedelta(microseconds=1)
    )


def parse_recorded_cutoff(value: datetime) -> AwareDatetime:
    """記録時点パラメータを UTC AwareDatetime へ変換し、範囲外を拒否する。"""
    timestamp = AwareDatetime(value if value.tzinfo is not None else value.replace(tzinfo=UTC))
    try:
        return AwareDatetime(timestamp.value.astimezone(UTC))
    except OverflowError as exc:
        raise DomainValidationError(
            "記録日時が UTC で扱える範囲を超えています。",
            details={"field": "recorded_as_of"},
        ) from exc

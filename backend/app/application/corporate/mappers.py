"""法人コンテキストにおける Domain と Application 契約の変換ヘルパー。"""

from app.application.corporate.contracts import CorporationHistoryItem, CorporationItem
from app.application.foundation.audit import EMPTY_AUDIT, AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationBadRequestError,
    ApplicationError,
    ApplicationValidationError,
)
from app.domain.corporate.exceptions import (
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
)
from app.domain.corporate.value_objects import (
    CorporationCategory,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
)
from app.domain.foundation.exceptions import DomainError


def to_application_error(exc: DomainError) -> ApplicationError:
    """ドメイン例外をアプリケーション層の公開例外へ変換する。"""
    if isinstance(
        exc,
        (
            EmptyCorporationUpdateError,
            InvalidCorporationUpdateError,
            InvalidCorporationTransitionError,
        ),
    ):
        return ApplicationBadRequestError(
            exc.message,
            code=exc.code,
            details=exc.details,
        )
    return from_domain_error(exc)


def to_corporation_item(
    snapshot: CorporationSnapshot,
    *,
    include_period: bool = True,
) -> CorporationItem:
    """法人スナップショットを公開用読み取り結果へ変換する。"""
    return CorporationItem(
        id=snapshot.corporation_id.value,
        corporation_key=snapshot.corporation_key.value,
        category=snapshot.category.value,
        name=snapshot.name.value,
        corporate_number=(
            snapshot.corporate_number.value if snapshot.corporate_number is not None else None
        ),
        address=snapshot.address.value,
        status=snapshot.status.value,
        created_at=snapshot.created_at.value,
        updated_at=snapshot.updated_at.value,
        valid_from=snapshot.period.valid_from if include_period else None,
        valid_to=snapshot.period.valid_to if include_period else None,
        usage_status=snapshot.usage_status.value,
        representative_name=(
            snapshot.representative_name.value if snapshot.representative_name is not None else ""
        ),
    )


def to_corporation_history_item(
    snapshot: CorporationSnapshot,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> CorporationHistoryItem:
    """有効期間つきの法人スナップショットを公開契約に変換する。"""
    return CorporationHistoryItem(
        corporation=to_corporation_item(snapshot, include_period=True),
        valid_from=snapshot.period.valid_from,
        valid_to=snapshot.period.valid_to,
        recorded_at=snapshot.recorded_at.value,
        kind=snapshot.kind.value,
        evidence=audit.evidence,
        surviving_corporation_id=(
            snapshot.surviving_corporation_id.value
            if snapshot.surviving_corporation_id is not None
            else None
        ),
        recorded_by=audit.recorded_by,
    )


def parse_category(raw: str) -> CorporationCategory:
    """法人区分文字列を検証付きで Value Object へ変換する。"""
    try:
        return CorporationCategory(raw)
    except ValueError as exc:
        raise ApplicationValidationError(
            "不正な法人区分です。",
            code="VALIDATION_ERROR",
            details={"field": "category"},
        ) from exc


def parse_status(raw: str) -> CorporationStatus:
    """存続状態文字列を検証付きで Value Object へ変換する。"""
    try:
        return CorporationStatus(raw)
    except ValueError as exc:
        raise ApplicationValidationError(
            "不正な存続状態です。",
            code="VALIDATION_ERROR",
            details={"field": "status"},
        ) from exc


def parse_usage_status(raw: str) -> CorporationUsageStatus:
    """システム利用状態文字列を検証付きで Value Object へ変換する。"""
    try:
        return CorporationUsageStatus(raw)
    except ValueError as exc:
        raise ApplicationValidationError(
            "不正なシステム利用状態です。",
            code="VALIDATION_ERROR",
            details={"field": "usage_status"},
        ) from exc

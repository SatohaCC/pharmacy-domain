"""物理拠点（StoreLocation）の Domain ⇔ Application Contract 変換。"""

from datetime import UTC

from app.application.foundation.audit import EMPTY_AUDIT, AuditMetadata
from app.application.store.contracts import StoreLocationItem
from app.domain.store.entities import StoreLocation
from app.domain.store.identifiers import StoreId, StoreLocationId
from app.domain.store.value_objects import StoreLocationRevision


def to_store_location_item(
    location: StoreLocation,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreLocationItem:
    """StoreLocation 集約を StoreLocationItem DTO へ変換する。"""
    return StoreLocationItem(
        id=location.id.value,
        store_id=location.store_id.value,
        address=location.address.value,
        section=location.section.value if location.section is not None else None,
        latitude=(
            location.coordinates.latitude.value if location.coordinates is not None else None
        ),
        longitude=(
            location.coordinates.longitude.value if location.coordinates is not None else None
        ),
        has_privacy_counter=location.compliance.has_privacy_counter,
        is_smoke_free_premises=location.compliance.is_smoke_free_premises,
        is_independent_from_medical_institution=(
            location.compliance.is_independent_from_medical_institution
        ),
        valid_from=location.period.valid_from,
        valid_to=location.period.valid_to,
        evidence=audit.evidence,
        recorded_at=location.recorded_at.value.astimezone(UTC),
        recorded_by=audit.recorded_by,
    )


def revision_to_store_location_item(
    store_id: StoreId,
    location_id: StoreLocationId,
    revision: StoreLocationRevision,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreLocationItem:
    """StoreLocationRevision を履歴表示用の StoreLocationItem DTO へ変換する。"""
    return StoreLocationItem(
        id=location_id.value,
        store_id=store_id.value,
        address=revision.address.value,
        section=revision.section.value if revision.section is not None else None,
        latitude=(
            revision.coordinates.latitude.value if revision.coordinates is not None else None
        ),
        longitude=(
            revision.coordinates.longitude.value if revision.coordinates is not None else None
        ),
        has_privacy_counter=revision.compliance.has_privacy_counter,
        is_smoke_free_premises=revision.compliance.is_smoke_free_premises,
        is_independent_from_medical_institution=(
            revision.compliance.is_independent_from_medical_institution
        ),
        valid_from=revision.period.valid_from,
        valid_to=revision.period.valid_to,
        evidence=audit.evidence,
        recorded_at=revision.recorded_at.value.astimezone(UTC),
        recorded_by=audit.recorded_by,
    )

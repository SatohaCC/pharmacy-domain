"""店舗屋号（StoreBrandAssignment）の Domain ⇔ Application Contract 変換。"""

from datetime import UTC

from app.application.foundation.audit import EMPTY_AUDIT, AuditMetadata
from app.application.store.contracts import StoreBrandAssignmentItem
from app.domain.store.entities import StoreBrandAssignment
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId
from app.domain.store.value_objects import StoreBrandAssignmentRevision


def to_store_brand_item(
    assignment: StoreBrandAssignment,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreBrandAssignmentItem:
    """StoreBrandAssignment 集約を StoreBrandAssignmentItem DTO へ変換する。"""
    return StoreBrandAssignmentItem(
        id=assignment.id.value,
        store_id=assignment.store_id.value,
        brand_name=assignment.brand_name.value,
        valid_from=assignment.period.valid_from,
        valid_to=assignment.period.valid_to,
        evidence=audit.evidence,
        recorded_at=assignment.recorded_at.value.astimezone(UTC),
        recorded_by=audit.recorded_by,
        catalog_brand_id=assignment.catalog_brand_id,
    )


def revision_to_store_brand_item(
    store_id: StoreId,
    assignment_id: StoreBrandAssignmentId,
    revision: StoreBrandAssignmentRevision,
    *,
    audit: AuditMetadata = EMPTY_AUDIT,
) -> StoreBrandAssignmentItem:
    """StoreBrandAssignmentRevision を履歴表示用の StoreBrandAssignmentItem DTO へ変換する。"""
    return StoreBrandAssignmentItem(
        id=assignment_id.value,
        store_id=store_id.value,
        brand_name=revision.brand_name.value,
        valid_from=revision.period.valid_from,
        valid_to=revision.period.valid_to,
        evidence=audit.evidence,
        recorded_at=revision.recorded_at.value.astimezone(UTC),
        recorded_by=audit.recorded_by,
        catalog_brand_id=revision.catalog_brand_id,
    )

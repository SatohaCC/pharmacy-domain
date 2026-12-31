"""#830 処方監査（PrescriptionAudit）・疑義照会（PrescriptionInquiry）ドメイン単体テスト。"""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import (
    PrescriptionAudit,
    PrescriptionInquiry,
)
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
    PrescriptionAuditId,
    PrescriptionInquiryId,
)
from app.domain.medication_history.primitives import (
    PrescriptionAuditNote,
    PrescriptionInquiryContent,
    PrescriptionInquiryResponse,
)
from app.domain.medication_history.value_objects import (
    FOOTER_KEYS,
    AuditCheckStatus,
)
from app.domain.store.identifiers import StoreId

_JST = timezone(timedelta(hours=9))
_NOW_UTC = AwareDatetime(datetime(2027, 1, 15, 1, 0, 0, tzinfo=UTC))
_DEFAULT_AUDIT_ID = PrescriptionAuditId("audit-1")
_DEFAULT_TENANT_ID = TenantId("corp-a")
_DEFAULT_PATIENT_ID = CarePatientId("pat-1")
_DEFAULT_STORE_ID = StoreId("store-a")


def _sample_audit(*, audited_at: AwareDatetime = _NOW_UTC) -> PrescriptionAudit:
    """検証用の処方監査エンティティを組み立てる。"""
    return PrescriptionAudit(
        id=PrescriptionAuditId("audit-1"),
        tenant_id=TenantId("corp-a"),
        patient_id=CarePatientId("pat-1"),
        event_id=CareEventId("ev-1"),
        store_id=StoreId("store-a"),
        audited_at=audited_at,
        interaction_status=AuditCheckStatus.NO_ISSUE,
        duplication_status=AuditCheckStatus.NEEDS_CAUTION,
        contraindication_status=AuditCheckStatus.NO_ISSUE,
        confirmation_summary=PrescriptionAuditNote("併用薬との相互作用・重複・禁忌を確認済み"),
        recorded_by=UserId("user-1"),
        recorded_at=_NOW_UTC,
    )


def _sample_inquiry(
    *,
    audit_id: PrescriptionAuditId = _DEFAULT_AUDIT_ID,
    tenant_id: TenantId = _DEFAULT_TENANT_ID,
    patient_id: CarePatientId = _DEFAULT_PATIENT_ID,
    store_id: StoreId = _DEFAULT_STORE_ID,
    inquired_at: AwareDatetime = _NOW_UTC,
) -> PrescriptionInquiry:
    """検証用の疑義照会エンティティを組み立てる。"""
    return PrescriptionInquiry(
        id=PrescriptionInquiryId("inq-1"),
        audit_id=audit_id,
        tenant_id=tenant_id,
        patient_id=patient_id,
        store_id=store_id,
        inquired_at=inquired_at,
        inquiry_content=PrescriptionInquiryContent("同効薬の重複有無を処方医へ照会"),
        response_content=PrescriptionInquiryResponse("処方変更なし、経過観察で継続"),
        prescription_changed=False,
        recorded_by=UserId("user-1"),
        recorded_at=_NOW_UTC,
    )


def test_prescription_audit_primitives_validate_multiline_length_and_controls() -> None:
    """AC-01 / INV-E1: 確認内容・照会内容・回答は改行可、2000文字超過や制御文字を拒否する。"""
    # 改行を含む2000文字以内のテキストは受理する。
    note = PrescriptionAuditNote("1行目: 相互作用確認済み\n2行目: 重複なし")
    assert "\n" in note.value
    assert len(PrescriptionAuditNote("あ" * 2000).value) == 2000
    assert len(PrescriptionInquiryContent("い" * 2000).value) == 2000
    assert len(PrescriptionInquiryResponse("う" * 2000).value) == 2000

    # 2000文字超過・制御文字（NULL・タブ・CR・ESC）は拒否する。
    invalid_factories = (
        lambda: PrescriptionAuditNote("あ" * 2001),
        lambda: PrescriptionAuditNote("確認\x00内容"),
        lambda: PrescriptionAuditNote("確認\t内容"),
        lambda: PrescriptionAuditNote("確認\r内容"),
        lambda: PrescriptionInquiryContent("い" * 2001),
        lambda: PrescriptionInquiryContent("照会\x1b内容"),
        lambda: PrescriptionInquiryResponse("う" * 2001),
        lambda: PrescriptionInquiryResponse("回答\x00内容"),
    )
    for factory in invalid_factories:
        with pytest.raises(DomainValidationError):
            factory()


def test_audit_check_status_and_footer_keys_contract() -> None:
    """AC-01 / INV-C1: 確認結果区分3種とフッター8項目（prescription_audit 含む）を固定する。"""
    assert [status.value for status in AuditCheckStatus] == [
        "no_issue",
        "needs_caution",
        "concern",
    ]
    assert FOOTER_KEYS == (
        "timeline",
        "summary",
        "inquiry",
        "prescription_matrix",
        "medication_usage_history",
        "lab_result",
        "prescription_audit",
        "remaining_medication",
    )


def test_prescription_audit_validate_not_future_enforces_exact_boundary() -> None:
    """AC-03 / INV-E3 / INV-D1: 現在時刻と等価な JST/UTC は受理し、+1秒の未来日時は拒否する。"""
    jst_equal = AwareDatetime(datetime(2027, 1, 15, 10, 0, 0, tzinfo=_JST))
    _sample_audit(audited_at=_NOW_UTC).validate_not_future(_NOW_UTC)
    _sample_audit(audited_at=jst_equal).validate_not_future(_NOW_UTC)

    future_audit = _sample_audit(audited_at=AwareDatetime(_NOW_UTC.value + timedelta(seconds=1)))
    with pytest.raises(DomainValidationError) as exc_info:
        future_audit.validate_not_future(_NOW_UTC)
    assert exc_info.value.code == "FUTURE_DATETIME_NOT_ALLOWED"


def test_prescription_inquiry_validate_not_future_and_audit_ownership() -> None:
    """AC-01 / AC-03 / INV-A1 / INV-E3: 疑義照会の未来日時拒否と監査・記録元店舗整合を検証する。"""
    audit = _sample_audit()
    inquiry = _sample_inquiry()
    inquiry.validate_not_future(_NOW_UTC)
    inquiry.validate_for_audit(audit, StoreId("store-a"))

    future_inquiry = _sample_inquiry(
        inquired_at=AwareDatetime(_NOW_UTC.value + timedelta(seconds=1))
    )
    with pytest.raises(DomainValidationError) as future_exc:
        future_inquiry.validate_not_future(_NOW_UTC)
    assert future_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

    # 別店舗からの照会連動は権限エラーで拒否する。
    with pytest.raises(DomainAuthorizationError) as store_exc:
        inquiry.validate_for_audit(audit, StoreId("store-b"))
    assert store_exc.value.code == "PRESCRIPTION_INQUIRY_STORE_MISMATCH"

    # 監査ID・法人・患者の不一致は検証エラーで拒否する。
    with pytest.raises(DomainValidationError):
        _sample_inquiry(audit_id=PrescriptionAuditId("audit-other")).validate_for_audit(
            audit, StoreId("store-a")
        )
    with pytest.raises(DomainValidationError):
        _sample_inquiry(patient_id=CarePatientId("pat-other")).validate_for_audit(
            audit, StoreId("store-a")
        )
    with pytest.raises(DomainValidationError):
        _sample_inquiry(tenant_id=TenantId("corp-other")).validate_for_audit(
            audit, StoreId("store-a")
        )

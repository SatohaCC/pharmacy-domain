"""薬歴拡張仕様（追記・訂正、NSIPS 再完了、関連、引継ぎ）の不変条件テスト。

Spark フェーズで ``CareEvent`` 集約と組み込む前段として、既存集約の
確定後上書き禁止と、新規雛形 VO（revisions.py）の店舗境界・資格・本人確定・
版競合のガードを AAA 形式で検証する。
"""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from types import MappingProxyType

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import (
    CareEvent,
    CareEventLink,
    FollowUpHandover,
    MedicationRevision,
)
from app.domain.medication_history.identifiers import (
    CareEventId,
    CareEventLinkId,
    CarePatientId,
    FollowUpRecordId,
    MedicationRevisionId,
)
from app.domain.medication_history.primitives import CheckItem, NsipsReceiptVersion, RevisionReason
from app.domain.medication_history.value_objects import (
    CareEventRelationType,
    MedicationDraft,
    NsipsChangePolicy,
    NsipsDifferenceConfirmation,
    ResolvedCareSettings,
    RevisionKind,
)
from app.domain.store.identifiers import StoreId

_TENANT = TenantId("corp-1")
_PATIENT = CarePatientId("patient-1")
_STORE_A = StoreId("store-a")
_STORE_B = StoreId("store-b")
_AUTHOR = UserId("pharmacist-1")
_OTHER_PHARMACIST = UserId("pharmacist-2")


def _now() -> AwareDatetime:
    return AwareDatetime(datetime(2026, 12, 14, 9, 0, tzinfo=UTC))


def _confirmed_event() -> CareEvent:
    """下書き記録後に確定した、版3のイベントを用意する。"""
    event = CareEvent(
        id=CareEventId("event-1"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        store_id=_STORE_A,
        event_type_id="prescription",
        event_type_name="処方箋受付",
        occurred_at=_now(),
        created_at=_now(),
        created_by=_AUTHOR,
        settings=ResolvedCareSettings(None, None, (), NsipsChangePolicy.REOPEN),
    )
    draft = MedicationDraft(_AUTHOR, MappingProxyType({CheckItem("S"): "腹痛あり"}))
    drafted = event.record_draft(draft, version=1)
    return drafted.confirm(_AUTHOR, _now(), version=2, acknowledge_missing=True)


def _revision(**overrides: object) -> MedicationRevision:
    """訂正内容を持つ未確定の追記・訂正履歴を用意する。"""
    values: dict[str, object] = {
        "id": MedicationRevisionId("revision-1"),
        "event_id": CareEventId("event-1"),
        "tenant_id": _TENANT,
        "patient_id": _PATIENT,
        "store_id": _STORE_A,
        "author_id": _AUTHOR,
        "kind": RevisionKind.CORRECTION,
        "reason": RevisionReason("聞き取り内容の誤りを訂正する"),
        "before_entries": {CheckItem("S"): "腹痛あり"},
        "entries": {CheckItem("S"): "腹痛と吐き気あり"},
        "recorded_at": _now(),
        "base_event_version": 3,
    }
    values.update(overrides)
    return MedicationRevision(**values)  # type: ignore[arg-type]


def test_confirmed_event_rejects_draft_overwrite_and_keeps_original_entries() -> None:
    # 準備: 確定済みイベントと、確定後に上書きを試みる下書き
    event = _confirmed_event()
    overwrite = MedicationDraft(_AUTHOR, MappingProxyType({CheckItem("S"): "書き換えた内容"}))

    # 操作: 確定済みイベントへ下書き記録を試みる
    with pytest.raises(DomainConflictError):
        event.record_draft(overwrite, version=event.version)

    # 検証: 原記載は確定時の内容のまま保持される
    assert event.draft is not None
    assert event.draft.entries[CheckItem("S")] == "腹痛あり"
    assert event.confirmed_by == _AUTHOR


def test_pending_event_rejects_stale_version() -> None:
    # 準備: 未確定イベントと、古い想定版
    event = _confirmed_event()
    assert event.version == 3

    # 操作・検証: 想定版がずれた下書き記録は競合として拒否される
    with pytest.raises(DomainConflictError):
        event.record_draft(MedicationDraft(_AUTHOR, MappingProxyType({})), version=1)


def test_revision_confirm_by_author_at_origin_store_preserves_snapshots() -> None:
    # 準備: 未確定の訂正履歴
    revision = _revision()

    # 操作: 記録元店舗で保険薬剤師本人が確定する
    confirmed = revision.confirm(
        _AUTHOR,
        actor_store_id=_STORE_A,
        is_insurance_pharmacist=True,
        at=_now(),
        expected_version=3,
    )

    # 検証: 新しい確定履歴が返り、元の履歴と変更前後は変わらない
    assert confirmed.is_confirmed
    assert confirmed.confirmed_by == _AUTHOR
    assert not revision.is_confirmed
    assert confirmed.before_entries[CheckItem("S")] == "腹痛あり"
    assert confirmed.entries[CheckItem("S")] == "腹痛と吐き気あり"


def test_confirmed_revision_cannot_be_reconfirmed_or_mutated() -> None:
    # 準備: 確定済みの訂正履歴
    confirmed = _revision().confirm(
        _AUTHOR,
        actor_store_id=_STORE_A,
        is_insurance_pharmacist=True,
        at=_now(),
        expected_version=3,
    )

    # 操作・検証: 再確定は競合、属性と記載内容の書き換えはできない
    with pytest.raises(DomainConflictError):
        confirmed.confirm(
            _AUTHOR,
            actor_store_id=_STORE_A,
            is_insurance_pharmacist=True,
            at=_now(),
            expected_version=3,
        )
    with pytest.raises(FrozenInstanceError):
        confirmed.reason = RevisionReason("書き換え")  # type: ignore[misc]
    with pytest.raises(TypeError):
        confirmed.entries[CheckItem("S")] = "書き換えた内容"  # type: ignore[index]
    assert confirmed.entries[CheckItem("S")] == "腹痛と吐き気あり"


def test_revision_confirm_rejects_other_store() -> None:
    # 準備: 店舗Aで記録された未確定の訂正履歴
    revision = _revision()

    # 操作・検証: 他店舗からの確定は認可違反として拒否される
    with pytest.raises(DomainAuthorizationError):
        revision.confirm(
            _AUTHOR,
            actor_store_id=_STORE_B,
            is_insurance_pharmacist=True,
            at=_now(),
            expected_version=3,
        )


def test_revision_confirm_rejects_non_insurance_pharmacist() -> None:
    # 準備: 未確定の訂正履歴
    revision = _revision()

    # 操作・検証: 有効な保険薬剤師登録がない場合は認可違反として拒否される
    with pytest.raises(DomainAuthorizationError):
        revision.confirm(
            _AUTHOR,
            actor_store_id=_STORE_A,
            is_insurance_pharmacist=False,
            at=_now(),
            expected_version=3,
        )


def test_revision_confirm_rejects_non_author() -> None:
    # 準備: 別薬剤師が実施した未確定の追記履歴
    revision = _revision(author_id=_OTHER_PHARMACIST, kind=RevisionKind.ADDENDUM)

    # 操作・検証: 本人以外による確定は認可違反として拒否される
    with pytest.raises(DomainAuthorizationError):
        revision.confirm(
            _AUTHOR,
            actor_store_id=_STORE_A,
            is_insurance_pharmacist=True,
            at=_now(),
            expected_version=3,
        )


def test_revision_confirm_rejects_stale_expected_version() -> None:
    # 準備: 基準版3で作成された未確定の訂正履歴
    revision = _revision()

    # 操作・検証: 想定版がずれた確定は競合として拒否される
    with pytest.raises(DomainConflictError):
        revision.confirm(
            _AUTHOR,
            actor_store_id=_STORE_A,
            is_insurance_pharmacist=True,
            at=_now(),
            expected_version=2,
        )


def test_revision_reason_and_receipt_version_reject_invalid_values() -> None:
    # 操作・検証: 空白のみの理由、過長な理由、0や真偽値の受信版は拒否される
    with pytest.raises(DomainValidationError):
        RevisionReason("   ")
    with pytest.raises(DomainValidationError):
        RevisionReason("あ" * 501)
    with pytest.raises(DomainValidationError):
        NsipsReceiptVersion(0)
    with pytest.raises(DomainValidationError):
        NsipsReceiptVersion(True)


def _nsips_confirmation() -> NsipsDifferenceConfirmation:
    return NsipsDifferenceConfirmation(
        event_id=CareEventId("event-1"),
        tenant_id=_TENANT,
        store_id=_STORE_A,
        receipt_version=NsipsReceiptVersion(2),
        confirmed_by=_AUTHOR,
        confirmed_at=_now(),
        base_event_version=3,
    )


def test_nsips_difference_confirmation_applies_only_for_matching_store_and_version() -> None:
    # 準備: 受信版2に対する差分確認レコード
    confirmation = _nsips_confirmation()

    # 操作・検証: 同一店舗・同一受信版・同一薬歴版であれば適用できる
    confirmation.require_applicable(
        actor_store_id=_STORE_A,
        receipt_version=NsipsReceiptVersion(2),
        expected_version=3,
    )
    # 操作・検証: 他店舗、古い受信版確認、版競合はいずれも拒否される
    with pytest.raises(DomainAuthorizationError):
        confirmation.require_applicable(
            actor_store_id=_STORE_B,
            receipt_version=NsipsReceiptVersion(2),
            expected_version=3,
        )
    with pytest.raises(DomainConflictError):
        confirmation.require_applicable(
            actor_store_id=_STORE_A,
            receipt_version=NsipsReceiptVersion(1),
            expected_version=3,
        )
    with pytest.raises(DomainConflictError):
        confirmation.require_applicable(
            actor_store_id=_STORE_A,
            receipt_version=NsipsReceiptVersion(2),
            expected_version=2,
        )


def test_care_event_link_rejects_self_link_and_shares_tenant_and_patient() -> None:
    # 準備: 同一テナント・同一患者の範囲で張る関連
    link = CareEventLink(
        id=CareEventLinkId("link-1"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        source_event_id=CareEventId("event-1"),
        target_event_id=CareEventId("event-2"),
        relation_type=CareEventRelationType.RELATED,
        registered_by=_AUTHOR,
        registered_at=_now(),
    )

    # 検証: 関連元と関連先が同一イベントの自己関連は拒否される
    assert link.tenant_id == _TENANT
    assert link.patient_id == _PATIENT
    with pytest.raises(DomainValidationError):
        CareEventLink(
            id=CareEventLinkId("link-2"),
            tenant_id=_TENANT,
            patient_id=_PATIENT,
            source_event_id=CareEventId("event-1"),
            target_event_id=CareEventId("event-1"),
            relation_type=CareEventRelationType.RELATED,
            registered_by=_AUTHOR,
            registered_at=_now(),
        )


def test_follow_up_handover_requires_other_store_and_grants_no_source_rights() -> None:
    # 準備: X店の元イベントをY店へ引き継ぐ参照情報
    handover = FollowUpHandover(
        record_id=FollowUpRecordId("follow-up-1"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        source_event_id=CareEventId("event-1"),
        source_store_id=_STORE_A,
        receiving_store_id=_STORE_B,
        receiving_event_id="event-2",
        implemented_by=_AUTHOR,
        implemented_at=_now(),
    )

    # 検証: 引継ぎは元薬歴への追記・訂正権限を与えず、同店舗間の引継ぎは拒否される
    assert handover.grants_source_revision_rights is False
    with pytest.raises(DomainValidationError):
        FollowUpHandover(
            record_id=FollowUpRecordId("follow-up-2"),
            tenant_id=_TENANT,
            patient_id=_PATIENT,
            source_event_id=CareEventId("event-1"),
            source_store_id=_STORE_A,
            receiving_store_id=_STORE_A,
            receiving_event_id="event-3",
            implemented_by=_AUTHOR,
            implemented_at=_now(),
        )


def test_extension_identifiers_parse_and_reject_invalid_characters() -> None:
    # 操作・検証: 拡張用識別子も基底の形式検証を継承する
    assert MedicationRevisionId.parse(" revision-1 ").value == "revision-1"
    assert CareEventLinkId.parse("link-1").value == "link-1"
    assert FollowUpRecordId.parse("follow-up-1").value == "follow-up-1"
    with pytest.raises(DomainValidationError):
        MedicationRevisionId.parse("revision 1")

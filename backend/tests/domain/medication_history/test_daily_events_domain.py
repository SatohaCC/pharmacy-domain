"""#780 患者識別・日別一覧・未来日時拒否のドメイン不変条件テスト。"""

from datetime import UTC, date, datetime
from types import MappingProxyType

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import CareEvent
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
)
from app.domain.medication_history.primitives import CheckItem
from app.domain.medication_history.value_objects import (
    ClinicalProfile,
    DailyProgressStatus,
    MedicationDraft,
    NsipsChangePolicy,
    PatientSex,
    ResolvedCareSettings,
)
from app.domain.store.identifiers import StoreId

_TENANT = TenantId("corp-a")
_PATIENT = CarePatientId("patient-1")
_STORE = StoreId("store-a")
_USER = UserId("pharmacist-1")
_NOW = AwareDatetime(datetime(2026, 12, 27, 3, 0, tzinfo=UTC))
_FUTURE = AwareDatetime(datetime(2026, 12, 28, 3, 0, tzinfo=UTC))
_PAST = AwareDatetime(datetime(2026, 12, 26, 3, 0, tzinfo=UTC))


def _event(
    *,
    occurred_at: AwareDatetime = _NOW,
    scheduled_at: AwareDatetime | None = None,
    is_scheduled_only: bool = False,
    draft: MedicationDraft | None = None,
    confirmed_at: AwareDatetime | None = None,
    confirmed_by: UserId | None = None,
    reopen_pending: bool = False,
) -> CareEvent:
    return CareEvent(
        id=CareEventId("ev-1"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        store_id=_STORE,
        event_type_id="follow_up" if scheduled_at is not None else "prescription",
        event_type_name="フォローアップ" if scheduled_at is not None else "処方箋受付",
        occurred_at=occurred_at,
        created_at=_NOW,
        created_by=_USER,
        settings=ResolvedCareSettings(None, None, (), NsipsChangePolicy.REOPEN),
        version=2 if draft is not None and confirmed_at is None else 1,
        draft=draft,
        confirmed_at=confirmed_at,
        confirmed_by=confirmed_by,
        reopen_pending=reopen_pending,
        scheduled_at=scheduled_at,
        is_scheduled_only=is_scheduled_only,
    )


def test_patient_sex_re_code_mapping() -> None:
    assert PatientSex.MALE.re_code == "1"
    assert PatientSex.FEMALE.re_code == "2"
    assert PatientSex.UNKNOWN.re_code is None


@pytest.mark.parametrize(
    ("birth_date", "target_date", "expected"),
    [
        (None, date(2026, 12, 27), None),
        (date(2000, 12, 28), date(2026, 12, 27), 25),
        (date(2000, 12, 27), date(2026, 12, 27), 26),
        (date(2000, 2, 29), date(2026, 2, 28), 25),
        (date(2000, 2, 29), date(2026, 3, 1), 26),
        (date(2027, 1, 1), date(2026, 12, 27), None),
    ],
)
def test_clinical_profile_age_on_handles_boundaries(
    birth_date: date | None, target_date: date, expected: int | None
) -> None:
    profile = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        full_name="山田 太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date=birth_date,
        sex=PatientSex.MALE,
    )
    assert profile.age_on(target_date) == expected


def test_care_event_reference_time_and_progress_status() -> None:
    draft = MedicationDraft(_USER, MappingProxyType({CheckItem("SOAP"): "確認中"}))
    scheduled = _event(occurred_at=_NOW, scheduled_at=_FUTURE, is_scheduled_only=True)
    both_specified = _event(occurred_at=_PAST, scheduled_at=_FUTURE, is_scheduled_only=False)
    executed = _event(occurred_at=_PAST, scheduled_at=_FUTURE, draft=draft)
    confirmed = _event(occurred_at=_PAST, draft=draft, confirmed_at=_NOW, confirmed_by=_USER)
    reopened = _event(
        occurred_at=_PAST,
        draft=draft,
        confirmed_at=_NOW,
        confirmed_by=_USER,
        reopen_pending=True,
    )

    assert scheduled.is_unexecuted_schedule is True
    assert scheduled.reference_at == _FUTURE
    assert scheduled.is_future_scheduled(_NOW) is True
    assert scheduled.progress_status == DailyProgressStatus.UNSTARTED

    # occurred_at と scheduled_at の両方を指定した実績イベントは未実施予定扱いにならない
    assert both_specified.is_unexecuted_schedule is False
    assert both_specified.reference_at == _PAST
    assert both_specified.is_future_scheduled(_NOW) is False

    assert executed.is_unexecuted_schedule is False
    assert executed.reference_at == _PAST
    assert executed.is_future_scheduled(_NOW) is False
    assert executed.progress_status == DailyProgressStatus.DRAFT

    assert confirmed.progress_status == DailyProgressStatus.CONFIRMED
    assert reopened.progress_status == DailyProgressStatus.REOPEN_PENDING


def test_care_event_scheduled_only_invariants_and_actual_execution_time() -> None:
    draft = MedicationDraft(_USER, MappingProxyType({CheckItem("SOAP"): "連絡完了"}))
    with pytest.raises(DomainValidationError):
        _event(is_scheduled_only=True, scheduled_at=None)
    with pytest.raises(DomainValidationError):
        _event(is_scheduled_only=True, scheduled_at=_PAST, draft=draft)

    # 前日予定のフォローを当日実施（明示実施日時あり / 省略時は now）
    planned = _event(occurred_at=_PAST, scheduled_at=_PAST, is_scheduled_only=True)
    explicit_actual = AwareDatetime(datetime(2026, 12, 27, 2, 0, tzinfo=UTC))
    executed_explicit = planned.record_draft(
        draft, version=1, now=_NOW, occurred_at=explicit_actual
    )
    assert executed_explicit.is_scheduled_only is False
    assert executed_explicit.scheduled_at == _PAST
    assert executed_explicit.occurred_at == explicit_actual
    assert executed_explicit.reference_at == explicit_actual

    executed_default = planned.record_draft(draft, version=1, now=_NOW)
    assert executed_default.is_scheduled_only is False
    assert executed_default.scheduled_at == _PAST
    assert executed_default.occurred_at == _NOW

    # 未来の実施日時指定は拒否される
    with pytest.raises(DomainValidationError) as future_exc:
        planned.record_draft(draft, version=1, now=_NOW, occurred_at=_FUTURE)
    assert future_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

    # 実績イベントの下書き更新では occurred_at を変更できない
    actual_event = _event(occurred_at=_PAST, is_scheduled_only=False)
    with pytest.raises(DomainValidationError):
        actual_event.record_draft(draft, version=1, now=_NOW, occurred_at=_NOW)


def test_care_event_rejects_draft_and_confirm_on_future_event() -> None:
    draft = MedicationDraft(_USER, MappingProxyType({CheckItem("SOAP"): "未来入力"}))
    future_scheduled = _event(occurred_at=_FUTURE, scheduled_at=_FUTURE, is_scheduled_only=True)
    with pytest.raises(DomainValidationError) as draft_exc:
        future_scheduled.record_draft(draft, version=1, now=_NOW)
    assert draft_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

    future_occurred = _event(occurred_at=_FUTURE)
    with pytest.raises(DomainValidationError) as occurred_draft_exc:
        future_occurred.record_draft(draft, version=1, now=_NOW)
    assert occurred_draft_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

    drafted_future = _event(occurred_at=_FUTURE, draft=draft)
    with pytest.raises(DomainValidationError) as confirm_exc:
        drafted_future.confirm(_USER, _NOW, version=2, acknowledge_missing=True)
    assert confirm_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

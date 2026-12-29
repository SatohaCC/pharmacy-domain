"""店舗横断比較、個人表示順、確定時の頭書きの API 契約を検証する。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
)
from tests.integration.test_medication_history_api import (
    _API,
    _HEADERS,
    _PATIENT,
    CareScenario,
    _confirm,
    _create,
    _draft,
    _grant,
    _login,
    _login_vendor,
    _read,
    _staff,
)
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_medication_history_api import store_access_db as store_access_db

_MEDICATION = {
    "brand_name": "併用薬A",
    "generic_name": "",
    "ingredient_name": "",
    "drug_code": "",
    "dosage": "",
    "dose_per_time": "",
    "frequency_per_day": "",
    "days": "",
    "dispensed_quantity": "",
}


def _update_profile(db: Path, **values: object) -> None:
    engine = create_app_engine(str(db))
    try:
        with engine.begin() as conn:
            table = care_patient_profiles_table
            conn.execute(
                table.update()
                .where(table.c.tenant_id == "corp-a", table.c.patient_id == _PATIENT)
                .values(**values)
            )
    finally:
        engine.dispose()


def test_snapshot_survives_profile_edit_and_conflicting_confirmation(
    care: CareScenario, store_access_db: Path
) -> None:
    _update_profile(
        store_access_db, concomitant_medications=[_MEDICATION], has_ongoing_precaution=True
    )
    pharmacist_id, staff_id = _staff(care.admin, "snapshot-pharmacist")
    assert (
        care.admin.post(
            f"/api/tenant/staff/{staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "検証用資格番号",
                "experience_years": "1",
                "valid_from": "2025-01-01",
                "valid_to": None,
            },
        ).status_code
        == 201
    )
    assert (
        _grant(care.admin, pharmacist_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    assert (
        _grant(care.admin, pharmacist_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    created = _create(care.writer, care.store_a)
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    assert _draft(care.writer, care.store_a, event_id, 1, "記録本文").status_code == 200

    before_confirm = _read(care.writer, care.store_a).json()
    assert before_confirm["has_ongoing_precaution"] is True
    assert before_confirm["events"][0]["confirmed_at"] is None
    assert before_confirm["events"][0]["clinical_profile_snapshot"] is None

    with (
        TestClient(care.app, headers=_HEADERS) as pharmacist,
        TestClient(care.app, headers=_HEADERS) as other_session,
        ThreadPoolExecutor(max_workers=2) as pool,
    ):
        for client in (pharmacist, other_session):
            _login(client, "corp-a", "snapshot-pharmacist")
        requests = [
            pool.submit(_confirm, client, care.store_a, event_id, 2)
            for client in (pharmacist, other_session)
        ]
        assert sorted(request.result().status_code for request in requests) == [200, 409]

        (event,) = _read(care.writer, care.store_a).json()["events"]
        expected = {
            "allergies": ["検証用A"],
            "adverse_reactions": ["検証用副作用A"],
            "concomitant_medications": [_MEDICATION],
            "has_ongoing_precaution": True,
            "captured_at": event["confirmed_at"],
        }
        assert event["clinical_profile_snapshot"] == expected
        _update_profile(
            store_access_db,
            allergies=["変更後"],
            adverse_reactions=[],
            concomitant_medications=[],
            has_ongoing_precaution=False,
        )
        assert _confirm(pharmacist, care.store_a, event_id, 3).status_code == 409
        nsips_changed = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/nsips-change",
            json={"receipt_version": 1, "base_version": 3},
        )
        assert nsips_changed.status_code == 200, nsips_changed.text
        assert nsips_changed.json()["reopen_pending"] is True
        nsips_recompleted = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/nsips-recomplete",
            json={"receipt_version": 1, "base_version": 4},
        )
        assert nsips_recompleted.status_code == 200, nsips_recompleted.text
        assert nsips_recompleted.json()["reopen_pending"] is False

    patient = _read(care.writer, care.store_a).json()
    assert patient["allergies"] == ["変更後"]
    assert patient["has_ongoing_precaution"] is False
    assert patient["events"][0]["reopen_pending"] is False
    assert patient["events"][0]["clinical_profile_snapshot"] == expected

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            table = care_events_table
            conn.execute(
                table.update().where(table.c.id == event_id).values(clinical_profile_snapshot=None)
            )
    finally:
        engine.dispose()
    legacy = _read(care.writer, care.store_a).json()["events"][0]
    assert legacy["confirmed_at"]
    assert legacy["clinical_profile_snapshot"] is None


def test_personal_order_is_reflected_in_history_without_settings_permission(
    care: CareScenario,
) -> None:
    first = _create(care.writer, care.store_a).json()["id"]
    second = _create(care.writer, care.store_b).json()["id"]
    oldest, newest = sorted((first, second))
    personal = f"{_API}/settings/personal"
    assert care.writer.get(personal).status_code == 403
    history = _read(care.writer, care.store_a).json()
    assert history["history_order"] == "newest_first"
    assert [item["id"] for item in history["events"]] == [newest, oldest]

    assert _grant(care.admin, care.writer_id, "personal_settings_manage", None).status_code == 200
    assert care.writer.get(personal).json() == {
        "history_order": "newest_first",
        "footer_display": None,
    }
    assert care.writer.put(personal, json={"history_order": "oldest_first"}).status_code == 200
    with TestClient(care.app, headers=_HEADERS) as later_session:
        _login(later_session, "corp-a", "writer")
        assert later_session.get(personal).json() == {
            "history_order": "oldest_first",
            "footer_display": None,
        }
        history = _read(later_session, care.store_a).json()
        assert history["history_order"] == "oldest_first"
        assert [item["id"] for item in history["events"]] == [oldest, newest]


def test_closed_store_access_preserves_current_clinical_profile(
    care: CareScenario, store_access_db: Path
) -> None:
    _update_profile(
        store_access_db, concomitant_medications=[_MEDICATION], has_ongoing_precaution=True
    )
    event = _create(care.writer, care.store_b).json()["id"]
    assert (
        _grant(care.admin, care.writer_id, "medication_history_read", care.store_b).status_code
        == 200
    )
    care.app.state.store_commands.change_business_status(
        care.store_b,
        ChangeStoreBusinessStatusInput("closed", effective_date=datetime.now(JAPAN_TIME).date()),
    )
    hidden = _read(care.writer, care.store_a).json()
    assert hidden["events"] == []
    assert hidden["allergies"] == ["検証用A"]
    assert hidden["adverse_reactions"] == ["検証用副作用A"]
    assert hidden["concomitant_medications"][0]["brand_name"] == "併用薬A"
    assert hidden["has_ongoing_precaution"] is True
    with TestClient(care.app, headers=_HEADERS) as vendor:
        assert _login_vendor(vendor) == 200
        assert (
            vendor.put(
                f"/api/stores/{care.store_b}/closed-view-option", json={"enabled": True}
            ).status_code
            == 200
        )
    visible = _read(care.writer, care.store_b)
    assert visible.status_code == 200
    assert visible.json()["events"][0]["id"] == event
    assert _draft(care.writer, care.store_b, event, 1, "変更不可").status_code == 403


def test_patient_history_exposes_effective_entries_with_confirmed_revisions(
    care: CareScenario,
) -> None:
    pharmacist_id, staff_id = _staff(care.admin, "revision-compare-pharmacist")
    assert (
        care.admin.post(
            f"/api/tenant/staff/{staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "改訂検証用資格番号",
                "experience_years": "1",
                "valid_from": "2025-01-01",
                "valid_to": None,
            },
        ).status_code
        == 201
    )
    assert (
        _grant(care.admin, pharmacist_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    assert (
        _grant(care.admin, pharmacist_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    created = _create(care.writer, care.store_a)
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    assert _draft(care.writer, care.store_a, event_id, 1, "原記載本文").status_code == 200

    draft_event = _read(care.writer, care.store_a).json()["events"][0]
    assert draft_event["draft"] == {"SOAP": "原記載本文"}
    assert draft_event["effective_entries"] == {"SOAP": "原記載本文"}
    assert draft_event["has_confirmed_revisions"] is False

    with TestClient(care.app, headers=_HEADERS) as pharmacist:
        _login(pharmacist, "corp-a", "revision-compare-pharmacist")
        assert _confirm(pharmacist, care.store_a, event_id, 2).status_code == 200

        correction = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/revisions",
            json={
                "kind": "correction",
                "entries": {"SOAP": "訂正後本文"},
                "reason": "表現の訂正",
                "base_version": 3,
            },
        )
        assert correction.status_code == 201, correction.text
        correction_id = correction.json()["id"]

        unconfirmed_rev = _read(care.writer, care.store_a).json()["events"][0]
        assert unconfirmed_rev["draft"] == {"SOAP": "原記載本文"}
        assert unconfirmed_rev["effective_entries"] == {"SOAP": "原記載本文"}
        assert unconfirmed_rev["has_confirmed_revisions"] is False

        confirmed_correction = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/revisions/{correction_id}/confirm"
        )
        assert confirmed_correction.status_code == 200, confirmed_correction.text

        after_correction = _read(care.writer, care.store_a).json()["events"][0]
        assert after_correction["draft"] == {"SOAP": "原記載本文"}
        assert after_correction["effective_entries"] == {"SOAP": "訂正後本文"}
        assert after_correction["has_confirmed_revisions"] is True

        addendum = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/revisions",
            json={
                "kind": "addendum",
                "entries": {"SOAP": "追記本文"},
                "reason": "補足情報の追記",
                "base_version": 3,
            },
        )
        assert addendum.status_code == 201, addendum.text
        addendum_id = addendum.json()["id"]

        confirmed_addendum = pharmacist.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/revisions/{addendum_id}/confirm"
        )
        assert confirmed_addendum.status_code == 200, confirmed_addendum.text

        after_addendum = _read(care.writer, care.store_a).json()["events"][0]
        assert after_addendum["draft"] == {"SOAP": "原記載本文"}
        assert after_addendum["effective_entries"] == {"SOAP": "訂正後本文\n追記本文"}
        assert after_addendum["has_confirmed_revisions"] is True

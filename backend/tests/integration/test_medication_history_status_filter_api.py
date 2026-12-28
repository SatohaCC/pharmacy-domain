"""患者区分抽出の公開 API、日付境界、認可と監査を検証する。"""

from datetime import date
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    medication_revision_records_table,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_api import _grant
from tests.integration.test_medication_history_drug_search_api import (
    _API,
    _HEADERS,
    DrugSearchScenario,
    _insert_event,
    _login_vendor,
    _register_store,
)
from tests.integration.test_medication_history_drug_search_api import drug_scenario as drug_scenario
from tests.integration.test_medication_history_drug_search_api import (
    store_access_db as store_access_db,
)

_UNCONFIRMED = "unconfirmed_today"
_ONGOING = "ongoing_precaution"
_FOLLOW_UP = "follow_up_today"
_CONSENT = "primary_pharmacist_consent"
_TARGET = "specific_management_target"
_TODAY = "2027-01-15"


def _filter(client: TestClient, store: str, statuses: list[str], **body: object) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store}/patients/filter-by-status", json={"statuses": statuses, **body}
        ),
    )


def _items(response: Response) -> list[dict[str, object]]:
    assert response.status_code == 200, response.text
    return cast(list[dict[str, object]], response.json()["items"])


def _seed_profile(
    s: DrugSearchScenario, patient_id: str, *, tenant_id: str = "corp-a", **values: object
) -> None:
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_patient_profiles_table.insert().values(
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    allergies=[],
                    adverse_reactions=[],
                    full_name=f"検証 {patient_id}",
                    full_name_kana=f"ケンショウ {patient_id}",
                    **values,
                )
            )
    finally:
        engine.dispose()


def _event(
    s: DrugSearchScenario,
    patient_id: str,
    stamp: str,
    *,
    scheduled: bool = False,
    confirmed: bool = False,
    entries: dict[str, str] | None = None,
    store: str | None = None,
    suffix: str = "",
) -> str:
    event_id = f"event-{patient_id}{suffix}"
    timestamp = f"{stamp}+09:00"
    if confirmed and entries is None:
        entries = {"SOAP": "確定済みの記載"}
    _insert_event(
        s.db_path,
        event_id=event_id,
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=store or s.store_a,
        created_by=s.reader_id,
        occurred_at=timestamp,
        event_type_id="follow_up" if scheduled else "prescription",
        draft_entries=entries,
        confirmed_at=timestamp if confirmed else None,
        scheduled_at=timestamp if scheduled else None,
        is_scheduled_only=scheduled,
    )
    return event_id


def test_requires_at_least_one_status_and_strict_pagination(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    empty = _filter(s.reader, s.store_a, [])
    assert empty.status_code == 422
    assert empty.json()["code"] == "STATUS_FILTER_REQUIRED"
    for paging in (
        {"page": 0},
        {"page_size": 0},
        {"page_size": 51},
        {"page": True},
        {"page_size": "2"},
    ):
        assert _filter(s.reader, s.store_a, [_TARGET], **paging).status_code == 422


def test_five_statuses_intersection_all_badges_and_private_audit(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _seed_profile(
        s,
        "secret-all",
        has_ongoing_precaution=True,
        specific_management_target=True,
        primary_pharmacist_consent_store_id=s.store_a,
        primary_pharmacist_consent_from=_TODAY,
        primary_pharmacist_consent_to=_TODAY,
        specific_management_valid_from=_TODAY,
        specific_management_valid_to=_TODAY,
    )
    _seed_profile(s, "ongoing", has_ongoing_precaution=True)
    _seed_profile(s, "pending")
    _event(s, "pending", f"{_TODAY}T08:00:00")
    pending_event_id = "event-pending"
    _event(s, "secret-all", f"{_TODAY}T09:00:00")
    latest = _event(s, "secret-all", f"{_TODAY}T18:00:00", scheduled=True, suffix="-follow")
    response = _filter(s.reader, s.store_a, [_ONGOING, _UNCONFIRMED, _ONGOING, _FOLLOW_UP])
    assert response.headers.get("cache-control") == "private, no-store"
    (item,) = _items(response)
    assert item["patient_id"] == "secret-all"
    assert item["representative_event_id"] == latest
    assert item["matched_statuses"] == [_UNCONFIRMED, _ONGOING, _FOLLOW_UP, _CONSENT, _TARGET]
    assert item["latest_store_name"] == "本店"
    engine = create_app_engine(s.db_path)
    try:
        with engine.connect() as conn:
            audit = conn.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "care_status_filter"
                )
            ).one()
        assert audit.operation_type == "search"
        assert audit.resource_type == "care_status_filter"
        assert audit.resource_id == f"{s.store_a}:all"
        assert audit.store_id == s.store_a
        assert audit.outcome == "success"
        assert audit.patient_id is None
        assert audit.after_summary == {
            "statuses": [_ONGOING, _UNCONFIRMED, _FOLLOW_UP],
            "scope_store_id": None,
            "page": 1,
            "page_size": 50,
            "returned_count": 1,
            "total_count": 1,
        }
        assert "secret-all" not in str(audit)
    finally:
        engine.dispose()

    for statuses, expected in (
        ([_UNCONFIRMED], {"pending", "secret-all"}),
        ([_ONGOING], {"ongoing", "secret-all"}),
        ([_FOLLOW_UP], {"secret-all"}),
        ([_CONSENT], {"secret-all"}),
        ([_TARGET], {"secret-all"}),
        ([_UNCONFIRMED, _ONGOING], {"secret-all"}),
    ):
        assert {
            row["patient_id"] for row in _items(_filter(s.reader, s.store_a, statuses))
        } == expected
    pending_rows = {
        row["patient_id"]: row for row in _items(_filter(s.reader, s.store_a, [_UNCONFIRMED]))
    }
    assert pending_rows["pending"]["representative_event_id"] == pending_event_id


def test_today_half_open_jst_interval_and_reopened_events(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    for patient, stamp in (
        ("before", "2027-01-14T23:59:59"),
        ("first", f"{_TODAY}T00:00:00"),
        ("last", f"{_TODAY}T23:59:59"),
        ("after", "2027-01-16T00:00:00"),
    ):
        for scheduled in (False, True):
            patient_id = f"{patient}-{scheduled}"
            _seed_profile(s, patient_id)
            _event(s, patient_id, stamp, scheduled=scheduled)
    for patient in ("reopened", "confirmed"):
        _seed_profile(s, patient)
        _event(s, patient, f"{_TODAY}T10:00:00", confirmed=True)
    # follow_up 以外の未実施予定は「本日フォロー予定」「本日未確定」のどちらにも含めない
    _seed_profile(s, "non-followup-plan")
    _insert_event(
        s.db_path,
        event_id="event-non-followup-plan",
        tenant_id="corp-a",
        patient_id="non-followup-plan",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at=f"{_TODAY}T12:00:00+09:00",
        event_type_id="prescription",
        scheduled_at=f"{_TODAY}T12:00:00+09:00",
        is_scheduled_only=True,
    )
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_events_table.update()
                .where(care_events_table.c.id == "event-reopened")
                .values(reopen_pending=True)
            )
    finally:
        engine.dispose()

    assert {row["patient_id"] for row in _items(_filter(s.reader, s.store_a, [_UNCONFIRMED]))} == {
        "first-False",
        "last-False",
        "reopened",
    }
    assert {row["patient_id"] for row in _items(_filter(s.reader, s.store_a, [_FOLLOW_UP]))} == {
        "first-True",
        "last-True",
    }


def test_effective_precautions_and_inclusive_profile_periods(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    for patient, entries in (
        ("current", {"継続的留意点": " 留意内容 "}),
        ("previous", {"前回継続的留意点": " 留意内容 "}),
        ("corrected", {"継続的留意点": "訂正前の留意内容"}),
        ("blank", {"前回継続的留意点": "　 "}),
    ):
        _seed_profile(s, patient)
        _event(s, patient, "2020-01-01T08:00:00", entries=entries, confirmed=True)
    for patient, start, end in (
        ("first-day", _TODAY, None),
        ("last-day", "2027-01-14", _TODAY),
        ("expired", "2027-01-13", "2027-01-14"),
        ("future", "2027-01-16", None),
        ("no-start", None, None),
    ):
        _seed_profile(
            s,
            patient,
            primary_pharmacist_consent_store_id=s.store_a,
            primary_pharmacist_consent_from=start,
            primary_pharmacist_consent_to=end,
            specific_management_target=True,
            specific_management_valid_from=start,
            specific_management_valid_to=end,
        )
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                medication_revision_records_table.insert().values(
                    id="correction",
                    tenant_id="corp-a",
                    event_id="event-corrected",
                    patient_id="corrected",
                    store_id=s.store_a,
                    author_id=s.reader_id,
                    kind="correction",
                    reason="留意点の終了",
                    before_entries={"継続的留意点": "訂正前の留意内容"},
                    entries={"継続的留意点": ""},
                    recorded_at="2020-01-01T09:00:00+09:00",
                    base_event_version=3,
                    confirmed_by=s.reader_id,
                    confirmed_at="2020-01-01T09:00:00+09:00",
                )
            )
    finally:
        engine.dispose()

    for status, expected in (
        (_ONGOING, {"current", "previous"}),
        (_CONSENT, {"first-day", "last-day"}),
        (_TARGET, {"first-day", "last-day", "no-start"}),
    ):
        assert {
            row["patient_id"] for row in _items(_filter(s.reader, s.store_a, [status]))
        } == expected


def test_authorization_and_closed_store_isolation(drug_scenario: DrugSearchScenario) -> None:
    s = drug_scenario
    no_grant = _register_store(s.app, "権限未付与店", "corp-a")
    write_only_store = _register_store(s.app, "記載のみ店", "corp-a")
    expired_read_store = _register_store(s.app, "期限切れ閲覧店", "corp-a")
    assert (
        _grant(s.admin, s.reader_id, "medication_history_write", write_only_store).status_code
        == 200
    )
    assert (
        s.admin.post(
            f"/api/tenant/access/accounts/{s.reader_id}/permissions/grant",
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": expired_read_store,
                "valid_from": "2026-01-01",
                "valid_to": "2027-01-14",
            },
        ).status_code
        == 200
    )
    assert _grant(s.admin, s.reader_id, "medication_history_write", s.store_b).status_code == 200
    _seed_profile(
        s,
        "closed",
        has_ongoing_precaution=True,
        specific_management_target=True,
        primary_pharmacist_consent_store_id=s.store_b,
        primary_pharmacist_consent_from=_TODAY,
    )
    _seed_profile(s, "closed-note")
    _seed_profile(
        s,
        "closed-consent",
        primary_pharmacist_consent_store_id=s.store_b,
        primary_pharmacist_consent_from=_TODAY,
    )
    _seed_profile(s, "ungranted", specific_management_target=True)
    _seed_profile(s, "write-only-patient", specific_management_target=True)
    _seed_profile(s, "expired-read-patient", specific_management_target=True)
    _seed_profile(s, "foreign", tenant_id="corp-b", specific_management_target=True)
    _event(s, "closed", f"{_TODAY}T08:00:00", store=s.store_b)
    _event(s, "closed-note", f"{_TODAY}T09:00:00", store=s.store_a, suffix="-open")
    _event(
        s,
        "closed-note",
        f"{_TODAY}T08:30:00",
        store=s.store_b,
        entries={"継続的留意点": "閉店限定"},
    )
    _event(s, "ungranted", f"{_TODAY}T08:00:00", store=no_grant)
    _event(s, "write-only-patient", f"{_TODAY}T08:00:00", store=write_only_store)
    _event(s, "expired-read-patient", f"{_TODAY}T08:00:00", store=expired_read_store)
    assert {row["patient_id"] for row in _items(_filter(s.reader, s.store_a, [_TARGET]))} == {
        "closed"
    }
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _filter(anon, s.store_a, [_CONSENT]).status_code == 401
    for client in (s.writer_only, s.store_admin, s.tenant_b):
        assert _filter(client, s.store_a, [_CONSENT]).status_code == 403
    for scope in (s.foreign_store, no_grant, write_only_store, expired_read_store):
        assert _filter(s.reader, s.store_a, [_CONSENT], scope_store_id=scope).status_code == 403

    s.app.state.store_commands.change_business_status(
        s.store_b,
        ChangeStoreBusinessStatusInput("closed", effective_date=date.fromisoformat(_TODAY)),
    )
    for status in (_TARGET, _CONSENT, _ONGOING):
        assert _items(_filter(s.reader, s.store_a, [status])) == []
    assert _filter(s.reader, s.store_b, [_CONSENT]).status_code == 403
    assert _filter(s.reader, s.store_a, [_CONSENT], scope_store_id=s.store_b).status_code == 403

    with TestClient(s.app, headers=_HEADERS) as vendor:
        _login_vendor(vendor)
        assert (
            vendor.put(
                f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True}
            ).status_code
            == 200
        )
    assert [
        row["patient_id"]
        for row in _items(_filter(s.reader, s.store_b, [_CONSENT], scope_store_id=s.store_b))
    ] == ["closed"]
    assert (
        s.reader.put(
            f"{_API}/stores/{s.store_b}/events/event-closed/draft",
            json={"version": 1, "entries": {"SOAP": "変更"}},
        ).status_code
        == 403
    )


def test_pagination_and_order_by_last_visit_then_patient_identity(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    for i in range(51):
        _seed_profile(s, f"patient-{i:02}", specific_management_target=True)
    _event(s, "patient-50", "2027-01-14T17:00:00")
    _event(s, "patient-49", f"{_TODAY}T09:00:00")

    first = _filter(s.reader, s.store_a, [_TARGET])
    rows = _items(first)
    assert first.json()["total_count"] == 51
    assert first.json()["has_next"] is True
    assert [row["patient_id"] for row in rows] == [
        "patient-49",
        "patient-50",
        *(f"patient-{i:02}" for i in range(48)),
    ]
    second = _filter(s.reader, s.store_a, [_TARGET], page=2)
    assert [row["patient_id"] for row in _items(second)] == ["patient-48"]
    assert second.json()["has_next"] is False

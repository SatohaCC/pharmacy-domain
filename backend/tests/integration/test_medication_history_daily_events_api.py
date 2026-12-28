"""#780 本日の患者一覧・患者識別基盤・未来日時拒否の HTTP API 統合テスト。"""

from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _grant, _login, _staff
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_FIXED_NOW = datetime(2027, 1, 15, 3, 0, 0, tzinfo=UTC)  # JST 2027-01-15 12:00:00
_TODAY_JST = "2027-01-15"
_YESTERDAY_JST = "2027-01-14"
_TOMORROW_JST = "2027-01-16"


@dataclass(frozen=True)
class DailyScenario:
    app: FastAPI
    db_path: str
    admin: TestClient
    reader: TestClient
    writer_only: TestClient
    store_admin: TestClient
    tenant_b: TestClient
    store_a: str
    store_b: str
    foreign_store: str
    reader_id: str


def _register_store(app: FastAPI, name: str, tenant: str) -> str:
    result = app.state.store_commands.register_store(
        RegisterStoreInput(name, tenant, business_status="open", effective_from=date(2025, 1, 1))
    )
    return str(result.id)


def _insert_profile(
    db_path: str,
    *,
    tenant_id: str,
    patient_id: str,
    full_name: str,
    full_name_kana: str,
    birth_date: str | None,
    sex: str,
    has_ongoing_precaution: bool = False,
) -> None:
    engine = create_app_engine(db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_patient_profiles_table.insert().values(
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    allergies=[],
                    adverse_reactions=[],
                    full_name=full_name,
                    full_name_kana=full_name_kana,
                    birth_date=birth_date,
                    sex=sex,
                    has_ongoing_precaution=has_ongoing_precaution,
                    updated_at=_FIXED_NOW.isoformat(),
                )
            )
    finally:
        engine.dispose()


def _canonical_utc(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _insert_event(
    db_path: str,
    *,
    event_id: str,
    tenant_id: str,
    patient_id: str,
    store_id: str,
    created_by: str,
    event_type_id: str = "prescription",
    event_type_name: str = "処方箋受付",
    occurred_at: str,
    created_at: str,
    scheduled_at: str | None = None,
    is_scheduled_only: bool = False,
    draft_entries: dict[str, str] | None = None,
    confirmed_at: str | None = None,
    confirmed_by: str | None = None,
    reopen_pending: bool = False,
) -> None:
    reference_iso = scheduled_at if is_scheduled_only and scheduled_at is not None else occurred_at
    engine = create_app_engine(db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_events_table.insert().values(
                    id=event_id,
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    store_id=store_id,
                    event_type_id=event_type_id,
                    event_type_name=event_type_name,
                    occurred_at=occurred_at,
                    created_at=created_at,
                    created_by=created_by,
                    checklist=[],
                    nsips_change_policy="reopen",
                    version=3 if confirmed_at else (2 if draft_entries else 1),
                    draft_entries=draft_entries,
                    author_id=created_by if draft_entries is not None else None,
                    confirmed_by=confirmed_by,
                    confirmed_at=confirmed_at,
                    reopen_pending=reopen_pending,
                    scheduled_at=scheduled_at,
                    is_scheduled_only=is_scheduled_only,
                    reference_at_utc=_canonical_utc(reference_iso),
                    created_at_utc=_canonical_utc(created_at),
                )
            )
    finally:
        engine.dispose()


@pytest.fixture
def daily_scenario(
    store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[DailyScenario]:
    monkeypatch.setattr(SystemClock, "now", lambda _clock: _FIXED_NOW)
    db_path = str(store_access_db)
    app = create_app(Settings(database_path=db_path))
    with ExitStack() as stack:
        admin, reader, writer_only, store_admin, tenant_b = (
            stack.enter_context(TestClient(app, headers=_HEADERS)) for _ in range(5)
        )
        _login(admin, "corp-a")
        _login(tenant_b, "corp-b")
        store_a = _register_store(app, "本店", "corp-a")
        store_b = _register_store(app, "支店", "corp-a")
        foreign_store = _register_store(app, "他法人店", "corp-b")

        reader_id, reader_staff_id = _staff(admin, "daily-reader")
        writer_only_id, _ = _staff(admin, "daily-writer-only")
        store_admin_id, _ = _staff(admin, "daily-store-admin")

        qual = admin.post(
            f"/api/tenant/staff/{reader_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "Q-001",
                "experience_years": "3",
                "valid_from": "2020-01-01",
                "valid_to": None,
            },
        )
        assert qual.status_code == 201, qual.text
        assert _grant(admin, reader_id, "medication_history_read", store_a).status_code == 200
        assert _grant(admin, reader_id, "medication_history_write", store_a).status_code == 200
        assert _grant(admin, reader_id, "medication_history_confirm", store_a).status_code == 200
        assert _grant(admin, reader_id, "medication_history_read", store_b).status_code == 200
        assert _grant(admin, writer_only_id, "medication_history_write", store_a).status_code == 200
        assert admin.put(f"{_ACCESS}/{store_admin_id}/store-admins/{store_a}").status_code == 200

        _login(reader, "corp-a", "daily-reader")
        _login(writer_only, "corp-a", "daily-writer-only")
        _login(store_admin, "corp-a", "daily-store-admin")

        yield DailyScenario(
            app=app,
            db_path=db_path,
            admin=admin,
            reader=reader,
            writer_only=writer_only,
            store_admin=store_admin,
            tenant_b=tenant_b,
            store_a=store_a,
            store_b=store_b,
            foreign_store=foreign_store,
            reader_id=reader_id,
        )


def _daily(client: TestClient, store_id: str, **params: str | int) -> Response:
    return cast(Response, client.get(f"{_API}/stores/{store_id}/daily-events", params=params))


def test_daily_events_jst_boundaries_grouping_ordering_and_audit(
    daily_scenario: DailyScenario,
) -> None:
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-yamada",
        full_name="山田 太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date="1990-01-15",
        sex="male",
        has_ongoing_precaution=False,
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-sato",
        full_name="佐藤 花子",
        full_name_kana="サトウ ハナコ",
        birth_date="1985-01-16",
        sex="female",
        has_ongoing_precaution=True,
    )
    # JST 境界外（前日 23:59:59 JST / 翌日 00:00:00 JST）
    _insert_event(
        s.db_path,
        event_id="ev-prev-out",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-14T14:59:59+00:00",
        created_at="2027-01-14T14:59:59+00:00",
        draft_entries={"継続的留意点": "腎機能低下あり"},
    )
    _insert_event(
        s.db_path,
        event_id="ev-next-out",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T15:00:00+00:00",
        created_at="2027-01-15T15:00:00+00:00",
    )
    # 当日境界内（00:00:00 JST と 23:59:59 JST）、同時刻 tie-break は created_at 降順
    _insert_event(
        s.db_path,
        event_id="ev-start-in",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-14T15:00:00+00:00",
        created_at="2027-01-14T15:00:00+00:00",
    )
    _insert_event(
        s.db_path,
        event_id="ev-same-older",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="in_person",
        event_type_name="来局相談",
        occurred_at="2027-01-15T10:00:00+09:00",
        created_at="2027-01-15T00:10:00+00:00",
        draft_entries={"SOAP": "相談中"},
    )
    _insert_event(
        s.db_path,
        event_id="ev-same-newer",
        tenant_id="corp-a",
        patient_id="p-sato",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-15T00:00:00+00:00",
        created_at="2027-01-15T00:20:00+00:00",
        scheduled_at="2027-01-15T10:00:00+09:00",
        is_scheduled_only=True,
    )
    _insert_event(
        s.db_path,
        event_id="ev-end-in",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T14:59:59+00:00",
        created_at="2027-01-15T14:59:59+00:00",
        draft_entries={"SOAP": "確定済み"},
        confirmed_at="2027-01-15T02:00:00+00:00",
        confirmed_by=s.reader_id,
    )
    # 未来予定（最終来局日に含めない）
    _insert_event(
        s.db_path,
        event_id="ev-future-plan",
        tenant_id="corp-a",
        patient_id="p-sato",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-16T10:00:00+09:00",
        created_at="2027-01-15T02:00:00+00:00",
        scheduled_at="2027-01-16T10:00:00+09:00",
        is_scheduled_only=True,
    )

    response = _daily(s.reader, s.store_a)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert body["target_date"] == _TODAY_JST
    assert body["is_future_date"] is False
    assert body["total_count"] == 4
    assert body["page"] == 1
    assert body["page_size"] == 50
    assert body["has_next"] is False
    assert [item["event_id"] for item in body["items"]] == [
        "ev-end-in",
        "ev-same-newer",
        "ev-same-older",
        "ev-start-in",
    ]

    by_id = {item["event_id"]: item for item in body["items"]}
    assert by_id["ev-same-newer"]["reference_time_kind"] == "scheduled"
    assert by_id["ev-same-newer"]["progress_status"] == "unstarted"
    assert by_id["ev-same-newer"]["has_previous_precaution"] is True
    assert by_id["ev-same-newer"]["patient"] == {
        "full_name": "佐藤 花子",
        "full_name_kana": "サトウ ハナコ",
        "birth_date": "1985-01-16",
        "age": 41,
        "sex": "female",
        "last_visit_date": None,
        "public_ref": "",
    }
    assert by_id["ev-same-older"]["reference_time_kind"] == "occurred"
    assert by_id["ev-same-older"]["progress_status"] == "draft"
    assert by_id["ev-same-older"]["has_previous_precaution"] is True
    assert by_id["ev-same-older"]["patient"] == {
        "full_name": "山田 太郎",
        "full_name_kana": "ヤマダ タロウ",
        "birth_date": "1990-01-15",
        "age": 37,
        "sex": "male",
        "last_visit_date": "2027-01-15",
        "public_ref": "",
    }
    assert by_id["ev-end-in"]["progress_status"] == "confirmed"
    assert by_id["ev-end-in"]["store_name"] == "本店"

    # 進捗絞込
    filtered = _daily(s.reader, s.store_a, progress="draft")
    assert filtered.status_code == 200
    assert [item["event_id"] for item in filtered.json()["items"]] == ["ev-same-older"]

    # 監査ログの内容検証（患者氏名・内部患者IDを平文で残さない）
    engine = create_app_engine(s.db_path)
    try:
        with engine.connect() as conn:
            logs = conn.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "daily_care_events"
                )
            ).all()
    finally:
        engine.dispose()
    assert len(logs) == 2
    first_log = logs[0]
    assert first_log.operation_type == "read"
    assert first_log.store_id == s.store_a
    assert first_log.patient_id is None
    assert first_log.actor_user_id == s.reader_id
    assert first_log.after_summary == {
        "target_date": _TODAY_JST,
        "progress": "all",
        "page": 1,
        "page_size": 50,
        "returned_count": 4,
        "total_count": 4,
    }
    assert "山田 太郎" not in str(first_log.after_summary)
    assert "p-yamada" not in str(first_log.after_summary)


def test_daily_events_authorization_closed_store_and_patient_history_view(
    daily_scenario: DailyScenario,
) -> None:
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-1",
        full_name="鈴木 一郎",
        full_name_kana="スズキ イチロウ",
        birth_date="1980-01-01",
        sex="male",
    )
    _insert_event(
        s.db_path,
        event_id="ev-b-precaution",
        tenant_id="corp-a",
        patient_id="p-1",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_at="2027-01-14T01:00:00+00:00",
        draft_entries={"前回継続的留意点": "眠気に注意"},
    )
    _insert_event(
        s.db_path,
        event_id="ev-a-today",
        tenant_id="corp-a",
        patient_id="p-1",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T01:00:00+00:00",
        created_at="2027-01-15T01:00:00+00:00",
    )

    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _daily(anon, s.store_a).status_code == 401
    assert _daily(s.writer_only, s.store_a).status_code == 403
    assert _daily(s.store_admin, s.store_a).status_code == 403
    assert _daily(s.admin, s.store_a).status_code == 403
    assert _daily(s.reader, s.foreign_store).status_code == 403

    # 閲覧可能時は B 店の留意点・最終来局日が見え、閉店（閲覧無効）後は除外される
    visible = _daily(s.reader, s.store_a).json()["items"][0]
    assert visible["has_previous_precaution"] is True
    assert visible["patient"]["last_visit_date"] == "2027-01-15"

    s.app.state.store_commands.change_business_status(
        s.store_b,
        ChangeStoreBusinessStatusInput(
            "closed", effective_date=_FIXED_NOW.astimezone(JAPAN_TIME).date()
        ),
    )
    assert _daily(s.reader, s.store_b).status_code == 403
    after_close = _daily(s.reader, s.store_a).json()["items"][0]
    assert after_close["has_previous_precaution"] is False

    # 閲覧オプション有効時は閲覧専用（200）、書込・確定は 403
    with TestClient(s.app, headers=_HEADERS) as vendor:
        assert _login_vendor(vendor) == 200
        assert (
            vendor.put(
                f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True}
            ).status_code
            == 200
        )
    assert _daily(s.reader, s.store_b).status_code == 200
    assert (
        s.reader.post(
            f"{_API}/stores/{s.store_b}/events",
            json={
                "patient_id": "p-1",
                "event_type_id": "prescription",
                "occurred_at": _FIXED_NOW.isoformat(),
            },
        ).status_code
        == 403
    )

    # 既存 patient-history 応答にも store_name と patient が含まれる
    history = s.reader.post(
        f"{_API}/stores/{s.store_a}/patient-history", json={"patient_id": "p-1"}
    )
    assert history.status_code == 200, history.text
    history_body = history.json()
    assert history_body["patient"] == {
        "full_name": "鈴木 一郎",
        "full_name_kana": "スズキ イチロウ",
        "birth_date": "1980-01-01",
        "age": 47,
        "sex": "male",
        "last_visit_date": "2027-01-15",
        "public_ref": "",
    }
    store_names = {ev["id"]: ev["store_name"] for ev in history_body["events"]}
    assert store_names == {"ev-a-today": "本店", "ev-b-precaution": "支店"}


def test_daily_events_empty_future_date_and_future_write_rejection(
    daily_scenario: DailyScenario,
) -> None:
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-future",
        full_name="高橋 次郎",
        full_name_kana="タカハシ ジロウ",
        birth_date=None,
        sex="unknown",
    )

    # 0 件応答
    empty = _daily(s.reader, s.store_a)
    assert empty.status_code == 200
    assert empty.json()["total_count"] == 0
    assert empty.json()["items"] == []

    # 未来日時の実績イベント作成は 422
    future_actual = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-future",
            "event_type_id": "prescription",
            "occurred_at": (_FIXED_NOW + timedelta(minutes=1)).isoformat(),
        },
    )
    assert future_actual.status_code == 422
    assert future_actual.json()["code"] == "FUTURE_DATETIME_NOT_ALLOWED"

    # 非 follow_up の予定単独指定は 422
    bad_plan = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-future",
            "event_type_id": "prescription",
            "scheduled_at": (_FIXED_NOW + timedelta(days=1)).isoformat(),
        },
    )
    assert bad_plan.status_code == 422

    # 未来日の follow_up 予定登録は可能だが、未来日時の下書き・確定は拒否される
    plan = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-future",
            "event_type_id": "follow_up",
            "scheduled_at": "2027-01-16T10:00:00+09:00",
        },
    )
    assert plan.status_code == 201, plan.text
    plan_id = plan.json()["id"]

    # 未来日に実績扱いのイベントが紛れ込んでいても予定のみ表示される
    _insert_event(
        s.db_path,
        event_id="ev-future-actual",
        tenant_id="corp-a",
        patient_id="p-future",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-16T11:00:00+09:00",
        created_at="2027-01-15T01:00:00+00:00",
    )
    tomorrow = _daily(s.reader, s.store_a, target_date=_TOMORROW_JST)
    assert tomorrow.status_code == 200
    assert tomorrow.json()["is_future_date"] is True
    assert [item["event_id"] for item in tomorrow.json()["items"]] == [plan_id]
    assert tomorrow.json()["items"][0]["is_future_scheduled"] is True

    draft_future = s.reader.put(
        f"{_API}/stores/{s.store_a}/events/{plan_id}/draft",
        json={"version": 1, "entries": {"SOAP": "未来記入"}},
    )
    assert draft_future.status_code == 422
    assert draft_future.json()["code"] == "FUTURE_DATETIME_NOT_ALLOWED"

    # 過去日切替
    _insert_event(
        s.db_path,
        event_id="ev-yday",
        tenant_id="corp-a",
        patient_id="p-future",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        created_at="2027-01-14T01:00:00+00:00",
    )
    yday = _daily(s.reader, s.store_a, target_date=_YESTERDAY_JST)
    assert yday.status_code == 200
    assert [item["event_id"] for item in yday.json()["items"]] == ["ev-yday"]


def test_daily_events_pagination_enforces_max_50(daily_scenario: DailyScenario) -> None:
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-bulk",
        full_name="大量 確認",
        full_name_kana="タイリョウ カクニン",
        birth_date="1975-05-01",
        sex="unknown",
    )
    for idx in range(51):
        event_at = (datetime(2027, 1, 15, 0, 0, tzinfo=UTC) + timedelta(minutes=idx)).isoformat()
        _insert_event(
            s.db_path,
            event_id=f"ev-bulk-{idx:02d}",
            tenant_id="corp-a",
            patient_id="p-bulk",
            store_id=s.store_a,
            created_by=s.reader_id,
            occurred_at=event_at,
            created_at=event_at,
        )

    assert _daily(s.reader, s.store_a, page_size=51).status_code == 422
    assert _daily(s.reader, s.store_a, page=0).status_code == 422
    page1 = _daily(s.reader, s.store_a, page=1, page_size=50)
    assert page1.status_code == 200
    assert page1.json()["total_count"] == 51
    assert len(page1.json()["items"]) == 50
    assert page1.json()["has_next"] is True
    assert page1.json()["items"][0]["event_id"] == "ev-bulk-50"

    page2 = _daily(s.reader, s.store_a, page=2, page_size=50)
    assert page2.status_code == 200
    assert [item["event_id"] for item in page2.json()["items"]] == ["ev-bulk-00"]
    assert page2.json()["has_next"] is False


def test_scheduled_follow_up_execution_and_both_timestamps_rules(
    daily_scenario: DailyScenario,
) -> None:
    """両方指定時の分類・非 follow_up 予定拒否・予定実施時の実施日時更新を検証する。"""
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-sched",
        full_name="予定 実施",
        full_name_kana="ヨテイ ジッシ",
        birth_date="1992-03-10",
        sex="female",
    )

    # 非 follow_up では occurred_at と scheduled_at 両方指定しても 422
    bad_rx = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-sched",
            "event_type_id": "prescription",
            "occurred_at": "2027-01-15T09:00:00+09:00",
            "scheduled_at": "2027-01-16T10:00:00+09:00",
        },
    )
    assert bad_rx.status_code == 422

    # follow_up で過去 occurred_at と未来 scheduled_at 両方指定時は実績扱い
    both_fu = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-sched",
            "event_type_id": "follow_up",
            "occurred_at": "2027-01-15T09:00:00+09:00",
            "scheduled_at": "2027-01-16T10:00:00+09:00",
        },
    )
    assert both_fu.status_code == 201, both_fu.text
    both_fu_id = both_fu.json()["id"]
    today_items = _daily(s.reader, s.store_a, target_date=_TODAY_JST).json()["items"]
    assert [item["event_id"] for item in today_items] == [both_fu_id]
    assert today_items[0]["reference_time_kind"] == "occurred"
    assert _daily(s.reader, s.store_a, target_date=_TOMORROW_JST).json()["items"] == []

    # 既に実績イベントへの下書き保存で occurred_at は変更できない
    reject_move = s.reader.put(
        f"{_API}/stores/{s.store_a}/events/{both_fu_id}/draft",
        json={
            "version": 1,
            "entries": {"SOAP": "更新"},
            "occurred_at": "2027-01-15T10:00:00+09:00",
        },
    )
    assert reject_move.status_code == 422

    # 前日予定の follow_up を当日実施（明示 occurred_at）すると、
    # scheduled_at を保持したまま当日一覧へ移り最終来局日も更新される
    plan_yday = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-sched",
            "event_type_id": "follow_up",
            "scheduled_at": "2027-01-14T15:00:00+09:00",
        },
    )
    assert plan_yday.status_code == 201, plan_yday.text
    plan_id = plan_yday.json()["id"]
    assert [
        item["event_id"]
        for item in _daily(s.reader, s.store_a, target_date=_YESTERDAY_JST).json()["items"]
    ] == [plan_id]

    # 予定単独イベントへの未来実施日時は HTTP でも 422 拒否される
    reject_future_exec = s.reader.put(
        f"{_API}/stores/{s.store_a}/events/{plan_id}/draft",
        json={
            "version": 1,
            "entries": {"SOAP": "未来実施"},
            "occurred_at": "2027-01-16T10:00:00+09:00",
        },
    )
    assert reject_future_exec.status_code == 422
    assert reject_future_exec.json()["code"] == "FUTURE_DATETIME_NOT_ALLOWED"

    actual_at = "2027-01-15T11:30:00+09:00"
    executed = s.reader.put(
        f"{_API}/stores/{s.store_a}/events/{plan_id}/draft",
        json={
            "version": 1,
            "entries": {"SOAP": "翌日に電話で実施"},
            "occurred_at": actual_at,
        },
    )
    assert executed.status_code == 200, executed.text
    assert _daily(s.reader, s.store_a, target_date=_YESTERDAY_JST).json()["items"] == []
    today_after = _daily(s.reader, s.store_a, target_date=_TODAY_JST).json()["items"]
    assert today_after[0]["event_id"] == plan_id
    assert today_after[0]["reference_time_kind"] == "occurred"
    assert today_after[0]["patient"]["last_visit_date"] == _TODAY_JST
    history = s.reader.post(
        f"{_API}/stores/{s.store_a}/patient-history", json={"patient_id": "p-sched"}
    ).json()
    ev_detail = next(ev for ev in history["events"] if ev["id"] == plan_id)
    assert datetime.fromisoformat(ev_detail["scheduled_at"]) == datetime.fromisoformat(
        "2027-01-14T15:00:00+09:00"
    )
    assert datetime.fromisoformat(ev_detail["occurred_at"]) == datetime.fromisoformat(actual_at)

    # 予定単独イベントの省略時実施は now を採用
    plan_omit = s.reader.post(
        f"{_API}/stores/{s.store_a}/events",
        json={
            "patient_id": "p-sched",
            "event_type_id": "follow_up",
            "scheduled_at": "2027-01-14T16:00:00+09:00",
        },
    )
    assert plan_omit.status_code == 201
    omit_id = plan_omit.json()["id"]
    exec_omit = s.reader.put(
        f"{_API}/stores/{s.store_a}/events/{omit_id}/draft",
        json={"version": 1, "entries": {"SOAP": "実施日時省略"}},
    )
    assert exec_omit.status_code == 200
    assert _daily(s.reader, s.store_a, target_date=_YESTERDAY_JST).json()["items"] == []
    today_after_omit = _daily(s.reader, s.store_a, target_date=_TODAY_JST).json()["items"]
    assert today_after_omit[0]["event_id"] == omit_id

    # HTTP confirm でも未来日時のイベントは 422 拒否される
    _insert_event(
        s.db_path,
        event_id="ev-future-draft",
        tenant_id="corp-a",
        patient_id="p-sched",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-16T12:00:00+09:00",
        created_at="2027-01-15T01:00:00+00:00",
        draft_entries={"SOAP": "不正未来下書き"},
    )
    bad_confirm = s.reader.post(
        f"{_API}/stores/{s.store_a}/events/ev-future-draft/confirm",
        json={"version": 2},
    )
    assert bad_confirm.status_code == 422
    assert bad_confirm.json()["code"] == "FUTURE_DATETIME_NOT_ALLOWED"


def test_daily_events_sql_progress_filters_and_id_tiebreak(
    daily_scenario: DailyScenario,
) -> None:
    s = daily_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-filter",
        full_name="絞込 テスト",
        full_name_kana="シボリコミ テスト",
        birth_date="1992-05-01",
        sex="unknown",
    )
    _insert_event(
        s.db_path,
        event_id="ev-unstarted",
        tenant_id="corp-a",
        patient_id="p-filter",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        created_at="2027-01-15T00:00:00+00:00",
    )
    _insert_event(
        s.db_path,
        event_id="ev-draft",
        tenant_id="corp-a",
        patient_id="p-filter",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T09:30:00+09:00",
        created_at="2027-01-15T00:30:00+00:00",
        draft_entries={"SOAP": "下書き"},
    )
    _insert_event(
        s.db_path,
        event_id="ev-confirmed",
        tenant_id="corp-a",
        patient_id="p-filter",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        created_at="2027-01-15T01:00:00+00:00",
        draft_entries={"SOAP": "確定済み"},
        confirmed_at="2027-01-15T01:10:00+00:00",
        confirmed_by=s.reader_id,
        reopen_pending=False,
    )
    _insert_event(
        s.db_path,
        event_id="ev-reopen-a",
        tenant_id="corp-a",
        patient_id="p-filter",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T10:30:00+09:00",
        created_at="2027-01-15T01:30:00+00:00",
        draft_entries={"SOAP": "差分確認待ちA"},
        confirmed_at="2027-01-15T01:40:00+00:00",
        confirmed_by=s.reader_id,
        reopen_pending=True,
    )
    _insert_event(
        s.db_path,
        event_id="ev-reopen-b",
        tenant_id="corp-a",
        patient_id="p-filter",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-15T10:30:00+09:00",
        created_at="2027-01-15T01:30:00+00:00",
        draft_entries={"SOAP": "差分確認待ちB"},
        confirmed_at="2027-01-15T01:40:00+00:00",
        confirmed_by=s.reader_id,
        reopen_pending=True,
    )

    all_res = _daily(s.reader, s.store_a)
    assert all_res.status_code == 200
    assert all_res.json()["total_count"] == 5
    assert [item["event_id"] for item in all_res.json()["items"]] == [
        "ev-reopen-b",
        "ev-reopen-a",
        "ev-confirmed",
        "ev-draft",
        "ev-unstarted",
    ]

    for progress, expected_ids in (
        ("unstarted", ["ev-unstarted"]),
        ("draft", ["ev-draft"]),
        ("confirmed", ["ev-confirmed"]),
        ("reopen_pending", ["ev-reopen-b", "ev-reopen-a"]),
    ):
        res = _daily(s.reader, s.store_a, progress=progress)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["total_count"] == len(expected_ids)
        assert [item["event_id"] for item in body["items"]] == expected_ids
        assert all(item["progress_status"] == progress for item in body["items"])

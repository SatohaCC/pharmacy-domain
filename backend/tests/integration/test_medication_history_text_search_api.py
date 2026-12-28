"""薬歴本文キーワード検索の HTTP 契約と可視範囲を検証する。"""

from datetime import date
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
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
    _insert_profile,
    _login_vendor,
    _register_store,
)
from tests.integration.test_medication_history_drug_search_api import drug_scenario as drug_scenario
from tests.integration.test_medication_history_drug_search_api import (
    store_access_db as store_access_db,
)


def _search(client: TestClient, store_id: str, **body: object) -> Response:
    return cast(Response, client.post(f"{_API}/stores/{store_id}/search/by-text", json=body))


def _seed(s: DrugSearchScenario, foreign: bool = False) -> None:
    _insert_profile(
        s.db_path,
        tenant_id="corp-b" if foreign else "corp-a",
        patient_id="patient-secret",
        full_name="検索 太郎",
        full_name_kana="ケンサク タロウ",
    )


def _items(response: Response) -> list[dict[str, object]]:
    assert response.status_code == 200, response.text
    return cast(list[dict[str, object]], response.json()["items"])


def test_effective_entries_status_filters_and_private_audit(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _seed(s)
    _seed(s, foreign=True)
    for event, store, kind, text, confirmed, scheduled in (
        ("foreign", s.foreign_store, "prescription", "発熱 あり", False, False),
        ("draft", s.store_b, "consultation", "発熱 あり", False, False),
        ("confirmed", s.store_a, "prescription", "旧記載のみ", True, False),
        ("pending", s.store_a, "prescription", "発熱 なし", True, False),
        ("scheduled", s.store_a, "follow_up", "発熱 あり", False, True),
    ):
        _insert_event(
            s.db_path,
            event_id=event,
            tenant_id="corp-b" if event == "foreign" else "corp-a",
            patient_id="patient-secret",
            store_id=store,
            event_type_id=kind,
            occurred_at="2027-01-10T10:00:00+09:00",
            created_by=s.reader_id,
            draft_entries={"S": text, "O": "咳"},
            confirmed_at="2027-01-10T11:00:00+09:00" if confirmed else None,
            scheduled_at="2027-01-11T10:00:00+09:00" if scheduled else None,
            is_scheduled_only=scheduled,
        )
    author_id = s.writer_only.get("/api/auth/me").json()["id"]
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_events_table.update()
                .where(care_events_table.c.id == "draft")
                .values(author_id=author_id, draft_on_behalf_of_user_id=s.reader_id)
            )
            conn.execute(
                care_events_table.update()
                .where(care_events_table.c.id == "pending")
                .values(reopen_pending=True)
            )
            for revision, kind, before, entries, hour, confirmed in (
                ("correction", "correction", {"S": "旧記載のみ"}, {"S": "発熱 あり"}, 11, True),
                ("addendum", "addendum", {"O": "参照履歴のみ"}, {"P": "補水"}, 12, True),
                ("unconfirmed", "correction", {"S": "発熱 あり"}, {"S": "未確定のみ"}, 13, False),
            ):
                at = f"2027-01-11T{hour}:00:00+09:00"
                conn.execute(
                    medication_revision_records_table.insert().values(
                        id=revision,
                        tenant_id="corp-a",
                        event_id="confirmed",
                        patient_id="patient-secret",
                        store_id=s.store_a,
                        author_id=author_id,
                        kind=kind,
                        reason="検証",
                        before_entries=before,
                        entries=entries,
                        recorded_at=at,
                        base_event_version=3,
                        confirmed_by=author_id if confirmed else None,
                        confirmed_at=at if confirmed else None,
                    )
                )
        response = _search(s.reader, s.store_a, query='"発熱 あり" AND 咳')
        assert response.headers.get("cache-control") == "private, no-store"
        assert [
            (item["event_id"], item["record_status"], item["matched_item"], item["excerpt"])
            for item in _items(response)
        ] == [
            ("draft", "draft", "S", "発熱 あり"),
            ("confirmed", "confirmed", "S", "発熱 あり"),
        ]
        with engine.connect() as conn:
            log = conn.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "text_search"
                )
            ).one()
        assert log.operation_type == "search"
        assert log.store_id == s.store_a
        assert log.resource_id == f"{s.store_a}:all"
        assert log.outcome == "success"
        assert log.patient_id is None
        assert log.after_summary == {
            "scope_store_id": None,
            "has_date_range": False,
            "has_author_filter": False,
            "event_type_id": None,
            "page": 1,
            "page_size": 50,
            "returned_count": 2,
            "total_count": 2,
        }
        for secret in ("発熱", "咳", "検索 太郎", "patient-secret"):
            assert secret not in str(log)
    finally:
        engine.dispose()

    for query, ids in (
        ("旧記載のみ OR 参照履歴のみ OR 未確定のみ", []),
        ("補水 OR 咳 AND なし", ["pending", "confirmed"]),
        ("咳 発熱", ["pending", "draft", "confirmed"]),
    ):
        assert [
            item["event_id"] for item in _items(_search(s.reader, s.store_a, query=query))
        ] == ids
    pending = _items(_search(s.reader, s.store_a, query='"発熱 なし"'))
    assert [item["record_status"] for item in pending] == ["reopen_pending"]
    assert [
        item["event_id"]
        for item in _items(_search(s.reader, s.store_a, query="発熱", author_id=author_id))
    ] == ["draft", "confirmed"]
    assert [
        item["event_id"]
        for item in _items(_search(s.reader, s.store_a, query="発熱", event_type_id="consultation"))
    ] == ["draft"]
    assert [
        item["event_id"]
        for item in _items(_search(s.reader, s.store_a, query="発熱", scope_store_id=s.store_b))
    ] == ["draft"]


def test_dates_pagination_and_boundaries(drug_scenario: DrugSearchScenario) -> None:
    s = drug_scenario
    _seed(s)
    for idx in range(51):
        _insert_event(
            s.db_path,
            event_id=f"bulk-{idx:02d}",
            tenant_id="corp-a",
            patient_id="patient-secret",
            store_id=s.store_a,
            created_by=s.reader_id,
            occurred_at="2020-01-10T00:00:00+09:00",
            draft_entries={"S": "境界"},
        )
    for event, timestamp in (
        ("before", "2020-01-09T23:59:59+09:00"),
        ("after", "2020-01-11T00:00:00+09:00"),
    ):
        _insert_event(
            s.db_path,
            event_id=event,
            tenant_id="corp-a",
            patient_id="patient-secret",
            store_id=s.store_a,
            created_by=s.reader_id,
            occurred_at=timestamp,
            draft_entries={"S": "境界"},
        )

    period = {"start_date": "2020-01-10", "end_date": "2020-01-10"}
    first = _search(s.reader, s.store_a, query="境界", **period)
    assert [item["event_id"] for item in _items(first)] == [
        f"bulk-{idx:02d}" for idx in range(50, 0, -1)
    ]
    assert first.json()["total_count"] == 51 and first.json()["has_next"] is True
    second = _search(s.reader, s.store_a, query="境界", page=2, **period)
    assert [item["event_id"] for item in _items(second)] == ["bulk-00"]
    assert second.json()["has_next"] is False
    for filters, count in (
        ({}, 53),
        ({"start_date": "2020-01-10"}, 52),
        ({"end_date": "2020-01-10"}, 52),
    ):
        result = _search(s.reader, s.store_a, query="境界", **filters)
        assert result.status_code == 200 and result.json()["total_count"] == count
    for dates in (
        {"start_date": "2027-01-11", "end_date": "2027-01-10"},
        {"start_date": "0001-01-01"},
        {"end_date": "9999-12-31"},
    ):
        response = _search(s.reader, s.store_a, query="境界", **dates)
        assert response.status_code == 422 and response.json()["code"] == "INVALID_DATE_RANGE"
    for query in ('"未閉鎖', '""', "　 ", "OR", "あ" * 201):
        response = _search(s.reader, s.store_a, query=query)
        assert response.status_code == 422 and response.json()["code"] == "INVALID_SEARCH_QUERY"
    for paging in ({"page": 0}, {"page_size": 0}, {"page_size": 51}, {"page": True}):
        assert _search(s.reader, s.store_a, query="境界", **paging).status_code == 422


def test_authorization_and_closed_store_read_only(drug_scenario: DrugSearchScenario) -> None:
    s = drug_scenario
    _seed(s)
    no_grant_store = _register_store(s.app, "未付与店", "corp-a")
    assert _grant(s.admin, s.reader_id, "medication_history_write", s.store_b).status_code == 200
    _insert_event(
        s.db_path,
        event_id="closed",
        tenant_id="corp-a",
        patient_id="patient-secret",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        draft_entries={"S": "閉店限定"},
    )
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _search(anon, s.store_a, query="閉店限定").status_code == 401
    for client in (s.writer_only, s.store_admin, s.tenant_b):
        assert _search(client, s.store_a, query="閉店限定").status_code == 403
    for scope in (s.foreign_store, no_grant_store):
        assert (
            _search(s.reader, s.store_a, query="閉店限定", scope_store_id=scope).status_code == 403
        )

    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert _items(_search(s.reader, s.store_a, query="閉店限定")) == []
    assert _search(s.reader, s.store_b, query="閉店限定").status_code == 403
    assert (
        _search(s.reader, s.store_a, query="閉店限定", scope_store_id=s.store_b).status_code == 403
    )
    with TestClient(s.app, headers=_HEADERS) as vendor:
        _login_vendor(vendor)
        assert (
            vendor.put(
                f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True}
            ).status_code
            == 200
        )
    assert [
        item["event_id"] for item in _items(_search(s.reader, s.store_b, query="閉店限定"))
    ] == ["closed"]
    write = s.reader.put(
        f"{_API}/stores/{s.store_b}/events/closed/draft",
        json={"version": 2, "entries": {"S": "変更"}},
    )
    assert write.status_code == 403


def test_ordering_uses_occurred_at_then_created_at_then_id(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _seed(s)
    for event_id, occurred_at in (
        ("ord-old", "2027-01-08T10:00:00+09:00"),
        ("ord-mid-a", "2027-01-10T10:00:00+09:00"),
        ("ord-mid-b", "2027-01-10T10:00:00+09:00"),
        ("ord-mid-early", "2027-01-10T10:00:00+09:00"),
        ("ord-new", "2027-01-12T10:00:00+09:00"),
    ):
        _insert_event(
            s.db_path,
            event_id=event_id,
            tenant_id="corp-a",
            patient_id="patient-secret",
            store_id=s.store_a,
            created_by=s.reader_id,
            occurred_at=occurred_at,
            draft_entries={"S": "並び順検証"},
        )
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_events_table.update()
                .where(care_events_table.c.id.in_(["ord-mid-a", "ord-mid-b"]))
                .values(created_at_utc="2027-01-10T02:00:00.000000Z")
            )
            conn.execute(
                care_events_table.update()
                .where(care_events_table.c.id == "ord-mid-early")
                .values(created_at_utc="2027-01-10T01:30:00.000000Z")
            )
    finally:
        engine.dispose()

    items = _items(_search(s.reader, s.store_a, query="並び順検証"))
    assert [item["event_id"] for item in items] == [
        "ord-new",
        "ord-mid-b",
        "ord-mid-a",
        "ord-mid-early",
        "ord-old",
    ]


def test_list_store_event_types_includes_stopped_custom_and_enforces_auth(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _seed(s)
    active = s.admin.post(f"{_API}/settings/event-types", json={"name": "有効独自相談"})
    stopped = s.admin.post(f"{_API}/settings/event-types", json={"name": "停止独自相談"})
    assert active.status_code == 201 and stopped.status_code == 201
    active_id = str(active.json()["id"])
    stopped_id = str(stopped.json()["id"])
    assert s.admin.post(f"{_API}/settings/event-types/{stopped_id}/stop").status_code == 204

    _insert_event(
        s.db_path,
        event_id="ev-stopped-custom",
        tenant_id="corp-a",
        patient_id="patient-secret",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id=stopped_id,
        event_type_name="停止独自相談",
        occurred_at="2027-01-10T10:00:00+09:00",
        draft_entries={"S": "停止独自相談の記録"},
    )

    res = s.reader.get(f"{_API}/stores/{s.store_a}/event-types")
    assert res.status_code == 200, res.text
    assert res.headers.get("cache-control") == "private, no-store"
    by_id = {row["id"]: row for row in res.json()}
    assert "prescription" in by_id
    assert by_id[active_id] == {
        "id": active_id,
        "name": "有効独自相談",
        "custom": True,
        "active": True,
    }
    assert by_id[stopped_id] == {
        "id": stopped_id,
        "name": "停止独自相談",
        "custom": True,
        "active": False,
    }

    # 停止済み独自種別 ID で本文検索の絞り込みができる
    filtered = _items(_search(s.reader, s.store_a, query="停止独自相談", event_type_id=stopped_id))
    assert [item["event_id"] for item in filtered] == ["ev-stopped-custom"]

    # 認可境界
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert anon.get(f"{_API}/stores/{s.store_a}/event-types").status_code == 401
    for client in (s.writer_only, s.store_admin, s.tenant_b):
        assert client.get(f"{_API}/stores/{s.store_a}/event-types").status_code == 403
    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert s.reader.get(f"{_API}/stores/{s.store_b}/event-types").status_code == 403

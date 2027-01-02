"""患者一覧・登録の公開 API 契約を検証する。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Connection, select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_api import _grant
from tests.integration.test_medication_history_daily_events_api import (
    _insert_event,
    _insert_profile,
)
from tests.integration.test_medication_history_patient_search_api import (
    SearchScenario,
    _register_store,
)
from tests.integration.test_medication_history_patient_search_api import (
    search_scenario as search_scenario,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"


@contextmanager
def _database(scenario: SearchScenario) -> Iterator[Connection]:
    engine = create_app_engine(scenario.db_path)
    try:
        with engine.begin() as connection:
            yield connection
    finally:
        engine.dispose()


def _list(client: TestClient, **filters: object) -> Response:
    return cast(Response, client.post(f"{_API}/patients/list", json=filters))


def _profile(s: SearchScenario, patient: str, name: str, kana: str, tenant: str = "corp-a") -> None:
    _insert_profile(
        s.db_path,
        tenant_id=tenant,
        patient_id=patient,
        full_name=name,
        full_name_kana=kana,
        birth_date="1990-01-15",
        sex="unknown",
    )


def _event(
    s: SearchScenario,
    event: str,
    patient: str,
    store: str,
    when: str,
    *,
    entries: dict[str, str] | None = None,
    confirmed: bool = False,
    scheduled: bool = False,
    tenant: str = "corp-a",
) -> None:
    _insert_event(
        s.db_path,
        event_id=event,
        tenant_id=tenant,
        patient_id=patient,
        store_id=store,
        created_by=s.reader_id,
        occurred_at=when,
        created_at="2027-01-14T00:00:00+00:00",
        scheduled_at=when if scheduled else None,
        is_scheduled_only=scheduled,
        event_type_id="follow_up" if scheduled else "prescription",
        event_type_name="フォローアップ" if scheduled else "処方箋受付",
        draft_entries=(entries or {"SOAP": "記載済み"}) if confirmed else entries,
        confirmed_at=when if confirmed else None,
        confirmed_by=s.reader_id if confirmed else None,
    )


def test_filters_compose_and_use_only_actual_events_in_jst(search_scenario: SearchScenario) -> None:
    s = search_scenario
    _profile(s, "z-private-patient", "山田 太郎", "ヤマダ タロウ")
    _profile(s, "a-private-patient", "青井 花子", "アオイ ハナコ")
    _profile(s, "n-private-patient", "新規 一子", "シンキ イチコ")
    _event(s, "past", "z-private-patient", s.store_a, "2027-01-14T23:59:59+09:00")
    _event(
        s,
        "midnight",
        "z-private-patient",
        s.store_b,
        "2027-01-14T15:00:00+00:00",
        entries={"SOAP": "継続観察キーワード", "残薬確認": "あり"},
    )
    _event(
        s,
        "b-actual",
        "a-private-patient",
        s.store_a,
        "2027-01-14T22:00:00+09:00",
        entries={"SOAP": "定期面談"},
        confirmed=True,
    )
    _event(
        s,
        "future",
        "a-private-patient",
        s.store_a,
        "2027-01-15T13:00:00+09:00",
        entries={"残薬確認": "未来限定キーワード"},
    )
    _event(
        s,
        "scheduled",
        "n-private-patient",
        s.store_a,
        "2027-01-15T11:00:00+09:00",
        scheduled=True,
    )
    with _database(s) as connection:
        connection.execute(
            care_events_table.update()
            .where(care_events_table.c.id == "midnight")
            .values(
                dispensed_medications=[{"brand_name": "架空薬Ａ"}],
            )
        )
        connection.execute(
            care_patient_profiles_table.update()
            .where(care_patient_profiles_table.c.patient_id == "z-private-patient")
            .values(allergies=["検証用アレルギー"])
        )

    response = _list(s.reader, store_id=s.store_a)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    items = response.json()["items"]
    assert [item["patient"]["full_name"] for item in items] == [
        "山田 太郎",
        "青井 花子",
        "新規 一子",
    ]
    # store_id 指定時は他店舗（store_b の midnight）を集計・状態判定へ混入させない。
    assert items[0]["last_event_at"].startswith("2027-01-14T14:59:59")
    assert items[0]["previous_event_at"] is None
    assert items[0]["own_store_record_count"] == 1
    assert items[0]["has_unfinalized_entry"] is True
    assert items[0]["has_allergy_info"] is True
    assert items[0]["has_remaining_medication_note"] is False
    assert items[1]["own_store_record_count"] == 1
    assert items[1]["has_unfinalized_entry"] is False
    assert items[1]["has_remaining_medication_note"] is False
    assert items[2]["last_event_at"] is None
    assert items[2]["own_store_record_count"] == 0
    assert _list(s.reader, store_id=s.store_a, today_only=True).json()["total_count"] == 0
    assert _list(s.reader, store_id=s.store_a, drug_query="架空薬a").json()["total_count"] == 0
    assert (
        _list(s.reader, store_id=s.store_a, history_text_query="継続観察キーワード").json()[
            "total_count"
        ]
        == 0
    )

    # store_id 省略時は閲覧可能全店舗を横断する既存契約を維持する。
    all_stores_items = _list(s.reader).json()["items"]
    assert all_stores_items[0]["last_event_at"].startswith("2027-01-14T15:00:00")
    assert all_stores_items[0]["previous_event_at"].startswith("2027-01-14T14:59:59")
    assert all_stores_items[0]["own_store_record_count"] == 0
    assert all_stores_items[0]["has_remaining_medication_note"] is True

    filters = {
        "patient_query": "やまだ ﾀﾛｳ",
        "drug_query": "架空薬a",
        "history_text_query": "継続観察キーワード",
        "today_only": True,
        "unfinalized_only": True,
    }
    for condition, value in filters.items():
        result = _list(s.reader, **{condition: value})
        assert result.status_code == 200, result.text
        assert result.json()["total_count"] == 1
        assert result.json()["items"][0]["own_store_record_count"] == 0
    combined = _list(s.reader, **filters)
    assert combined.json()["total_count"] == 1
    assert _list(s.reader, **(filters | {"patient_query": "青井"})).json()["total_count"] == 0
    assert _list(s.reader).json()["total_count"] == 3
    assert _list(s.reader, patient_query="1990/01/15").json()["total_count"] == 3
    for term in ("未来限定", "予定限定"):
        assert _list(s.reader, history_text_query=term).json()["total_count"] == 0

    names = _list(s.reader, sort="name_asc").json()["items"]
    assert [item["patient"]["full_name"] for item in names] == [
        "青井 花子",
        "新規 一子",
        "山田 太郎",
    ]
    by_id = _list(s.reader, sort="patient_id_asc").json()["items"]
    assert [item["patient_id"] for item in by_id] == [
        "a-private-patient",
        "n-private-patient",
        "z-private-patient",
    ]

    with _database(s) as connection:
        logs = tenant_audit_logs_table
        rows = connection.execute(select(logs).where(logs.c.resource_type == "patient_list")).all()
    combined_audit = next(
        row
        for row in rows
        if all(
            row.after_summary[key]
            for key in ("has_patient_query", "has_drug_query", "has_history_text_query")
        )
    )
    assert combined_audit.operation_type == "search"
    assert combined_audit.patient_id is None
    for secret in (*filters.values(), "山田 太郎", "z-private-patient", "1990/01/15"):
        if isinstance(secret, str):
            assert secret not in str(rows)


def test_list_excludes_unreadable_stores_in_every_filter(search_scenario: SearchScenario) -> None:
    s = search_scenario
    restricted = _register_store(s.app, "未付与店", "corp-a")
    _profile(s, "shared", "共有 患者", "キョウユウ")
    _profile(s, "restricted-only", "未付与 患者", "ミフヨ")
    _profile(s, "other-tenant", "他法人 患者", "タホウジン", "corp-b")
    _event(s, "shared-own", "shared", s.store_a, "2027-01-14T20:00:00+09:00", confirmed=True)
    _event(
        s,
        "shared-restricted",
        "shared",
        restricted,
        "2027-01-15T08:00:00+09:00",
        entries={"残薬": "限定語句"},
    )
    _event(s, "restricted", "restricted-only", restricted, "2027-01-15T09:00:00+09:00")
    _event(
        s, "other", "other-tenant", s.foreign_store, "2027-01-15T11:00:00+09:00", tenant="corp-b"
    )

    unscoped = _list(s.reader)
    assert unscoped.status_code == 200, unscoped.text
    for store_id in (None, s.store_a):
        scoped = _list(s.reader, store_id=store_id).json()
        assert scoped["total_count"] == 1
        assert scoped["items"][0]["patient"]["full_name"] == "共有 患者"
        assert scoped["items"][0]["has_remaining_medication_note"] is False
        assert scoped["items"][0]["previous_event_at"] is None
    for filters in (
        {"today_only": True},
        {"unfinalized_only": True},
        {"history_text_query": "限定語句"},
        {"patient_query": "未付与"},
    ):
        assert _list(s.reader, **filters).json()["total_count"] == 0
    for store in (restricted, s.foreign_store, "absent-store"):
        assert _list(s.reader, store_id=store).status_code == 403
    for actor in (s.writer_only, s.admin, s.store_admin):
        assert _list(actor).status_code == _list(actor, store_id=s.store_a).status_code == 403
    assert (
        s.reader.post(
            f"{_API}/stores/{s.store_a}/patient-history", json={"patient_id": "other-tenant"}
        ).status_code
        == 404
    )

    assert _grant(s.admin, s.reader_id, "medication_history_read", restricted).status_code == 200
    assert _list(s.reader, today_only=True).json()["total_count"] == 2
    assert _list(s.reader, history_text_query="限定語句").json()["total_count"] == 1
    s.app.state.store_commands.change_business_status(
        restricted, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert _list(s.reader, store_id=restricted).status_code == 403
    assert _list(s.reader).json()["total_count"] == 1


def test_patient_list_caps_deterministic_pages_and_rejects_invalid_input(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    with _database(s) as connection:
        connection.execute(
            care_patient_profiles_table.insert(),
            [
                {
                    "tenant_id": "corp-a",
                    "patient_id": f"list-{i:04}",
                    "full_name": "架空患者",
                    "allergies": [],
                    "adverse_reactions": [],
                }
                for i in range(1001)
            ],
        )

    first = _list(s.reader)
    assert first.status_code == 200, first.text
    assert first.json()["total_count"] == 1000
    assert first.json()["max_limit_reached"] is True
    assert first.json()["has_next"] is True
    assert [item["patient_id"] for item in first.json()["items"]] == [
        f"list-{i:04}" for i in range(50)
    ]
    last = _list(s.reader, page=20).json()
    assert last["has_next"] is False
    assert last["max_limit_reached"] is True
    assert [item["patient_id"] for item in last["items"]] == [
        f"list-{i:04}" for i in range(950, 1000)
    ]
    assert _list(s.reader, page=21).json()["items"] == []
    for invalid in (
        {"page": 0},
        {"page_size": 51},
        {"page_size": True},
        {"patient_id": "forbidden"},
    ):
        assert _list(s.reader, **invalid).status_code == 422


def test_register_patient_requires_write_and_keeps_identifiers_out_of_response_and_audit(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    name = "登録 検証子"
    birth_date = "1990-01-15"
    data = {
        "full_name": name,
        "full_name_kana": "トウロク ケンショウコ",
        "birth_date": birth_date,
        "allergies": ["架空登録アレルギー"],
    }
    path = f"{_API}/stores/{s.store_a}/patients"
    assert s.admin.post(path, json=data).status_code == 403
    assert s.reader.post(f"{_API}/stores/{s.store_b}/patients", json=data).status_code == 403
    assert s.reader.post(path, json=data | {"birth_date": "2027-01-16"}).status_code == 422
    for key in ("patient_id", "receipt_number", "insurance_number"):
        assert s.reader.post(path, json=data | {key: "禁止識別子"}).status_code == 422

    registered = s.writer_only.post(path, json=data)

    assert registered.status_code == 201, registered.text
    assert registered.headers["cache-control"] == "private, no-store"
    assert "patient_id" not in registered.json()
    listed = _list(s.reader, patient_query="登録").json()
    assert listed["total_count"] == 1
    item = listed["items"][0]
    assert item["patient"]["full_name"] == data["full_name"]
    assert item["last_event_at"] is None
    assert item["has_allergy_info"] is True
    assert item["patient_id"] not in registered.text
    with _database(s) as connection:
        logs = tenant_audit_logs_table
        row = connection.execute(select(logs).where(logs.c.resource_type == "care_patient")).one()
    assert row.operation_type == "create"
    assert row.patient_id is None
    for secret in (name, birth_date, "架空登録アレルギー", item["patient_id"]):
        assert secret not in str(row)


def test_store_scoped_list_excludes_other_store_only_records_and_keeps_today_boundaries(
    search_scenario: SearchScenario,
) -> None:
    """AC-01 / INV-A1 / INV-D1 / INV-E5 / INV-X1: 選択店舗限定と当日来局境界を検証する。"""
    s = search_scenario
    # 複数店舗（store_a / store_b）に閲覧権限がある職員で store_a を選択する。
    _profile(s, "p-a-today", "自店 当日", "ジテン トウジツ")
    _profile(s, "p-a-now-exact", "自店 当日境界", "ジテン キョウカイ")
    _profile(s, "p-a-yesterday", "自店 前日", "ジテン ゼンジツ")
    _profile(s, "p-a-future", "自店 未来", "ジテン ミライ")
    _profile(s, "p-a-scheduled", "自店 予定", "ジテン ヨテイ")
    _profile(s, "p-b-event-only", "他店 イベントのみ", "タテン イベント")
    _profile(s, "p-b-lab-only", "他店 検査値のみ", "タテン ケンサ")
    _profile(s, "p-b-audit-only", "他店 監査のみ", "タテン カンサ")
    _profile(s, "p-b-remaining-only", "他店 残薬のみ", "タテン ザンヤク")
    _profile(s, "p-no-records", "新規 未記録", "シンキ ミキロク")

    # 凍結時計 2027-01-15T12:00:00+09:00（UTC 2027-01-15T03:00:00Z）に対する境界。
    _event(s, "ev-a-today", "p-a-today", s.store_a, "2027-01-15T00:00:00+09:00")
    _event(s, "ev-a-now-exact", "p-a-now-exact", s.store_a, "2027-01-15T12:00:00+09:00")
    _event(s, "ev-a-yesterday", "p-a-yesterday", s.store_a, "2027-01-14T23:59:59+09:00")
    _event(s, "ev-a-future", "p-a-future", s.store_a, "2027-01-15T12:00:01+09:00")
    _event(
        s,
        "ev-a-scheduled",
        "p-a-scheduled",
        s.store_a,
        "2027-01-15T10:00:00+09:00",
        scheduled=True,
    )
    _event(
        s,
        "ev-b-only",
        "p-b-event-only",
        s.store_b,
        "2027-01-15T09:00:00+09:00",
        entries={"SOAP": "他店専用本文", "残薬確認": "あり"},
    )
    _event(s, "ev-b-audit-base", "p-b-audit-only", s.store_b, "2027-01-14T10:00:00+09:00")
    _event(s, "ev-b-rem-base", "p-b-remaining-only", s.store_b, "2027-01-14T11:00:00+09:00")
    with _database(s) as connection:
        from app.infrastructure.persistence.database import (
            care_lab_results_table,
            care_prescription_audits_table,
            care_remaining_medications_table,
        )

        connection.execute(
            care_events_table.update()
            .where(care_events_table.c.id == "ev-b-only")
            .values(dispensed_medications=[{"brand_name": "他店専用薬"}])
        )
        connection.execute(
            care_lab_results_table.insert().values(
                id="lab-b-only",
                series_id="lab-b-only",
                revision=1,
                supersedes_id=None,
                tenant_id="corp-a",
                patient_id="p-b-lab-only",
                store_id=s.store_b,
                item_name="eGFR",
                item_name_normalized="egfr",
                lab_item_name=None,
                measured_value="55.0",
                unit="mL/min/1.73m2",
                measured_on=date(2027, 1, 15),
                source="検査結果",
                correction_reason=None,
                origin_created_at="2027-01-15T09:00:00+09:00",
                origin_created_at_utc="2027-01-15T00:00:00+00:00",
                recorded_by=s.reader_id,
                recorded_at="2027-01-15T09:00:00+09:00",
                recorded_at_utc="2027-01-15T00:00:00+00:00",
            )
        )
        connection.execute(
            care_prescription_audits_table.insert().values(
                id="audit-b-only",
                tenant_id="corp-a",
                patient_id="p-b-audit-only",
                event_id="ev-b-audit-base",
                store_id=s.store_b,
                audited_at="2027-01-15T09:00:00+09:00",
                audited_at_utc="2027-01-15T00:00:00+00:00",
                interaction_status="no_issue",
                duplication_status="no_issue",
                contraindication_status="no_issue",
                confirmation_summary="他店監査",
                recorded_by=s.reader_id,
                recorded_at="2027-01-15T09:00:00+09:00",
                recorded_at_utc="2027-01-15T00:00:00+00:00",
            )
        )
        connection.execute(
            care_remaining_medications_table.insert().values(
                id="rem-b-only",
                tenant_id="corp-a",
                patient_id="p-b-remaining-only",
                event_id="ev-b-rem-base",
                store_id=s.store_b,
                confirmed=True,
                has_remaining=False,
                remaining_quantity=None,
                reason=None,
                next_confirmation_plan=None,
                recorded_by=s.reader_id,
                recorded_at="2027-01-15T09:00:00+09:00",
                recorded_at_utc="2027-01-15T00:00:00+00:00",
            )
        )

    # 1. today_only=True（既定表示）は store_a の JST 当日実績のみ含み、
    #    凍結時刻ちょうどは含め、前日・未来・予定・新規未記録・他店のみを除外する。
    today_res = _list(s.reader, store_id=s.store_a, today_only=True)
    assert today_res.status_code == 200, today_res.text
    assert {item["patient_id"] for item in today_res.json()["items"]} == {
        "p-a-today",
        "p-a-now-exact",
    }

    # 2. today_only=False は store_a 記録あり＋全店舗記録 0 件のみ含み、
    #    他店舗のみ記録がある患者を除外する。
    all_a_res = _list(s.reader, store_id=s.store_a, today_only=False)
    assert all_a_res.status_code == 200, all_a_res.text
    all_a_ids = {item["patient_id"] for item in all_a_res.json()["items"]}
    assert all_a_ids == {
        "p-a-today",
        "p-a-now-exact",
        "p-a-yesterday",
        "p-a-future",
        "p-a-scheduled",
        "p-no-records",
    }
    for hidden_id in ("p-b-event-only", "p-b-lab-only", "p-b-audit-only", "p-b-remaining-only"):
        assert hidden_id not in all_a_ids

    # 3. 検索条件（患者検索・薬剤名・本文・未確定）でも他店のみの患者は出ない。
    for extra in (
        {"patient_query": "他店"},
        {"drug_query": "他店専用薬"},
        {"history_text_query": "他店専用本文"},
        {"unfinalized_only": True, "patient_query": "他店"},
    ):
        scoped = _list(s.reader, store_id=s.store_a, **extra)
        assert scoped.status_code == 200, scoped.text
        assert scoped.json()["total_count"] == 0

    # 4. ページサイズ超過・権限外・他法人店舗の拒否は store_id 指定時も維持される。
    assert _list(s.reader, store_id=s.store_a, page_size=51).status_code == 422
    assert _list(s.reader, store_id=s.foreign_store).status_code == 403
    # 5. store_id 省略時は store_b 記録のみの患者も引き続き参照できる。
    unscoped_ids = {item["patient_id"] for item in _list(s.reader).json()["items"]}
    assert {"p-b-event-only", "p-b-lab-only", "p-b-audit-only", "p-b-remaining-only"}.issubset(
        unscoped_ids
    )

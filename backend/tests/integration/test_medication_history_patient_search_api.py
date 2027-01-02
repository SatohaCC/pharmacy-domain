"""#781 患者氏名検索および #754 患者選択方式の架空 NSIPS 取込 API 統合テスト。"""

import json
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    create_app_engine,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _grant, _login, _staff
from tests.integration.test_medication_history_daily_events_api import (
    _insert_event,
    _insert_profile,
)
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_FIXED_NOW = datetime(2027, 1, 15, 3, 0, 0, tzinfo=UTC)  # JST 2027-01-15 12:00:00


@dataclass(frozen=True)
class SearchScenario:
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


@pytest.fixture
def search_scenario(
    store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[SearchScenario]:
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

        reader_id, reader_staff_id = _staff(admin, "search-reader")
        writer_only_id, _ = _staff(admin, "search-writer-only")
        store_admin_id, _ = _staff(admin, "search-store-admin")

        qual = admin.post(
            f"/api/tenant/staff/{reader_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "Q-S01",
                "experience_years": "3",
                "valid_from": "2020-01-01",
                "valid_to": None,
            },
        )
        assert qual.status_code == 201, qual.text
        for op in ("medication_history_read", "medication_history_write"):
            assert _grant(admin, reader_id, op, store_a).status_code == 200
        assert _grant(admin, reader_id, "medication_history_read", store_b).status_code == 200
        assert _grant(admin, writer_only_id, "medication_history_write", store_a).status_code == 200
        assert admin.put(f"{_ACCESS}/{store_admin_id}/store-admins/{store_a}").status_code == 200

        _login(reader, "corp-a", "search-reader")
        _login(writer_only, "corp-a", "search-writer-only")
        _login(store_admin, "corp-a", "search-store-admin")

        yield SearchScenario(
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


def _search(
    client: TestClient,
    store_id: str,
    **body: object,
) -> Response:
    return cast(Response, client.post(f"{_API}/stores/{store_id}/patients/search", json=body))


def test_patient_search_normalization_filters_history_and_audit(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-yamada",
        full_name="山田　太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date="1990-01-15",
        sex="male",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-yamada-f",
        full_name="山田 花子",
        full_name_kana="ヤマダ ハナコ",
        birth_date="1992-05-01",
        sex="female",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-yamada-new",
        full_name="山田 新規",
        full_name_kana="ヤマダ シンキ",
        birth_date="2000-01-01",
        sex="unknown",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-yamada-foreign",
        full_name="山田 他法人",
        full_name_kana="ヤマダ タホウジン",
        birth_date="1990-01-15",
        sex="male",
    )
    _insert_event(
        s.db_path,
        event_id="ev-a1",
        tenant_id="corp-a",
        patient_id="p-yamada",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        created_at="2027-01-10T01:00:00+00:00",
    )
    _insert_event(
        s.db_path,
        event_id="ev-b1",
        tenant_id="corp-a",
        patient_id="p-yamada-f",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-14T11:30:00+09:00",
        created_at="2027-01-14T02:30:00+00:00",
    )
    # 未来予定は最終来局日・直近受付に含めない
    _insert_event(
        s.db_path,
        event_id="ev-future",
        tenant_id="corp-a",
        patient_id="p-yamada-new",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-20T10:00:00+09:00",
        created_at="2027-01-15T01:00:00+00:00",
        scheduled_at="2027-01-20T10:00:00+09:00",
        is_scheduled_only=True,
    )

    # 漢字・空白揺れ検索（既定＝閲覧可能全店舗）
    res = _search(s.reader, s.store_a, query="　山 田　")
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    body = res.json()
    assert body["total_count"] == 3
    assert body["has_more"] is False
    # 並び順: 最終来局日降順（未受診末尾）→ カナ昇順
    assert [item["patient_id"] for item in body["items"]] == [
        "p-yamada-f",
        "p-yamada",
        "p-yamada-new",
    ]
    assert body["items"][0]["latest_store_name"] == "支店"
    assert body["items"][0]["patient"] == {
        "full_name": "山田 花子",
        "full_name_kana": "ヤマダ ハナコ",
        "birth_date": "1992-05-01",
        "age": 34,
        "sex": "female",
        "last_visit_date": "2027-01-14",
        "public_ref": "",
    }
    assert body["items"][2]["latest_event_at"] is None
    assert body["items"][2]["latest_store_name"] == ""
    assert body["items"][2]["patient"]["last_visit_date"] is None

    # ひらがな・半角カナ検索＋補助条件（生年月日・性別・特定店舗絞込）
    kana_res = _search(
        s.reader,
        s.store_a,
        query="やまだ ﾀﾛｳ",
        birth_date="1990-01-15",
        sex="male",
        scope_store_id=s.store_a,
    )
    assert kana_res.status_code == 200
    assert [item["patient_id"] for item in kana_res.json()["items"]] == ["p-yamada"]

    # 特定店舗絞込ではその店舗にイベントがある患者のみ返す
    scope_b = _search(s.reader, s.store_a, query="山田", scope_store_id=s.store_b)
    assert scope_b.status_code == 200
    assert [item["patient_id"] for item in scope_b.json()["items"]] == ["p-yamada-f"]

    # 患者選択後に記録元店舗名付きの履歴を参照できる
    history = s.reader.post(
        f"{_API}/stores/{s.store_a}/patient-history",
        json={"patient_id": "p-yamada-f"},
    )
    assert history.status_code == 200
    assert history.json()["events"][0]["store_name"] == "支店"

    # 監査ログに検索語・氏名・内部患者IDの生値を残さない
    engine = create_app_engine(s.db_path)
    try:
        with engine.connect() as conn:
            logs = conn.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "patient_search"
                )
            ).all()
    finally:
        engine.dispose()
    assert len(logs) == 3
    first_log = logs[0]
    assert first_log.operation_type == "search"
    assert first_log.actor_user_id == s.reader_id
    assert first_log.store_id == s.store_a
    assert first_log.patient_id is None
    assert first_log.after_summary == {
        "scope_store_id": None,
        "has_birth_date": False,
        "sex": None,
        "returned_count": 3,
        "total_count": 3,
        "has_more": False,
    }
    assert "山田" not in str(first_log.after_summary)
    assert "p-yamada" not in str(first_log.after_summary)


def test_patient_search_limit_50_and_short_query_rejection(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    for idx in range(51):
        _insert_profile(
            s.db_path,
            tenant_id="corp-a",
            patient_id=f"p-bulk-{idx:02d}",
            full_name=f"大量 患者{idx:02d}",
            full_name_kana=f"タイリョウ カンジャ{idx:02d}",
            birth_date="1980-01-01",
            sex="unknown",
        )

    # 2文字未満は空白除去後も 422 拒否
    for bad in ("", "   ", "大", "　大　"):
        short_res = _search(s.reader, s.store_a, query=bad)
        assert short_res.status_code == 422, (bad, short_res.text)
        assert short_res.json()["code"] == "SEARCH_QUERY_TOO_SHORT"

    # 51 件一致時は先頭 50 件 + has_more=True
    res_51 = _search(s.reader, s.store_a, query="大量")
    assert res_51.status_code == 200
    body_51 = res_51.json()
    assert body_51["total_count"] == 51
    assert body_51["has_more"] is True
    assert len(body_51["items"]) == 50

    # 50 件ちょうど一致時は has_more=False
    for idx in range(50):
        _insert_profile(
            s.db_path,
            tenant_id="corp-a",
            patient_id=f"p-fifty-{idx:02d}",
            full_name=f"五十 試験{idx:02d}",
            full_name_kana=f"ゴジュウ シケン{idx:02d}",
            birth_date="1981-01-01",
            sex="female",
        )
    exact_50 = _search(s.reader, s.store_a, query="五十")
    assert exact_50.status_code == 200
    assert exact_50.json()["total_count"] == 50
    assert exact_50.json()["has_more"] is False
    assert len(exact_50.json()["items"]) == 50


def test_patient_search_authorization_and_closed_store_rules(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-zero-event",
        full_name="登録 直後",
        full_name_kana="トウロク チョクゴ",
        birth_date="1995-03-01",
        sex="female",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-closed-only",
        full_name="閉店 限定",
        full_name_kana="ヘイテン ゲンテイ",
        birth_date="1988-08-08",
        sex="male",
    )
    _insert_event(
        s.db_path,
        event_id="ev-closed-b",
        tenant_id="corp-a",
        patient_id="p-closed-only",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-12T10:00:00+09:00",
        created_at="2027-01-12T01:00:00+00:00",
    )

    # 未認証 401
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _search(anon, s.store_a, query="登録").status_code == 401

    # 記載権限のみ・店舗管理者のみ・他法人店舗 403
    assert _search(s.writer_only, s.store_a, query="登録").status_code == 403
    assert _search(s.store_admin, s.store_a, query="登録").status_code == 403
    assert _search(s.tenant_b, s.store_a, query="登録").status_code == 403
    foreign_scope = _search(s.reader, s.store_a, query="登録", scope_store_id=s.foreign_store)
    assert foreign_scope.status_code == 403

    # イベント 0 件患者は全店舗検索でヒットする
    zero_res = _search(s.reader, s.store_a, query="登録")
    assert zero_res.status_code == 200
    assert [item["patient_id"] for item in zero_res.json()["items"]] == ["p-zero-event"]
    # 特定店舗絞込では 0 件患者は除外
    scoped_zero = _search(s.reader, s.store_a, query="登録", scope_store_id=s.store_a)
    assert scoped_zero.json()["items"] == []

    # store_b を閉店（閲覧オプション無効）にすると除外され scope_store_id=store_b も 403
    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert _search(s.reader, s.store_a, query="閉店").json()["items"] == []
    assert _search(s.reader, s.store_a, query="閉店", scope_store_id=s.store_b).status_code == 403

    # 閉店閲覧オプション有効で検索・参照可能になる
    with TestClient(s.app, headers=_HEADERS) as vendor:
        _login_vendor(vendor)
        opt = vendor.put(f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True})
        assert opt.status_code == 200, opt.text
    reopened_view = _search(s.reader, s.store_a, query="閉店")
    assert reopened_view.status_code == 200
    assert [item["patient_id"] for item in reopened_view.json()["items"]] == ["p-closed-only"]


def test_demo_nsips_import_supports_omitted_patient_id_and_rejects_mismatch(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    structured_body = {
        "file_name": "A_demo-omit-001.json",
        "patient": {
            "insurance_symbol": "1234",
            "insurance_number": "999123",
            "name": "取込 患者",
            "kana": "トリコミ カンジャ",
            "date_of_birth": "1991-02-03",
            "sex": "female",
            "address": "東京都千代田区千代田1-1",
        },
        "prescription": {
            "institution_name": "サンプル内科クリニック",
            "department_name": "内科",
            "prescriber_name": "佐藤 花子",
            "prescription_date": "2026-06-01",
            "dispensing_date": "2026-06-01",
            "rp_groups": [
                {
                    "rp_number": 1,
                    "dosage_form_code": "1",
                    "usage_name": "1日3回 毎食後",
                    "dispensing_quantity": 14,
                    "drugs": [
                        {
                            "drug_code": "620000001",
                            "drug_name": "アムロジピン錠5mg",
                            "dosage": "1錠",
                            "days_supply": 14,
                        }
                    ],
                }
            ],
        },
        "billing": {"points": []},
    }
    first = s.reader.post(f"{_API}/stores/{s.store_a}/nsips-import", json=structured_body)
    assert first.status_code == 201, first.text
    retry = s.reader.post(f"{_API}/stores/{s.store_a}/nsips-import", json=structured_body)
    assert retry.status_code == 201 and retry.json()["already_applied"] is True

    # 旧 demo v1 JSON はスキーマ違反（422）で拒否される
    legacy = s.reader.post(
        f"{_API}/stores/{s.store_a}/nsips-import",
        json={
            "patient_id": "p-nsips",
            "payload": json.dumps(
                {
                    "format": "pharmacy-demo-nsips/v1",
                    "receiptId": "demo-null-001",
                    "receivedAt": "2026-06-01T10:00:00+09:00",
                }
            ),
        },
    )
    assert legacy.status_code == 422


def test_patient_search_filters_latest_event_isolation_and_tiebreaks(
    search_scenario: SearchScenario,
) -> None:
    s = search_scenario
    # (a) 同姓同クエリで birth_date / sex SQL フィルタが独立して効く
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-f-1",
        full_name="絞込 対象",
        full_name_kana="シボリコミ タイショウ",
        birth_date="1990-01-01",
        sex="male",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-f-2",
        full_name="絞込 対象",
        full_name_kana="シボリコミ タイショウ",
        birth_date="1990-01-01",
        sex="female",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-f-3",
        full_name="絞込 対象",
        full_name_kana="シボリコミ タイショウ",
        birth_date="1991-01-01",
        sex="male",
    )
    only_birth = _search(s.reader, s.store_a, query="絞込", birth_date="1990-01-01")
    assert {item["patient_id"] for item in only_birth.json()["items"]} == {"p-f-1", "p-f-2"}
    only_sex = _search(s.reader, s.store_a, query="絞込", sex="female")
    assert [item["patient_id"] for item in only_sex.json()["items"]] == ["p-f-2"]
    both_filters = _search(s.reader, s.store_a, query="絞込", birth_date="1990-01-01", sex="male")
    assert [item["patient_id"] for item in both_filters.json()["items"]] == ["p-f-1"]

    # (d) 同一患者に複数の実績イベントがある場合、最新実績の店舗・日時を返す
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-multi",
        full_name="複数 来局",
        full_name_kana="フクスウ ライキョク",
        birth_date="1985-01-01",
        sex="male",
    )
    for event_id, store_id, occurred in (
        ("ev-m-1", s.store_a, "2027-01-02T10:00:00+09:00"),
        ("ev-m-2", s.store_a, "2027-01-08T10:00:00+09:00"),
        ("ev-m-3", s.store_b, "2027-01-11T10:00:00+09:00"),
    ):
        _insert_event(
            s.db_path,
            event_id=event_id,
            tenant_id="corp-a",
            patient_id="p-multi",
            store_id=store_id,
            created_by=s.reader_id,
            occurred_at=occurred,
            created_at=occurred,
        )
    multi_res = _search(s.reader, s.store_a, query="複数")
    assert multi_res.json()["items"][0]["latest_store_name"] == "支店"
    assert multi_res.json()["items"][0]["patient"]["last_visit_date"] == "2027-01-11"

    # (c) 過去日の未実施予定・未来日の実績イベントは最新来局に含めない
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-sched-iso",
        full_name="境界 検証",
        full_name_kana="キョウカイ ケンショウ",
        birth_date="1986-01-01",
        sex="female",
    )
    _insert_event(
        s.db_path,
        event_id="ev-iso-actual",
        tenant_id="corp-a",
        patient_id="p-sched-iso",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-05T10:00:00+09:00",
        created_at="2027-01-05T01:00:00+00:00",
    )
    _insert_event(
        s.db_path,
        event_id="ev-iso-past-plan",
        tenant_id="corp-a",
        patient_id="p-sched-iso",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-12T10:00:00+09:00",
        created_at="2027-01-10T01:00:00+00:00",
        scheduled_at="2027-01-12T10:00:00+09:00",
        is_scheduled_only=True,
    )
    _insert_event(
        s.db_path,
        event_id="ev-iso-future-actual",
        tenant_id="corp-a",
        patient_id="p-sched-iso",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-20T10:00:00+09:00",
        created_at="2027-01-15T01:00:00+00:00",
        is_scheduled_only=False,
    )
    iso_res = _search(s.reader, s.store_a, query="境界")
    assert iso_res.json()["items"][0]["patient"]["last_visit_date"] == "2027-01-05"

    # (e) 未受診同士のタイブレーク: カナ昇順 → 漢字昇順 → 内部ID昇順
    for pid, name, kana in (
        ("p-t4", "阿部", "イイイ タイ"),
        ("p-t3", "高橋", "アアア タイ"),
        ("p-t2", "佐藤", "アアア タイ"),
        ("p-t1", "佐藤", "アアア タイ"),
    ):
        _insert_profile(
            s.db_path,
            tenant_id="corp-a",
            patient_id=pid,
            full_name=f"{name} 順位",
            full_name_kana=kana,
            birth_date="1995-01-01",
            sex="unknown",
        )
    tie_res = _search(s.reader, s.store_a, query="順位")
    assert [item["patient_id"] for item in tie_res.json()["items"]] == [
        "p-t1",
        "p-t2",
        "p-t3",
        "p-t4",
    ]

    # (b) 営業中店舗（古）＋閉店店舗（新）を持つ患者で、閉店店舗の記録が最新来局へ漏洩しない
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-both-stores",
        full_name="店舗 隔離",
        full_name_kana="テンポ カクリ",
        birth_date="1984-01-01",
        sex="male",
    )
    _insert_event(
        s.db_path,
        event_id="ev-open-old",
        tenant_id="corp-a",
        patient_id="p-both-stores",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        created_at="2027-01-10T01:00:00+00:00",
    )
    _insert_event(
        s.db_path,
        event_id="ev-closed-new",
        tenant_id="corp-a",
        patient_id="p-both-stores",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        created_at="2027-01-14T01:00:00+00:00",
    )
    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    isolated = _search(s.reader, s.store_a, query="隔離")
    assert isolated.status_code == 200
    assert isolated.json()["items"][0]["latest_store_name"] == "本店"
    assert isolated.json()["items"][0]["patient"]["last_visit_date"] == "2027-01-10"

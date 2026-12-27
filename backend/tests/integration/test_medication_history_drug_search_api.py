"""#782 薬品名横断検索 HTTP API 統合テスト。"""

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
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    medication_revision_records_table,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _grant, _login, _staff
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_FIXED_NOW = datetime(2027, 1, 15, 3, 0, 0, tzinfo=UTC)  # JST 2027-01-15 12:00:00


@dataclass(frozen=True)
class DrugSearchScenario:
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


def _canonical_utc(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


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
    birth_date: str | None = "1990-01-15",
    sex: str = "male",
    concomitant_medications: list[dict[str, str]] | None = None,
    updated_at: str | None = None,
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
                    has_ongoing_precaution=False,
                    concomitant_medications=concomitant_medications or [],
                    updated_at=updated_at or _FIXED_NOW.isoformat(),
                )
            )
    finally:
        engine.dispose()


def _insert_event(
    db_path: str,
    *,
    event_id: str,
    tenant_id: str,
    patient_id: str,
    store_id: str,
    created_by: str,
    occurred_at: str,
    event_type_id: str = "prescription",
    event_type_name: str = "処方箋受付",
    dispensed_medications: list[dict[str, str]] | None = None,
    draft_entries: dict[str, str] | None = None,
    confirmed_at: str | None = None,
    scheduled_at: str | None = None,
    is_scheduled_only: bool = False,
) -> None:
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
                    created_at=occurred_at,
                    created_by=created_by,
                    checklist=[],
                    nsips_change_policy="reopen",
                    version=3 if confirmed_at else (2 if draft_entries else 1),
                    draft_entries=draft_entries,
                    author_id=created_by if draft_entries is not None else None,
                    confirmed_by=created_by if confirmed_at is not None else None,
                    confirmed_at=confirmed_at,
                    reopen_pending=False,
                    scheduled_at=scheduled_at,
                    is_scheduled_only=is_scheduled_only,
                    dispensed_medications=dispensed_medications or [],
                    reference_at_utc=_canonical_utc(scheduled_at or occurred_at),
                    created_at_utc=_canonical_utc(occurred_at),
                )
            )
    finally:
        engine.dispose()


@pytest.fixture
def drug_scenario(
    store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[DrugSearchScenario]:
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

        reader_id, reader_staff_id = _staff(admin, "drug-reader")
        writer_only_id, _ = _staff(admin, "drug-writer-only")
        store_admin_id, _ = _staff(admin, "drug-store-admin")

        qual = admin.post(
            f"/api/tenant/staff/{reader_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "Q-D01",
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

        _login(reader, "corp-a", "drug-reader")
        _login(writer_only, "corp-a", "drug-writer-only")
        _login(store_admin, "corp-a", "drug-store-admin")

        yield DrugSearchScenario(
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


def _search_drug(client: TestClient, store_id: str, **body: object) -> Response:
    return cast(Response, client.post(f"{_API}/stores/{store_id}/search/by-drug", json=body))


def test_drug_search_matches_three_categories_excludes_superseded_and_audits(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-disp",
        full_name="処方 太郎",
        full_name_kana="ショホウ タロウ",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-prof",
        full_name="頭書 花子",
        full_name_kana="トウショ ハナコ",
        sex="female",
        concomitant_medications=[
            {
                "brand_name": "ロキソニンS",
                "generic_name": "ロキソプロフェン",
                "ingredient_name": "ロキソプロフェンナトリウム",
            }
        ],
        updated_at="2024-01-10T01:00:00+00:00",  # 期間外更新日でも頭書き併用薬は常時ヒット
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-note",
        full_name="記載 次郎",
        full_name_kana="キサイ ジロウ",
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-foreign",
        full_name="他法 三郎",
        full_name_kana="タホウ サブロウ",
        concomitant_medications=[{"brand_name": "ロキソニン錠60mg"}],
    )

    _insert_event(
        s.db_path,
        event_id="ev-disp-1",
        tenant_id="corp-a",
        patient_id="p-disp",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        dispensed_medications=[
            {
                "brand_name": "ロキソニン錠60mg",
                "generic_name": "ロキソプロフェンNa錠",
                "ingredient_name": "ロキソプロフェンナトリウム水和物",
            }
        ],
    )
    # 薬歴内併用薬（下書き＋確定済み訂正で旧薬品名を除外・新薬品名のみヒット）
    _insert_event(
        s.db_path,
        event_id="ev-note-draft",
        tenant_id="corp-a",
        patient_id="p-note",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-12T10:00:00+09:00",
        draft_entries={"OTC": "市販のロキソニンパップを使用"},
    )
    _insert_event(
        s.db_path,
        event_id="ev-note-corr",
        tenant_id="corp-a",
        patient_id="p-note",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-08T10:00:00+09:00",
        draft_entries={"併用薬": "旧鎮痛薬アルファ"},
        confirmed_at="2027-01-08T11:00:00+09:00",
    )
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                medication_revision_records_table.insert().values(
                    id="rev-corr-1",
                    tenant_id="corp-a",
                    event_id="ev-note-corr",
                    patient_id="p-note",
                    store_id=s.store_a,
                    author_id=s.reader_id,
                    kind="correction",
                    reason="記載修正",
                    before_entries={"併用薬": "旧鎮痛薬アルファ"},
                    entries={"併用薬": "新鎮痛薬ベータ"},
                    recorded_at="2027-01-09T10:00:00+09:00",
                    base_event_version=3,
                    confirmed_by=s.reader_id,
                    confirmed_at="2027-01-09T10:00:00+09:00",
                )
            )
    finally:
        engine.dispose()

    res = _search_drug(s.reader, s.store_a, query="ろきそにん")
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    body = res.json()
    assert body["start_date"] == "2026-01-15"
    assert body["end_date"] == "2027-01-15"
    assert body["total_count"] == 3
    categories = {(item["patient_id"], item["match_category"]) for item in body["items"]}
    assert categories == {
        ("p-disp", "dispensed"),
        ("p-note", "note_concomitant_otc"),
        ("p-prof", "profile_concomitant"),
    }
    by_pid = {item["patient_id"]: item for item in body["items"]}
    assert by_pid["p-disp"]["store_name"] == "支店"
    assert by_pid["p-disp"]["matched_medication_name"] == "ロキソニン錠60mg"
    assert by_pid["p-prof"]["recorded_date"] == "2024-01-10"

    # 一般名・成分名一致
    assert len(_search_drug(s.reader, s.store_a, query="ロキソプロフェン").json()["items"]) == 2
    assert len(_search_drug(s.reader, s.store_a, query="ナトリウム水和物").json()["items"]) == 1

    # 訂正前のみに含まれる旧薬品名は非ヒット、訂正後のみヒット
    assert _search_drug(s.reader, s.store_a, query="旧鎮痛薬").json()["items"] == []
    corr_hit = _search_drug(s.reader, s.store_a, query="新鎮痛薬").json()["items"]
    assert [item["event_id"] for item in corr_hit] == ["ev-note-corr"]

    # 監査ログ（検索語・薬品名・患者情報を残さない）
    engine = create_app_engine(s.db_path)
    try:
        with engine.connect() as conn:
            logs = conn.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "drug_search"
                )
            ).all()
    finally:
        engine.dispose()
    assert len(logs) == 5
    first_log = logs[0]
    assert first_log.operation_type == "search"
    assert first_log.actor_user_id == s.reader_id
    assert first_log.store_id == s.store_a
    assert first_log.patient_id is None
    assert first_log.outcome == "success"
    assert first_log.resource_id == f"{s.store_a}:all"
    assert first_log.after_summary == {
        "scope_store_id": None,
        "start_date": "2026-01-15",
        "end_date": "2027-01-15",
        "page": 1,
        "page_size": 50,
        "returned_count": 3,
        "total_count": 3,
    }
    assert "ろきそにん" not in str(first_log.after_summary)
    assert "ロキソニン" not in str(first_log.after_summary)
    assert "p-disp" not in str(first_log.after_summary)


def test_drug_search_period_boundaries_pagination_and_authorization(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-period",
        full_name="期間 検証",
        full_name_kana="キカン ケンショウ",
    )
    # 既定直近1年（2026-01-15〜2027-01-15 JST）境界
    _insert_event(
        s.db_path,
        event_id="ev-before-year",
        tenant_id="corp-a",
        patient_id="p-period",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2026-01-14T23:59:59+09:00",
        dispensed_medications=[{"brand_name": "境界薬テスト"}],
    )
    _insert_event(
        s.db_path,
        event_id="ev-on-start",
        tenant_id="corp-a",
        patient_id="p-period",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2026-01-15T00:00:00+09:00",
        dispensed_medications=[{"brand_name": "境界薬テスト"}],
    )
    _insert_event(
        s.db_path,
        event_id="ev-closed-b",
        tenant_id="corp-a",
        patient_id="p-period",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        dispensed_medications=[{"brand_name": "閉店限定薬"}],
    )

    # 既定1年では ev-on-start のみ
    default_res = _search_drug(s.reader, s.store_a, query="境界薬")
    assert [item["event_id"] for item in default_res.json()["items"]] == ["ev-on-start"]
    # 開始日＝終了日（1日分許可）
    same_day = _search_drug(
        s.reader,
        s.store_a,
        query="境界薬",
        start_date="2026-01-14",
        end_date="2026-01-14",
    )
    assert [item["event_id"] for item in same_day.json()["items"]] == ["ev-before-year"]
    # 開始日＞終了日は 422
    bad_range = _search_drug(
        s.reader,
        s.store_a,
        query="境界薬",
        start_date="2027-01-10",
        end_date="2027-01-09",
    )
    assert bad_range.status_code == 422
    assert bad_range.json()["code"] == "INVALID_DATE_RANGE"
    assert (
        _search_drug(s.reader, s.store_a, query="境界薬", end_date="9999-12-31").status_code == 422
    )
    assert (
        _search_drug(s.reader, s.store_a, query="境界薬", end_date="0001-01-01").status_code == 422
    )
    # 2文字未満は 422
    short = _search_drug(s.reader, s.store_a, query="薬")
    assert short.status_code == 422
    assert short.json()["code"] == "SEARCH_QUERY_TOO_SHORT"

    # 認可境界
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _search_drug(anon, s.store_a, query="境界薬").status_code == 401
    assert _search_drug(s.writer_only, s.store_a, query="境界薬").status_code == 403
    assert _search_drug(s.store_admin, s.store_a, query="境界薬").status_code == 403
    assert _search_drug(s.tenant_b, s.store_a, query="境界薬").status_code == 403
    foreign_scope = _search_drug(
        s.reader, s.store_a, query="境界薬", scope_store_id=s.foreign_store
    )
    assert foreign_scope.status_code == 403

    # 閉店閲覧無効店舗の除外 → 有効化で参照可
    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert _search_drug(s.reader, s.store_a, query="閉店限定").json()["items"] == []
    closed_scope = _search_drug(s.reader, s.store_a, query="閉店限定", scope_store_id=s.store_b)
    assert closed_scope.status_code == 403
    with TestClient(s.app, headers=_HEADERS) as vendor:
        _login_vendor(vendor)
        opt_res = vendor.put(f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True})
        assert opt_res.status_code == 200
    reopened = _search_drug(s.reader, s.store_a, query="閉店限定").json()["items"]
    assert [item["event_id"] for item in reopened] == ["ev-closed-b"]

    # 51 件ページング（1ページ上限50件）
    for idx in range(51):
        _insert_event(
            s.db_path,
            event_id=f"ev-bulk-{idx:02d}",
            tenant_id="corp-a",
            patient_id="p-period",
            store_id=s.store_a,
            created_by=s.reader_id,
            occurred_at=f"2026-11-{(idx % 28) + 1:02d}T10:00:00+09:00",
            dispensed_medications=[{"brand_name": "ページング検証薬"}],
        )
    p1 = _search_drug(s.reader, s.store_a, query="ページング検証薬", page=1, page_size=50).json()
    p2 = _search_drug(s.reader, s.store_a, query="ページング検証薬", page=2, page_size=50).json()
    assert p1["total_count"] == 51 and len(p1["items"]) == 50 and p1["has_next"] is True
    assert p2["total_count"] == 51 and len(p2["items"]) == 1 and p2["has_next"] is False
    # ページング入力境界の 422 拒否
    assert _search_drug(s.reader, s.store_a, query="ページング検証薬", page=0).status_code == 422
    assert (
        _search_drug(s.reader, s.store_a, query="ページング検証薬", page_size=0).status_code == 422
    )
    assert (
        _search_drug(s.reader, s.store_a, query="ページング検証薬", page_size=51).status_code == 422
    )


def test_drug_search_scope_revisions_and_closed_profile_isolation(
    drug_scenario: DrugSearchScenario,
) -> None:
    s = drug_scenario
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-scope-a",
        full_name="本店 患者",
        full_name_kana="ホンテン カンジャ",
        concomitant_medications=[{"brand_name": "範囲検証薬X"}],
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-scope-b",
        full_name="支店 患者",
        full_name_kana="シテン カンジャ",
        concomitant_medications=[{"brand_name": "範囲検証薬X"}],
    )
    _insert_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-closed-prof",
        full_name="閉店併用 患者",
        full_name_kana="ヘイテンヘイヨウ カンジャ",
        concomitant_medications=[{"brand_name": "隔離併用薬Z"}],
    )
    _insert_event(
        s.db_path,
        event_id="ev-scope-a",
        tenant_id="corp-a",
        patient_id="p-scope-a",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        dispensed_medications=[{"brand_name": "範囲検証薬X"}],
    )
    _insert_event(
        s.db_path,
        event_id="ev-scope-b",
        tenant_id="corp-a",
        patient_id="p-scope-b",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-11T10:00:00+09:00",
        dispensed_medications=[{"brand_name": "範囲検証薬X"}],
    )
    _insert_event(
        s.db_path,
        event_id="ev-closed-only",
        tenant_id="corp-a",
        patient_id="p-closed-prof",
        store_id=s.store_b,
        created_by=s.reader_id,
        occurred_at="2027-01-12T10:00:00+09:00",
    )
    # 未実施予定イベント（is_scheduled_only=True）は dispensed_medications を持っていても除外
    _insert_event(
        s.db_path,
        event_id="ev-scheduled-only",
        tenant_id="corp-a",
        patient_id="p-scope-a",
        store_id=s.store_a,
        created_by=s.reader_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-13T10:00:00+09:00",
        scheduled_at="2027-01-13T10:00:00+09:00",
        is_scheduled_only=True,
        dispensed_medications=[{"brand_name": "予定除外検証薬Y"}],
    )
    # 確定済み追記と未確定訂正の扱い検証
    _insert_event(
        s.db_path,
        event_id="ev-rev-mix",
        tenant_id="corp-a",
        patient_id="p-scope-a",
        store_id=s.store_a,
        created_by=s.reader_id,
        occurred_at="2027-01-09T10:00:00+09:00",
        draft_entries={"併用薬": "当初併用薬A"},
        confirmed_at="2027-01-09T11:00:00+09:00",
    )
    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                medication_revision_records_table.insert(),
                [
                    {
                        "id": "rev-add-confirmed",
                        "tenant_id": "corp-a",
                        "event_id": "ev-rev-mix",
                        "patient_id": "p-scope-a",
                        "store_id": s.store_a,
                        "author_id": s.reader_id,
                        "kind": "addendum",
                        "reason": "確認後追記",
                        "before_entries": {"併用薬": "当初併用薬A"},
                        "entries": {"OTC": "確定追記OTC"},
                        "recorded_at": "2027-01-09T12:00:00+09:00",
                        "base_event_version": 3,
                        "confirmed_by": s.reader_id,
                        "confirmed_at": "2027-01-09T12:00:00+09:00",
                    },
                    {
                        "id": "rev-corr-unconfirmed",
                        "tenant_id": "corp-a",
                        "event_id": "ev-rev-mix",
                        "patient_id": "p-scope-a",
                        "store_id": s.store_a,
                        "author_id": s.reader_id,
                        "kind": "correction",
                        "reason": "未確定訂正",
                        "before_entries": {"併用薬": "当初併用薬A"},
                        "entries": {"併用薬": "未確定訂正薬Q"},
                        "recorded_at": "2027-01-09T13:00:00+09:00",
                        "base_event_version": 3,
                        "confirmed_by": None,
                        "confirmed_at": None,
                    },
                ],
            )
    finally:
        engine.dispose()

    # scope_store_id 指定で他店舗イベントと対象外患者の頭書き併用薬を除外
    only_a = _search_drug(s.reader, s.store_a, query="範囲検証薬X", scope_store_id=s.store_a).json()
    assert {(item["patient_id"], item["match_category"]) for item in only_a["items"]} == {
        ("p-scope-a", "dispensed"),
        ("p-scope-a", "profile_concomitant"),
    }
    only_b = _search_drug(s.reader, s.store_a, query="範囲検証薬X", scope_store_id=s.store_b).json()
    assert {(item["patient_id"], item["match_category"]) for item in only_b["items"]} == {
        ("p-scope-b", "dispensed"),
        ("p-scope-b", "profile_concomitant"),
    }

    # 確定済み追記はヒットし、未確定訂正は未適用（旧値ヒット・未確定新値非ヒット）
    add_hit = _search_drug(s.reader, s.store_a, query="確定追記OTC").json()["items"]
    assert [item["event_id"] for item in add_hit] == ["ev-rev-mix"]
    unconf_hit = _search_drug(s.reader, s.store_a, query="未確定訂正薬Q").json()["items"]
    assert unconf_hit == []
    orig_hit = _search_drug(s.reader, s.store_a, query="当初併用薬A").json()["items"]
    assert [item["event_id"] for item in orig_hit] == ["ev-rev-mix"]

    # 未実施予定イベントは検索対象外
    assert _search_drug(s.reader, s.store_a, query="予定除外検証薬Y").json()["items"] == []

    # 閉店閲覧無効店舗にのみイベントがある患者の profile_concomitant は漏洩しない
    s.app.state.store_commands.change_business_status(
        s.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15))
    )
    assert _search_drug(s.reader, s.store_a, query="隔離併用薬Z").json()["items"] == []
    with TestClient(s.app, headers=_HEADERS) as vendor:
        _login_vendor(vendor)
        opt = vendor.put(f"/api/stores/{s.store_b}/closed-view-option", json={"enabled": True})
        assert opt.status_code == 200
    reopened_prof = _search_drug(s.reader, s.store_a, query="隔離併用薬Z").json()["items"]
    assert [(item["patient_id"], item["match_category"]) for item in reopened_prof] == [
        ("p-closed-prof", "profile_concomitant")
    ]
    # 閲覧専用（閉店閲覧有効）店舗を直接指定しても参照 200 可・更新 403 不可
    ro_search = _search_drug(s.reader, s.store_b, query="隔離併用薬Z")
    assert ro_search.status_code == 200
    assert [item["patient_id"] for item in ro_search.json()["items"]] == ["p-closed-prof"]
    ro_create = s.reader.post(
        f"{_API}/stores/{s.store_b}/events",
        json={
            "patient_id": "p-closed-prof",
            "event_type_id": "prescription",
            "occurred_at": "2027-01-15T10:00:00+09:00",
        },
    )
    assert ro_create.status_code == 403

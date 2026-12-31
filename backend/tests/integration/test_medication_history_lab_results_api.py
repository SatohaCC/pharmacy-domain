"""#829 患者詳細フッター「検査値（LabResult）」API の HTTP 統合テスト。"""

import threading
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import delete, select, update

from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_lab_results_table,
    care_patient_external_ids_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _grant, _login, _staff
from tests.integration.test_medication_history_patient_detail_api import (
    _API,
    PatientDetailScenario,
    _canonical_utc,
    _database,
    _insert_detail_event,
    _insert_detail_profile,
    _register_store,
)
from tests.integration.test_medication_history_patient_detail_api import (
    detail_scenario as detail_scenario,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db


@pytest.fixture(autouse=True)
def _lab_result_clock_advances_per_call(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """登録ごとに操作時計を進め、同一検査日の登録順を決定的にする。"""
    # detail_scenario は操作時計を固定値に凍結するため、全登録の
    # origin_created_at が同一になり、同日順がランダムな series_id で決まる。
    # そのため detail_scenario 利用時のみ時計を差し替え、呼び出しごとに1µs進める。
    if "detail_scenario" not in request.fixturenames:
        yield
        return
    request.getfixturevalue("detail_scenario")
    original_now = SystemClock.now
    lock = threading.Lock()
    next_now: dict[str, datetime | None] = {"value": None}

    def advancing_now(clock: SystemClock) -> datetime:
        with lock:
            base = next_now["value"]
            if base is None:
                base = original_now(clock)
            advanced = base + timedelta(microseconds=1)
            next_now["value"] = advanced
            return advanced

    monkeypatch.setattr(SystemClock, "now", advancing_now)
    yield


def _list_lab_results(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    *,
    page: int | None = None,
    page_size: int | None = None,
) -> Response:
    params: dict[str, int] = {}
    if page is not None:
        params["page"] = page
    if page_size is not None:
        params["page_size"] = page_size
    return cast(
        Response,
        client.get(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/lab-results",
            params=params,
        ),
    )


def _register_lab_result(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    payload: Mapping[str, object],
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/lab-results",
            json=dict(payload),
        ),
    )


def _correct_lab_result(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    series_id: str,
    payload: Mapping[str, object],
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/lab-results/{series_id}/corrections",
            json=dict(payload),
        ),
    )


def _insert_lab_row(
    db_path: str,
    *,
    row_id: str,
    series_id: str,
    revision: int = 1,
    supersedes_id: str | None = None,
    tenant_id: str = "corp-a",
    patient_id: str,
    store_id: str,
    item_name: str,
    item_name_normalized: str | None = None,
    lab_item_name: str | None = None,
    measured_value: str,
    unit: str,
    measured_on: date,
    source: str = "検査結果用紙",
    correction_reason: str | None = None,
    origin_created_at: str = "2027-01-15T01:00:00+00:00",
    recorded_by: str,
    recorded_at: str | None = None,
) -> None:
    """検査値検証用の追記行を DB へ直接投入する。"""
    resolved_recorded = recorded_at or origin_created_at
    with _database(db_path) as connection:
        connection.execute(
            care_lab_results_table.insert().values(
                id=row_id,
                series_id=series_id,
                revision=revision,
                supersedes_id=supersedes_id,
                tenant_id=tenant_id,
                patient_id=patient_id,
                store_id=store_id,
                item_name=item_name,
                item_name_normalized=(
                    item_name_normalized
                    if item_name_normalized is not None
                    else item_name.strip().lower()
                ),
                lab_item_name=lab_item_name,
                measured_value=measured_value,
                unit=unit,
                measured_on=measured_on,
                source=source,
                correction_reason=correction_reason,
                origin_created_at=origin_created_at,
                origin_created_at_utc=_canonical_utc(origin_created_at),
                recorded_by=recorded_by,
                recorded_at=resolved_recorded,
                recorded_at_utc=_canonical_utc(resolved_recorded),
            )
        )


def test_lab_results_register_initial_master_and_generic_items_and_stable_ordering(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-02 / INV-E1 / INV-D1: 初期項目・マスタ任意紐付け・汎用入力と並び順を検証する。"""
    s = detail_scenario
    patient_id = "p-lab-01"
    patient_ref = "pat_829000000001"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="検査 太郎",
        full_name_kana="ケンサ タロウ",
    )

    # 店舗マスタへ AST のみ登録し、任意紐付けの検証対象を用意する。
    assert (
        s.admin.put(
            f"/api/tenant/access/accounts/{s.pharmacist_id}/store-admins/{s.store_a}"
        ).status_code
        == 200
    )
    assert _grant(s.admin, s.pharmacist_id, "store_settings_manage", s.store_a).status_code == 200
    store_settings_url = f"{_API}/settings/stores/{s.store_a}/store-settings"
    cur = s.pharmacist.get(store_settings_url)
    assert cur.status_code == 200, cur.text
    saved_master = s.pharmacist.put(
        store_settings_url,
        json={
            "version": cur.json()["local"]["version"],
            "checklists": cur.json()["local"]["checklists"],
            "nsips_change_policy": cur.json()["local"]["nsips_change_policy"],
            "masters": {
                "lab_items": [{"name": "AST", "unit": "U/L", "low": "10", "high": "40"}],
                "questionnaire_items": [],
                "current_entry_fields": [],
            },
        },
    )
    assert saved_master.status_code == 200, saved_master.text

    # 1. 初期項目 eGFR・Cr・HbA1c（LabItem 紐付けなし）を登録する。
    r_egfr = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "58.2",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert r_egfr.status_code == 201, r_egfr.text
    assert r_egfr.json()["item_name"] == "eGFR"
    assert r_egfr.json()["lab_item_name"] is None
    assert r_egfr.json()["measured_value"] == "58.2"
    assert r_egfr.json()["unit"] == "mL/min/1.73m2"
    assert r_egfr.json()["measured_on"] == "2027-01-15"
    assert r_egfr.json()["source"] == "検査結果用紙"
    assert r_egfr.json()["revision"] == 1

    r_cr = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "Cr",
            "measured_value": "0.92",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert r_cr.status_code == 201, r_cr.text

    r_hba1c = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "HbA1c",
            "measured_value": "6.8",
            "unit": "%",
            "measured_on": "2027-01-10",
            "source": "お薬手帳",
        },
    )
    assert r_hba1c.status_code == 201, r_hba1c.text

    # 2. 店舗マスタ LabItem へ任意紐付けした AST を登録する。
    r_ast = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "AST",
            "lab_item_name": "AST",
            "measured_value": "24",
            "unit": "U/L",
            "measured_on": "2027-01-14",
            "source": "医療機関連携",
        },
    )
    assert r_ast.status_code == 201, r_ast.text
    assert r_ast.json()["lab_item_name"] == "AST"

    # 3. 汎用名称の自由入力（LabItem 紐付けなし）を登録する。
    r_generic = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "フェリチン",
            "measured_value": "85.5",
            "unit": "ng/mL",
            "measured_on": "2027-01-15",
            "source": "他院紹介状",
        },
    )
    assert r_generic.status_code == 201, r_generic.text
    assert r_generic.json()["lab_item_name"] is None

    # 4. 未登録の lab_item_name 指定は 422 で拒否する。
    r_unknown_master = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "ALT",
            "lab_item_name": "未登録マスタ項目",
            "measured_value": "21",
            "unit": "U/L",
            "measured_on": "2027-01-14",
            "source": "検査結果用紙",
        },
    )
    assert r_unknown_master.status_code == 422, r_unknown_master.text

    # 5. 同日・同一 created_at のタイブレーク（id 昇順）を検証するため2件を同日同時刻で投入する。
    _insert_lab_row(
        s.db_path,
        row_id="lab-tie-b",
        series_id="lab-tie-b",
        patient_id=patient_id,
        store_id=s.store_a,
        item_name="K",
        measured_value="4.2",
        unit="mEq/L",
        measured_on=date(2027, 1, 12),
        source="検査結果用紙",
        origin_created_at="2027-01-12T01:00:00+00:00",
        recorded_by=s.pharmacist_id,
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-tie-a",
        series_id="lab-tie-a",
        patient_id=patient_id,
        store_id=s.store_a,
        item_name="Na",
        measured_value="140",
        unit="mEq/L",
        measured_on=date(2027, 1, 12),
        source="検査結果用紙",
        origin_created_at="2027-01-12T01:00:00+00:00",
        recorded_by=s.pharmacist_id,
    )

    # 一覧取得: 新しい検査日順、同日は初回登録日時昇順＋ID昇順で安定して並ぶ。
    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["patient_ref"] == patient_ref
    assert body["total_count"] == 7
    assert body["has_next"] is False
    ordered_pairs = [(item["measured_on"], item["item_name"]) for item in body["items"]]
    same_day_15_ids = [
        (item["created_at"], item["series_id"])
        for item in body["items"]
        if item["measured_on"] == "2027-01-15"
    ]
    assert same_day_15_ids == sorted(same_day_15_ids)
    assert [d for d, _ in ordered_pairs] == [
        "2027-01-15",
        "2027-01-15",
        "2027-01-15",
        "2027-01-14",
        "2027-01-12",
        "2027-01-12",
        "2027-01-10",
    ]
    assert ordered_pairs[3] == ("2027-01-14", "AST")
    assert ordered_pairs[4:6] == [("2027-01-12", "Na"), ("2027-01-12", "K")]
    assert ordered_pairs[6] == ("2027-01-10", "HbA1c")

    # INV-E1: 出典（evidence）が DB に永続化されていることを確認する。
    with _database(s.db_path) as connection:
        stored_sources = set(
            connection.execute(
                select(care_lab_results_table.c.source).where(
                    care_lab_results_table.c.patient_id == patient_id
                )
            )
            .scalars()
            .all()
        )
    assert {"検査結果用紙", "お薬手帳", "医療機関連携", "他院紹介状"} <= stored_sources


def test_lab_results_future_date_and_invalid_values_rejected_with_422(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E2 / INV-E3 / INV-D1 / INV-X1: 未来日・不正測定値・余剰項目を422拒否する。"""
    s = detail_scenario
    patient_id = "p-lab-02"
    patient_ref = "pat_829000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="境界 検証",
        full_name_kana="キョウカイ ケンショウ",
    )

    # 当日（JST 2027-01-15）は登録を受理する。
    today_res = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "60.0",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert today_res.status_code == 201, today_res.text
    series_id = today_res.json()["series_id"]

    # 翌日（未来検査日 2027-01-16）は登録自体を 422 拒否し、永続化されない。
    future_res = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "Cr",
            "measured_value": "0.88",
            "unit": "mg/dL",
            "measured_on": "2027-01-16",
            "source": "検査結果用紙",
        },
    )
    assert future_res.status_code == 422, future_res.text

    # 訂正での未来検査日指定も 422 拒否する。
    future_correct = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_id,
        {
            "expected_revision": 1,
            "item_name": "eGFR",
            "measured_value": "62.0",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-16",
            "source": "検査結果用紙",
            "reason": "未来日への誤訂正",
        },
    )
    assert future_correct.status_code == 422, future_correct.text

    # 不正な検査値・空項目・余剰フィールドをすべて 422 拒否する。
    invalid_payloads: list[dict[str, object]] = [
        {
            "item_name": "Cr",
            "measured_value": "-1.5",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
        {
            "item_name": "Cr",
            "measured_value": "not-a-number",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
        {
            "item_name": "Cr",
            "measured_value": "0.9",
            "unit": "",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
        {
            "item_name": "Cr",
            "measured_value": "0.9",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "",
        },
        {
            "item_name": "   ",
            "measured_value": "0.9",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
        {
            "item_name": "Cr",
            "measured_value": "0.9",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "patient_id": patient_id,
        },
    ]
    for payload in invalid_payloads:
        res = _register_lab_result(s.pharmacist, s.store_a, patient_ref, payload)
        assert res.status_code == 422, (payload, res.text)

    # DB には当日登録した 1 件のみが残り、未来・不正レコードは一切含まれない。
    with _database(s.db_path) as connection:
        count = len(
            connection.execute(
                select(care_lab_results_table.c.id).where(
                    care_lab_results_table.c.patient_id == patient_id
                )
            ).all()
        )
    assert count == 1


def test_lab_results_jst_day_boundary_rejects_future_date_in_jst(
    store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-D1 / INV-E3: JST 日付境界（23:59:59 vs 翌日 00:00:00）で未来日判定が厳密に切り替わる。"""
    clock = {"value": datetime(2027, 1, 15, 14, 59, 59, tzinfo=UTC)}  # JST 2027-01-15 23:59:59
    monkeypatch.setattr(SystemClock, "now", lambda _self: clock["value"])
    db_path = str(store_access_db)
    app = create_app(Settings(database_path=db_path))
    with (
        TestClient(app, headers=_HEADERS) as admin,
        TestClient(app, headers=_HEADERS) as pharmacist,
    ):
        _login(admin, "corp-a")
        store_a = _register_store(app, "境界検証店", "corp-a")
        pharm_id, _ = _staff(admin, "jst-boundary-pharm")
        for op in ("medication_history_read", "medication_history_write"):
            assert _grant(admin, pharm_id, op, store_a).status_code == 200
        _login(pharmacist, "corp-a", "jst-boundary-pharm")

        patient_ref = "pat_829000000099"
        _insert_detail_profile(
            db_path,
            tenant_id="corp-a",
            patient_id="p-jst-boundary",
            public_ref=patient_ref,
            full_name="境界 太郎",
            full_name_kana="キョウカイ タロウ",
        )
        payload = {
            "item_name": "eGFR",
            "measured_value": "55.0",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-16",
            "source": "検査結果用紙",
        }
        # JST 2027-01-15 23:59:59 時点では 2027-01-16 は未来日のため 422 拒否。
        before_midnight = _register_lab_result(pharmacist, store_a, patient_ref, payload)
        assert before_midnight.status_code == 422, before_midnight.text

        # 1秒進めた JST 2027-01-16 00:00:00 時点では当日となり 201 受理。
        clock["value"] = datetime(2027, 1, 15, 15, 0, 0, tzinfo=UTC)
        after_midnight = _register_lab_result(pharmacist, store_a, patient_ref, payload)
        assert after_midnight.status_code == 201, after_midnight.text


def test_lab_results_append_only_correction_shows_only_effective_value_and_blocks_physical_update(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E1 / INV-T1: 追記型訂正で有効値のみ表示し物理上書きと他店舗訂正を拒否する。"""
    s = detail_scenario
    patient_id = "p-lab-03"
    patient_ref = "pat_829000000003"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="訂正 花子",
        full_name_kana="テイセイ ハナコ",
    )

    first = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "58.2",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert first.status_code == 201, first.text
    first_body = first.json()

    second_same_day = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "Cr",
            "measured_value": "0.95",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert second_same_day.status_code == 201, second_same_day.text

    # 記録元店舗（store_a）から追記型訂正を実行する。
    corrected = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        first_body["series_id"],
        {
            "expected_revision": 1,
            "item_name": "eGFR",
            "measured_value": "61.4",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "医療機関連携",
            "reason": "転記誤りの訂正",
        },
    )
    assert corrected.status_code == 201, corrected.text
    corrected_body = corrected.json()
    assert corrected_body["series_id"] == first_body["series_id"]
    assert corrected_body["id"] != first_body["id"]
    assert corrected_body["revision"] == 2
    assert corrected_body["measured_value"] == "61.4"
    assert corrected_body["source"] == "医療機関連携"
    assert corrected_body["correction_reason"] == "転記誤りの訂正"

    # 一覧には訂正後の有効値のみが返り、同日順は初回登録順を維持する。
    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert listed.json()["total_count"] == 2
    assert [(item["item_name"], item["measured_value"], item["revision"]) for item in items] == [
        ("eGFR", "61.4", 2),
        ("Cr", "0.95", 1),
    ]

    # DB には訂正前（revision=1）と訂正後（revision=2）の双方が追記行として残る。
    with _database(s.db_path) as connection:
        rows = (
            connection.execute(
                select(care_lab_results_table)
                .where(care_lab_results_table.c.series_id == first_body["series_id"])
                .order_by(care_lab_results_table.c.revision)
            )
            .mappings()
            .all()
        )
    assert len(rows) == 2
    assert rows[0]["revision"] == 1
    assert rows[0]["measured_value"] == "58.2"
    assert rows[1]["revision"] == 2
    assert rows[1]["supersedes_id"] == rows[0]["id"]
    assert rows[1]["measured_value"] == "61.4"

    # 物理上書き（UPDATE）と削除（DELETE）はランタイムガードで拒否される。
    engine = create_app_engine(s.db_path)
    try:
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                update(care_lab_results_table)
                .where(care_lab_results_table.c.id == rows[0]["id"])
                .values(measured_value="99.9")
            )
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                delete(care_lab_results_table).where(care_lab_results_table.c.id == rows[0]["id"])
            )
    finally:
        engine.dispose()

    # 別店舗（store_b に書込権限があっても）からの訂正は 403 で拒否される。
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )
    other_store_correct = _correct_lab_result(
        s.pharmacist,
        s.store_b,
        patient_ref,
        first_body["series_id"],
        {
            "expected_revision": 2,
            "item_name": "eGFR",
            "measured_value": "63.0",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "医療機関連携",
            "reason": "他店舗からの訂正試み",
        },
    )
    assert other_store_correct.status_code == 403, other_store_correct.text


def test_lab_results_concurrent_duplicate_registration_and_correction_conflict_409(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-S1 / INV-X1: 同一項目・同検査日の並行登録および同版並行訂正が 409 で整合する。"""
    s = detail_scenario
    patient_id = "p-lab-04"
    patient_ref = "pat_829000000004"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="並行 検証",
        full_name_kana="ヘイコウ ケンショウ",
    )

    payload_a = {
        "item_name": "eGFR",
        "measured_value": "58.2",
        "unit": "mL/min/1.73m2",
        "measured_on": "2027-01-15",
        "source": "検査結果用紙",
    }
    payload_b = {
        "item_name": " ｅｇｆｒ ",
        "measured_value": "59.0",
        "unit": "mL/min/1.73m2",
        "measured_on": "2027-01-15",
        "source": "お薬手帳",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_register_lab_result, s.pharmacist, s.store_a, patient_ref, payload_a)
        f2 = pool.submit(_register_lab_result, s.pharmacist, s.store_a, patient_ref, payload_b)
        results = [f1.result(), f2.result()]
    assert sorted(r.status_code for r in results) == [201, 409], [
        (r.status_code, r.text) for r in results
    ]
    winner = next(r for r in results if r.status_code == 201).json()

    # 同一シリーズへの同一 expected_revision=1 による並行訂正も 1 件 201・他方 409 で整合する。
    corr_a = {
        "expected_revision": 1,
        "item_name": "eGFR",
        "measured_value": "60.1",
        "unit": "mL/min/1.73m2",
        "measured_on": "2027-01-15",
        "source": "検査結果用紙",
        "reason": "訂正A",
    }
    corr_b = {
        "expected_revision": 1,
        "item_name": "eGFR",
        "measured_value": "60.2",
        "unit": "mL/min/1.73m2",
        "measured_on": "2027-01-15",
        "source": "検査結果用紙",
        "reason": "訂正B",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        c1 = pool.submit(
            _correct_lab_result, s.pharmacist, s.store_a, patient_ref, winner["series_id"], corr_a
        )
        c2 = pool.submit(
            _correct_lab_result, s.pharmacist, s.store_a, patient_ref, winner["series_id"], corr_b
        )
        corr_results = [c1.result(), c2.result()]
    assert sorted(r.status_code for r in corr_results) == [201, 409], [
        (r.status_code, r.text) for r in corr_results
    ]

    with _database(s.db_path) as connection:
        revisions = (
            connection.execute(
                select(care_lab_results_table.c.revision)
                .where(care_lab_results_table.c.series_id == winner["series_id"])
                .order_by(care_lab_results_table.c.revision)
            )
            .scalars()
            .all()
        )
    assert revisions == [1, 2]


def test_lab_results_authorization_read_only_store_concealment_404_and_forbidden_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-04 / INV-A1 / INV-X1: 閲覧専用・権限外除外・隠蔽404・403・401を検証する。"""
    s = detail_scenario
    patient_id = "p-lab-05"
    patient_ref = "pat_829000000005"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="認可 太郎",
        full_name_kana="ニンカ タロウ",
    )
    # 閲覧可能2店舗（store_a・suspended_store）と権限外店舗（ungranted_store）に検査値を配置する。
    _insert_lab_row(
        s.db_path,
        row_id="lab-auth-a",
        series_id="lab-auth-a",
        patient_id=patient_id,
        store_id=s.store_a,
        item_name="eGFR",
        measured_value="55.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-auth-ro",
        series_id="lab-auth-ro",
        patient_id=patient_id,
        store_id=s.suspended_store,
        item_name="Cr",
        measured_value="1.05",
        unit="mg/dL",
        measured_on=date(2027, 1, 14),
        recorded_by=s.pharmacist_id,
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-auth-secret",
        series_id="lab-auth-secret",
        patient_id=patient_id,
        store_id=s.ungranted_store,
        item_name="秘匿店舗HbA1c",
        measured_value="9.9",
        unit="%",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )

    # 1. 閲覧可能店舗の一覧に権限外店舗（ungranted_store）の結果・件数が混入しない。
    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total_count"] == 2
    assert [item["item_name"] for item in listed.json()["items"]] == ["eGFR", "Cr"]
    assert "秘匿店舗HbA1c" not in listed.text

    # 2. 閲覧専用店舗（suspended_store）では GET は 200 だが、登録・訂正は 403 拒否。
    assert _list_lab_results(s.pharmacist, s.suspended_store, patient_ref).status_code == 200
    assert (
        _register_lab_result(
            s.pharmacist,
            s.suspended_store,
            patient_ref,
            {
                "item_name": "HbA1c",
                "measured_value": "6.5",
                "unit": "%",
                "measured_on": "2027-01-15",
                "source": "検査結果用紙",
            },
        ).status_code
        == 403
    )
    assert (
        _correct_lab_result(
            s.pharmacist,
            s.suspended_store,
            patient_ref,
            "lab-auth-ro",
            {
                "expected_revision": 1,
                "item_name": "Cr",
                "measured_value": "1.10",
                "unit": "mg/dL",
                "measured_on": "2027-01-14",
                "source": "検査結果用紙",
                "reason": "閲覧専用店舗での訂正試み",
            },
        ).status_code
        == 403
    )

    # 3. 閲覧権限のみ職員（read_only_staff）は GET 200、登録・訂正 403。
    assert _list_lab_results(s.read_only_staff, s.store_a, patient_ref).status_code == 200
    assert (
        _register_lab_result(
            s.read_only_staff,
            s.store_a,
            patient_ref,
            {
                "item_name": "HbA1c",
                "measured_value": "6.5",
                "unit": "%",
                "measured_on": "2027-01-15",
                "source": "検査結果用紙",
            },
        ).status_code
        == 403
    )
    assert (
        _correct_lab_result(
            s.read_only_staff,
            s.store_a,
            patient_ref,
            "lab-auth-a",
            {
                "expected_revision": 1,
                "item_name": "eGFR",
                "measured_value": "56.0",
                "unit": "mL/min/1.73m2",
                "measured_on": "2027-01-15",
                "source": "検査結果用紙",
                "reason": "書込権限なし訂正",
            },
        ).status_code
        == 403
    )

    # 4. 自法人内の権限不足（法人管理者単独・店舗管理者単独・未付与店舗指定）は 403。
    assert _list_lab_results(s.admin, s.store_a, patient_ref).status_code == 403
    assert _list_lab_results(s.store_admin, s.store_a, patient_ref).status_code == 403
    assert _list_lab_results(s.pharmacist, s.ungranted_store, patient_ref).status_code == 403

    # 5. 権限外店舗にのみ検査値を持つ患者・イベントのみ権限外店舗の患者・他法人・不存在は隠蔽 404。
    hidden_lab_only_ref = "pat_829000000006"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-hidden-only",
        public_ref=hidden_lab_only_ref,
        full_name="権限外検査値のみ 患者",
        full_name_kana="ケンゲンガイ ケンサチ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-hidden-only",
        series_id="lab-hidden-only",
        patient_id="p-lab-hidden-only",
        store_id=s.ungranted_store,
        item_name="eGFR",
        measured_value="40.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    hidden_event_only_ref = "pat_829000000007"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-hidden-ev",
        public_ref=hidden_event_only_ref,
        full_name="権限外イベントのみ 患者",
        full_name_kana="ケンゲンガイ イベント",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-hidden-829",
        public_ref="cev_829000000007",
        tenant_id="corp-a",
        patient_id="p-lab-hidden-ev",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
    )
    foreign_patient_ref = "pat_829000000008"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-lab-foreign",
        public_ref=foreign_patient_ref,
        full_name="他法人 患者",
        full_name_kana="タホウジン カンジャ",
    )

    assert _list_lab_results(s.pharmacist, s.store_a, hidden_lab_only_ref).status_code == 404
    assert _list_lab_results(s.pharmacist, s.store_a, hidden_event_only_ref).status_code == 404
    assert _list_lab_results(s.pharmacist, s.store_a, foreign_patient_ref).status_code == 404
    assert _list_lab_results(s.pharmacist, s.foreign_store, patient_ref).status_code == 404
    assert _list_lab_results(s.pharmacist, "store-nonexistent", patient_ref).status_code == 404
    assert _list_lab_results(s.pharmacist, s.store_a, "pat_ffffffffffff").status_code == 404
    # 権限外店舗の series_id 訂正も存在を推測させない隠蔽 404。
    assert (
        _correct_lab_result(
            s.pharmacist,
            s.store_a,
            patient_ref,
            "lab-auth-secret",
            {
                "expected_revision": 1,
                "item_name": "秘匿店舗HbA1c",
                "measured_value": "7.0",
                "unit": "%",
                "measured_on": "2027-01-15",
                "source": "検査結果用紙",
                "reason": "権限外シリーズ訂正試み",
            },
        ).status_code
        == 404
    )

    # 6. 未認証は 401。
    with TestClient(s.app, headers=_HEADERS) as anon:
        assert _list_lab_results(anon, s.store_a, patient_ref).status_code == 401


def test_lab_results_pagination_max_50_and_over_limit_422(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E5 / INV-X1: 1ページ最大50件・総件数・次ページ有無と50超422を検証する。"""
    s = detail_scenario
    patient_id = "p-lab-06"
    patient_ref = "pat_829000000009"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="ページング 太郎",
        full_name_kana="ページング タロウ",
    )
    base_day = date(2027, 1, 15)
    for idx in range(51):
        _insert_lab_row(
            s.db_path,
            row_id=f"lab-page-{idx:03d}",
            series_id=f"lab-page-{idx:03d}",
            patient_id=patient_id,
            store_id=s.store_a,
            item_name=f"項目{idx:03d}",
            measured_value=f"{idx + 1}.0",
            unit="U/L",
            measured_on=base_day - timedelta(days=idx),
            origin_created_at=f"2027-01-15T00:{idx:02d}:00+00:00",
            recorded_by=s.pharmacist_id,
        )
    # 権限外店舗に3件あっても total_count / has_next に含まれない。
    for idx in range(3):
        _insert_lab_row(
            s.db_path,
            row_id=f"lab-page-hidden-{idx}",
            series_id=f"lab-page-hidden-{idx}",
            patient_id=patient_id,
            store_id=s.ungranted_store,
            item_name=f"秘匿項目{idx}",
            measured_value="10.0",
            unit="U/L",
            measured_on=base_day,
            recorded_by=s.pharmacist_id,
        )

    page1 = _list_lab_results(s.pharmacist, s.store_a, patient_ref, page=1, page_size=50)
    assert page1.status_code == 200, page1.text
    b1 = page1.json()
    assert b1["total_count"] == 51
    assert b1["page"] == 1
    assert b1["page_size"] == 50
    assert b1["has_next"] is True
    assert len(b1["items"]) == 50

    page2 = _list_lab_results(s.pharmacist, s.store_a, patient_ref, page=2, page_size=50)
    assert page2.status_code == 200, page2.text
    b2 = page2.json()
    assert b2["total_count"] == 51
    assert b2["page"] == 2
    assert b2["page_size"] == 50
    assert b2["has_next"] is False
    assert len(b2["items"]) == 1

    assert _list_lab_results(s.pharmacist, s.store_a, patient_ref, page_size=51).status_code == 422
    assert _list_lab_results(s.pharmacist, s.store_a, patient_ref, page_size=0).status_code == 422
    assert _list_lab_results(s.pharmacist, s.store_a, patient_ref, page=0).status_code == 422


def test_lab_results_hides_forbidden_identifiers_in_response_and_audit_logs(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-06 / INV-E6: 応答・監査ログの内容を検証し禁止識別子の非露出を保証する。"""
    s = detail_scenario
    internal_patient_id = "p-secret-internal-829"
    patient_ref = "pat_829000000010"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="監査 秘匿太郎",
        full_name_kana="カンサ ヒトクタロウ",
        address="東京都秘匿区8-2-9",
        phone="03-8290-0000",
    )
    with _database(s.db_path) as connection:
        connection.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="rececon",
                ref_a="RECECON-SECRET-829",
                ref_b="",
                patient_id=internal_patient_id,
                created_at="2027-01-01T00:00:00+00:00",
            )
        )
        connection.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="insurance",
                ref_a="INS-SYM-SECRET-829",
                ref_b="INS-NUM-SECRET-829",
                patient_id=internal_patient_id,
                created_at="2027-01-01T00:00:00+00:00",
            )
        )

    reg = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "58.2",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert reg.status_code == 201, reg.text
    series_id = reg.json()["series_id"]

    corr = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_id,
        {
            "expected_revision": 1,
            "item_name": "eGFR",
            "measured_value": "60.5",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "reason": "数値訂正",
        },
    )
    assert corr.status_code == 201, corr.text

    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text

    forbidden_keys = (
        "patient_id",
        "rececon_patient_id",
        "profile_number",
        "insurance_symbol",
        "insurance_number",
        "external_patient_number",
    )
    forbidden_secrets = (
        internal_patient_id,
        "RECECON-SECRET-829",
        "INS-SYM-SECRET-829",
        "INS-NUM-SECRET-829",
        "東京都秘匿区8-2-9",
        "03-8290-0000",
    )
    for res in (reg, corr, listed):
        data = res.json()
        for key in forbidden_keys:
            assert key not in data
        if "items" in data:
            for item in data["items"]:
                for key in forbidden_keys:
                    assert key not in item
        for secret in forbidden_secrets:
            assert secret not in res.text

    # INV-E6: 登録・訂正・閲覧の各監査ログの内容（種別・対象・サマリ・禁止識別子非露出）を検証する。
    with _database(s.db_path) as connection:
        logs = tenant_audit_logs_table
        rows = (
            connection.execute(
                select(logs).where(
                    logs.c.resource_type.in_(
                        (
                            "patient_lab_result",
                            "patient_lab_result_correction",
                            "patient_lab_results",
                        )
                    )
                )
            )
            .mappings()
            .all()
        )
    by_type = {row["resource_type"]: row for row in rows}
    assert set(by_type) == {
        "patient_lab_result",
        "patient_lab_result_correction",
        "patient_lab_results",
    }
    assert by_type["patient_lab_result"]["operation_type"] == "create"
    assert by_type["patient_lab_result"]["resource_id"] == patient_ref
    assert by_type["patient_lab_result"]["patient_id"] is None
    assert by_type["patient_lab_result"]["outcome"] == "success"
    assert by_type["patient_lab_result"]["after_summary"] == {
        "series_id": series_id,
        "revision": 1,
        "measured_on": "2027-01-15",
        "has_lab_item_link": False,
    }

    assert by_type["patient_lab_result_correction"]["operation_type"] == "create"
    assert by_type["patient_lab_result_correction"]["resource_id"] == patient_ref
    assert by_type["patient_lab_result_correction"]["patient_id"] is None
    assert by_type["patient_lab_result_correction"]["before_summary"] == {
        "series_id": series_id,
        "revision": 1,
    }
    assert by_type["patient_lab_result_correction"]["after_summary"] == {
        "series_id": series_id,
        "revision": 2,
        "measured_on": "2027-01-15",
        "has_lab_item_link": False,
    }

    assert by_type["patient_lab_results"]["operation_type"] == "read"
    assert by_type["patient_lab_results"]["resource_id"] == patient_ref
    assert by_type["patient_lab_results"]["patient_id"] is None
    assert by_type["patient_lab_results"]["after_summary"] == {
        "page": 1,
        "page_size": 50,
        "returned_count": 1,
        "total_count": 1,
        "has_next": False,
    }
    for row in rows:
        for secret in (*forbidden_secrets, "監査 秘匿太郎"):
            assert secret not in str(dict(row))


def test_footer_settings_accepts_six_items_including_lab_result_and_rejects_seven(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-C1: 既定・法人・店舗・個人フッター設定6項目受理と7項目422拒否を検証する。"""
    s = detail_scenario
    default_display = s.pharmacist.get(f"{_API}/stores/{s.store_a}/display-settings")
    assert default_display.status_code == 200, default_display.text
    assert default_display.json()["footer_display"] == [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": True},
        {"key": "lab_result", "visible": True},
        {"key": "prescription_audit", "visible": True},
        {"key": "remaining_medication", "visible": True},
    ]

    six_items = [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": True},
        {"key": "lab_result", "visible": False},
    ]
    seven_items = [*six_items, {"key": "timeline", "visible": True}]

    corp_cur = s.admin.get(f"{_API}/settings/corporation")
    assert corp_cur.status_code == 200, corp_cur.text
    corp_saved = s.admin.put(
        f"{_API}/settings/corporation",
        json={
            "version": corp_cur.json()["local"]["version"],
            "checklists": corp_cur.json()["local"]["checklists"],
            "nsips_change_policy": corp_cur.json()["local"]["nsips_change_policy"],
            "footer_display": six_items,
        },
    )
    assert corp_saved.status_code == 200, corp_saved.text
    assert corp_saved.json()["local"]["footer_display"] == six_items
    assert (
        s.admin.put(
            f"{_API}/settings/corporation",
            json={
                "version": corp_saved.json()["local"]["version"],
                "checklists": corp_saved.json()["local"]["checklists"],
                "nsips_change_policy": corp_saved.json()["local"]["nsips_change_policy"],
                "footer_display": seven_items,
            },
        ).status_code
        == 422
    )

    assert (
        s.admin.put(
            f"/api/tenant/access/accounts/{s.pharmacist_id}/store-admins/{s.store_a}"
        ).status_code
        == 200
    )
    assert _grant(s.admin, s.pharmacist_id, "store_settings_manage", s.store_a).status_code == 200
    assert _grant(s.admin, s.pharmacist_id, "personal_settings_manage", None).status_code == 200

    store_url = f"{_API}/settings/stores/{s.store_a}/store-settings"
    store_cur = s.pharmacist.get(store_url)
    assert store_cur.status_code == 200, store_cur.text
    store_saved = s.pharmacist.put(
        store_url,
        json={
            "version": store_cur.json()["local"]["version"],
            "checklists": store_cur.json()["local"]["checklists"],
            "nsips_change_policy": store_cur.json()["local"]["nsips_change_policy"],
            "footer_display": six_items,
        },
    )
    assert store_saved.status_code == 200, store_saved.text
    assert store_saved.json()["local"]["footer_display"] == six_items
    assert (
        s.pharmacist.put(
            store_url,
            json={
                "version": store_saved.json()["local"]["version"],
                "checklists": store_saved.json()["local"]["checklists"],
                "nsips_change_policy": store_saved.json()["local"]["nsips_change_policy"],
                "footer_display": seven_items,
            },
        ).status_code
        == 422
    )

    personal_url = f"{_API}/settings/personal/footer"
    personal_saved = s.pharmacist.put(personal_url, json={"footer_display": six_items})
    assert personal_saved.status_code == 200, personal_saved.text
    assert personal_saved.json()["footer_display"] == six_items
    assert s.pharmacist.put(personal_url, json={"footer_display": seven_items}).status_code == 422


def test_lab_results_patient_visibility_consistent_between_detail_and_lab_list(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1 / INV-X1: 患者詳細と検査値一覧で同じ患者可視性（404/200）を返す。"""
    s = detail_scenario

    def detail_status(patient_ref: str) -> int:
        return int(
            s.pharmacist.get(f"{_API}/stores/{s.store_a}/patients/{patient_ref}").status_code
        )

    def lab_list_status(patient_ref: str) -> int:
        return _list_lab_results(s.pharmacist, s.store_a, patient_ref).status_code

    # 1. 権限外店舗に検査値のみある患者は、患者詳細・検査値一覧とも隠蔽404にする。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-vis-1",
        public_ref="pat_829000000011",
        full_name="可視性 検査値のみ",
        full_name_kana="カシセイ ケンサチ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-vis-1",
        series_id="lab-vis-1",
        patient_id="p-lab-vis-1",
        store_id=s.ungranted_store,
        item_name="eGFR",
        measured_value="40.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    assert detail_status("pat_829000000011") == 404
    assert lab_list_status("pat_829000000011") == 404

    # 2. 権限外店舗にイベントのみある患者も、両経路とも隠蔽404にする。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-vis-2",
        public_ref="pat_829000000012",
        full_name="可視性 イベントのみ",
        full_name_kana="カシセイ イベント",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-vis-829",
        public_ref="cev_829000000012",
        tenant_id="corp-a",
        patient_id="p-lab-vis-2",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
    )
    assert detail_status("pat_829000000012") == 404
    assert lab_list_status("pat_829000000012") == 404

    # 3. 閲覧可能店舗に検査値のみある患者（イベントなし）は、両経路とも200にする。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-vis-3",
        public_ref="pat_829000000013",
        full_name="可視性 閲覧可能検査値",
        full_name_kana="カシセイ ケンサチ ノミ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-vis-3",
        series_id="lab-vis-3",
        patient_id="p-lab-vis-3",
        store_id=s.store_a,
        item_name="eGFR",
        measured_value="55.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    assert detail_status("pat_829000000013") == 200
    assert lab_list_status("pat_829000000013") == 200

    # 4. 権限外店舗イベント＋閲覧可能店舗検査値の患者は、検査値により両経路とも可視（200）にする。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-vis-4",
        public_ref="pat_829000000014",
        full_name="可視性 混在記録",
        full_name_kana="カシセイ コンザイ",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-vis-mixed-829",
        public_ref="cev_829000000014",
        tenant_id="corp-a",
        patient_id="p-lab-vis-4",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-vis-4",
        series_id="lab-vis-4",
        patient_id="p-lab-vis-4",
        store_id=s.store_a,
        item_name="Cr",
        measured_value="0.88",
        unit="mg/dL",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    assert detail_status("pat_829000000014") == 200
    assert lab_list_status("pat_829000000014") == 200

    # 5. 記録が一切ない患者は両経路とも200にし、初回登録前の表示・登録を妨げない。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-vis-5",
        public_ref="pat_829000000015",
        full_name="可視性 記録なし",
        full_name_kana="カシセイ キロクナシ",
    )
    assert detail_status("pat_829000000015") == 200
    assert lab_list_status("pat_829000000015") == 200


def test_patient_list_and_search_hide_lab_only_patient_in_ungranted_store(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1 / INV-X1: 権限外検査値のみの患者を一覧・検索にも露出させない。"""
    s = detail_scenario

    def list_patients(**filters: object) -> Response:
        return cast(Response, s.pharmacist.post(f"{_API}/patients/list", json=filters))

    def search_patients(query: str) -> Response:
        return cast(
            Response,
            s.pharmacist.post(f"{_API}/stores/{s.store_a}/patients/search", json={"query": query}),
        )

    # 1. 権限外店舗に検査値のみある患者は、詳細が隠蔽404になる前提で一覧・検索にも出さない。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-list-hidden",
        public_ref="pat_829000000021",
        full_name="一覧隠蔽 検査値",
        full_name_kana="イチランインペイ ケンサチ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-list-hidden",
        series_id="lab-list-hidden",
        patient_id="p-lab-list-hidden",
        store_id=s.ungranted_store,
        item_name="eGFR",
        measured_value="40.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )
    assert (
        s.pharmacist.get(f"{_API}/stores/{s.store_a}/patients/pat_829000000021").status_code == 404
    )

    # 2. 閲覧可能店舗に検査値のみある患者（イベントなし）は一覧・検索に含める。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-list-visible-lab",
        public_ref="pat_829000000022",
        full_name="一覧可視 検査値",
        full_name_kana="イチランカシ ケンサチ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-list-visible",
        series_id="lab-list-visible",
        patient_id="p-lab-list-visible-lab",
        store_id=s.store_a,
        item_name="eGFR",
        measured_value="55.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )

    # 3. 閲覧可能店舗にイベントがある患者は一覧・検索に含める（従来表示の維持）。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-list-visible-event",
        public_ref="pat_829000000023",
        full_name="一覧可視 イベント",
        full_name_kana="イチランカシ イベント",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-lab-list-visible",
        public_ref="cev_829000000023",
        tenant_id="corp-a",
        patient_id="p-lab-list-visible-event",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
    )

    # 4. 記録が一切ない患者は一覧・検索に含める（初回登録前の従来表示の維持）。
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-lab-list-norecord",
        public_ref="pat_829000000024",
        full_name="一覧可視 記録なし",
        full_name_kana="イチランカシ キロクナシ",
    )

    hidden_list = list_patients(patient_query="インペイ")
    assert hidden_list.status_code == 200, hidden_list.text
    assert hidden_list.json()["total_count"] == 0
    hidden_search = search_patients("インペイ")
    assert hidden_search.status_code == 200, hidden_search.text
    assert hidden_search.json()["total_count"] == 0
    assert hidden_search.json()["items"] == []

    visible_ids = {
        "p-lab-list-visible-lab",
        "p-lab-list-visible-event",
        "p-lab-list-norecord",
    }
    visible_list = list_patients(patient_query="イチランカシ")
    assert visible_list.status_code == 200, visible_list.text
    assert visible_list.json()["total_count"] == 3
    assert {item["patient_id"] for item in visible_list.json()["items"]} == visible_ids
    visible_search = search_patients("イチランカシ")
    assert visible_search.status_code == 200, visible_search.text
    assert visible_search.json()["total_count"] == 3
    assert {item["patient_id"] for item in visible_search.json()["items"]} == visible_ids

    # 全件一覧でも隠蔽対象患者の氏名・属性は露出させない。
    all_list = list_patients()
    assert all_list.status_code == 200, all_list.text
    assert "p-lab-list-hidden" not in {item["patient_id"] for item in all_list.json()["items"]}


def test_lab_results_correction_after_master_item_removed_keeps_or_unlinks_link(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02 / AC-03 / INV-C1: マスタ削除後も訂正時に紐付け据置・解除・変更できる。"""
    s = detail_scenario
    patient_id = "p-lab-07"
    patient_ref = "pat_829000000016"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="紐付け 訂正",
        full_name_kana="ヒモツケ テイセイ",
    )

    # 店舗マスタへ AST を登録し、紐付け付きで検査値を登録する。
    assert (
        s.admin.put(
            f"/api/tenant/access/accounts/{s.pharmacist_id}/store-admins/{s.store_a}"
        ).status_code
        == 200
    )
    assert _grant(s.admin, s.pharmacist_id, "store_settings_manage", s.store_a).status_code == 200
    store_settings_url = f"{_API}/settings/stores/{s.store_a}/store-settings"
    cur = s.pharmacist.get(store_settings_url)
    assert cur.status_code == 200, cur.text
    saved_master = s.pharmacist.put(
        store_settings_url,
        json={
            "version": cur.json()["local"]["version"],
            "checklists": cur.json()["local"]["checklists"],
            "nsips_change_policy": cur.json()["local"]["nsips_change_policy"],
            "masters": {
                "lab_items": [{"name": "AST", "unit": "U/L", "low": "10", "high": "40"}],
                "questionnaire_items": [],
                "current_entry_fields": [],
            },
        },
    )
    assert saved_master.status_code == 200, saved_master.text

    first = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "AST",
            "lab_item_name": "AST",
            "measured_value": "24",
            "unit": "U/L",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["lab_item_name"] == "AST"
    series_id = first.json()["series_id"]

    # 店舗マスタから AST を削除する（削除・改名後の状態を再現する）。
    cur_after_add = s.pharmacist.get(store_settings_url)
    assert cur_after_add.status_code == 200, cur_after_add.text
    removed = s.pharmacist.put(
        store_settings_url,
        json={
            "version": cur_after_add.json()["local"]["version"],
            "checklists": cur_after_add.json()["local"]["checklists"],
            "nsips_change_policy": cur_after_add.json()["local"]["nsips_change_policy"],
            "masters": {
                "lab_items": [],
                "questionnaire_items": [],
                "current_entry_fields": [],
            },
        },
    )
    assert removed.status_code == 200, removed.text

    # マスタ削除後も紐付け据置き（同一 lab_item_name）で訂正でき、再検証422にならない。
    kept = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_id,
        {
            "expected_revision": 1,
            "item_name": "AST",
            "lab_item_name": "AST",
            "measured_value": "25",
            "unit": "U/L",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "reason": "数値の訂正",
        },
    )
    assert kept.status_code == 201, kept.text
    assert kept.json()["revision"] == 2
    assert kept.json()["lab_item_name"] == "AST"

    # 未登録名への紐付け変更は訂正でも422拒否する。
    invalid_change = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_id,
        {
            "expected_revision": 2,
            "item_name": "AST",
            "lab_item_name": "未登録項目",
            "measured_value": "26",
            "unit": "U/L",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "reason": "不正な紐付け変更",
        },
    )
    assert invalid_change.status_code == 422, invalid_change.text

    # 紐付け解除（lab_item_name 省略）で訂正でき、有効値の紐付けが外れる。
    unlinked = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_id,
        {
            "expected_revision": 2,
            "item_name": "AST",
            "measured_value": "26",
            "unit": "U/L",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "reason": "マスタ削除に伴う紐付け解除",
        },
    )
    assert unlinked.status_code == 201, unlinked.text
    assert unlinked.json()["revision"] == 3
    assert unlinked.json()["lab_item_name"] is None

    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    [effective] = listed.json()["items"]
    assert effective["revision"] == 3
    assert effective["measured_value"] == "26"
    assert effective["lab_item_name"] is None

    # 新規登録時のマスタ検証は維持し、削除済み名の指定は422拒否する。
    reregister = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "ALT",
            "lab_item_name": "AST",
            "measured_value": "21",
            "unit": "U/L",
            "measured_on": "2027-01-14",
            "source": "検査結果用紙",
        },
    )
    assert reregister.status_code == 422, reregister.text


def test_lab_results_correction_colliding_with_other_series_conflict_409_keeps_both_values(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-03 / INV-S1 / INV-T1: 別シリーズと同一項目・同日訂正で409となり両値を維持する。"""
    s = detail_scenario
    patient_id = "p-lab-08"
    patient_ref = "pat_829000000017"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="重複 訂正",
        full_name_kana="ジュウフク テイセイ",
    )

    first_a = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "58.2",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert first_a.status_code == 201, first_a.text
    series_a = first_a.json()["series_id"]

    first_b = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "Cr",
            "measured_value": "0.92",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert first_b.status_code == 201, first_b.text
    series_b = first_b.json()["series_id"]

    # シリーズAを別シリーズBと同一項目・同検査日に訂正する試みは409で拒否する。
    colliding = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_a,
        {
            "expected_revision": 1,
            "item_name": "Cr",
            "measured_value": "9.9",
            "unit": "mg/dL",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
            "reason": "別シリーズとの重複訂正",
        },
    )
    assert colliding.status_code == 409, colliding.text

    # 両シリーズの有効値が訂正前のまま維持される。
    listed = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total_count"] == 2
    by_series = {item["series_id"]: item for item in listed.json()["items"]}
    assert by_series[series_a]["item_name"] == "eGFR"
    assert by_series[series_a]["measured_value"] == "58.2"
    assert by_series[series_a]["revision"] == 1
    assert by_series[series_b]["item_name"] == "Cr"
    assert by_series[series_b]["measured_value"] == "0.92"
    assert by_series[series_b]["revision"] == 1

    # DB にもシリーズAの訂正前行のみが残る。
    with _database(s.db_path) as connection:
        revisions_a = (
            connection.execute(
                select(care_lab_results_table.c.revision)
                .where(care_lab_results_table.c.series_id == series_a)
                .order_by(care_lab_results_table.c.revision)
            )
            .scalars()
            .all()
        )
    assert revisions_a == [1]

    # 陽性対照: 検査日を変えた同一項目への訂正は201で受理され、別シリーズは不変である。
    moved = _correct_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        series_a,
        {
            "expected_revision": 1,
            "item_name": "Cr",
            "measured_value": "9.9",
            "unit": "mg/dL",
            "measured_on": "2027-01-14",
            "source": "検査結果用紙",
            "reason": "検査日の訂正",
        },
    )
    assert moved.status_code == 201, moved.text
    assert moved.json()["revision"] == 2

    listed_after = _list_lab_results(s.pharmacist, s.store_a, patient_ref)
    assert listed_after.status_code == 200, listed_after.text
    by_series_after = {item["series_id"]: item for item in listed_after.json()["items"]}
    assert by_series_after[series_a]["item_name"] == "Cr"
    assert by_series_after[series_a]["revision"] == 2
    assert by_series_after[series_b]["item_name"] == "Cr"
    assert by_series_after[series_b]["measured_value"] == "0.92"
    assert by_series_after[series_b]["revision"] == 1


def test_lab_results_correction_from_other_store_prefers_403_over_422_for_invalid_link(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-X1 / INV-T1: 別店舗からの訂正は入力不備があっても422より先に403で拒否する。"""
    s = detail_scenario
    patient_id = "p-lab-09"
    patient_ref = "pat_829000000018"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="順序 優先",
        full_name_kana="ジュンジョ ユウセン",
    )
    first = _register_lab_result(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "item_name": "eGFR",
            "measured_value": "58.2",
            "unit": "mL/min/1.73m2",
            "measured_on": "2027-01-15",
            "source": "検査結果用紙",
        },
    )
    assert first.status_code == 201, first.text
    series_id = first.json()["series_id"]
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )

    # 未登録マスタ名を含む訂正を別店舗から送っても、紐付け検証422より先に403で拒否する。
    invalid_payload = {
        "expected_revision": 1,
        "item_name": "eGFR",
        "lab_item_name": "未登録マスタ項目",
        "measured_value": "63.0",
        "unit": "mL/min/1.73m2",
        "measured_on": "2027-01-15",
        "source": "医療機関連携",
        "reason": "他店舗からの訂正試み",
    }
    other_store = _correct_lab_result(
        s.pharmacist, s.store_b, patient_ref, series_id, invalid_payload
    )
    assert other_store.status_code == 403, other_store.text

    # 対照: 同一ペイロードを記録元店舗から送ると422（紐付け検証自体は生きている）。
    same_store = _correct_lab_result(
        s.pharmacist, s.store_a, patient_ref, series_id, invalid_payload
    )
    assert same_store.status_code == 422, same_store.text


def test_lab_results_out_of_range_pages_return_empty_without_500(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E5 / INV-T1: 範囲外ページは空の一覧200で返し巨大ページ番号でも500にしない。"""
    s = detail_scenario
    patient_id = "p-lab-10"
    patient_ref = "pat_829000000019"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="範囲外 ページ",
        full_name_kana="ハンイガイ ページ",
    )
    _insert_lab_row(
        s.db_path,
        row_id="lab-range-1",
        series_id="lab-range-1",
        patient_id=patient_id,
        store_id=s.store_a,
        item_name="eGFR",
        measured_value="55.0",
        unit="mL/min/1.73m2",
        measured_on=date(2027, 1, 15),
        recorded_by=s.pharmacist_id,
    )

    beyond = _list_lab_results(s.pharmacist, s.store_a, patient_ref, page=3, page_size=50)
    assert beyond.status_code == 200, beyond.text
    beyond_body = beyond.json()
    assert beyond_body["total_count"] == 1
    assert beyond_body["page"] == 3
    assert beyond_body["items"] == []
    assert beyond_body["has_next"] is False

    huge = _list_lab_results(s.pharmacist, s.store_a, patient_ref, page=10**18, page_size=50)
    assert huge.status_code == 200, huge.text
    huge_body = huge.json()
    assert huge_body["total_count"] == 1
    assert huge_body["page"] == 10**18
    assert huge_body["items"] == []
    assert huge_body["has_next"] is False


def test_lab_results_register_view_failure_leaves_no_row_and_no_success_audit(
    detail_scenario: PatientDetailScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-01 / INV-E1 / INV-E6 / INV-T1: ビュー組立の失敗時は検査値行と成功監査を残さない。"""
    s = detail_scenario
    patient_id = "p-lab-11"
    patient_ref = "pat_829000000020"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="原子性 確認",
        full_name_kana="ゲンシセイ カクニン",
    )

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("ビュー組立の失敗注入")

    # ビュー組立は commit 前に行う順序が仕様であり、失敗時は追記行も監査も残さない。
    monkeypatch.setattr("app.application.medication_history.service._lab_result_view", _boom)
    with pytest.raises(RuntimeError, match="ビュー組立の失敗注入"):
        _register_lab_result(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {
                "item_name": "eGFR",
                "measured_value": "58.2",
                "unit": "mL/min/1.73m2",
                "measured_on": "2027-01-15",
                "source": "検査結果用紙",
            },
        )

    with _database(s.db_path) as connection:
        lab_rows = (
            connection.execute(
                select(care_lab_results_table).where(
                    care_lab_results_table.c.patient_id == patient_id
                )
            )
            .mappings()
            .all()
        )
        audit_rows = (
            connection.execute(
                select(tenant_audit_logs_table).where(
                    tenant_audit_logs_table.c.resource_type == "patient_lab_result"
                )
            )
            .mappings()
            .all()
        )
    assert lab_rows == []
    assert audit_rows == []

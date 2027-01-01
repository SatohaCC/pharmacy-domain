"""#831 患者詳細フッター「残薬確認（RemainingMedicationStatus）」API の HTTP 統合テスト。"""

import threading
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import cast

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.clock import SystemClock
from app.infrastructure.persistence.database import (
    care_patient_external_ids_table,
    care_remaining_medications_table,
    tenant_audit_logs_table,
)
from tests.integration.medication_history_access_cases import (
    ACCESS_CASES,
    FORBIDDEN_DETAIL,
    AccessCase,
    assert_same_concealed_404,
)
from tests.integration.test_medication_history_api import _HEADERS, _grant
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
def _remaining_medication_clock_advances_per_call(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """登録ごとに操作時計を1µs進め、同一受付日時の並び順を決定的にする。"""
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


def _list_remaining_medications(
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
            f"{_API}/stores/{store_id}/patients/{patient_ref}/remaining-medications",
            params=params,
        ),
    )


def _register_remaining_medication(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    payload: Mapping[str, object],
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/remaining-medications",
            json=dict(payload),
        ),
    )


def _insert_remaining_medication_row(
    db_path: str,
    *,
    record_id: str,
    tenant_id: str = "corp-a",
    patient_id: str,
    event_id: str,
    store_id: str,
    confirmed: bool = True,
    has_remaining: bool | None = True,
    remaining_quantity: str | None = "7日分",
    reason: str | None = "飲み忘れ",
    next_confirmation_plan: str | None = "次回一包化提案",
    recorded_by: str,
    recorded_at: str = "2027-01-15T01:00:00+00:00",
) -> None:
    """残薬確認検証用の追記行を DB へ直接投入する。"""
    with _database(db_path) as connection:
        connection.execute(
            sa.text(
                "INSERT INTO care_remaining_medications "
                "(id, tenant_id, patient_id, event_id, store_id, confirmed, has_remaining, "
                "remaining_quantity, reason, next_confirmation_plan, recorded_by, "
                "recorded_at, recorded_at_utc) "
                "VALUES (:id, :tenant_id, :patient_id, :event_id, :store_id, :confirmed, "
                ":has_remaining, :remaining_quantity, :reason, :next_confirmation_plan, "
                ":recorded_by, :recorded_at, :recorded_at_utc)"
            ),
            {
                "id": record_id,
                "tenant_id": tenant_id,
                "patient_id": patient_id,
                "event_id": event_id,
                "store_id": store_id,
                "confirmed": confirmed,
                "has_remaining": has_remaining,
                "remaining_quantity": remaining_quantity,
                "reason": reason,
                "next_confirmation_plan": next_confirmation_plan,
                "recorded_by": recorded_by,
                "recorded_at": recorded_at,
                "recorded_at_utc": _canonical_utc(recorded_at),
            },
        )


def test_remaining_medications_register_all_patterns_order_by_reception_and_append_only(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-02 / INV-E1 / INV-D1: 3パターン登録・新しい受付日順・物理更新禁止を検証する。"""
    s = detail_scenario
    patient_id = "p-rem-01"
    patient_ref = "pat_831000000001"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="残薬 太郎",
        full_name_kana="ザンヤク タロウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-old",
        public_ref="cev_831000000001",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-10T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-mid",
        public_ref="cev_831000000002",
        patient_id=patient_id,
        store_id=s.store_b,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-new",
        public_ref="cev_831000000003",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )

    # 1. 古い受付（1/10）へ確認済み・残薬ありを登録する（201）。
    r_old = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000001",
            "confirmed": True,
            "has_remaining": True,
            "remaining_quantity": "7日分",
            "reason": "朝分の飲み忘れが続いた",
            "next_confirmation_plan": "次回一包化を提案する",
        },
    )
    assert r_old.status_code == 201, r_old.text
    old_item = r_old.json()
    assert old_item["reception_ref"] == "cev_831000000001"
    assert old_item["confirmed"] is True
    assert old_item["has_remaining"] is True
    assert old_item["remaining_quantity"] == "7日分"
    assert old_item["reason"] == "朝分の飲み忘れが続いた"
    assert old_item["next_confirmation_plan"] == "次回一包化を提案する"

    # 2. 新しい受付（1/14）へ確認済み・残薬なしを登録する（201）。
    r_new = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000003",
            "confirmed": True,
            "has_remaining": False,
            "remaining_quantity": None,
            "reason": "毎回飲み切っている",
            "next_confirmation_plan": None,
        },
    )
    assert r_new.status_code == 201, r_new.text
    new_item = r_new.json()
    assert new_item["confirmed"] is True
    assert new_item["has_remaining"] is False
    assert new_item["remaining_quantity"] is None

    # 3. 中間の受付（1/12、別店舗 store_b）へ未確認を登録する（登録順は最後だが受付日は2番目）。
    r_mid = _register_remaining_medication(
        s.pharmacist,
        s.store_b,
        patient_ref,
        {
            "reception_ref": "cev_831000000002",
            "confirmed": False,
            "has_remaining": None,
            "remaining_quantity": None,
            "reason": "家族来局のため自宅残数を確認できず",
            "next_confirmation_plan": "次回本人に残薬持参を依頼する",
        },
    )
    assert r_mid.status_code == 201, r_mid.text
    mid_item = r_mid.json()
    assert mid_item["confirmed"] is False
    assert mid_item["has_remaining"] is None

    # 4. 履歴は登録順ではなく新しい受付日順（1/14 -> 1/12 -> 1/10）で返る。
    listed = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total_count"] == 3
    assert body["has_next"] is False
    assert [item["reception_ref"] for item in body["items"]] == [
        "cev_831000000003",
        "cev_831000000002",
        "cev_831000000001",
    ]
    assert [item["id"] for item in body["items"]] == [
        new_item["id"],
        mid_item["id"],
        old_item["id"],
    ]

    # 5. 同一受付への重複登録は 409 で拒否される。
    dup = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000001",
            "confirmed": True,
            "has_remaining": False,
        },
    )
    assert dup.status_code == 409, dup.text

    # 6. INV-E1: care_remaining_medications の物理 UPDATE / DELETE 禁止を検証する。
    with pytest.raises(RuntimeError, match="追記専用"), _database(s.db_path) as conn:
        conn.execute(
            sa.text("UPDATE care_remaining_medications SET reason = '改ざん' WHERE id = :id"),
            {"id": old_item["id"]},
        )
    with pytest.raises(RuntimeError, match="追記専用"), _database(s.db_path) as conn:
        conn.execute(
            sa.text("DELETE FROM care_remaining_medications WHERE id = :id"),
            {"id": old_item["id"]},
        )


def test_remaining_medications_read_only_store_and_other_store_write_rejected_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-04 / INV-A1 / INV-X1: 閲覧専用店舗・別店舗受付への書込は422より先に403で
    拒否する。"""
    s = detail_scenario
    patient_id = "p-rem-02"
    patient_ref = "pat_831000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="閲覧専用 残薬",
        full_name_kana="エツランセンヨウ ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-ro-a",
        public_ref="cev_831000000010",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-ro-susp",
        public_ref="cev_831000000011",
        patient_id=patient_id,
        store_id=s.suspended_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    # 正常登録1件を作成して閲覧専用店舗から参照できることを確認する。
    created = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000010",
            "confirmed": True,
            "has_remaining": False,
        },
    )
    assert created.status_code == 201, created.text

    # store_b に記載権限があっても store_a の受付へ書込は 403（業務項目不正の422より優先）。
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )
    cross_store = _register_remaining_medication(
        s.pharmacist,
        s.store_b,
        patient_ref,
        {
            "reception_ref": "cev_831000000010",
            "confirmed": True,
            "has_remaining": None,  # 業務項目不正だが別店舗のため 403 を先行させる
        },
    )
    assert cross_store.status_code == 403, cross_store.text

    # 閲覧専用店舗（suspended_store）では GET は 200 だが POST は 403。
    ro_list = _list_remaining_medications(s.pharmacist, s.suspended_store, patient_ref)
    assert ro_list.status_code == 200, ro_list.text
    assert ro_list.json()["total_count"] == 1

    ro_post = _register_remaining_medication(
        s.pharmacist,
        s.suspended_store,
        patient_ref,
        {
            "reception_ref": "cev_831000000011",
            "confirmed": True,
            "has_remaining": False,
        },
    )
    assert ro_post.status_code == 403, ro_post.text


def test_remaining_medications_future_reception_rejected_422_and_excluded_from_history(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E3 / INV-D1 / INV-X1: 未来受付・未実施予定は登録422拒否かつ履歴・件数から
    除外する。"""
    s = detail_scenario
    patient_id = "p-rem-03"
    patient_ref = "pat_831000000003"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="未来境界 残薬",
        full_name_kana="ミライキョウカイ ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-past",
        public_ref="cev_831000000020",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-future-occurred",
        public_ref="cev_831000000021",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-20T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-future-sched",
        public_ref="cev_831000000022",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-21T01:00:00+00:00",
        scheduled_at="2027-01-21T01:00:00+00:00",
        is_scheduled_only=True,
        created_by=s.pharmacist_id,
    )

    # 1. 未来日時の受付・未実施予定受付に対する登録は 422（FUTURE_DATETIME_NOT_ALLOWED）で拒否する。
    for future_ref in ("cev_831000000021", "cev_831000000022"):
        res = _register_remaining_medication(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {
                "reception_ref": future_ref,
                "confirmed": True,
                "has_remaining": False,
            },
        )
        assert res.status_code == 422, f"{future_ref}: {res.text}"
        assert res.json().get("code") == "FUTURE_DATETIME_NOT_ALLOWED", res.text

    # 2. 過去受付へ1件登録し、DB直投入で未来受付の記録が存在しても
    #    実績履歴・総件数・has_nextに含めない。
    ok = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000020",
            "confirmed": True,
            "has_remaining": False,
        },
    )
    assert ok.status_code == 201, ok.text
    _insert_remaining_medication_row(
        s.db_path,
        record_id="rem-future-direct-1",
        patient_id=patient_id,
        event_id="ev-rem-future-occurred",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
    )
    _insert_remaining_medication_row(
        s.db_path,
        record_id="rem-future-direct-2",
        patient_id=patient_id,
        event_id="ev-rem-future-sched",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
    )

    listed = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total_count"] == 1
    assert body["has_next"] is False
    assert [item["reception_ref"] for item in body["items"]] == ["cev_831000000020"]


def test_remaining_medications_concurrent_registration_for_same_reception_resolves_with_409(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02 / INV-S1 / INV-X1: 同一受付への並行登録は1件のみ201・他方409で整合する。"""
    s = detail_scenario
    patient_id = "p-rem-04"
    patient_ref = "pat_831000000004"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="並行 残薬",
        full_name_kana="ヘイコウ ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-conc-1",
        public_ref="cev_831000000030",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    cookies = dict(s.pharmacist.cookies)
    app = s.pharmacist.app
    barrier = threading.Barrier(2)

    def worker(idx: int) -> int:
        with TestClient(app, headers=_HEADERS, cookies=cookies) as client:
            barrier.wait(timeout=5)
            res = _register_remaining_medication(
                client,
                s.store_a,
                patient_ref,
                {
                    "reception_ref": "cev_831000000030",
                    "confirmed": True,
                    "has_remaining": True,
                    "remaining_quantity": f"{idx}日分",
                    "reason": f"並行登録-{idx}",
                },
            )
            return int(res.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(worker, (1, 2)))

    assert statuses == [201, 409]
    with _database(s.db_path) as conn:
        count = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM care_remaining_medications WHERE event_id = 'ev-rem-conc-1'"
            )
        ).scalar_one()
    assert count == 1


def _remaining_medication_rows(db_path: str, patient_id: str) -> list[dict[str, object]]:
    records = care_remaining_medications_table
    with _database(db_path) as connection:
        rows = connection.execute(
            select(records).where(records.c.patient_id == patient_id).order_by(records.c.id)
        ).mappings()
        return [dict(row) for row in rows]


@pytest.mark.parametrize("case", ACCESS_CASES)
def test_remaining_medications_shared_access_contract(
    detail_scenario: PatientDetailScenario, case: AccessCase
) -> None:
    """#996 AC-01・02: 一覧・登録・拒否前後の保存行を共通ケースで確認する。"""
    s = detail_scenario
    patient_id = "p-remaining-access"
    patient_ref = "pat_996000000001"
    reception_ref = "cev_996000000002"
    client = getattr(s, case.actor)
    store = getattr(s, case.operation_store) if case.operation_store else "store-missing"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="認可テスト患者",
        full_name_kana="ニンカテストカンジャ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-remaining-visible",
        public_ref="cev_996000000001",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_remaining_medication_row(
        s.db_path,
        record_id="remaining-access-visible",
        patient_id=patient_id,
        event_id="ev-remaining-visible",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
        reason="保存済みの残薬理由",
    )
    if case.reception_store:
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id="ev-remaining-target",
            public_ref=reception_ref,
            patient_id=patient_id,
            store_id=getattr(s, case.reception_store),
            occurred_at="2027-01-13T01:00:00+00:00",
            created_by=s.pharmacist_id,
        )
    before = _remaining_medication_rows(s.db_path, patient_id)

    payload = {"reception_ref": reception_ref, "confirmed": True, "has_remaining": False}
    listed = _list_remaining_medications(client, store, patient_ref)
    registered = _register_remaining_medication(client, store, patient_ref, payload)

    assert listed.status_code == case.list_status, listed.text
    if case.list_status == 200:
        assert [item["id"] for item in listed.json()["items"]] == ["remaining-access-visible"]
    else:
        if case.list_status == 404:
            assert_same_concealed_404(
                listed, _list_remaining_medications(client, "store-unknown", patient_ref)
            )
        else:
            assert listed.json()["detail"] == FORBIDDEN_DETAIL
        assert "remaining-access-visible" not in listed.text
        assert "保存済みの残薬理由" not in listed.text

    assert registered.status_code == case.register_status, registered.text
    if case.register_status == 201:
        after = _remaining_medication_rows(s.db_path, patient_id)
        created = registered.json()
        assert created["reception_ref"] == reception_ref
        assert len(after) == len(before) + 1
        assert before[0] in after
        assert any(
            row["id"] == created["id"] and row["event_id"] == "ev-remaining-target" for row in after
        )
    else:
        if case.register_status == 404:
            if case.list_status == 404:
                missing = _register_remaining_medication(
                    client, "store-unknown", patient_ref, payload
                )
            else:
                missing = _register_remaining_medication(
                    client, store, patient_ref, {**payload, "reception_ref": "cev_996999999999"}
                )
            assert_same_concealed_404(registered, missing)
        elif case.reception_store == "store_b":
            assert registered.json()["code"] == "REMAINING_MEDICATION_STORE_MISMATCH"
        else:
            assert registered.json()["detail"] == FORBIDDEN_DETAIL
        for hidden in (
            patient_ref,
            reception_ref,
            "remaining-access-visible",
            "保存済みの残薬理由",
        ):
            assert hidden not in registered.text
        assert _remaining_medication_rows(s.db_path, patient_id) == before


def test_remaining_medications_authorization_boundaries_and_concealed_404_vs_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1 / INV-X1: 権限外除外・他法人隠蔽404・自法人権限不足403・未認証401。"""
    s = detail_scenario
    patient_id = "p-rem-05"
    patient_ref = "pat_831000000005"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="認可境界 残薬",
        full_name_kana="ニンカキョウカイ ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-auth-a",
        public_ref="cev_831000000040",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-auth-c",
        public_ref="cev_831000000041",
        patient_id=patient_id,
        store_id=s.ungranted_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    reg = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000040",
            "confirmed": True,
            "has_remaining": False,
        },
    )
    assert reg.status_code == 201, reg.text
    _insert_remaining_medication_row(
        s.db_path,
        record_id="rem-hidden-c",
        patient_id=patient_id,
        event_id="ev-rem-auth-c",
        store_id=s.ungranted_store,
        recorded_by=s.pharmacist_id,
    )
    before = _remaining_medication_rows(s.db_path, patient_id)

    # 1. 権限外店舗（ungranted_store）の記録は一覧・total_count・has_next に含まれない。
    listed = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total_count"] == 1
    assert body["has_next"] is False
    assert [item["reception_ref"] for item in body["items"]] == ["cev_831000000040"]

    # 2. 業務項目が不正でも、権限外店舗の受付には不存在と同じ応答を返す。
    invalid_payload = {
        "reception_ref": "cev_831000000041",
        "confirmed": True,
        "has_remaining": None,
    }
    assert_same_concealed_404(
        _register_remaining_medication(s.pharmacist, s.store_a, patient_ref, invalid_payload),
        _register_remaining_medication(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {**invalid_payload, "reception_ref": "cev_nonexistent"},
        ),
    )

    # 3. 他法人店舗・患者・未登録受付は、対応する不存在対象と同じ応答を返す。
    foreign_patient_id = "p-rem-other-corp"
    foreign_patient_ref = "pat_831999999999"
    foreign_reception_ref = "cev_831000000042"
    missing_patient_ref = "pat_831999999998"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id=foreign_patient_id,
        public_ref=foreign_patient_ref,
        full_name="他法人 残薬",
        full_name_kana="タホウジン ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-b",
        event_id="ev-rem-auth-foreign",
        public_ref=foreign_reception_ref,
        patient_id=foreign_patient_id,
        store_id=s.foreign_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by="admin-corp-b",
    )
    foreign_before = _remaining_medication_rows(s.db_path, foreign_patient_id)
    assert_same_concealed_404(
        _list_remaining_medications(s.pharmacist, s.store_a, foreign_patient_ref),
        _list_remaining_medications(s.pharmacist, s.store_a, missing_patient_ref),
    )
    assert_same_concealed_404(
        _list_remaining_medications(s.pharmacist, s.foreign_store, patient_ref),
        _list_remaining_medications(s.pharmacist, "store-unknown", patient_ref),
    )
    foreign_payload = {
        "reception_ref": foreign_reception_ref,
        "confirmed": True,
        "has_remaining": False,
    }
    assert_same_concealed_404(
        _register_remaining_medication(
            s.pharmacist, s.store_a, foreign_patient_ref, foreign_payload
        ),
        _register_remaining_medication(
            s.pharmacist, s.store_a, missing_patient_ref, foreign_payload
        ),
    )
    assert_same_concealed_404(
        _register_remaining_medication(s.pharmacist, s.store_a, patient_ref, foreign_payload),
        _register_remaining_medication(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {**foreign_payload, "reception_ref": "cev_nonexistent"},
        ),
    )
    assert _remaining_medication_rows(s.db_path, foreign_patient_id) == foreign_before

    # 4. 自法人内の権限不足（法人管理者単独・店舗管理者単独・閲覧のみ職員の書込）は 403。
    assert _list_remaining_medications(s.admin, s.store_a, patient_ref).status_code == 403
    assert _list_remaining_medications(s.store_admin, s.store_a, patient_ref).status_code == 403
    assert _list_remaining_medications(s.read_only_staff, s.store_a, patient_ref).status_code == 200
    assert (
        _register_remaining_medication(
            s.read_only_staff,
            s.store_a,
            patient_ref,
            {
                "reception_ref": "cev_831000000040",
                "confirmed": True,
                "has_remaining": False,
            },
        ).status_code
        == 403
    )

    # 5. 未認証は 401。
    anon = TestClient(s.pharmacist.app, headers=_HEADERS)
    assert _list_remaining_medications(anon, s.store_a, patient_ref).status_code == 401
    assert _remaining_medication_rows(s.db_path, patient_id) == before


def test_remaining_medications_patient_visibility_consistent_across_detail_list_and_search(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1: 権限外店舗のみ記録がある患者は詳細・残薬一覧・患者一覧・検索で一貫
    隠蔽する。"""
    s = detail_scenario
    hidden_pid = "p-rem-hidden-only"
    hidden_ref = "pat_831000000050"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=hidden_pid,
        public_ref=hidden_ref,
        full_name="隠蔽 残薬専用",
        full_name_kana="インペイ ザンヤクセンヨウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-hidden-only",
        public_ref="cev_831000000050",
        patient_id=hidden_pid,
        store_id=s.ungranted_store,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_remaining_medication_row(
        s.db_path,
        record_id="rem-hidden-only-c",
        patient_id=hidden_pid,
        event_id="ev-rem-hidden-only",
        store_id=s.ungranted_store,
        recorded_by=s.pharmacist_id,
    )

    missing_ref = "pat_831999999998"
    detail_url = f"{_API}/stores/{s.store_a}/patients"
    assert_same_concealed_404(
        s.pharmacist.get(f"{detail_url}/{hidden_ref}"),
        s.pharmacist.get(f"{detail_url}/{missing_ref}"),
    )
    assert_same_concealed_404(
        _list_remaining_medications(s.pharmacist, s.store_a, hidden_ref),
        _list_remaining_medications(s.pharmacist, s.store_a, missing_ref),
    )

    search_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/patients/search",
        json={"query": "隠蔽"},
    )
    assert search_res.status_code == 200, search_res.text
    assert search_res.json()["items"] == []

    list_res = s.pharmacist.post(
        f"{_API}/patients/list",
        json={"patient_query": "隠蔽"},
    )
    assert list_res.status_code == 200, list_res.text
    assert list_res.json()["items"] == []


def test_remaining_medications_pagination_max_50_and_rejects_over_50_with_422(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E5 / INV-X1: 1ページ最大50件・総件数・has_next・50超過の422拒否を検証する。"""
    s = detail_scenario
    patient_id = "p-rem-06"
    patient_ref = "pat_831000000006"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="上限五十 残薬",
        full_name_kana="ジョウゲンゴジュウ ザンヤク",
    )
    base_dt = datetime(2027, 1, 1, 0, 0, 0, tzinfo=UTC)
    for idx in range(55):
        ev_id = f"ev-rem-page-{idx:03d}"
        dt_str = (base_dt + timedelta(hours=idx)).isoformat()
        store = s.store_a if idx % 2 == 0 else s.store_b
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=ev_id,
            public_ref=f"cev_831001000{idx:03d}",
            patient_id=patient_id,
            store_id=store,
            occurred_at=dt_str,
            created_by=s.pharmacist_id,
        )
        _insert_remaining_medication_row(
            s.db_path,
            record_id=f"rem-page-{idx:03d}",
            patient_id=patient_id,
            event_id=ev_id,
            store_id=store,
            confirmed=True,
            has_remaining=False,
            remaining_quantity=None,
            reason=f"確認-{idx:03d}",
            next_confirmation_plan=None,
            recorded_by=s.pharmacist_id,
            recorded_at=dt_str,
        )
    # 権限外店舗に5件追加しても総件数55・次ページ判定に影響しない。
    for idx in range(5):
        ev_id = f"ev-rem-page-hidden-{idx:03d}"
        dt_str = (base_dt + timedelta(hours=100 + idx)).isoformat()
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=ev_id,
            public_ref=f"cev_831002000{idx:03d}",
            patient_id=patient_id,
            store_id=s.ungranted_store,
            occurred_at=dt_str,
            created_by=s.pharmacist_id,
        )
        _insert_remaining_medication_row(
            s.db_path,
            record_id=f"rem-page-hidden-{idx:03d}",
            patient_id=patient_id,
            event_id=ev_id,
            store_id=s.ungranted_store,
            recorded_by=s.pharmacist_id,
            recorded_at=dt_str,
        )

    # 1. 既定ページサイズ50で1ページ目50件・has_next=True・最新受付が先頭。
    p1 = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, page=1, page_size=50)
    assert p1.status_code == 200, p1.text
    b1 = p1.json()
    assert b1["total_count"] == 55
    assert b1["page"] == 1
    assert b1["page_size"] == 50
    assert b1["has_next"] is True
    assert len(b1["items"]) == 50
    assert b1["items"][0]["id"] == "rem-page-054"

    # 2. 2ページ目は残り5件・has_next=False・最古受付が末尾。
    p2 = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, page=2, page_size=50)
    assert p2.status_code == 200, p2.text
    b2 = p2.json()
    assert b2["total_count"] == 55
    assert b2["page"] == 2
    assert b2["page_size"] == 50
    assert b2["has_next"] is False
    assert len(b2["items"]) == 5
    assert b2["items"][-1]["id"] == "rem-page-000"

    # 3. 50超過の page_size=51 / 100・0以下・page=0 は 422 で拒否される。
    for kwargs in (
        {"page": 1, "page_size": 51},
        {"page": 1, "page_size": 100},
        {"page": 1, "page_size": 0},
        {"page": 0, "page_size": 10},
    ):
        rejected = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, **kwargs)
        assert rejected.status_code == 422, f"{kwargs}: {rejected.text}"


def test_remaining_medications_hides_forbidden_identifiers_and_writes_safe_audit_logs(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-06 / INV-E6: 応答・ヘッダ・監査ログに禁止識別子・患者名・臨床生値を露出しない。"""
    s = detail_scenario
    internal_patient_id = "p-secret-831-internal"
    patient_ref = "pat_831000000007"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="残薬 秘匿花子",
        full_name_kana="ザンヤク ヒトクハナコ",
        address="東京都秘匿区8-3-1",
        phone="03-8310-0000",
    )
    with _database(s.db_path) as conn:
        conn.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="rececon",
                ref_a="RECECON-SECRET-831",
                ref_b="HEAD-SECRET-831",
                patient_id=internal_patient_id,
                created_at="2027-01-10T00:00:00+00:00",
            )
        )
        conn.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="insurance",
                ref_a="INS-SYM-SECRET-831",
                ref_b="INS-NUM-SECRET-831",
                patient_id=internal_patient_id,
                created_at="2027-01-10T00:00:00+00:00",
            )
        )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-sec-831",
        public_ref="cev_831000000070",
        patient_id=internal_patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    secret_qty = "臨床秘密残薬数-831"
    secret_reason = "臨床秘密理由-831"
    secret_plan = "臨床秘密次回計画-831"
    reg = _register_remaining_medication(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_831000000070",
            "confirmed": True,
            "has_remaining": True,
            "remaining_quantity": secret_qty,
            "reason": secret_reason,
            "next_confirmation_plan": secret_plan,
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.headers.get("cache-control") == "private, no-store"
    record_id = reg.json()["id"]

    listed = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    assert listed.headers.get("cache-control") == "private, no-store"

    forbidden_keys = (
        "patient_id",
        "event_id",
        "rececon_patient_no",
        "head_number",
        "insurance_symbol",
        "insurance_number",
    )
    forbidden_secrets = (
        internal_patient_id,
        "RECECON-SECRET-831",
        "HEAD-SECRET-831",
        "INS-SYM-SECRET-831",
        "INS-NUM-SECRET-831",
        "東京都秘匿区8-3-1",
        "03-8310-0000",
    )
    for res in (reg, listed):
        data = res.json()
        for key in forbidden_keys:
            assert key not in data
        if "items" in data:
            for item in data["items"]:
                for key in forbidden_keys:
                    assert key not in item
        for secret in forbidden_secrets:
            assert secret not in res.text

    # INV-E6: 監査ログに禁止識別子・患者名・臨床生値を含めない。
    with _database(s.db_path) as conn:
        logs = tenant_audit_logs_table
        rows = (
            conn.execute(
                select(logs).where(
                    logs.c.resource_type.in_(
                        (
                            "patient_remaining_medication",
                            "patient_remaining_medications",
                        )
                    )
                )
            )
            .mappings()
            .all()
        )
    by_type = {row["resource_type"]: row for row in rows}
    assert set(by_type) == {
        "patient_remaining_medication",
        "patient_remaining_medications",
    }
    assert by_type["patient_remaining_medication"]["operation_type"] == "create"
    assert by_type["patient_remaining_medication"]["resource_id"] == patient_ref
    assert by_type["patient_remaining_medication"]["patient_id"] is None
    assert by_type["patient_remaining_medication"]["outcome"] == "success"
    assert by_type["patient_remaining_medication"]["after_summary"] == {
        "remaining_medication_id": record_id,
        "reception_ref": "cev_831000000070",
        "confirmed": True,
        "has_remaining": True,
    }

    assert by_type["patient_remaining_medications"]["operation_type"] == "read"
    assert by_type["patient_remaining_medications"]["resource_id"] == patient_ref
    assert by_type["patient_remaining_medications"]["patient_id"] is None
    assert by_type["patient_remaining_medications"]["after_summary"] == {
        "page": 1,
        "page_size": 50,
        "returned_count": 1,
        "total_count": 1,
        "has_next": False,
    }
    for row in rows:
        serialized = str(dict(row))
        for secret in (
            *forbidden_secrets,
            "残薬 秘匿花子",
            secret_qty,
            secret_reason,
            secret_plan,
        ):
            assert secret not in serialized


def test_footer_settings_accepts_eight_items_including_remaining_medication_and_rejects_nine(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-C1 / INV-X1: 既定・法人・店舗・個人フッター設定8項目受理と9項目422拒否を
    検証する。"""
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

    eight_items = [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": True},
        {"key": "lab_result", "visible": True},
        {"key": "prescription_audit", "visible": True},
        {"key": "remaining_medication", "visible": False},
    ]
    nine_items = [*eight_items, {"key": "timeline", "visible": True}]

    corp_cur = s.admin.get(f"{_API}/settings/corporation")
    assert corp_cur.status_code == 200, corp_cur.text
    corp_saved = s.admin.put(
        f"{_API}/settings/corporation",
        json={
            "version": corp_cur.json()["local"]["version"],
            "checklists": corp_cur.json()["local"]["checklists"],
            "nsips_change_policy": corp_cur.json()["local"]["nsips_change_policy"],
            "footer_display": eight_items,
        },
    )
    assert corp_saved.status_code == 200, corp_saved.text
    assert corp_saved.json()["local"]["footer_display"] == eight_items
    assert (
        s.admin.put(
            f"{_API}/settings/corporation",
            json={
                "version": corp_saved.json()["local"]["version"],
                "checklists": corp_saved.json()["local"]["checklists"],
                "nsips_change_policy": corp_saved.json()["local"]["nsips_change_policy"],
                "footer_display": nine_items,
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
            "footer_display": eight_items,
        },
    )
    assert store_saved.status_code == 200, store_saved.text
    assert store_saved.json()["local"]["footer_display"] == eight_items
    assert (
        s.pharmacist.put(
            store_url,
            json={
                "version": store_saved.json()["local"]["version"],
                "checklists": store_saved.json()["local"]["checklists"],
                "nsips_change_policy": store_saved.json()["local"]["nsips_change_policy"],
                "footer_display": nine_items,
            },
        ).status_code
        == 422
    )

    personal_url = f"{_API}/settings/personal/footer"
    personal_saved = s.pharmacist.put(personal_url, json={"footer_display": eight_items})
    assert personal_saved.status_code == 200, personal_saved.text
    assert personal_saved.json()["footer_display"] == eight_items
    assert s.pharmacist.put(personal_url, json={"footer_display": nine_items}).status_code == 422


def test_remaining_medications_closed_store_without_view_contract_concealed_404_vs_open_store_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """#831 AC-04 / #996 AC-02・04: 閉店店舗の直接指定と記録の参照を隠蔽する。"""
    s = detail_scenario
    patient_id = "p-rem-closed-01"
    patient_ref = "pat_831000000060"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="閉店隠蔽 残薬",
        full_name_kana="ヘイテンインペイ ザンヤク",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-rem-closed-a",
        public_ref="cev_831000000060",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    # 閲覧契約（closed-view-option）を有効化せず閉店した自法人店舗へ直接指定する。
    closed_store = _register_store(s.app, "閉店閲覧契約なし店", "corp-a")
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_read", closed_store).status_code == 200
    )
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", closed_store).status_code
        == 200
    )
    s.app.state.store_commands.change_business_status(
        closed_store,
        ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15)),
    )
    _insert_remaining_medication_row(
        s.db_path,
        record_id="rem-996-visible",
        patient_id=patient_id,
        event_id="ev-rem-closed-a",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
        recorded_at="2027-01-12T02:00:00+00:00",
    )
    for sequence, store, label, day in (
        (61, s.ungranted_store, "ungranted", 13),
        (62, closed_store, "closed", 14),
    ):
        event_id = f"ev-rem-996-{label}"
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=event_id,
            public_ref=f"cev_8310000000{sequence}",
            patient_id=patient_id,
            store_id=store,
            occurred_at=f"2027-01-{day}T01:00:00+00:00",
            created_by=s.pharmacist_id,
        )
        _insert_remaining_medication_row(
            s.db_path,
            record_id=f"rem-996-{label}",
            patient_id=patient_id,
            event_id=event_id,
            store_id=store,
            recorded_by=s.pharmacist_id,
            recorded_at=f"2027-01-{day}T02:00:00+00:00",
            reason=f"残薬理由-{label}",
        )
    before = _remaining_medication_rows(s.db_path, patient_id)
    payload = {"reception_ref": "cev_831000000062", "confirmed": True, "has_remaining": False}
    visible_payload = {**payload, "reception_ref": "cev_831000000060"}

    unknown_store = "store-unknown"
    missing_list = _list_remaining_medications(s.pharmacist, unknown_store, patient_ref)
    missing_store_post = _register_remaining_medication(
        s.pharmacist, unknown_store, patient_ref, visible_payload
    )
    missing_reception_post = _register_remaining_medication(
        s.pharmacist, s.store_a, patient_ref, {**payload, "reception_ref": "cev_831999999999"}
    )

    # 直接指定と通常店舗経由の参照を、それぞれ不存在の応答と比較する。
    for hidden, missing in (
        (_list_remaining_medications(s.pharmacist, closed_store, patient_ref), missing_list),
        (
            _register_remaining_medication(
                s.pharmacist, closed_store, patient_ref, visible_payload
            ),
            missing_store_post,
        ),
        (
            _register_remaining_medication(s.pharmacist, closed_store, patient_ref, payload),
            missing_store_post,
        ),
        (
            _register_remaining_medication(s.pharmacist, s.store_a, patient_ref, payload),
            missing_reception_post,
        ),
    ):
        assert_same_concealed_404(hidden, missing)

    # 通常店舗で薬歴権限だけが不足する場合は従来どおり403。
    assert (
        _list_remaining_medications(s.pharmacist, s.ungranted_store, patient_ref).status_code == 403
    )
    assert (
        _register_remaining_medication(
            s.pharmacist,
            s.ungranted_store,
            patient_ref,
            visible_payload,
        ).status_code
        == 403
    )

    assert _remaining_medication_rows(s.db_path, patient_id) == before

    listed = _list_remaining_medications(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert [item["id"] for item in body["items"]] == ["rem-996-visible"]
    assert body["total_count"] == 1
    assert body["has_next"] is False
    for secret in (
        "cev_831000000061",
        "cev_831000000062",
        "rem-996-ungranted",
        "rem-996-closed",
        "残薬理由-ungranted",
        "残薬理由-closed",
    ):
        assert secret not in listed.text

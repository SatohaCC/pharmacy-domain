"""NSIPS 取込仮構造（台帳・ファイル名判定・冪等・更新/削除・パーサ隔離・認可）の API 統合テスト。

対象: Issue #975（AC-01〜AC-07）、#998（再送・部分失敗・明示的再処理）。
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.clock import SystemClock
from app.infrastructure.persistence.database import (
    care_events_table,
    create_app_engine,
    nsips_import_files_table,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_api import (
    _API,
    _PATIENT,
    CareScenario,
    _grant,
    _login,
    _save,
    _staff,
)
from tests.integration.test_medication_history_api import (
    care as care,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_CSV_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)

_ROW_1 = (
    "R101,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-LEDGER-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)

_ROW_1_UPDATED = (
    "R101,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-LEDGER-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,14日,14,2026-02-01"
)


def _csv(*rows: str) -> str:
    return "\n".join([_CSV_HEADER, *rows]) + "\n"


def _post_csv(client: TestClient, store_id: str, payload: str, *, file_name: str | None = None):
    body: dict[str, object] = {"payload": payload}
    if file_name is not None:
        body["file_name"] = file_name
    return client.post(f"{_API}/stores/{store_id}/nsips-csv-import", json=body)


def _post_json(
    client: TestClient,
    store_id: str,
    *,
    patient_id: str = _PATIENT,
    receipt_id: str = "demo-ledger-001",
    received_at: str = "2026-02-01T10:00:00+09:00",
    file_name: str | None = None,
):
    payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": receipt_id,
            "patientId": patient_id,
            "receivedAt": received_at,
        }
    )
    body: dict[str, object] = {"patient_id": patient_id, "payload": payload}
    if file_name is not None:
        body["file_name"] = file_name
    return client.post(f"{_API}/stores/{store_id}/nsips-import", json=body)


def _confirm_event(care: CareScenario, event_id: str, *, draft_text: str) -> str:
    """下書き記録と保険薬剤師による確定を完了させ、確定日時文字列を返す。"""
    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": draft_text}},
    )
    assert draft.status_code == 200, draft.text
    confirmer_id, staff_id = _staff(care.admin, f"confirmer-{event_id[:8]}")
    today = datetime.now(JAPAN_TIME).date()
    qual = care.admin.post(
        f"/api/tenant/staff/{staff_id}/qualifications",
        json={
            "kind": "保険薬剤師",
            "identifier": f"QUAL-{event_id[:8]}",
            "experience_years": "2",
            "valid_from": (today - timedelta(days=2)).isoformat(),
            "valid_to": None,
        },
    )
    assert qual.status_code == 201, qual.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(confirmer, "corp-a", f"confirmer-{event_id[:8]}")
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    return str(confirmed.json()["id"])


def test_ac01_import_persists_ledger_with_raw_payload_and_target_event(
    care: CareScenario,
) -> None:
    """AC-01 / INV-E1: 取込台帳に全必須項目と生データ・対象受付が永続化される。"""
    payload = _csv(_ROW_1)
    response = _post_csv(care.writer, care.store_a, payload, file_name="A20260201001.csv")
    assert response.status_code == 200

    import_file_id = response.headers.get("X-Nsips-Import-File-Id")
    assert import_file_id, "応答ヘッダ X-Nsips-Import-File-Id が返却されること"
    event_id = response.json()["results"][0]["event_id"]

    ledger_res = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ledger_res.status_code == 200
    assert ledger_res.headers.get("Cache-Control") == "private, no-store"
    ledger = ledger_res.json()
    assert ledger["id"] == import_file_id
    assert ledger["store_id"] == care.store_a
    assert ledger["file_name"] == "A20260201001.csv"
    assert ledger["file_id"] == "20260201001"
    assert ledger["operation"] == "register"
    assert ledger["status"] == "applied"
    assert ledger["received_at"] is not None
    raw_payload_matches = ledger["raw_payload"] == payload
    assert raw_payload_matches
    assert ledger["target_event_id"] == event_id
    assert ledger["target_event_ids"] == [event_id]
    assert ledger["processed_at"] is not None
    failure_reason_cleared = ledger["failure_reason"] is None
    assert failure_reason_cleared
    assert ledger["retention_until"] is None


def test_ac02_unknown_filename_is_rejected_without_registering_event_or_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-02 / INV-T1 / INV-X1: 未知操作文字のファイル名は 422 で拒否され、登録誤認しない。"""
    csv_res = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="X20260201001.csv")
    assert csv_res.status_code == 422
    assert csv_res.json()["code"] == "NSIPS_INVALID_FILENAME"

    json_res = _post_json(care.writer, care.store_a, file_name="X20260201001.json")
    assert json_res.status_code == 422
    assert json_res.json()["code"] == "NSIPS_INVALID_FILENAME"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            event_count = conn.execute(
                sa.select(sa.func.count()).select_from(care_events_table)
            ).scalar_one()
            assert event_count == 0
    finally:
        engine.dispose()


def test_ac03_same_store_file_id_operation_resend_is_idempotent_and_other_store_is_independent(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-03 / INV-T1: 同一 (店舗, file_id, 操作) の再送は既存台帳結果を返し二重登録しない。"""
    first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201003.csv")
    assert first.status_code == 200
    first_import_id = first.headers.get("X-Nsips-Import-File-Id")
    assert first_import_id
    first_event_id = first.json()["results"][0]["event_id"]

    # 反証テスト: 内容が少し変わっていても同一 (店舗, file_id, 操作) の再送は冪等に既存結果を返す
    second = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="A20260201003.csv"
    )
    assert second.status_code == 200
    assert second.headers.get("X-Nsips-Import-File-Id") == first_import_id
    assert second.json()["results"][0]["event_id"] == first_event_id
    assert second.json()["results"][0]["applied"] == "skipped"
    assert second.json()["results"][0]["version"] == 1

    # 別店舗では同じ file_id・操作でも独立して登録できる
    other_store = _post_csv(care.writer, care.store_b, _csv(_ROW_1), file_name="A20260201003.csv")
    assert other_store.status_code == 200
    assert other_store.headers.get("X-Nsips-Import-File-Id") != first_import_id
    assert other_store.json()["results"][0]["event_id"] != first_event_id

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            store_a_events = conn.execute(
                sa.select(sa.func.count())
                .select_from(care_events_table)
                .where(care_events_table.c.store_id == care.store_a)
            ).scalar_one()
            assert store_a_events == 1
    finally:
        engine.dispose()


def test_csv_parallel_resend_preserves_persisted_receipt_event_mapping(
    care: CareScenario, store_access_db: Path
) -> None:
    """同じ登録キーを並行送信しても受付が重複せず、双方の応答が保存結果と一致する。"""
    payload = _csv(_ROW_1, _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002"))

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                _post_csv, care.writer, care.store_a, payload, file_name="A20260201004.csv"
            )
            for _ in range(2)
        ]
        res1, res2 = (future.result() for future in futures)

    assert res1.status_code == 200
    assert res2.status_code == 200
    ledger_id = res1.headers["X-Nsips-Import-File-Id"]
    assert res2.headers["X-Nsips-Import-File-Id"] == ledger_id

    ledgers = nsips_import_files_table
    events = care_events_table
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            stored = conn.execute(
                sa.select(ledgers.c.id, ledgers.c.result_receipts).where(
                    ledgers.c.tenant_id == "corp-a",
                    ledgers.c.store_id == care.store_a,
                    ledgers.c.file_id == "20260201004",
                    ledgers.c.operation == "register",
                )
            ).one()
            persisted_events = conn.execute(
                sa.select(events.c.source_receipt_id, events.c.id)
                .where(events.c.tenant_id == "corp-a", events.c.store_id == care.store_a)
                .order_by(events.c.source_receipt_id)
            ).all()
    finally:
        engine.dispose()

    assert stored.id == ledger_id
    assert [row.source_receipt_id for row in persisted_events] == [
        "RCPT-LEDGER-001",
        "RCPT-LEDGER-002",
    ]
    expected = [
        {"receipt_id": row.source_receipt_id, "event_id": row.id} for row in persisted_events
    ]
    assert stored.result_receipts == expected
    for response in (res1, res2):
        assert [
            {"receipt_id": item["receipt_id"], "event_id": item["event_id"]}
            for item in response.json()["results"]
        ] == expected
    ledger = _get_ledger(care, ledger_id)
    assert ledger["status"] == "applied"
    assert set(ledger["target_event_ids"]) == {row.id for row in persisted_events}
    assert ledger["target_event_id"] == persisted_events[0].id


def test_ac04_update_and_delete_reflect_on_applied_registration_without_rewriting_history(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-04: U/D は適用済み登録の対象受付へ反映し、確定済み薬歴本体は書き換えない。"""
    # 準備: A で登録し、下書き・確定を行う
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201010.csv")
    assert reg.status_code == 200
    result = reg.json()["results"][0]
    event_id = result["event_id"]
    patient_id = result["patient_id"]
    _confirm_event(care, event_id, draft_text="確定済みの薬剤師記載")

    before_history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    )
    assert before_history.status_code == 200, before_history.text
    confirmed_at_before = before_history.json()["events"][0]["confirmed_at"]
    assert confirmed_at_before is not None

    # 操作 1: U で同一 file_id を更新する
    upd = _post_csv(care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="U20260201010.csv")
    assert upd.status_code == 200
    upd_import_id = upd.headers.get("X-Nsips-Import-File-Id")
    assert upd_import_id
    assert upd.json()["results"][0]["event_id"] == event_id

    upd_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{upd_import_id}"
    ).json()
    assert upd_ledger["operation"] == "update"
    assert upd_ledger["status"] == "applied"
    assert upd_ledger["target_event_id"] == event_id

    after_upd = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    ).json()["events"][0]
    # 薬歴本体（下書き・確定日時）は書き換わらず、NSIPS 更新状態のみ反映される
    assert after_upd["draft"] == {"SOAP": "確定済みの薬剤師記載"}
    assert after_upd["confirmed_at"] == confirmed_at_before
    assert after_upd["reopen_pending"] is True

    # 操作 2: D で同一 file_id を削除（受付紐付け解除）する
    deleted = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="D20260201010.csv"
    )
    assert deleted.status_code == 200
    del_import_id = deleted.headers.get("X-Nsips-Import-File-Id")
    assert del_import_id

    del_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{del_import_id}"
    ).json()
    assert del_ledger["operation"] == "delete"
    assert del_ledger["status"] == "applied"
    assert del_ledger["target_event_id"] == event_id

    # 検証: source_receipt_id の紐付けのみ解除され、薬歴本体は残る
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = conn.execute(
                sa.select(care_events_table).where(care_events_table.c.id == event_id)
            ).one()
            assert row.source_receipt_id is None
    finally:
        engine.dispose()

    after_del = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    ).json()["events"]
    assert len(after_del) == 1
    assert after_del[0]["draft"] == {"SOAP": "確定済みの薬剤師記載"}
    assert after_del[0]["confirmed_at"] == confirmed_at_before


def test_ac04_bulk_registers_first_and_updates_when_registration_already_applied(
    care: CareScenario,
) -> None:
    """AC-04: B（一括）は初回なら登録、適用済み登録がある場合は更新として扱う。"""
    # 初回 B -> 登録
    bulk_first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="B20260201020.csv")
    assert bulk_first.status_code == 200
    bulk_first_id = bulk_first.headers.get("X-Nsips-Import-File-Id")
    assert bulk_first_id
    bulk_event_id = bulk_first.json()["results"][0]["event_id"]
    bulk_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_first_id}"
    ).json()
    assert bulk_ledger["operation"] == "bulk"
    assert bulk_ledger["status"] == "applied"
    assert bulk_ledger["target_event_id"] == bulk_event_id

    # A 登録済みに対して同一 file_id で B -> 更新
    row_other = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    row_other_upd = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    reg = _post_csv(care.writer, care.store_a, _csv(row_other), file_name="A20260201021.csv")
    assert reg.status_code == 200
    reg_event_id = reg.json()["results"][0]["event_id"]

    bulk_update = _post_csv(
        care.writer, care.store_a, _csv(row_other_upd), file_name="B20260201021.csv"
    )
    assert bulk_update.status_code == 200
    bulk_upd_id = bulk_update.headers.get("X-Nsips-Import-File-Id")
    assert bulk_upd_id
    assert bulk_update.json()["results"][0]["event_id"] == reg_event_id
    assert bulk_update.json()["results"][0]["applied"] == "overwrote"


def test_ac04_missing_target_for_update_or_delete_records_failed_ledger_and_supports_reprocess(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-04 / INV-E1 / T1 / X1: 対象未特定の U/D は失敗台帳を残し生データ再処理できる。"""
    # 反証テスト: 未登録 file_id への U は 404 で拒否され、失敗台帳が生データ付きで永続化される
    upd_payload = _csv(_ROW_1_UPDATED)
    missing_u = _post_csv(care.writer, care.store_a, upd_payload, file_name="U20260201099.csv")
    assert missing_u.status_code == 404
    assert missing_u.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_u_id = missing_u.json()["details"]["import_file_id"]
    assert isinstance(failed_u_id, str) and failed_u_id

    failed_u_ledger = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_u_id}")
    assert failed_u_ledger.status_code == 200
    u_body = failed_u_ledger.json()
    assert u_body["operation"] == "update"
    assert u_body["status"] == "failed"
    raw_payload_matches = u_body["raw_payload"] == upd_payload
    assert raw_payload_matches
    assert u_body["target_event_id"] is None
    failure_reason_present = bool(u_body["failure_reason"])
    assert failure_reason_present
    failure_reason_excludes_patient = "山田 花子" not in u_body["failure_reason"]
    assert failure_reason_excludes_patient

    # 反証テスト: 未登録 file_id への D も 404＋失敗台帳永続化
    missing_d = _post_csv(care.writer, care.store_a, upd_payload, file_name="D20260201098.csv")
    assert missing_d.status_code == 404
    assert missing_d.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_d_id = missing_d.json()["details"]["import_file_id"]
    d_body = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_d_id}").json()
    assert d_body["operation"] == "delete"
    assert d_body["status"] == "failed"

    # 受付は一切作成されていない
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            assert (
                conn.execute(sa.select(sa.func.count()).select_from(care_events_table)).scalar_one()
                == 0
            )
    finally:
        engine.dispose()

    # 追って A が届いたあと、生データを再送せずに失敗台帳から再処理できる
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201099.csv")
    assert reg.status_code == 200
    reg_event_id = reg.json()["results"][0]["event_id"]

    reprocessed = care.app.state.nsips_import_service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_u_id
    )
    assert reprocessed.status == "applied"
    assert reprocessed.target_event_id == reg_event_id
    failure_reason_cleared = reprocessed.failure_reason is None
    assert failure_reason_cleared
    assert reprocessed.processed_at is not None


def test_ac05_unregistered_csv_column_count_fails_with_422_and_persists_failed_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-05 / INV-E1 / X1: 未登録の CSV 列数は 422 形式エラー＋失敗台帳記録・生データ非露出。"""
    bad_csv = "c1,c2,c3,c4,c5\nSENSITIVE-PATIENT-NAME-秘密,v2,v3,v4,v5\n"
    response = _post_csv(care.writer, care.store_a, bad_csv, file_name="A20260201050.csv")

    assert response.status_code == 422
    assert response.json()["code"] == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    error_excludes_patient = "SENSITIVE-PATIENT-NAME-秘密" not in response.text
    assert error_excludes_patient
    import_file_id = response.json()["details"]["import_file_id"]

    ledger_res = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ledger_res.status_code == 200
    ledger = ledger_res.json()
    assert ledger["status"] == "failed"
    raw_payload_matches = ledger["raw_payload"] == bad_csv
    assert raw_payload_matches
    failure_reason_present = bool(ledger["failure_reason"])
    assert failure_reason_present
    failure_reason_excludes_patient = "SENSITIVE-PATIENT-NAME-秘密" not in ledger["failure_reason"]
    assert failure_reason_excludes_patient
    assert ledger["target_event_id"] is None

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            assert (
                conn.execute(sa.select(sa.func.count()).select_from(care_events_table)).scalar_one()
                == 0
            )
    finally:
        engine.dispose()


def test_ac06_legacy_file_name_omitted_imports_also_record_ledger_entries(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-06: file_name 省略の既存 demo JSON/CSV 経路も台帳経路へ一本化される。"""
    json_res = _post_json(care.writer, care.store_a, receipt_id="legacy-json-001")
    assert json_res.status_code == 200
    assert json_res.headers.get("X-Nsips-Import-File-Id")
    # 既存 EventVersion の JSON 契約を崩さない
    assert set(json_res.json().keys()) == {"id", "version"}

    csv_res = _post_csv(care.writer, care.store_a, _csv(_ROW_1))
    assert csv_res.status_code == 200
    assert csv_res.headers.get("X-Nsips-Import-File-Id")

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            count = conn.execute(
                sa.text("SELECT COUNT(*) FROM nsips_import_files WHERE store_id = :store_id"),
                {"store_id": care.store_a},
            ).scalar_one()
            assert count == 2
    finally:
        engine.dispose()


def test_ac07_authorization_and_concealed_404_for_import_and_ledger_read(
    care: CareScenario,
) -> None:
    """AC-07 / INV-A1 / X1: 取込と台帳閲覧の認可境界・隠蔽 404/403・生データ非露出を検証する。"""
    # 準備: store_a に機密マーカー入り生データを含む台帳を作成する
    payload = _csv(_ROW_1.replace("山田 花子", "秘密患者 花子"))
    created = _post_csv(care.writer, care.store_a, payload, file_name="A20260201070.csv")
    assert created.status_code == 200
    import_file_id = created.headers.get("X-Nsips-Import-File-Id")
    assert import_file_id

    # 1. 未認証 -> 401
    anonymous = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    anon_get = anonymous.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert anon_get.status_code == 401
    anonymous_response_excludes_patient = "秘密患者 花子" not in anon_get.text
    assert anonymous_response_excludes_patient

    # 2. 自法人・閲覧権限なし（記載権限のみ）-> 403、生データ非露出
    write_only_id, _ = _staff(care.admin, "nsips-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    write_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(write_only, "corp-a", "nsips-write-only")
    wo_res = write_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert wo_res.status_code == 403
    write_only_response_excludes_patient = "秘密患者 花子" not in wo_res.text
    assert write_only_response_excludes_patient

    # 3. 自法人・店舗管理者単独（閲覧権限なし）-> 403
    store_admin_id, _ = _staff(care.admin, "nsips-store-admin")
    assert (
        care.admin.put(
            f"/api/tenant/access/accounts/{store_admin_id}/store-admins/{care.store_a}"
        ).status_code
        == 200
    )
    store_admin = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(store_admin, "corp-a", "nsips-store-admin")
    sa_res = store_admin.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert sa_res.status_code == 403
    store_admin_response_excludes_patient = "秘密患者 花子" not in sa_res.text
    assert store_admin_response_excludes_patient

    # 4. 自法人・閲覧権限のみの職員は台帳閲覧可（200）だが、取込は拒否（403）
    read_only_id, _ = _staff(care.admin, "nsips-read-only")
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_a).status_code == 200
    )
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_b).status_code == 200
    )
    read_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(read_only, "corp-a", "nsips-read-only")
    ro_get = read_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ro_get.status_code == 200
    raw_payload_matches = ro_get.json()["raw_payload"] == payload
    assert raw_payload_matches
    ro_post = _post_csv(read_only, care.store_a, payload, file_name="A20260201071.csv")
    assert ro_post.status_code == 403

    # 5. 自法人・別店舗 URL 経由での他店舗台帳参照 -> 隠蔽 404、生データ非露出
    cross_store = read_only.get(f"{_API}/stores/{care.store_b}/nsips-imports/{import_file_id}")
    assert cross_store.status_code == 404
    cross_store_response_excludes_patient = "秘密患者 花子" not in cross_store.text
    assert cross_store_response_excludes_patient

    # 6. 他法人からの台帳閲覧 -> 隠蔽 404、生データ非露出（取込は既存契約どおり 403）
    foreign_get = care.tenant_b.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert foreign_get.status_code == 404
    foreign_response_excludes_patient = "秘密患者 花子" not in foreign_get.text
    assert foreign_response_excludes_patient
    foreign_post = _post_csv(care.tenant_b, care.store_a, payload, file_name="A20260201072.csv")
    assert foreign_post.status_code == 403

    # 7. 存在しない台帳 ID -> 404
    not_found = read_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/non-existent-id")
    assert not_found.status_code == 404


def _history_event(care: CareScenario, patient_id: str, event_id: str) -> dict[str, Any]:
    res = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    )
    assert res.status_code == 200
    for event in res.json()["events"]:
        if event["id"] == event_id:
            return cast(dict[str, Any], event)
    raise AssertionError(f"イベントが履歴に見つかりません: {event_id}")


def _event_row(store_access_db: Path, event_id: str):
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(care_events_table).where(care_events_table.c.id == event_id)
            ).one()
    finally:
        engine.dispose()


def _get_ledger(care: CareScenario, ledger_id: str) -> dict[str, Any]:
    response = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}")
    assert response.status_code == 200
    return cast(dict[str, Any], response.json())


def _ledger_row(store_access_db: Path, ledger_id: str):
    ledger = nsips_import_files_table
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    ledger.c.result_receipts, ledger.c.failure_code, ledger.c.failure_details
                ).where(ledger.c.id == ledger_id)
            ).one()
    finally:
        engine.dispose()


def _successful_update_audit_ids(
    store_access_db: Path, store_id: str, resource_type: str, *event_ids: str
) -> set[str]:
    logs = tenant_audit_logs_table
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return set(
                conn.scalars(
                    sa.select(logs.c.id).where(
                        logs.c.tenant_id == "corp-a",
                        logs.c.store_id == store_id,
                        logs.c.resource_type == resource_type,
                        logs.c.resource_id.in_(event_ids),
                        logs.c.operation_type == "update",
                        logs.c.outcome == "success",
                    )
                )
            )
    finally:
        engine.dispose()


def test_csv_update_with_unknown_receipt_rolls_back_all_receipt_changes(
    care: CareScenario, store_access_db: Path
) -> None:
    """後続行で失敗すると受付変更と成功監査が取り消され、失敗台帳が残る。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A20260201101.csv")
    assert reg.status_code == 200
    event1 = reg.json()["results"][0]["event_id"]
    event2 = reg.json()["results"][1]["event_id"]
    before1 = _event_row(store_access_db, event1)
    before2 = _event_row(store_access_db, event2)
    audit_type = "care_event_nsips_csv_import"
    audit_before = _successful_update_audit_ids(
        store_access_db, care.store_a, audit_type, event1, event2
    )

    unknown_row = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-UNKNOWN-999")
    upd_payload = _csv(_ROW_1_UPDATED, unknown_row)
    upd = _post_csv(care.writer, care.store_a, upd_payload, file_name="U20260201101.csv")

    assert upd.status_code == 404
    assert upd.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failure_detail_matches = upd.json()["detail"] == "更新対象の適用済み登録が見つかりません。"
    assert failure_detail_matches
    failed_id = upd.json()["details"]["import_file_id"]

    for before in (before1, before2):
        after = _event_row(store_access_db, before.id)
        assert after.version == before.version
        assert after.nsips_receipt_version == before.nsips_receipt_version
        assert after.source_content_hash == before.source_content_hash
        assert after.source_receipt_id == before.source_receipt_id
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event1, event2)
        == audit_before
    )

    ledger = _get_ledger(care, failed_id)
    assert ledger["id"] == failed_id
    assert ledger["status"] == "failed"
    assert ledger["operation"] == "update"
    failure_reason_matches = ledger["failure_reason"] == "更新対象の適用済み登録が見つかりません。"
    assert failure_reason_matches
    assert ledger["target_event_id"] is None
    assert ledger["target_event_ids"] == []
    stored = _ledger_row(store_access_db, failed_id)
    assert stored.failure_code == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failure_details_match = stored.failure_details == {
        "kind": "not_found",
        "row_errors": [],
        "column_count": None,
    }
    assert failure_details_match
    raw_payload_matches = ledger["raw_payload"] == upd_payload
    assert raw_payload_matches


def test_failed_key_resend_returns_existing_failure_without_reprocessing_new_body(
    care: CareScenario, store_access_db: Path
) -> None:
    """Blocking2: 失敗済みキーの再送は既存失敗結果を返し、再送本文で再処理しない。"""
    # CSV: 対象未特定で失敗した U キーへ、登録後に本文を変えて再送しても既存失敗が返る
    upd_payload = _csv(_ROW_1_UPDATED)
    missing_u = _post_csv(care.writer, care.store_a, upd_payload, file_name="U20260201102.csv")
    assert missing_u.status_code == 404
    missing_error = missing_u.json()
    assert missing_error["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_u_id = missing_error["details"]["import_file_id"]

    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201102.csv")
    assert reg.status_code == 200

    resend_u = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="U20260201102.csv")
    assert resend_u.status_code == missing_u.status_code
    assert resend_u.json()["code"] == missing_error["code"]
    assert resend_u.json()["details"]["import_file_id"] == failed_u_id
    update_failure_detail_matches = resend_u.json()["detail"] == missing_error["detail"]
    assert update_failure_detail_matches
    u_ledger = _get_ledger(care, failed_u_id)
    assert u_ledger["status"] == "failed"
    update_failure_reason_matches = u_ledger["failure_reason"] == missing_error["detail"]
    assert update_failure_reason_matches
    original_u_preserved = u_ledger["raw_payload"] == upd_payload
    assert original_u_preserved

    # CSV: 形式エラーで失敗したキーへ正しい本文を再送しても既存失敗が返り受付は作られない
    bad_csv = "c1,c2,c3,c4,c5\nv1,v2,v3,v4,v5\n"
    bad = _post_csv(care.writer, care.store_a, bad_csv, file_name="A20260201103.csv")
    assert bad.status_code == 422
    bad_error = bad.json()
    assert bad_error["code"] == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    failed_bad_id = bad_error["details"]["import_file_id"]
    assert bad_error["details"]["column_count"] == 5

    resend_bad = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201103.csv")
    assert resend_bad.status_code == bad.status_code
    assert resend_bad.json()["code"] == bad_error["code"]
    assert resend_bad.json()["details"]["import_file_id"] == failed_bad_id
    assert resend_bad.json()["details"]["column_count"] == bad_error["details"]["column_count"]
    invalid_csv_failure_detail_matches = resend_bad.json()["detail"] == bad_error["detail"]
    assert invalid_csv_failure_detail_matches
    bad_ledger = _get_ledger(care, failed_bad_id)
    assert bad_ledger["status"] == "failed"
    original_bad_preserved = bad_ledger["raw_payload"] == bad_csv
    assert original_bad_preserved

    # JSON: 対象未特定で失敗した U キーの再送も既存失敗を返す
    missing_json_u = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        file_name="U20260201104.json",
    )
    assert missing_json_u.status_code == 404
    missing_json_error = missing_json_u.json()
    assert missing_json_error["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_json_u_id = missing_json_error["details"]["import_file_id"]

    json_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        file_name="A20260201104.json",
    )
    assert json_reg.status_code == 200

    resend_json_u = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        received_at="2026-02-02T10:00:00+09:00",
        file_name="U20260201104.json",
    )
    assert resend_json_u.status_code == missing_json_u.status_code
    assert resend_json_u.json()["code"] == missing_json_error["code"]
    assert resend_json_u.json()["details"]["import_file_id"] == failed_json_u_id
    json_failure_detail_matches = resend_json_u.json()["detail"] == missing_json_error["detail"]
    assert json_failure_detail_matches


def test_applied_csv_resend_response_comes_from_stored_result_not_resend_body(
    care: CareScenario,
) -> None:
    """Blocking3: 適用済CSV再送の応答は保存結果から組み立て、再送本文に依存しない。"""
    first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201110.csv")
    assert first.status_code == 200
    first_event_id = first.json()["results"][0]["event_id"]

    # 未登録列数の本文を再送しても、保存済み結果（受付番号・イベント・版）が返る
    garbage = _post_csv(care.writer, care.store_a, "x,y,z\n1,2,3\n", file_name="A20260201110.csv")
    assert garbage.status_code == 200
    result = garbage.json()["results"][0]
    assert result["receipt_id"] == "RCPT-LEDGER-001"
    assert result["event_id"] == first_event_id
    assert result["applied"] == "skipped"
    assert result["version"] == 1

    # 別受付番号の本文を再送しても、応答の受付番号は保存済みのものになる
    other_row = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-999")
    other = _post_csv(care.writer, care.store_a, _csv(other_row), file_name="A20260201110.csv")
    assert other.status_code == 200
    assert other.json()["results"][0]["receipt_id"] == "RCPT-LEDGER-001"
    assert other.json()["results"][0]["event_id"] == first_event_id


def test_bulk_partial_update_then_delete_unlinks_all_registered_receipts(
    care: CareScenario, store_access_db: Path
) -> None:
    """Blocking4: 一部受付のみのBで更新しても、後続のDは登録全体の紐付けを解除できる。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A20260201120.csv")
    assert reg.status_code == 200
    event1 = reg.json()["results"][0]["event_id"]
    event2 = reg.json()["results"][1]["event_id"]

    bulk_partial = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="B20260201120.csv"
    )
    assert bulk_partial.status_code == 200
    assert len(bulk_partial.json()["results"]) == 1
    assert bulk_partial.json()["results"][0]["event_id"] == event1

    deleted = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="D20260201120.csv"
    )
    assert deleted.status_code == 200
    del_ledger_id = deleted.headers.get("X-Nsips-Import-File-Id")
    assert del_ledger_id
    del_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{del_ledger_id}"
    ).json()
    assert set(del_ledger["target_event_ids"]) == {event1, event2}

    assert _event_row(store_access_db, event1).source_receipt_id is None
    assert _event_row(store_access_db, event2).source_receipt_id is None


def test_json_update_reflects_received_at_and_patient_mismatch_never_mutates(
    care: CareScenario, store_access_db: Path
) -> None:
    """Blocking5: JSON更新は受付日時を反映し、患者不一致の更新・削除は受付を変更しない。"""
    first_at = "2026-02-01T10:00:00+09:00"
    second_at = "2026-02-03T10:00:00+09:00"
    reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01130",
        received_at=first_at,
        file_name="A20260201130.json",
    )
    assert reg.status_code == 200
    event_id = reg.json()["id"]
    before = _history_event(care, _PATIENT, event_id)
    assert datetime.fromisoformat(before["occurred_at"]) == datetime.fromisoformat(first_at)

    upd = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01130",
        received_at=second_at,
        file_name="U20260201130.json",
    )
    assert upd.status_code == 200
    after_upd = _history_event(care, _PATIENT, event_id)
    assert datetime.fromisoformat(after_upd["occurred_at"]) == datetime.fromisoformat(second_at)
    assert after_upd["version"] == before["version"] + 1

    # 別 file_id で患者不一致の更新（パラメータ患者が登録患者と異なる）を試みる
    reg2 = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01131",
        received_at=first_at,
        file_name="A20260201131.json",
    )
    assert reg2.status_code == 200
    event2_id = reg2.json()["id"]
    before2 = _history_event(care, _PATIENT, event2_id)

    param_mismatch = _post_json(
        care.writer,
        care.store_a,
        patient_id="another-patient",
        receipt_id="demo-ledger-01131",
        received_at=second_at,
        file_name="U20260201131.json",
    )
    assert param_mismatch.status_code == 409
    after_mismatch = _history_event(care, _PATIENT, event2_id)
    assert after_mismatch["occurred_at"] == before2["occurred_at"]
    assert after_mismatch["version"] == before2["version"]

    # 本文患者とパラメータ患者の不一致も受付を変更しない
    payload_mismatch = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json={
            "patient_id": _PATIENT,
            "payload": json.dumps(
                {
                    "format": "pharmacy-demo-nsips/v1",
                    "receiptId": "demo-ledger-01131",
                    "patientId": "another-patient",
                    "receivedAt": second_at,
                }
            ),
            "file_name": "U20260201131.json",
        },
    )
    assert payload_mismatch.status_code == 422
    after_payload_mismatch = _history_event(care, _PATIENT, event2_id)
    assert after_payload_mismatch["occurred_at"] == before2["occurred_at"]
    assert after_payload_mismatch["version"] == before2["version"]

    # 患者不一致の削除は紐付けを解除しない
    del_mismatch = _post_json(
        care.writer,
        care.store_a,
        patient_id="another-patient",
        receipt_id="demo-ledger-01131",
        received_at=first_at,
        file_name="D20260201131.json",
    )
    assert del_mismatch.status_code == 409
    assert _event_row(store_access_db, event2_id).source_receipt_id == "demo-ledger-01131"

    # 正しい患者での削除は紐付けのみ解除する
    dele = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01131",
        received_at=first_at,
        file_name="D20260201131.json",
    )
    assert dele.status_code == 200
    assert _event_row(store_access_db, event2_id).source_receipt_id is None


def test_reprocess_uses_stored_format_and_patient_and_strips_raw_without_read_permission(
    care: CareScenario,
) -> None:
    """Blocking6: 再処理は保持した形式・患者を使い、生データは閲覧権限ありのみ公開する。"""
    service = care.app.state.nsips_import_service

    # JSON: 本文に患者IDが無くても、初回受信時の患者パラメータで再処理できる
    json_payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": "demo-ledger-01140",
            "receivedAt": "2026-02-01T10:00:00+09:00",
        }
    )
    missing_json_u = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json={
            "patient_id": _PATIENT,
            "payload": json_payload,
            "file_name": "U20260201140.json",
        },
    )
    assert missing_json_u.status_code == 404
    failed_json_u_id = missing_json_u.json()["details"]["import_file_id"]

    json_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01140",
        file_name="A20260201140.json",
    )
    assert json_reg.status_code == 200

    reprocessed_json = service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_json_u_id
    )
    assert reprocessed_json.status == "applied"
    assert reprocessed_json.target_event_id == json_reg.json()["id"]
    json_payload_matches = reprocessed_json.raw_payload == json_payload
    assert json_payload_matches

    # CSV: 拡張子なしファイル名でも、初回受信時の形式で再処理できる
    upd_payload = _csv(_ROW_1_UPDATED)
    missing_csv_u = _post_csv(care.writer, care.store_a, upd_payload, file_name="U20260201141")
    assert missing_csv_u.status_code == 404
    failed_csv_u_id = missing_csv_u.json()["details"]["import_file_id"]

    csv_reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201141.csv")
    assert csv_reg.status_code == 200

    reprocessed_csv = service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_csv_u_id
    )
    assert reprocessed_csv.status == "applied"
    assert reprocessed_csv.target_event_id == csv_reg.json()["results"][0]["event_id"]
    csv_payload_matches = reprocessed_csv.raw_payload == upd_payload
    assert csv_payload_matches

    # 閲覧権限のない記載担当の再処理結果には生データを含めない
    upd_payload2 = _csv(_ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-142"))
    missing_u2 = _post_csv(care.writer, care.store_a, upd_payload2, file_name="U20260201142.csv")
    assert missing_u2.status_code == 404
    failed_u2_id = missing_u2.json()["details"]["import_file_id"]

    reg2 = _post_csv(
        care.writer,
        care.store_a,
        _csv(_ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-142")),
        file_name="A20260201142.csv",
    )
    assert reg2.status_code == 200

    write_only_id, _ = _staff(care.admin, "nsips-reprocess-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    stripped = service.reprocess_nsips_import_file(
        write_only_id, "corp-a", care.store_a, failed_u2_id
    )
    assert stripped.status == "applied"
    raw_payload_redacted = stripped.raw_payload == ""
    assert raw_payload_redacted


def test_csv_oversized_field_becomes_422_with_failed_ledger(
    care: CareScenario,
) -> None:
    """Blocking7: CSV構文エラー（フィールド上限超過）は500でなく422となり、失敗台帳が残る。"""
    payload = _csv(_ROW_1.replace("東京都新宿区1-2-3", "x" * 200_000))
    response = _post_csv(care.writer, care.store_a, payload, file_name="A20260201150.csv")
    assert response.status_code == 422
    assert response.json()["code"] == "NSIPS_CSV_INVALID"
    error_excludes_patient = "山田 花子" not in response.text
    assert error_excludes_patient
    failed_id = response.json()["details"]["import_file_id"]

    ledger = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_id}").json()
    assert ledger["status"] == "failed"
    raw_payload_matches = ledger["raw_payload"] == payload
    assert raw_payload_matches


def test_ledger_get_denied_responses_carry_no_store_header(care: CareScenario) -> None:
    """要対応: 単件台帳GETの拒否応答（401/403/404）にも private, no-store が付く。"""
    created = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201160.csv")
    assert created.status_code == 200
    import_file_id = created.headers.get("X-Nsips-Import-File-Id")
    assert import_file_id

    anonymous = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    anon_get = anonymous.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert anon_get.status_code == 401
    assert anon_get.headers.get("Cache-Control") == "private, no-store"

    write_only_id, _ = _staff(care.admin, "nsips-get-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    write_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(write_only, "corp-a", "nsips-get-write-only")
    wo_res = write_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert wo_res.status_code == 403
    assert wo_res.headers.get("Cache-Control") == "private, no-store"

    foreign = care.tenant_b.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert foreign.status_code == 404
    assert foreign.headers.get("Cache-Control") == "private, no-store"

    not_found = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/non-existent-id")
    assert not_found.status_code == 404
    assert not_found.headers.get("Cache-Control") == "private, no-store"


def test_csv_partial_update_and_reordered_resend_keep_receipt_event_mapping(
    care: CareScenario, store_access_db: Path
) -> None:
    """部分更新の応答は更新した受付に限られ、削除では登録全体の連携を解除する。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    row2_upd = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A20260201201.csv")
    assert reg.status_code == 200
    registration_id = reg.headers["X-Nsips-Import-File-Id"]
    first, second = reg.json()["results"]
    event1, event2 = first["event_id"], second["event_id"]
    assert event1 != event2
    drafts = {event1: {"SOAP": "一件目の下書き"}, event2: {"SOAP": "二件目の下書き"}}
    for result in (first, second):
        draft = care.writer.put(
            f"{_API}/stores/{care.store_a}/events/{result['event_id']}/draft",
            json={"version": result["version"], "entries": drafts[result["event_id"]]},
        )
        assert draft.status_code == 200
    before1 = _event_row(store_access_db, event1)
    before2 = _event_row(store_access_db, event2)
    audit_type = "care_event_nsips_csv_import"
    audit_before1 = _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event1)
    audit_before2 = _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event2)

    # 一部受付のみの B 更新は該当 1 件だけ応答する
    bulk_partial = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="B20260201201.csv"
    )
    assert bulk_partial.status_code == 200
    bulk_import_id = bulk_partial.headers["X-Nsips-Import-File-Id"]
    partial_results = bulk_partial.json()["results"]
    assert len(partial_results) == 1
    assert partial_results[0]["receipt_id"] == "RCPT-LEDGER-001"
    assert partial_results[0]["event_id"] == event1
    assert partial_results[0]["applied"] == "overwrote"
    assert _ledger_row(store_access_db, bulk_import_id).result_receipts == [
        {"receipt_id": "RCPT-LEDGER-001", "event_id": event1}
    ]
    assert set(_get_ledger(care, bulk_import_id)["target_event_ids"]) == {event1, event2}
    updated = _event_row(store_access_db, event1)
    unchanged = _event_row(store_access_db, event2)
    assert updated.version == before1.version + 1 == partial_results[0]["version"]
    assert updated.source_content_hash != before1.source_content_hash
    assert unchanged.version == before2.version
    assert unchanged.source_content_hash == before2.source_content_hash
    audit_after1 = _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event1)
    assert audit_before1 < audit_after1
    assert len(audit_after1 - audit_before1) == 1
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event2)
        == audit_before2
    )

    # B キーの再送は本文の順序によらず保存時の受付別結果を返す
    resend_b = _post_csv(
        care.writer,
        care.store_a,
        _csv(row2_upd, _ROW_1_UPDATED),
        file_name="B20260201201.csv",
    )
    assert resend_b.status_code == 200
    assert resend_b.headers.get("X-Nsips-Import-File-Id") == bulk_import_id
    resent = resend_b.json()["results"]
    assert len(resent) == 1
    assert resent[0]["receipt_id"] == "RCPT-LEDGER-001"
    assert resent[0]["event_id"] == event1
    assert resent[0]["applied"] == "skipped"
    assert resent[0]["version"] == updated.version

    # A キーの再送も本文の順序によらず登録時の対応を返す
    resend_a = _post_csv(
        care.writer, care.store_a, _csv(row2, _ROW_1), file_name="A20260201201.csv"
    )
    assert resend_a.status_code == 200
    assert resend_a.headers["X-Nsips-Import-File-Id"] == registration_id
    resent_a = resend_a.json()["results"]
    assert [(item["receipt_id"], item["event_id"]) for item in resent_a] == [
        ("RCPT-LEDGER-001", event1),
        ("RCPT-LEDGER-002", event2),
    ]
    assert [item["version"] for item in resent_a] == [updated.version, unchanged.version]
    assert {item["applied"] for item in resent_a} == {"skipped"}
    for before in (updated, unchanged):
        after = _event_row(store_access_db, before.id)
        assert after.version == before.version
        assert after.source_content_hash == before.source_content_hash
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event1, event2)
        == audit_after1 | audit_before2
    )

    # D は削除本文の順序によらず登録時の対応で解除する
    deleted = _post_csv(
        care.writer,
        care.store_a,
        _csv(row2_upd, _ROW_1_UPDATED),
        file_name="D20260201201.csv",
    )
    assert deleted.status_code == 200
    assert [(item["receipt_id"], item["event_id"]) for item in deleted.json()["results"]] == [
        ("RCPT-LEDGER-001", event1),
        ("RCPT-LEDGER-002", event2),
    ]
    assert {item["applied"] for item in deleted.json()["results"]} == {"deleted"}
    for event_id, draft_entries in drafts.items():
        stored = _event_row(store_access_db, event_id)
        assert stored.source_receipt_id is None
        draft_preserved = stored.draft_entries == draft_entries
        assert draft_preserved


def test_failed_key_resend_returns_same_failure_after_time_advances(
    care: CareScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    """残存Blocking2: 失敗済みキーの再送は時刻を進めても同じ失敗を返す。"""
    now = datetime.now(JAPAN_TIME)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now)
    future_row = _ROW_1.replace(
        "RCPT-LEDGER-001,2026-02-01T10:00:00+09:00",
        f"RCPT-LEDGER-001,{(now + timedelta(seconds=120)).isoformat()}",
    )
    first = _post_csv(care.writer, care.store_a, _csv(future_row), file_name="A20260201202.csv")
    assert first.status_code == 422
    assert first.json()["code"] == "NSIPS_CSV_INVALID"
    first_detail = first.json()["detail"]
    failed_id = first.json()["details"]["import_file_id"]
    assert first.json()["details"]["error_count"] == 1
    first_errors = first.json()["errors"]
    row_errors_present = bool(first_errors)
    assert row_errors_present

    # 時刻を受付日時より後へ進める（再処理すれば成功する状態でも保存失敗が返る）
    later = now + timedelta(seconds=300)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: later)
    resend = _post_csv(care.writer, care.store_a, _csv(future_row), file_name="A20260201202.csv")
    assert resend.status_code == first.status_code
    assert resend.json()["code"] == "NSIPS_CSV_INVALID"
    failure_detail_matches = resend.json()["detail"] == first_detail
    assert failure_detail_matches
    assert resend.json()["details"]["import_file_id"] == failed_id
    assert resend.json()["details"]["error_count"] == 1
    row_errors_match = resend.json()["errors"] == first_errors
    assert row_errors_match
    ledger = _get_ledger(care, failed_id)
    assert ledger["status"] == "failed"
    failure_reason_matches = ledger["failure_reason"] == first_detail
    assert failure_reason_matches


def test_json_delete_patient_mismatch_records_failed_ledger_and_resend_returns_same_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """残存Blocking3: 患者不一致のJSON削除は受付不変・409・失敗台帳・再送で同台帳を返す。"""
    reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01230",
        file_name="A20260201230.json",
    )
    assert reg.status_code == 200
    event_id = reg.json()["id"]
    before = _history_event(care, _PATIENT, event_id)

    mismatch = _post_json(
        care.writer,
        care.store_a,
        patient_id="another-patient",
        receipt_id="demo-ledger-01230",
        file_name="D20260201230.json",
    )
    assert mismatch.status_code == 409
    assert mismatch.json()["code"] == "CONFLICT"
    failed_id = mismatch.json()["details"]["import_file_id"]

    after_mismatch = _history_event(care, _PATIENT, event_id)
    assert after_mismatch["occurred_at"] == before["occurred_at"]
    assert after_mismatch["version"] == before["version"]
    assert _event_row(store_access_db, event_id).source_receipt_id == "demo-ledger-01230"

    ledger = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_id}").json()
    assert ledger["operation"] == "delete"
    assert ledger["status"] == "failed"
    failure_reason_present = bool(ledger["failure_reason"])
    assert failure_reason_present
    failure_reason_excludes_patient = "another-patient" not in ledger["failure_reason"]
    assert failure_reason_excludes_patient
    assert ledger["target_event_id"] is None

    # 通常再送（同じ不一致）でも同じ台帳を返す
    resend = _post_json(
        care.writer,
        care.store_a,
        patient_id="another-patient",
        receipt_id="demo-ledger-01230",
        file_name="D20260201230.json",
    )
    assert resend.status_code == 409
    assert resend.json()["details"]["import_file_id"] == failed_id

    # 正しい患者での再送は同じ台帳で適用される
    fixed = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01230",
        file_name="D20260201230.json",
    )
    assert fixed.status_code == 200
    assert fixed.headers.get("X-Nsips-Import-File-Id") == failed_id
    assert _event_row(store_access_db, event_id).source_receipt_id is None


def test_json_bulk_update_inherits_multi_receipt_targets_and_rejects_unknown_receipt(
    care: CareScenario, store_access_db: Path
) -> None:
    """残存Blocking4: JSON一括は複数受付の対象集合を引き継ぎ、未知受付を拒否する。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A20260201240.csv")
    assert reg.status_code == 200
    event1 = reg.json()["results"][0]["event_id"]
    event2 = reg.json()["results"][1]["event_id"]
    csv_patient = reg.json()["results"][0]["patient_id"]
    before1 = _history_event(care, csv_patient, event1)

    # 形式またぎ更新: JSON の B で受付2だけを更新する
    upd = _post_json(
        care.writer,
        care.store_a,
        patient_id=csv_patient,
        receipt_id="RCPT-LEDGER-002",
        received_at="2026-02-03T10:00:00+09:00",
        file_name="B20260201240.json",
    )
    assert upd.status_code == 200
    bulk_import_id = upd.headers.get("X-Nsips-Import-File-Id")
    assert bulk_import_id
    assert upd.json()["id"] == event2

    after1 = _history_event(care, csv_patient, event1)
    assert after1["occurred_at"] == before1["occurred_at"]
    assert after1["version"] == before1["version"]
    after2 = _history_event(care, csv_patient, event2)
    assert datetime.fromisoformat(after2["occurred_at"]) == datetime.fromisoformat(
        "2026-02-03T10:00:00+09:00"
    )

    bulk_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_import_id}"
    ).json()
    assert bulk_ledger["operation"] == "bulk"
    assert bulk_ledger["status"] == "applied"
    assert bulk_ledger["target_event_id"] == event2
    assert bulk_ledger["target_event_ids"] == [event1, event2]

    # 登録に含まれない受付番号の U は対象なしとして拒否され、失敗台帳が残る
    unknown = _post_json(
        care.writer,
        care.store_a,
        patient_id=csv_patient,
        receipt_id="RCPT-UNKNOWN-999",
        received_at="2026-02-03T10:00:00+09:00",
        file_name="U20260201240.json",
    )
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    unknown_id = unknown.json()["details"]["import_file_id"]
    unknown_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{unknown_id}"
    ).json()
    assert unknown_ledger["operation"] == "update"
    assert unknown_ledger["status"] == "failed"
    assert _event_row(store_access_db, event1).version == after1["version"]
    assert _event_row(store_access_db, event2).version == after2["version"]

    # 単件の JSON 登録に対する別受付の U も対象なしとして拒否される
    single_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01241",
        file_name="A20260201241.json",
    )
    assert single_reg.status_code == 200
    single_event_id = single_reg.json()["id"]
    single_before = _history_event(care, _PATIENT, single_event_id)
    other_receipt = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01242",
        received_at="2026-02-03T10:00:00+09:00",
        file_name="U20260201241.json",
    )
    assert other_receipt.status_code == 404
    assert other_receipt.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    single_after = _history_event(care, _PATIENT, single_event_id)
    assert single_after["occurred_at"] == single_before["occurred_at"]
    assert single_after["version"] == single_before["version"]


@pytest.mark.parametrize("operation", ["U", "B"])
def test_json_update_keeps_confirmed_event_and_persists_change_warning(
    care: CareScenario, operation: str
) -> None:
    settings = _save(care.admin, "corporation", None, {}, "keep_completed")
    assert settings.status_code == 200, settings.text
    registered = _post_json(care.writer, care.store_a, file_name="A20260201250.json")
    assert registered.status_code == 200
    event_id = registered.json()["id"]
    _confirm_event(care, event_id, draft_text="確定済みの記載")
    before = _history_event(care, _PATIENT, event_id)
    assert before["confirmed_at"] is not None
    assert before["nsips_change_visible"] is False

    updated = _post_json(
        care.writer,
        care.store_a,
        received_at="2026-02-01T11:00:00+09:00",
        file_name=f"{operation}20260201250.json",
    )
    assert updated.status_code == 200
    after = _history_event(care, _PATIENT, event_id)
    assert after["confirmed_at"] == before["confirmed_at"]
    assert after["reopen_pending"] is False
    assert after["nsips_change_visible"] is True


@pytest.mark.parametrize("operation", ["U", "B"])
def test_json_update_replay_returns_recorded_representative_event(
    care: CareScenario, operation: str
) -> None:
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    registered = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A20260201251.csv"
    )
    assert registered.status_code == 200
    first, second = registered.json()["results"]
    assert first["event_id"] != second["event_id"]

    responses = [
        _post_json(
            care.writer,
            care.store_a,
            patient_id=second["patient_id"],
            receipt_id=second["receipt_id"],
            received_at="2026-02-01T11:00:00+09:00",
            file_name=f"{operation}20260201251.json",
        )
        for _ in range(2)
    ]
    initial, replay = responses
    assert initial.status_code == 200
    assert initial.json()["id"] == second["event_id"]
    assert replay.status_code == 200
    ledger_id = initial.headers["X-Nsips-Import-File-Id"]
    assert replay.headers["X-Nsips-Import-File-Id"] == ledger_id
    replay_matches = replay.json() == initial.json()
    assert replay_matches
    ledger = _get_ledger(care, ledger_id)
    assert ledger["target_event_id"] == second["event_id"]
    assert set(ledger["target_event_ids"]) == {first["event_id"], second["event_id"]}


def test_csv_bulk_restores_original_timestamp_after_json_update(care: CareScenario) -> None:
    original = _csv(_ROW_1)
    registered = _post_csv(care.writer, care.store_a, original, file_name="A20260201252.csv")
    assert registered.status_code == 200
    receipt = registered.json()["results"][0]
    event_id, patient_id = receipt["event_id"], receipt["patient_id"]
    before = _history_event(care, patient_id, event_id)

    updated = _post_json(
        care.writer,
        care.store_a,
        patient_id=patient_id,
        receipt_id=receipt["receipt_id"],
        received_at="2026-02-01T11:00:00+09:00",
        file_name="U20260201252.json",
    )
    assert updated.status_code == 200
    assert _history_event(care, patient_id, event_id)["occurred_at"] != before["occurred_at"]

    restored = _post_csv(care.writer, care.store_a, original, file_name="B20260201252.csv")
    assert restored.status_code == 200
    result = restored.json()["results"][0]
    assert result["event_id"] == event_id
    assert _history_event(care, patient_id, event_id)["occurred_at"] == before["occurred_at"]


def test_reprocess_endpoint_retries_missing_json_target_with_stored_payload(
    care: CareScenario, store_access_db: Path
) -> None:
    received_at = "2026-02-01T11:00:00+09:00"
    registration_time = "2026-02-01T10:00:00+09:00"
    resend_time = "2026-02-01T12:00:00+09:00"
    update_file = "U20260201253.json"
    failed = _post_json(care.writer, care.store_a, file_name=update_file, received_at=received_at)
    assert failed.status_code == 404
    failure = failed.json()
    assert failure["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    ledger_id = failure["details"]["import_file_id"]
    ledger_path = f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}"
    failed_ledger = _get_ledger(care, ledger_id)
    assert failed_ledger["status"] == "failed"
    failure_reason_matches = failed_ledger["failure_reason"] == failure["detail"]
    assert failure_reason_matches

    registered = _post_json(
        care.writer, care.store_a, file_name="A20260201253.json", received_at=registration_time
    )
    assert registered.status_code == 200
    event_id = registered.json()["id"]
    before = _event_row(store_access_db, event_id)
    assert datetime.fromisoformat(before.occurred_at) == datetime.fromisoformat(registration_time)
    audit_type = "care_event_nsips_import"
    audit_before = _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)

    resend = _post_json(care.writer, care.store_a, file_name=update_file, received_at=resend_time)

    assert resend.status_code == failed.status_code
    assert resend.json()["code"] == failure["code"]
    resend_detail_matches = resend.json()["detail"] == failure["detail"]
    assert resend_detail_matches
    assert resend.json()["details"]["import_file_id"] == ledger_id
    after_resend = _event_row(store_access_db, event_id)
    assert after_resend.version == before.version
    assert after_resend.occurred_at == before.occurred_at
    assert after_resend.nsips_receipt_version == before.nsips_receipt_version
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)
        == audit_before
    )
    replayed_ledger = _get_ledger(care, ledger_id)
    assert replayed_ledger["status"] == "failed"
    resend_failure_reason_matches = (
        replayed_ledger["failure_reason"] == failed_ledger["failure_reason"]
    )
    assert resend_failure_reason_matches

    response = care.writer.post(f"{ledger_path}/reprocess")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    ledger = response.json()
    assert ledger["id"] == ledger_id
    assert ledger["status"] == "applied"
    assert ledger["target_event_id"] == event_id
    assert ledger["target_event_ids"] == [event_id]
    failure_reason_cleared = ledger["failure_reason"] is None
    assert failure_reason_cleared
    stored_received_at = json.loads(ledger["raw_payload"])["receivedAt"]
    stored_received_at_matches = stored_received_at == received_at
    assert stored_received_at_matches
    assert datetime.fromisoformat(_history_event(care, _PATIENT, event_id)["occurred_at"]) == (
        datetime.fromisoformat(received_at)
    )
    applied = _event_row(store_access_db, event_id)
    assert applied.version == before.version + 1
    audits_applied = _successful_update_audit_ids(
        store_access_db, care.store_a, audit_type, event_id
    )
    assert audit_before < audits_applied
    assert len(audits_applied - audit_before) == 1

    duplicate = care.writer.post(f"{ledger_path}/reprocess")

    assert duplicate.status_code == 409
    after_duplicate = _event_row(store_access_db, event_id)
    assert after_duplicate.version == applied.version
    assert after_duplicate.nsips_receipt_version == applied.nsips_receipt_version
    assert after_duplicate.occurred_at == applied.occurred_at
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)
        == audits_applied
    )
    persisted = _get_ledger(care, ledger_id)
    persisted_ledger_matches = persisted == ledger
    assert persisted_ledger_matches
    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert history.status_code == 200
    assert [event["id"] for event in history.json()["events"]] == [event_id]


def test_reprocess_endpoint_requires_store_write_and_redacts_raw_without_read(
    care: CareScenario,
) -> None:
    patient_marker = "NSIPS-REPROCESS-SYNTHETIC-PATIENT"
    update_payload = _csv(_ROW_1_UPDATED.replace("山田 花子", patient_marker))
    failed = _post_csv(care.writer, care.store_a, update_payload, file_name="U20260201254.csv")
    assert failed.status_code == 404
    ledger_id = failed.json()["details"]["import_file_id"]
    raw_payload_matches = _get_ledger(care, ledger_id)["raw_payload"] == update_payload
    assert raw_payload_matches
    path = f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}/reprocess"
    registered = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201254.csv")
    assert registered.status_code == 200

    anonymous = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    anonymous_response = anonymous.post(path)
    other_tenant_response = care.tenant_b.post(path)
    wrong_store = f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_id}/reprocess"
    wrong_store_response = care.writer.post(wrong_store)

    assert (
        _grant(
            care.admin, care.writer_id, "medication_history_write", care.store_a, "revoke"
        ).status_code
        == 200
    )
    no_write_response = care.writer.post(path)
    for denied, expected_status in (
        (anonymous_response, 401),
        (other_tenant_response, 403),
        (wrong_store_response, 404),
        (no_write_response, 403),
    ):
        assert denied.status_code == expected_status
        # 比較結果だけを assert し、失敗時にも応答本文を表示させない。
        body_excludes_payload = (
            patient_marker not in denied.text and '"raw_payload"' not in denied.text
        )
        assert body_excludes_payload

    assert (
        _grant(care.admin, care.writer_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    assert (
        _grant(
            care.admin, care.writer_id, "medication_history_read", care.store_a, "revoke"
        ).status_code
        == 200
    )
    response = care.writer.post(path)
    assert response.status_code == 200
    ledger = response.json()
    assert ledger["status"] == "applied"
    raw_payload_redacted = ledger["raw_payload"] == ""
    assert raw_payload_redacted

"""NSIPS 取込仮構造（台帳・ファイル名判定・冪等・更新/削除・パーサ隔離・認可）の API 統合テスト。

対象: Issue #975（AC-01〜AC-07）、#998（再送・部分失敗・明示的再処理）。
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from typing import Any, cast

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response

from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.clock import SystemClock, Uuid4Generator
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
    response = _post_csv(care.writer, care.store_a, payload, file_name="A_20260201001.csv")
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
    assert ledger["file_name"] == "A_20260201001.csv"
    assert ledger["file_id"] == "20260201001"
    assert ledger["operation"] == "create"
    assert ledger["is_bulk"] is False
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
    """AC-02 / INV-T1 / INV-X1: 未知操作文字・不正形式は 400 で拒否し登録誤認しない。"""
    csv_res = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="X_20260201001.csv")
    assert csv_res.status_code == 400
    assert csv_res.json()["code"] == "NSIPS_INVALID_FILENAME"

    json_res = _post_json(care.writer, care.store_a, file_name="X_20260201001.json")
    assert json_res.status_code == 400
    assert json_res.json()["code"] == "NSIPS_INVALID_FILENAME"
    no_sep = _post_json(care.writer, care.store_a, file_name="A20260201001.json")
    assert no_sep.status_code == 400
    assert no_sep.json()["code"] == "NSIPS_INVALID_FILENAME"
    bad_ext = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201001.pdf")
    assert bad_ext.status_code == 400
    assert bad_ext.json()["code"] == "NSIPS_INVALID_FILENAME"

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
    first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201003.csv")
    assert first.status_code == 200
    first_import_id = first.headers.get("X-Nsips-Import-File-Id")
    assert first_import_id
    first_event_id = first.json()["results"][0]["event_id"]

    # 反証テスト: 内容が少し変わっていても同一 (店舗, file_id, 操作) の再送は冪等に既存結果を返す
    second = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="A_20260201003.csv"
    )
    assert second.status_code == 200
    assert second.headers.get("X-Nsips-Import-File-Id") == first_import_id
    assert second.json()["results"][0]["event_id"] == first_event_id
    assert second.json()["results"][0]["applied"] == "skipped"
    assert second.json()["results"][0]["version"] == 1

    # 別店舗では同じ file_id・操作でも独立して登録できる
    other_store = _post_csv(care.writer, care.store_b, _csv(_ROW_1), file_name="A_20260201003.csv")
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
                _post_csv, care.writer, care.store_a, payload, file_name="A_20260201004.csv"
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
                    ledgers.c.operation == "create",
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
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201010.csv")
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
    upd = _post_csv(care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="U_20260201010.csv")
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
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="D_20260201010.csv"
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
    bulk_first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="B_20260201020.csv")
    assert bulk_first.status_code == 200
    bulk_first_id = bulk_first.headers.get("X-Nsips-Import-File-Id")
    assert bulk_first_id
    bulk_event_id = bulk_first.json()["results"][0]["event_id"]
    bulk_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_first_id}"
    ).json()
    assert bulk_ledger["operation"] == "create"
    assert bulk_ledger["is_bulk"] is True
    assert bulk_ledger["status"] == "applied"
    assert bulk_ledger["target_event_id"] == bulk_event_id
    bulk_first_resend = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1), file_name="B_20260201020.csv"
    )
    assert bulk_first_resend.status_code == 200
    assert bulk_first_resend.headers.get("X-Nsips-Import-File-Id") == bulk_first_id
    assert bulk_first_resend.json()["results"][0]["applied"] == "skipped"

    # A 登録済みに対して同一 file_id で B -> 更新
    row_other = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    row_other_upd = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    reg = _post_csv(care.writer, care.store_a, _csv(row_other), file_name="A_20260201021.csv")
    assert reg.status_code == 200
    reg_event_id = reg.json()["results"][0]["event_id"]

    bulk_update = _post_csv(
        care.writer, care.store_a, _csv(row_other_upd), file_name="B_20260201021.csv"
    )
    assert bulk_update.status_code == 200
    bulk_upd_id = bulk_update.headers.get("X-Nsips-Import-File-Id")
    assert bulk_upd_id
    assert bulk_update.json()["results"][0]["event_id"] == reg_event_id
    assert bulk_update.json()["results"][0]["applied"] == "overwrote"
    bulk_upd_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_upd_id}"
    ).json()
    assert bulk_upd_ledger["operation"] == "update"
    assert bulk_upd_ledger["is_bulk"] is True
    bulk_upd_resend = _post_csv(
        care.writer, care.store_a, _csv(row_other_upd), file_name="B_20260201021.csv"
    )
    assert bulk_upd_resend.status_code == 200
    assert bulk_upd_resend.headers.get("X-Nsips-Import-File-Id") == bulk_upd_id
    assert bulk_upd_resend.json()["results"][0]["applied"] == "skipped"


def test_ac04_missing_target_for_update_or_delete_records_failed_ledger_and_supports_reprocess(
    care: CareScenario, store_access_db: Path
) -> None:
    """Issue #1058 AC-01/02: 未受付 U は新規作成し、未受付 D は 404 失敗台帳を残す。"""
    # 反証テスト: 未登録受付への U は A と同様に新規作成される（台帳 operation は update のまま）
    upd_payload = _csv(_ROW_1_UPDATED)
    missing_u = _post_csv(care.writer, care.store_a, upd_payload, file_name="U_20260201099.csv")
    assert missing_u.status_code == 200, missing_u.text
    u_import_id = missing_u.headers.get("X-Nsips-Import-File-Id")
    assert u_import_id
    created_u_event_id = missing_u.json()["results"][0]["event_id"]

    u_body = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{u_import_id}").json()
    assert u_body["operation"] == "update"
    assert u_body["status"] == "applied"
    raw_payload_matches = u_body["raw_payload"] == upd_payload
    assert raw_payload_matches
    assert u_body["target_event_id"] == created_u_event_id
    assert u_body["target_event_ids"] == [created_u_event_id]

    # 反証テスト: 未登録受付への D は 404＋失敗台帳永続化（患者作成なし）
    missing_d_payload = _csv(_ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-098"))
    missing_d = _post_csv(
        care.writer, care.store_a, missing_d_payload, file_name="D_20260201098.csv"
    )
    assert missing_d.status_code == 404
    assert missing_d.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_d_id = missing_d.json()["details"]["import_file_id"]
    assert isinstance(failed_d_id, str) and failed_d_id

    failed_d_ledger = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_d_id}")
    assert failed_d_ledger.status_code == 200
    d_body = failed_d_ledger.json()
    assert d_body["operation"] == "delete"
    assert d_body["status"] == "failed"
    d_raw_payload_matches = d_body["raw_payload"] == missing_d_payload
    assert d_raw_payload_matches
    assert d_body["target_event_id"] is None
    failure_reason_present = bool(d_body["failure_reason"])
    assert failure_reason_present
    failure_reason_excludes_patient = "山田 花子" not in d_body["failure_reason"]
    assert failure_reason_excludes_patient

    # D のみ対象受付は作成されていない（U で作成した 1 件のみ）
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            assert (
                conn.execute(sa.select(sa.func.count()).select_from(care_events_table)).scalar_one()
                == 1
            )
    finally:
        engine.dispose()

    # 追って A が届いたあと失敗台帳から再処理できる（より新しい A は解除しない）
    reg_payload = _csv(_ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-098"))
    reg = _post_csv(care.writer, care.store_a, reg_payload, file_name="A_20260201098.csv")
    assert reg.status_code == 200
    reg_event_id = reg.json()["results"][0]["event_id"]

    reprocessed = care.app.state.nsips_import_service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_d_id
    )
    assert reprocessed.status == "applied"
    assert reprocessed.target_event_id == reg_event_id
    failure_reason_cleared = reprocessed.failure_reason is None
    assert failure_reason_cleared
    assert reprocessed.processed_at is not None
    assert _event_row(store_access_db, reg_event_id).source_receipt_id == "RCPT-LEDGER-098"


def test_ac05_unregistered_csv_column_count_fails_with_422_and_persists_failed_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-05 / INV-E1 / X1: 未登録の CSV 列数は 422 形式エラー＋失敗台帳記録・生データ非露出。"""
    bad_csv = "c1,c2,c3,c4,c5\nSENSITIVE-PATIENT-NAME-秘密,v2,v3,v4,v5\n"
    response = _post_csv(care.writer, care.store_a, bad_csv, file_name="A_20260201050.csv")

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
    created = _post_csv(care.writer, care.store_a, payload, file_name="A_20260201070.csv")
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
    ro_post = _post_csv(read_only, care.store_a, payload, file_name="A_20260201071.csv")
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
    foreign_post = _post_csv(care.tenant_b, care.store_a, payload, file_name="A_20260201072.csv")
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
    """後続行で失敗すると受付解除と成功監査が取り消され、失敗台帳が残る（CSV D 原子性）。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A_20260201101.csv")
    assert reg.status_code == 200
    event1 = reg.json()["results"][0]["event_id"]
    event2 = reg.json()["results"][1]["event_id"]
    before1 = _event_row(store_access_db, event1)
    before2 = _event_row(store_access_db, event2)
    audit_type = "care_event_nsips_import"
    audit_before = _successful_update_audit_ids(
        store_access_db, care.store_a, audit_type, event1, event2
    )

    unknown_row = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-UNKNOWN-999")
    del_payload = _csv(_ROW_1_UPDATED, unknown_row)
    deleted = _post_csv(care.writer, care.store_a, del_payload, file_name="D_20260201101.csv")

    assert deleted.status_code == 404
    assert deleted.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failure_detail_matches = deleted.json()["detail"] == "更新対象の適用済み登録が見つかりません。"
    assert failure_detail_matches
    failed_id = deleted.json()["details"]["import_file_id"]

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
    assert ledger["operation"] == "delete"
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
    raw_payload_matches = ledger["raw_payload"] == del_payload
    assert raw_payload_matches


def test_failed_key_resend_returns_existing_failure_without_reprocessing_new_body(
    care: CareScenario, store_access_db: Path
) -> None:
    """Blocking2: 失敗済みキーの再送は既存失敗結果を返し、再送本文で再処理しない。"""
    # CSV: 対象未特定で失敗した D キーへ、登録後に本文を変えて再送しても既存失敗が返る
    del_payload = _csv(_ROW_1_UPDATED)
    missing_d = _post_csv(care.writer, care.store_a, del_payload, file_name="D_20260201102.csv")
    assert missing_d.status_code == 404
    missing_error = missing_d.json()
    assert missing_error["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_d_id = missing_error["details"]["import_file_id"]

    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201102.csv")
    assert reg.status_code == 200

    resend_d = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="D_20260201102.csv")
    assert resend_d.status_code == missing_d.status_code
    assert resend_d.json()["code"] == missing_error["code"]
    assert resend_d.json()["details"]["import_file_id"] == failed_d_id
    delete_failure_detail_matches = resend_d.json()["detail"] == missing_error["detail"]
    assert delete_failure_detail_matches
    d_ledger = _get_ledger(care, failed_d_id)
    assert d_ledger["status"] == "failed"
    delete_failure_reason_matches = d_ledger["failure_reason"] == missing_error["detail"]
    assert delete_failure_reason_matches
    original_d_preserved = d_ledger["raw_payload"] == del_payload
    assert original_d_preserved

    # CSV: 形式エラーで失敗したキーへ正しい本文を再送しても既存失敗が返り受付は作られない
    bad_csv = "c1,c2,c3,c4,c5\nv1,v2,v3,v4,v5\n"
    bad = _post_csv(care.writer, care.store_a, bad_csv, file_name="A_20260201103.csv")
    assert bad.status_code == 422
    bad_error = bad.json()
    assert bad_error["code"] == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    failed_bad_id = bad_error["details"]["import_file_id"]
    assert bad_error["details"]["column_count"] == 5

    resend_bad = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201103.csv")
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

    # JSON: 対象未特定で失敗した D キーの再送も既存失敗を返す
    missing_json_d = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        file_name="D_20260201104.json",
    )
    assert missing_json_d.status_code == 404
    missing_json_error = missing_json_d.json()
    assert missing_json_error["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_json_d_id = missing_json_error["details"]["import_file_id"]

    json_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        file_name="A_20260201104.json",
    )
    assert json_reg.status_code == 200

    resend_json_d = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01104",
        received_at="2026-02-02T10:00:00+09:00",
        file_name="D_20260201104.json",
    )
    assert resend_json_d.status_code == missing_json_d.status_code
    assert resend_json_d.json()["code"] == missing_json_error["code"]
    assert resend_json_d.json()["details"]["import_file_id"] == failed_json_d_id
    json_failure_detail_matches = resend_json_d.json()["detail"] == missing_json_error["detail"]
    assert json_failure_detail_matches


def test_applied_csv_resend_response_comes_from_stored_result_not_resend_body(
    care: CareScenario,
) -> None:
    """Blocking3: 適用済CSV再送の応答は保存結果から組み立て、再送本文に依存しない。"""
    first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201110.csv")
    assert first.status_code == 200
    first_event_id = first.json()["results"][0]["event_id"]

    # 未登録列数の本文を再送しても、保存済み結果（受付番号・イベント・版）が返る
    garbage = _post_csv(care.writer, care.store_a, "x,y,z\n1,2,3\n", file_name="A_20260201110.csv")
    assert garbage.status_code == 200
    result = garbage.json()["results"][0]
    assert result["receipt_id"] == "RCPT-LEDGER-001"
    assert result["event_id"] == first_event_id
    assert result["applied"] == "skipped"
    assert result["version"] == 1

    # 別受付番号の本文を再送しても、応答の受付番号は保存済みのものになる
    other_row = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-999")
    other = _post_csv(care.writer, care.store_a, _csv(other_row), file_name="A_20260201110.csv")
    assert other.status_code == 200
    assert other.json()["results"][0]["receipt_id"] == "RCPT-LEDGER-001"
    assert other.json()["results"][0]["event_id"] == first_event_id


def test_bulk_partial_update_then_delete_unlinks_all_registered_receipts(
    care: CareScenario, store_access_db: Path
) -> None:
    """Issue #1058 TC02: D は本文に含まれる一致受付だけを解除し、他の受付は維持する。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A_20260201120.csv")
    assert reg.status_code == 200
    event1 = reg.json()["results"][0]["event_id"]
    event2 = reg.json()["results"][1]["event_id"]

    bulk_partial = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="B_20260201120.csv"
    )
    assert bulk_partial.status_code == 200
    assert len(bulk_partial.json()["results"]) == 1
    assert bulk_partial.json()["results"][0]["event_id"] == event1

    deleted = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="D_20260201120.csv"
    )
    assert deleted.status_code == 200
    del_ledger_id = deleted.headers.get("X-Nsips-Import-File-Id")
    assert del_ledger_id
    del_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{del_ledger_id}"
    ).json()
    assert del_ledger["target_event_ids"] == [event1]

    assert _event_row(store_access_db, event1).source_receipt_id is None
    assert _event_row(store_access_db, event2).source_receipt_id == "RCPT-LEDGER-002"


def test_json_update_reflects_received_at_and_patient_mismatch_never_mutates(
    care: CareScenario, store_access_db: Path
) -> None:
    """Blocking5: JSON更新は受付日時を反映し、患者不一致の更新・削除は受付を変更しない。"""
    first_at = "2026-02-01T10:00:00+09:00"
    second_at = "2026-02-01T11:00:00+09:00"
    reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01130",
        received_at=first_at,
        file_name="A_20260201130.json",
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
        file_name="U_20260201130.json",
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
        file_name="A_20260201131.json",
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
        file_name="U_20260201131.json",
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
            "file_name": "U_20260201131.json",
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
        file_name="D_20260201131.json",
    )
    assert del_mismatch.status_code == 409
    assert _event_row(store_access_db, event2_id).source_receipt_id == "demo-ledger-01131"

    # 正しい患者での削除は紐付けのみ解除する
    dele = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01131",
        received_at=first_at,
        file_name="D_20260201131.json",
    )
    assert dele.status_code == 200
    assert _event_row(store_access_db, event2_id).source_receipt_id is None


def test_reprocess_uses_stored_format_and_patient_and_strips_raw_without_read_permission(
    care: CareScenario,
) -> None:
    """Blocking6: 再処理は保持した形式・患者を使い、生データは閲覧権限ありのみ公開する。"""
    service = care.app.state.nsips_import_service

    # JSON: 本文に患者IDが無くても、初回受信時の患者パラメータで再処理できる（D 失敗→後続 A→再処理）
    json_payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": "demo-ledger-01140",
            "receivedAt": "2026-02-01T10:00:00+09:00",
        }
    )
    missing_json_d = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json={
            "patient_id": _PATIENT,
            "payload": json_payload,
            "file_name": "D_20260201140.json",
        },
    )
    assert missing_json_d.status_code == 404
    failed_json_d_id = missing_json_d.json()["details"]["import_file_id"]

    json_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01140",
        file_name="A_20260201140.json",
    )
    assert json_reg.status_code == 200

    reprocessed_json = service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_json_d_id
    )
    assert reprocessed_json.status == "applied"
    assert reprocessed_json.target_event_id == json_reg.json()["id"]
    json_payload_matches = reprocessed_json.raw_payload == json_payload
    assert json_payload_matches

    # CSV: 内容と異なる拡張子（.xml）のファイル名でも、初回受信時の形式（csv）で再処理できる
    del_payload = _csv(_ROW_1_UPDATED)
    missing_csv_d = _post_csv(care.writer, care.store_a, del_payload, file_name="D_20260201141.xml")
    assert missing_csv_d.status_code == 404
    failed_csv_d_id = missing_csv_d.json()["details"]["import_file_id"]

    csv_reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201141.csv")
    assert csv_reg.status_code == 200

    reprocessed_csv = service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_csv_d_id
    )
    assert reprocessed_csv.status == "applied"
    assert reprocessed_csv.target_event_id == csv_reg.json()["results"][0]["event_id"]
    csv_payload_matches = reprocessed_csv.raw_payload == del_payload
    assert csv_payload_matches

    # 閲覧権限のない記載担当の再処理結果には生データを含めない
    del_payload2 = _csv(_ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-142"))
    missing_d2 = _post_csv(care.writer, care.store_a, del_payload2, file_name="D_20260201142.csv")
    assert missing_d2.status_code == 404
    failed_d2_id = missing_d2.json()["details"]["import_file_id"]

    reg2 = _post_csv(
        care.writer,
        care.store_a,
        _csv(_ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-142")),
        file_name="A_20260201142.csv",
    )
    assert reg2.status_code == 200

    write_only_id, _ = _staff(care.admin, "nsips-reprocess-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    stripped = service.reprocess_nsips_import_file(
        write_only_id, "corp-a", care.store_a, failed_d2_id
    )
    assert stripped.status == "applied"
    raw_payload_redacted = stripped.raw_payload == ""
    assert raw_payload_redacted


def test_csv_oversized_field_becomes_422_with_failed_ledger(
    care: CareScenario,
) -> None:
    """Blocking7: CSV構文エラー（フィールド上限超過）は500でなく422となり、失敗台帳が残る。"""
    payload = _csv(_ROW_1.replace("東京都新宿区1-2-3", "x" * 200_000))
    response = _post_csv(care.writer, care.store_a, payload, file_name="A_20260201150.csv")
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
    created = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201160.csv")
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
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A_20260201201.csv")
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
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="B_20260201201.csv"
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
    assert _get_ledger(care, bulk_import_id)["target_event_ids"] == [event1]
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
        file_name="B_20260201201.csv",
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
        care.writer, care.store_a, _csv(row2, _ROW_1), file_name="A_20260201201.csv"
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

    # D は今回の受付だけを本文順で解除する（過去の登録集合は継承しない）
    deleted = _post_csv(
        care.writer,
        care.store_a,
        _csv(row2_upd, _ROW_1_UPDATED),
        file_name="D_20260201201.csv",
    )
    assert deleted.status_code == 200
    assert [(item["receipt_id"], item["event_id"]) for item in deleted.json()["results"]] == [
        ("RCPT-LEDGER-002", event2),
        ("RCPT-LEDGER-001", event1),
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
    first = _post_csv(care.writer, care.store_a, _csv(future_row), file_name="A_20260201202.csv")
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
    resend = _post_csv(care.writer, care.store_a, _csv(future_row), file_name="A_20260201202.csv")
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
        file_name="A_20260201230.json",
    )
    assert reg.status_code == 200
    event_id = reg.json()["id"]
    before = _history_event(care, _PATIENT, event_id)

    mismatch = _post_json(
        care.writer,
        care.store_a,
        patient_id="another-patient",
        receipt_id="demo-ledger-01230",
        file_name="D_20260201230.json",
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
        file_name="D_20260201230.json",
    )
    assert resend.status_code == 409
    assert resend.json()["details"]["import_file_id"] == failed_id

    # 正しい患者での再送は同じ台帳で適用される
    fixed = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01230",
        file_name="D_20260201230.json",
    )
    assert fixed.status_code == 200
    assert fixed.headers.get("X-Nsips-Import-File-Id") == failed_id
    assert _event_row(store_access_db, event_id).source_receipt_id is None


def test_json_bulk_update_inherits_multi_receipt_targets_and_rejects_unknown_receipt(
    care: CareScenario, store_access_db: Path
) -> None:
    """残存Blocking4: JSON一括は複数受付の対象集合を引き継ぎ、未知受付を拒否する。"""
    row2 = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-002")
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A_20260201240.csv")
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
        received_at="2026-02-01T11:00:00+09:00",
        file_name="B_20260201240.json",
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
        "2026-02-01T11:00:00+09:00"
    )

    bulk_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_import_id}"
    ).json()
    assert bulk_ledger["operation"] == "update"
    assert bulk_ledger["is_bulk"] is True
    assert bulk_ledger["status"] == "applied"
    assert bulk_ledger["target_event_id"] == event2
    assert bulk_ledger["target_event_ids"] == [event2]

    # 登録に含まれない受付番号の U は A と同様に新規受付として作成され、既存受付は不変
    unknown = _post_json(
        care.writer,
        care.store_a,
        patient_id=csv_patient,
        receipt_id="RCPT-UNKNOWN-999",
        received_at="2026-02-03T10:00:00+09:00",
        file_name="U_20260201240.json",
    )
    assert unknown.status_code == 200
    unknown_id = unknown.headers.get("X-Nsips-Import-File-Id")
    assert unknown_id
    unknown_event_id = unknown.json()["id"]
    assert unknown_event_id not in {event1, event2}
    unknown_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{unknown_id}"
    ).json()
    assert unknown_ledger["operation"] == "update"
    assert unknown_ledger["status"] == "applied"
    assert unknown_ledger["target_event_ids"] == [unknown_event_id]
    assert _event_row(store_access_db, event1).version == after1["version"]
    assert _event_row(store_access_db, event2).version == after2["version"]

    # 単件の JSON 登録に対する別受付の U も新規受付として作成され、元受付は不変
    single_reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01241",
        file_name="A_20260201241.json",
    )
    assert single_reg.status_code == 200
    single_event_id = single_reg.json()["id"]
    single_before = _history_event(care, _PATIENT, single_event_id)
    other_receipt = _post_json(
        care.writer,
        care.store_a,
        receipt_id="demo-ledger-01242",
        received_at="2026-02-03T10:00:00+09:00",
        file_name="U_20260201241.json",
    )
    assert other_receipt.status_code == 200
    assert other_receipt.json()["id"] != single_event_id
    single_after = _history_event(care, _PATIENT, single_event_id)
    assert single_after["occurred_at"] == single_before["occurred_at"]
    assert single_after["version"] == single_before["version"]


@pytest.mark.parametrize("operation", ["U", "B"])
def test_json_update_keeps_confirmed_event_and_persists_change_warning(
    care: CareScenario, operation: str
) -> None:
    settings = _save(care.admin, "corporation", None, {}, "keep_completed")
    assert settings.status_code == 200, settings.text
    registered = _post_json(care.writer, care.store_a, file_name="A_20260201250.json")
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
        file_name=f"{operation}_20260201250.json",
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
        care.writer, care.store_a, _csv(_ROW_1, row2), file_name="A_20260201251.csv"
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
            file_name=f"{operation}_20260201251.json",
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
    assert ledger["target_event_ids"] == [second["event_id"]]


def test_csv_bulk_restores_original_timestamp_after_json_update(care: CareScenario) -> None:
    original = _csv(_ROW_1)
    registered = _post_csv(care.writer, care.store_a, original, file_name="A_20260201252.csv")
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
        file_name="U_20260201252.json",
    )
    assert updated.status_code == 200
    assert _history_event(care, patient_id, event_id)["occurred_at"] != before["occurred_at"]

    restored = _post_csv(care.writer, care.store_a, original, file_name="B_20260201252.csv")
    assert restored.status_code == 200
    result = restored.json()["results"][0]
    assert result["event_id"] == event_id
    assert _history_event(care, patient_id, event_id)["occurred_at"] == before["occurred_at"]


def test_reprocess_endpoint_retries_missing_json_target_with_stored_payload(
    care: CareScenario, store_access_db: Path
) -> None:
    """TC03: D(t1) 未受付失敗→A(t2)→同D再送404→再処理200 applied で A 不変→再処理409。"""
    received_at = "2026-02-01T11:00:00+09:00"
    registration_time = "2026-02-01T10:00:00+09:00"
    resend_time = "2026-02-01T12:00:00+09:00"
    delete_file = "D_20260201253.json"
    failed = _post_json(care.writer, care.store_a, file_name=delete_file, received_at=received_at)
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
        care.writer, care.store_a, file_name="A_20260201253.json", received_at=registration_time
    )
    assert registered.status_code == 200
    event_id = registered.json()["id"]
    before = _event_row(store_access_db, event_id)
    assert datetime.fromisoformat(before.occurred_at) == datetime.fromisoformat(registration_time)
    audit_type = "care_event_nsips_import"
    audit_before = _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)

    resend = _post_json(care.writer, care.store_a, file_name=delete_file, received_at=resend_time)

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
    # 反証: D(t1) はより新しい A(t2) を解除せず、版・発生日時・監査も不変
    applied = _event_row(store_access_db, event_id)
    assert applied.source_receipt_id == "demo-ledger-001"
    assert applied.version == before.version
    assert applied.occurred_at == before.occurred_at
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)
        == audit_before
    )

    duplicate = care.writer.post(f"{ledger_path}/reprocess")

    assert duplicate.status_code == 409
    after_duplicate = _event_row(store_access_db, event_id)
    assert after_duplicate.version == applied.version
    assert after_duplicate.nsips_receipt_version == applied.nsips_receipt_version
    assert after_duplicate.occurred_at == applied.occurred_at
    assert (
        _successful_update_audit_ids(store_access_db, care.store_a, audit_type, event_id)
        == audit_before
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
    delete_payload = _csv(_ROW_1_UPDATED.replace("山田 花子", patient_marker))
    failed = _post_csv(care.writer, care.store_a, delete_payload, file_name="D_20260201254.csv")
    assert failed.status_code == 404
    ledger_id = failed.json()["details"]["import_file_id"]
    raw_payload_matches = _get_ledger(care, ledger_id)["raw_payload"] == delete_payload
    assert raw_payload_matches
    path = f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}/reprocess"
    registered = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A_20260201254.csv")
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


# ---------------------------------------------------------------------------
# Issue #1058 TDD Red Tests (TC01–TC09)
# ---------------------------------------------------------------------------


def _csv_row(
    *,
    receipt_id: str = "RCPT-1058-001",
    received_at: str = "2026-02-01T10:00:00+09:00",
    rececon_id: str = "R1058",
    patient_name: str = "山田 花子",
    insurance_symbol: str = "123456",
    insurance_number: str = "78901234",
    drug_code: str = "1234567",
    drug_name: str = "アムロジピン錠5mg",
    days: str = "30日",
    quantity: str = "30",
) -> str:
    return (
        f"{rececon_id},{patient_name},ヤマダ ハナコ,1980-01-01,女,"
        f"{insurance_symbol},{insurance_number},東京都新宿区1-2-3,{receipt_id},{received_at},"
        f"さくら総合病院,内科,田中 一郎,2026-02-01,"
        f"{drug_code},{drug_name},朝食後,1錠,1回,{days},{quantity},2026-02-01"
    )


def _post_by_format(
    client: TestClient,
    store_id: str,
    fmt: str,
    *,
    op_char: str,
    file_id: str,
    receipt_id: str = "RCPT-1058-001",
    received_at: str = "2026-02-01T10:00:00+09:00",
    patient_id: str = _PATIENT,
    csv_row: str | None = None,
):
    if fmt == "json":
        return _post_json(
            client,
            store_id,
            patient_id=patient_id,
            receipt_id=receipt_id,
            received_at=received_at,
            file_name=f"{op_char}_{file_id}.json",
        )
    row = (
        csv_row if csv_row is not None else _csv_row(receipt_id=receipt_id, received_at=received_at)
    )
    return _post_csv(client, store_id, _csv(row), file_name=f"{op_char}_{file_id}.csv")


def _extract_event_id(fmt: str, response: Response) -> str:
    if fmt == "json":
        return str(response.json()["id"])
    return str(response.json()["results"][0]["event_id"])


def _ledger_count(store_access_db: Path, store_id: str) -> int:
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return int(
                conn.execute(
                    sa.select(sa.func.count())
                    .select_from(nsips_import_files_table)
                    .where(nsips_import_files_table.c.store_id == store_id)
                ).scalar_one()
            )
    finally:
        engine.dispose()


def _event_count(store_access_db: Path, store_id: str) -> int:
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return int(
                conn.execute(
                    sa.select(sa.func.count())
                    .select_from(care_events_table)
                    .where(care_events_table.c.store_id == store_id)
                ).scalar_one()
            )
    finally:
        engine.dispose()


def _all_audit_rows(store_access_db: Path, store_id: str, *event_ids: str) -> list[Any]:
    logs = tenant_audit_logs_table
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return list(
                conn.execute(
                    sa.select(logs)
                    .where(
                        logs.c.tenant_id == "corp-a",
                        logs.c.store_id == store_id,
                        logs.c.resource_id.in_(event_ids),
                    )
                    .order_by(logs.c.occurred_at, logs.c.id)
                ).mappings()
            )
    finally:
        engine.dispose()


def _patient_count(store_access_db: Path, tenant_id: str) -> int:
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return int(
                conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM care_patient_profiles WHERE tenant_id = :tenant_id"
                    ),
                    {"tenant_id": tenant_id},
                ).scalar_one()
            )
    finally:
        engine.dispose()


@pytest.mark.parametrize("fmt", ["json", "csv"])
@pytest.mark.parametrize(
    ("op_char", "expected_operation"),
    [("A", "create"), ("U", "update"), ("B", "create")],
)
def test_issue1058_tc01_empty_store_accepts_a_u_b_and_persists_ledger(
    care: CareScenario,
    store_access_db: Path,
    fmt: str,
    op_char: str,
    expected_operation: str,
) -> None:
    """TC01 / AC-01 / INV-E1,E4,T1: 空店舗で両形式×A/U/B が新規作成され台帳に元区分を保存。"""
    file_id = f"20260201{op_char}{'1' if fmt == 'json' else '2'}"
    res = _post_by_format(care.writer, care.store_a, fmt, op_char=op_char, file_id=file_id)

    assert res.status_code == 200, res.text
    ledger_id = res.headers.get("X-Nsips-Import-File-Id")
    assert ledger_id
    event_id = _extract_event_id(fmt, res)
    assert _event_count(store_access_db, care.store_a) == 1

    ledger = _get_ledger(care, ledger_id)
    assert ledger["operation"] == expected_operation
    assert ledger["status"] == "applied"
    assert ledger["received_at"] is not None
    assert ledger["raw_payload"]
    assert ledger["target_event_id"] == event_id
    assert ledger["target_event_ids"] == [event_id]
    assert _ledger_row(store_access_db, ledger_id).result_receipts == [
        {"receipt_id": "RCPT-1058-001", "event_id": event_id}
    ]


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_issue1058_tc01_initial_u_then_different_file_id_b_updates_same_event(
    care: CareScenario,
    store_access_db: Path,
    fmt: str,
) -> None:
    """TC01 / AC-01 / INV-E4,T1: 初回 U の後に別 file_id の B を送ると同一イベントを更新する。"""
    first = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="U",
        file_id="20260201301",
        received_at="2026-02-01T10:00:00+09:00",
    )
    assert first.status_code == 200, first.text
    event_id = _extract_event_id(fmt, first)

    second = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="B",
        file_id="20260201302",
        received_at="2026-02-01T11:00:00+09:00",
        csv_row=_csv_row(
            received_at="2026-02-01T11:00:00+09:00",
            drug_name="ロスバスタチン錠2.5mg",
        ),
    )
    assert second.status_code == 200, second.text
    assert _extract_event_id(fmt, second) == event_id
    assert _event_count(store_access_db, care.store_a) == 1
    assert _ledger_count(store_access_db, care.store_a) == 2


@pytest.mark.parametrize("delete_fmt", ["json", "csv"])
def test_issue1058_tc02_delete_unlinks_only_matching_receipt_and_preserves_history_and_audits(
    care: CareScenario,
    store_access_db: Path,
    delete_fmt: str,
) -> None:
    """TC02 / AC-01,02 / INV-E1,E6,T1: 別IDのDはR1のみ解除し、R2・確定内容・監査を保持。"""
    row1 = _csv_row(receipt_id="RCPT-1058-R1")
    row2 = _csv_row(receipt_id="RCPT-1058-R2")
    reg = _post_csv(care.writer, care.store_a, _csv(row1, row2), file_name="A_20260201401.csv")
    assert reg.status_code == 200, reg.text
    res1, res2 = reg.json()["results"]
    event1, event2 = res1["event_id"], res2["event_id"]
    patient_id = res1["patient_id"]
    _confirm_event(care, event1, draft_text="TC02確定済みSOAP")
    before1 = _history_event(care, patient_id, event1)
    before2 = _event_row(store_access_db, event2)
    audit_before_r2 = _successful_update_audit_ids(
        store_access_db, care.store_a, "care_event_nsips_import", event2
    )

    raw_marker = "TC02-RAW-SECRET-MARKER"
    if delete_fmt == "json":
        deleted = _post_json(
            care.writer,
            care.store_a,
            patient_id=patient_id,
            receipt_id="RCPT-1058-R1",
            received_at="2026-02-01T10:00:00+09:00",
            file_name="D_20260201402.json",
        )
    else:
        deleted = _post_csv(
            care.writer,
            care.store_a,
            _csv(_csv_row(receipt_id="RCPT-1058-R1", patient_name=raw_marker)),
            file_name="D_20260201402.csv",
        )

    assert deleted.status_code == 200, deleted.text
    del_ledger_id = deleted.headers.get("X-Nsips-Import-File-Id")
    assert del_ledger_id
    del_ledger = _get_ledger(care, del_ledger_id)
    assert del_ledger["operation"] == "delete"
    assert del_ledger["status"] == "applied"
    assert del_ledger["target_event_ids"] == [event1]
    assert _ledger_count(store_access_db, care.store_a) == 2

    # R1 のみ解除、R2 は不変
    assert _event_row(store_access_db, event1).source_receipt_id is None
    after2 = _event_row(store_access_db, event2)
    assert after2.source_receipt_id == "RCPT-1058-R2"
    assert after2.version == before2.version

    # R1 の確定済み内容・SOAP・確定日時/確定者が保持される
    after1 = _history_event(care, patient_id, event1)
    assert after1["draft"] == {"SOAP": "TC02確定済みSOAP"}
    assert after1["confirmed_at"] == before1["confirmed_at"]
    assert after1["confirmed_by"] == before1["confirmed_by"]
    assert after1["reopen_pending"] == before1["reopen_pending"]
    assert after1["nsips_change_visible"] == before1["nsips_change_visible"]

    # 監査検証: R2 に D の監査なし、生本文マーカーなし
    assert (
        _successful_update_audit_ids(
            store_access_db, care.store_a, "care_event_nsips_import", event2
        )
        == audit_before_r2
    )
    audits = _all_audit_rows(store_access_db, care.store_a, event1, event2)
    r1_create = [
        a for a in audits if a["resource_id"] == event1 and a["operation_type"] == "create"
    ]
    assert r1_create and r1_create[0]["resource_type"] == "care_event_nsips_csv_import"
    r1_del_update = [
        a
        for a in audits
        if a["resource_id"] == event1
        and a["operation_type"] == "update"
        and a["resource_type"] == "care_event_nsips_import"
    ]
    assert len(r1_del_update) == 1
    assert r1_del_update[0]["actor_user_id"] == care.writer_id
    assert r1_del_update[0]["store_id"] == care.store_a
    for audit in audits:
        summary_excludes_raw = raw_marker not in json.dumps(audit["after_summary"] or {})
        assert summary_excludes_raw


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_issue1058_tc03_missing_delete_fails_then_reprocess_after_newer_add_keeps_link(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
    fmt: str,
) -> None:
    """TC03 / AC-01,02 / INV-E4,S1,X1,T1: D(t1)失敗→A(t2)→同D再送404→再処理200でA不変→再処理409。"""
    t1 = datetime(2026, 2, 1, 10, 0, 0, tzinfo=JAPAN_TIME)
    t2 = t1 + timedelta(minutes=5)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1)

    failed = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="D",
        file_id="20260201501",
        received_at=t1.isoformat(),
    )
    assert failed.status_code == 404
    assert failed.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_id = failed.json()["details"]["import_file_id"]
    assert _get_ledger(care, failed_id)["status"] == "failed"

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t2)
    added = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="A",
        file_id="20260201502",
        received_at=t1.isoformat(),
    )
    assert added.status_code == 200, added.text
    event_id = _extract_event_id(fmt, added)
    before = _event_row(store_access_db, event_id)
    audit_before = _successful_update_audit_ids(
        store_access_db, care.store_a, "care_event_nsips_import", event_id
    )

    # 同キー D の通常再送は元の 404 を返す
    resend = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="D",
        file_id="20260201501",
        received_at=t1.isoformat(),
    )
    assert resend.status_code == 404
    assert resend.json()["details"]["import_file_id"] == failed_id

    # 明示再処理は 200 applied となるが、より新しい A を解除しない
    reprocess_path = f"{_API}/stores/{care.store_a}/nsips-imports/{failed_id}/reprocess"
    reprocessed = care.writer.post(reprocess_path)
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["status"] == "applied"
    assert reprocessed.json()["target_event_id"] == event_id

    after = _event_row(store_access_db, event_id)
    assert after.source_receipt_id == "RCPT-1058-001"
    assert after.version == before.version
    assert (
        _successful_update_audit_ids(
            store_access_db, care.store_a, "care_event_nsips_import", event_id
        )
        == audit_before
    )

    # 適用済みの再処理は 409
    assert care.writer.post(reprocess_path).status_code == 409


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_issue1058_tc03_new_import_after_delete_creates_distinct_event(
    care: CareScenario,
    store_access_db: Path,
    fmt: str,
) -> None:
    """TC03: D で紐付け解除した後の新しい A は別イベントを作成する。"""
    first = _post_by_format(care.writer, care.store_a, fmt, op_char="A", file_id="20260201511")
    assert first.status_code == 200, first.text
    old_event_id = _extract_event_id(fmt, first)

    deleted = _post_by_format(care.writer, care.store_a, fmt, op_char="D", file_id="20260201512")
    assert deleted.status_code == 200, deleted.text
    assert _event_row(store_access_db, old_event_id).source_receipt_id is None

    readded = _post_by_format(care.writer, care.store_a, fmt, op_char="A", file_id="20260201513")
    assert readded.status_code == 200, readded.text
    new_event_id = _extract_event_id(fmt, readded)
    assert new_event_id != old_event_id
    assert _event_row(store_access_db, old_event_id).source_receipt_id is None
    assert _event_row(store_access_db, new_event_id).source_receipt_id == "RCPT-1058-001"


def test_issue1058_tc04_jst_day_key_conflicts_patient_mismatch_and_future_boundary(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC04 / AC-02 / INV-D1,E3,X1: JST 暦日境界・衝突409・患者不一致422・未来1秒422。"""
    now = datetime(2026, 2, 5, 12, 0, 0, tzinfo=JAPAN_TIME)
    # 固定時計だとランダム UUID 順で前後関係が揺れるため、各リクエスト前に時計を進める。
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now - timedelta(minutes=10))

    # JST 00:00 と前日 15:00Z は同一瞬時、同日 23:59:59 まで同一受付
    reg = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-JST-001",
        received_at="2026-02-01T00:00:00+09:00",
        file_name="A_20260201601.json",
    )
    assert reg.status_code == 200, reg.text
    event_id = reg.json()["id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: now - timedelta(minutes=9))
    same_instant = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-JST-001",
        received_at="2026-01-31T15:00:00Z",
        file_name="U_20260201602.json",
    )
    assert same_instant.status_code == 200, same_instant.text
    assert same_instant.json()["id"] == event_id
    assert same_instant.json()["version"] == 1

    monkeypatch.setattr(SystemClock, "now", lambda _clock: now - timedelta(minutes=8))
    same_day_end = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-JST-001",
        received_at="2026-02-01T23:59:59+09:00",
        file_name="U_20260201603.json",
    )
    assert same_day_end.status_code == 200, same_day_end.text
    assert same_day_end.json()["id"] == event_id
    assert same_day_end.json()["version"] == 2

    # 前後日の境界（別日）および別患者で同じ受付番号 -> 409、既存受付は不変
    for idx, (pid, dt) in enumerate(
        [
            (_PATIENT, "2026-01-31T23:59:59+09:00"),
            (_PATIENT, "2026-02-02T00:00:00+09:00"),
            ("another-patient", "2026-02-01T10:00:00+09:00"),
        ],
        start=1,
    ):
        conflict_at = now - timedelta(minutes=8 - idx)
        monkeypatch.setattr(SystemClock, "now", lambda _clock, at=conflict_at: at)
        conflict = _post_json(
            care.writer,
            care.store_a,
            patient_id=pid,
            receipt_id="RCPT-JST-001",
            received_at=dt,
            file_name=f"A_2026020161{idx}.json",
        )
        assert conflict.status_code == 409, conflict.text
    assert _event_row(store_access_db, event_id).version == 2

    # 別受付番号なら同日・同患者でも独立
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now - timedelta(minutes=4))
    other_rcpt = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-JST-002",
        received_at="2026-02-01T10:00:00+09:00",
        file_name="A_20260201620.json",
    )
    assert other_rcpt.status_code == 200, other_rcpt.text
    assert other_rcpt.json()["id"] != event_id

    # JSON 本文患者と選択患者の不一致 -> 422
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now - timedelta(minutes=3))
    body_mismatch = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json={
            "patient_id": _PATIENT,
            "payload": json.dumps(
                {
                    "format": "pharmacy-demo-nsips/v1",
                    "receiptId": "RCPT-JST-001",
                    "patientId": "another-patient",
                    "receivedAt": "2026-02-01T10:00:00+09:00",
                }
            ),
            "file_name": "U_20260201621.json",
        },
    )
    assert body_mismatch.status_code == 422

    # now 一致は許可、未来 1 秒は両形式全区分 422＋failed 台帳、対象不変
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now)
    exact_now = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-NOW-001",
        received_at=now.isoformat(),
        file_name="A_20260201630.json",
    )
    assert exact_now.status_code == 200, exact_now.text
    now_event_id = exact_now.json()["id"]

    future_dt = (now + timedelta(seconds=1)).isoformat()
    for fmt in ("json", "csv"):
        for op_char in ("A", "U", "B", "D"):
            future_res = _post_by_format(
                care.writer,
                care.store_a,
                fmt,
                op_char=op_char,
                file_id=f"2026020164{fmt[0]}{op_char}",
                receipt_id="RCPT-NOW-001",
                received_at=future_dt,
            )
            assert future_res.status_code == 422, (fmt, op_char, future_res.text)
            failed_id = future_res.json()["details"]["import_file_id"]
            assert _get_ledger(care, failed_id)["status"] == "failed"
    assert _event_row(store_access_db, now_event_id).version == 1

    # CSV の D で未登録患者が指定されても患者頭書きを作成しない
    before_patients = _patient_count(store_access_db, "corp-a")
    missing_csv_d = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-NO-PATIENT-D",
                received_at="2026-02-01T10:00:00+09:00",
                rececon_id="R-NO-PAT-999",
                patient_name="未作成 患者",
                insurance_symbol="888888",
                insurance_number="99999999",
            )
        ),
        file_name="D_20260201650.csv",
    )
    assert missing_csv_d.status_code == 404
    assert _patient_count(store_access_db, "corp-a") == before_patients


def test_issue1058_tc05_system_receipt_order_and_monotonic_guard(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC05 / AC-02 / INV-S1,T1: システム受信順を正とし、古い入力による上書き/復活を防ぐ。"""
    # 1. 本文の時刻順ではなくシステム受信順（11:00のA → 10:00のUで薬剤X→Y、後着Yを採用）
    t1 = datetime(2026, 2, 1, 12, 0, 0, tzinfo=JAPAN_TIME)
    t2 = t1 + timedelta(seconds=10)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1)
    first = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-001",
                received_at="2026-02-01T11:00:00+09:00",
                drug_name="薬剤X錠",
            )
        ),
        file_name="A_20260201701.csv",
    )
    assert first.status_code == 200, first.text
    event_id = first.json()["results"][0]["event_id"]
    patient_id = first.json()["results"][0]["patient_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t2)
    second = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-001",
                received_at="2026-02-01T10:00:00+09:00",
                drug_name="薬剤Y錠",
            )
        ),
        file_name="U_20260201702.csv",
    )
    assert second.status_code == 200, second.text
    assert second.json()["results"][0]["event_id"] == event_id
    history = _history_event(care, patient_id, event_id)
    assert [m["brand_name"] for m in history["dispensed_medications"]] == ["薬剤Y錠"]

    # 2. 未来時刻で失敗した古い U(t3) → 時刻を進め A(t4) → D(t5) → 旧 U 再処理で復活なし
    t3 = datetime(2026, 2, 2, 9, 0, 0, tzinfo=JAPAN_TIME)
    t4 = datetime(2026, 2, 2, 10, 0, 0, tzinfo=JAPAN_TIME)
    t5 = datetime(2026, 2, 2, 11, 0, 0, tzinfo=JAPAN_TIME)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t3)
    stale_future_u = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-STALE",
                received_at="2026-02-02T09:30:00+09:00",
                drug_name="復活禁止薬",
            )
        ),
        file_name="U_20260202703.csv",
    )
    assert stale_future_u.status_code == 422
    stale_u_id = stale_future_u.json()["details"]["import_file_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t4)
    newer_a = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-STALE",
                received_at="2026-02-02T09:30:00+09:00",
                drug_name="正規登録薬",
            )
        ),
        file_name="A_20260202704.csv",
    )
    assert newer_a.status_code == 200, newer_a.text
    stale_event_id = newer_a.json()["results"][0]["event_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t5)
    newer_d = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-STALE",
                received_at="2026-02-02T09:30:00+09:00",
                drug_name="正規登録薬",
            )
        ),
        file_name="D_20260202705.csv",
    )
    assert newer_d.status_code == 200, newer_d.text
    assert _event_row(store_access_db, stale_event_id).source_receipt_id is None

    reprocessed_stale = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{stale_u_id}/reprocess"
    )
    assert reprocessed_stale.status_code == 200, reprocessed_stale.text
    assert reprocessed_stale.json()["status"] == "applied"
    assert _event_row(store_access_db, stale_event_id).source_receipt_id is None
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            linked_stale_count = conn.execute(
                sa.select(sa.func.count())
                .select_from(care_events_table)
                .where(
                    care_events_table.c.store_id == care.store_a,
                    care_events_table.c.source_receipt_id == "RCPT-ORD-STALE",
                )
            ).scalar_one()
    finally:
        engine.dispose()
    assert linked_stale_count == 0

    # 3. 対照: より新しい failed 台帳があっても古い有効入力の適用を妨げない
    t6 = datetime(2026, 2, 3, 9, 0, 0, tzinfo=JAPAN_TIME)
    t7 = datetime(2026, 2, 3, 10, 0, 0, tzinfo=JAPAN_TIME)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t6)
    failed_old_u = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-CTRL",
                received_at="2026-02-03T09:30:00+09:00",
                drug_name="有効対照薬",
            )
        ),
        file_name="U_20260203706.csv",
    )
    assert failed_old_u.status_code == 422
    ctrl_id = failed_old_u.json()["details"]["import_file_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t7)
    newer_failed = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-CTRL",
                received_at="2026-02-03T12:00:00+09:00",
                drug_name="未来失敗薬",
            )
        ),
        file_name="U_20260203707.csv",
    )
    assert newer_failed.status_code == 422

    ctrl_reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{ctrl_id}/reprocess"
    )
    assert ctrl_reprocessed.status_code == 200, ctrl_reprocessed.text
    ctrl_event_id = ctrl_reprocessed.json()["target_event_id"]
    assert ctrl_event_id is not None
    assert _event_row(store_access_db, ctrl_event_id).source_receipt_id == "RCPT-ORD-CTRL"

    # 4. R2 だけの更新は R1 への古い有効入力の適用を妨げない
    r2_upd = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-ORD-R2",
                received_at="2026-02-03T09:30:00+09:00",
                drug_name="別受付薬",
            )
        ),
        file_name="U_20260203708.csv",
    )
    assert r2_upd.status_code == 200, r2_upd.text


def test_issue1058_tc05_fixed_clock_ledger_id_tie_break_both_orders(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC05 / INV-S1,T1: 同一受信時刻では台帳 id 最大の内容を採用する。"""
    fixed_now = datetime(2026, 2, 4, 12, 0, 0, tzinfo=JAPAN_TIME)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: fixed_now)

    seq = {"n": 0}
    prefixes = {"current": "1000"}

    def _controlled_id(_gen: Uuid4Generator) -> str:
        seq["n"] += 1
        return f"{prefixes['current']}000000000000000000000000{seq['n']:04d}"

    monkeypatch.setattr(Uuid4Generator, "new_id", _controlled_id)

    # 小さい id で失敗台帳（未来時刻）→ 大きい id で適用 → 小さい id 再処理でも上書きなし
    prefixes["current"] = "1000"
    small_failed = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-TIE-001",
        received_at=(fixed_now + timedelta(seconds=60)).isoformat(),
        file_name="U_20260204710.json",
    )
    assert small_failed.status_code == 422
    small_id = small_failed.json()["details"]["import_file_id"]

    prefixes["current"] = "9000"
    large_applied = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-TIE-001",
        received_at="2026-02-04T10:00:00+09:00",
        file_name="A_20260204711.json",
    )
    assert large_applied.status_code == 200, large_applied.text
    event_id = large_applied.json()["id"]
    assert small_id < large_applied.headers["X-Nsips-Import-File-Id"]

    later_now = fixed_now + timedelta(minutes=5)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: later_now)
    reprocessed_small = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{small_id}/reprocess"
    )
    assert reprocessed_small.status_code == 200, reprocessed_small.text
    row = _event_row(store_access_db, event_id)
    assert datetime.fromisoformat(row.occurred_at) == datetime.fromisoformat(
        "2026-02-04T10:00:00+09:00"
    )

    # 逆順: 大きい id で失敗台帳を作成 → 小さい id で適用 → 大きい id を再処理すると上書きされる
    monkeypatch.setattr(SystemClock, "now", lambda _clock: fixed_now)
    prefixes["current"] = "9500"
    big_failed = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-TIE-002",
        received_at=(fixed_now + timedelta(seconds=60)).isoformat(),
        file_name="U_20260204712.json",
    )
    assert big_failed.status_code == 422
    big_id = big_failed.json()["details"]["import_file_id"]

    prefixes["current"] = "2000"
    small_applied = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-TIE-002",
        received_at="2026-02-04T10:00:00+09:00",
        file_name="A_20260204713.json",
    )
    assert small_applied.status_code == 200, small_applied.text
    event2_id = small_applied.json()["id"]
    assert big_id > small_applied.headers["X-Nsips-Import-File-Id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: later_now)
    reprocessed_big = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{big_id}/reprocess"
    )
    assert reprocessed_big.status_code == 200, reprocessed_big.text
    row2 = _event_row(store_access_db, event2_id)
    assert datetime.fromisoformat(row2.occurred_at) == (
        fixed_now + timedelta(seconds=60)
    ).astimezone(JAPAN_TIME)


@pytest.mark.parametrize("fmt", ["json", "csv"])
@pytest.mark.parametrize("policy", ["keep_completed", "reopen"])
def test_issue1058_tc06_policy_matrix_for_json_and_csv_confirmed_events(
    care: CareScenario,
    fmt: str,
    policy: str,
) -> None:
    """TC06 / AC-02 / INV-E1,E4,T1: 両形式×2方針で確定済み保護と再完了版照合を検証する。"""
    settings = _save(care.admin, "corporation", None, {}, policy)
    assert settings.status_code == 200, settings.text

    reg = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="A",
        file_id="20260201801",
        received_at="2026-02-01T10:00:00+09:00",
    )
    assert reg.status_code == 200, reg.text
    event_id = _extract_event_id(fmt, reg)
    patient_id = _PATIENT if fmt == "json" else reg.json()["results"][0]["patient_id"]
    _confirm_event(care, event_id, draft_text=f"TC06確定_{fmt}_{policy}")
    before = _history_event(care, patient_id, event_id)
    assert before["confirmed_at"] is not None

    # 同一内容の再送（別 file_id）は版を進めずフラグも立てない
    noop = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="U",
        file_id="20260201802",
        received_at="2026-02-01T01:00:00Z" if fmt == "json" else "2026-02-01T10:00:00+09:00",
    )
    assert noop.status_code == 200, noop.text
    after_noop = _history_event(care, patient_id, event_id)
    assert after_noop["version"] == before["version"]
    assert after_noop["reopen_pending"] is False
    assert after_noop["nsips_change_visible"] is False

    # 実変更を反映（別 file_id）
    changed = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="U",
        file_id="20260201803",
        received_at="2026-02-01T11:00:00+09:00",
        csv_row=_csv_row(
            received_at="2026-02-01T11:00:00+09:00",
            days="14日",
            quantity="14",
        ),
    )
    assert changed.status_code == 200, changed.text
    after = _history_event(care, patient_id, event_id)
    assert after["draft"] == {"SOAP": f"TC06確定_{fmt}_{policy}"}
    assert after["confirmed_at"] == before["confirmed_at"]
    assert after["confirmed_by"] == before["confirmed_by"]
    assert after["version"] == before["version"] + 1

    if policy == "keep_completed":
        assert after["reopen_pending"] is False
        assert after["nsips_change_visible"] is True
    else:
        assert after["reopen_pending"] is True
        confirmer_id, staff_id = _staff(care.admin, f"tc06-reconf-{fmt}")
        today = datetime.now(JAPAN_TIME).date()
        assert (
            care.admin.post(
                f"/api/tenant/staff/{staff_id}/qualifications",
                json={
                    "kind": "保険薬剤師",
                    "identifier": f"TC06-{fmt}",
                    "experience_years": "2",
                    "valid_from": (today - timedelta(days=2)).isoformat(),
                    "valid_to": None,
                },
            ).status_code
            == 201
        )
        assert (
            _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
            == 200
        )
        assert (
            _grant(care.admin, confirmer_id, "medication_history_write", care.store_a).status_code
            == 200
        )
        confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
        _login(confirmer, "corp-a", f"tc06-reconf-{fmt}")

        # JSON は初回登録の nsips_receipt_version が None のため1回変更後は 1。
        # 古い受信版（1）との照合 409 を検証できるよう、版が 2 未満ならもう1回変更する。
        latest_version = after["nsips_receipt_version"]
        if latest_version < 2:
            second_change = _post_by_format(
                care.writer,
                care.store_a,
                fmt,
                op_char="U",
                file_id="20260201804",
                received_at="2026-02-01T12:00:00+09:00",
            )
            assert second_change.status_code == 200, second_change.text
            after = _history_event(care, patient_id, event_id)
            latest_version = after["nsips_receipt_version"]
            assert latest_version == 2

        # 古い受信版での再完了は 409
        stale = confirmer.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/nsips-recomplete",
            json={"receipt_version": 1, "base_version": after["version"]},
        )
        assert stale.status_code == 409

        ok = confirmer.post(
            f"{_API}/stores/{care.store_a}/events/{event_id}/nsips-recomplete",
            json={"receipt_version": latest_version, "base_version": after["version"]},
        )
        assert ok.status_code == 200, ok.text
        assert ok.json()["reopen_pending"] is False


def test_issue1058_tc07_authz_and_concealed_404_for_import_and_reprocess(
    care: CareScenario,
) -> None:
    """TC07 / AC-01,02 / INV-A1,X1: 権限・法人・店舗境界と隠蔽 404・生データ非開示を検証する。"""
    marker_a = "TC07-STORE-A-SECRET"
    marker_b = "TC07-STORE-B-SECRET"
    marker_foreign = "TC07-CORP-B-SECRET"
    assert (
        _grant(care.admin, care.writer_id, "medication_history_read", care.store_b).status_code
        == 200
    )
    assert (
        _grant(
            care.tenant_b, "admin-corp-b", "medication_history_write", care.foreign_store
        ).status_code
        == 200
    )
    assert (
        _grant(
            care.tenant_b, "admin-corp-b", "medication_history_read", care.foreign_store
        ).status_code
        == 200
    )

    # store_a と store_b に失敗 D 台帳を用意
    fail_a = _post_csv(
        care.writer,
        care.store_a,
        _csv(_csv_row(receipt_id="RCPT-TC07-A", patient_name=marker_a)),
        file_name="D_20260201901.csv",
    )
    assert fail_a.status_code == 404
    ledger_a = fail_a.json()["details"]["import_file_id"]

    fail_b = _post_csv(
        care.writer,
        care.store_b,
        _csv(_csv_row(receipt_id="RCPT-TC07-B", patient_name=marker_b)),
        file_name="D_20260201902.csv",
    )
    assert fail_b.status_code == 404
    ledger_b = fail_b.json()["details"]["import_file_id"]

    # 他法人店舗にも実データを作成
    foreign_res = _post_csv(
        care.tenant_b,
        care.foreign_store,
        _csv(_csv_row(receipt_id="RCPT-TC07-F", patient_name=marker_foreign)),
        file_name="A_20260201903.csv",
    )
    assert foreign_res.status_code == 200
    ledger_foreign = foreign_res.headers["X-Nsips-Import-File-Id"]

    anonymous = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    assert (
        anonymous.post(
            f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_a}/reprocess"
        ).status_code
        == 401
    )
    assert (
        anonymous.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_a}").status_code == 401
    )

    read_only_id, _ = _staff(care.admin, "tc07-reader")
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_a).status_code == 200
    )
    read_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(read_only, "corp-a", "tc07-reader")
    assert (
        _post_csv(
            read_only,
            care.store_a,
            _csv(_csv_row(receipt_id="RCPT-TC07-RO")),
            file_name="A_20260201904.csv",
        ).status_code
        == 403
    )
    assert (
        read_only.post(
            f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_a}/reprocess"
        ).status_code
        == 403
    )
    assert (
        read_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_a}").status_code == 200
    )

    # 他法人店舗への取込は 403
    assert (
        _post_csv(
            care.tenant_b,
            care.store_a,
            _csv(_csv_row(receipt_id="RCPT-TC07-X")),
            file_name="A_20260201905.csv",
        ).status_code
        == 403
    )

    # 許可店舗 URL 内で他店・他法人台帳 ID を指定した GET/再処理は不存在と同じ 404 本文・非開示
    not_found_get = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/nonexistent-id")
    not_found_rep = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/nonexistent-id/reprocess"
    )
    for target_id, forbidden_marker in ((ledger_b, marker_b), (ledger_foreign, marker_foreign)):
        g = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{target_id}")
        r = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-imports/{target_id}/reprocess")
        assert g.status_code == 404
        assert g.headers.get("Cache-Control") == "private, no-store"
        assert g.json() == not_found_get.json()
        assert forbidden_marker not in g.text
        assert r.status_code == 404
        assert r.headers.get("Cache-Control") == "private, no-store"
        assert r.json() == not_found_rep.json()
        assert forbidden_marker not in r.text

    # 他境界の台帳状態は不変
    assert (
        care.writer.get(f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_b}").json()["status"]
        == "failed"
    )
    assert (
        care.tenant_b.get(
            f"{_API}/stores/{care.foreign_store}/nsips-imports/{ledger_foreign}"
        ).json()["status"]
        == "applied"
    )


def test_issue1058_tc08_concurrent_same_and_different_keys_and_csv_mixed_u_b(
    care: CareScenario,
    store_access_db: Path,
) -> None:
    """TC08 / AC-01,02 / INV-S1,E6: 並行送信・台帳順維持・CSV 混在 U/B を検証する。"""
    # 1. 同一キー並行送信（Barrier 同期、固定 sleep なし）
    same_barrier = Barrier(2)

    def _send_same() -> Response:
        same_barrier.wait()
        return cast(
            Response,
            _post_csv(
                care.writer,
                care.store_a,
                _csv(_csv_row(receipt_id="RCPT-CONC-SAME")),
                file_name="U_20260201950.csv",
            ),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        r1, r2 = [f.result() for f in (executor.submit(_send_same), executor.submit(_send_same))]

    assert r1.status_code == r2.status_code == 200
    assert r1.headers["X-Nsips-Import-File-Id"] == r2.headers["X-Nsips-Import-File-Id"]
    assert _extract_event_id("csv", r1) == _extract_event_id("csv", r2)
    assert _event_count(store_access_db, care.store_a) == 1

    # 2. 別キー並行更新 → 最終イベントは最大 (received_at_utc, id) の台帳内容に一致
    diff_barrier = Barrier(2)
    payloads = {
        "U_20260201951.csv": (
            "薬剤P錠",
            _csv(_csv_row(receipt_id="RCPT-CONC-SAME", drug_name="薬剤P錠")),
        ),
        "U_20260201952.csv": (
            "薬剤Q錠",
            _csv(_csv_row(receipt_id="RCPT-CONC-SAME", drug_name="薬剤Q錠")),
        ),
    }

    def _send_diff(fname: str) -> Response:
        diff_barrier.wait()
        return cast(
            Response,
            _post_csv(care.writer, care.store_a, payloads[fname][1], file_name=fname),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(_send_diff, fname) for fname in payloads]
        diff_results = [f.result() for f in futures]
    assert all(res.status_code == 200 for res in diff_results)

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            latest_file_name = conn.execute(
                sa.select(nsips_import_files_table.c.file_name)
                .where(
                    nsips_import_files_table.c.store_id == care.store_a,
                    nsips_import_files_table.c.file_name.in_(list(payloads)),
                )
                .order_by(
                    nsips_import_files_table.c.received_at_utc.desc(),
                    nsips_import_files_table.c.id.desc(),
                )
                .limit(1)
            ).scalar_one()
    finally:
        engine.dispose()

    event_id = _extract_event_id("csv", r1)
    patient_id = r1.json()["results"][0]["patient_id"]
    final_meds = [
        m["brand_name"] for m in _history_event(care, patient_id, event_id)["dispensed_medications"]
    ]
    assert final_meds == [payloads[latest_file_name][0]]

    # 3. CSV 既存 + 新規混在の U / B は成功する
    mixed_u = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(receipt_id="RCPT-CONC-SAME", drug_name="混在U更新薬"),
            _csv_row(receipt_id="RCPT-CONC-NEW-U", drug_name="混在U新規薬"),
        ),
        file_name="U_20260201953.csv",
    )
    assert mixed_u.status_code == 200, mixed_u.text
    assert [r["applied"] for r in mixed_u.json()["results"]] == ["overwrote", "created"]

    mixed_b = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(receipt_id="RCPT-CONC-NEW-U", drug_name="混在B更新薬"),
            _csv_row(receipt_id="RCPT-CONC-NEW-B", drug_name="混在B新規薬"),
        ),
        file_name="B_20260201954.csv",
    )
    assert mixed_b.status_code == 200, mixed_b.text
    assert [r["applied"] for r in mixed_b.json()["results"]] == ["overwrote", "created"]


def test_issue1058_tc09_json_csv_json_cross_format_and_filename_omitted(
    care: CareScenario,
    store_access_db: Path,
) -> None:
    """TC09 / AC-01,02 / INV-C1,T1: JSON→CSV→JSON 形式またぎ更新とファイル名省略を検証。"""
    csv_row = _csv_row(receipt_id="RCPT-CROSS-001", received_at="2026-02-01T10:00:00+09:00")
    step1 = _post_csv(care.writer, care.store_a, _csv(csv_row), file_name="A_20260201980.csv")
    assert step1.status_code == 200, step1.text
    event_id = step1.json()["results"][0]["event_id"]
    patient_id = step1.json()["results"][0]["patient_id"]

    # 別 file_id の JSON で日時変更 → CSV 内容ハッシュが無効化される
    step2 = _post_json(
        care.writer,
        care.store_a,
        patient_id=patient_id,
        receipt_id="RCPT-CROSS-001",
        received_at="2026-02-01T11:00:00+09:00",
        file_name="U_20260201981.json",
    )
    assert step2.status_code == 200, step2.text
    assert step2.json()["id"] == event_id
    assert _event_row(store_access_db, event_id).source_content_hash is None

    # 元の CSV と同じ本文を別 file_id で再送すると日時が元に戻り overwrote になる
    step3 = _post_csv(care.writer, care.store_a, _csv(csv_row), file_name="B_20260201982.csv")
    assert step3.status_code == 200, step3.text
    assert step3.json()["results"][0]["applied"] == "overwrote"
    assert datetime.fromisoformat(
        _history_event(care, patient_id, event_id)["occurred_at"]
    ) == datetime.fromisoformat("2026-02-01T10:00:00+09:00")

    # ファイル名省略でも自動採番された file_id で台帳記録され同一受付を更新できる
    omitted = _post_json(
        care.writer,
        care.store_a,
        patient_id=patient_id,
        receipt_id="RCPT-CROSS-001",
        received_at="2026-02-01T12:00:00+09:00",
        file_name=None,
    )
    assert omitted.status_code == 200, omitted.text
    assert omitted.json()["id"] == event_id
    omitted_ledger_id = omitted.headers.get("X-Nsips-Import-File-Id")
    assert omitted_ledger_id
    assert _get_ledger(care, omitted_ledger_id)["status"] == "applied"


def _active_event_ids_by_receipt(
    store_access_db: Path, store_id: str, receipt_id: str
) -> list[str]:
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            return [
                str(row_id)
                for row_id in conn.execute(
                    sa.select(care_events_table.c.id).where(
                        care_events_table.c.store_id == store_id,
                        care_events_table.c.source_receipt_id == receipt_id,
                    )
                ).scalars()
            ]
    finally:
        engine.dispose()


def test_issue1058_csv_batch_reprocess_does_not_resurrect_deleted_receipt(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """回帰: CSV 一括再処理で先行受付が患者を紐付けても後続の削除済み受付は復活しない。"""
    t0 = datetime(2026, 2, 5, 8, 0, 0, tzinfo=JAPAN_TIME)
    t1 = datetime(2026, 2, 5, 9, 0, 0, tzinfo=JAPAN_TIME)
    t2 = datetime(2026, 2, 5, 10, 0, 0, tzinfo=JAPAN_TIME)
    t3 = datetime(2026, 2, 5, 11, 0, 0, tzinfo=JAPAN_TIME)
    t4 = datetime(2026, 2, 5, 12, 0, 0, tzinfo=JAPAN_TIME)

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t0)
    base_res = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-BATCH-BASE",
                received_at="2026-02-05T08:00:00+09:00",
                rececon_id="R-BATCH-1",
                insurance_symbol="111101",
                insurance_number="00000001",
            )
        ),
        file_name="A_20260205101.csv",
    )
    assert base_res.status_code == 200, base_res.text
    patient_id = base_res.json()["results"][0]["patient_id"]

    # 先行受付は既存患者へ新規レセコンIDを紐付け、後続受付はそのレセコンIDのみ一致する。
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1)
    failed_batch = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-BATCH-LINK",
                received_at="2026-02-05T09:00:00+09:00",
                rececon_id="R-BATCH-LINK",
                insurance_symbol="111101",
                insurance_number="00000001",
                drug_name="先行紐付け薬",
            ),
            _csv_row(
                receipt_id="RCPT-BATCH-STALE",
                received_at="2026-02-05T09:30:00+09:00",
                rececon_id="R-BATCH-LINK",
                insurance_symbol="222202",
                insurance_number="00000002",
                drug_name="復活禁止バッチ薬",
            ),
        ),
        file_name="U_20260205102.csv",
    )
    assert failed_batch.status_code == 422
    batch_ledger_id = failed_batch.json()["details"]["import_file_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t2)
    newer_a = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-BATCH-STALE",
                received_at="2026-02-05T09:30:00+09:00",
                rececon_id="R-BATCH-1",
                insurance_symbol="111101",
                insurance_number="00000001",
                drug_name="正規バッチ薬",
            )
        ),
        file_name="A_20260205103.csv",
    )
    assert newer_a.status_code == 200, newer_a.text
    stale_event_id = newer_a.json()["results"][0]["event_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t3)
    newer_d = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-BATCH-STALE",
                received_at="2026-02-05T09:30:00+09:00",
                rececon_id="R-BATCH-1",
                insurance_symbol="111101",
                insurance_number="00000001",
                drug_name="正規バッチ薬",
            )
        ),
        file_name="D_20260205104.csv",
    )
    assert newer_d.status_code == 200, newer_d.text
    assert _event_row(store_access_db, stale_event_id).source_receipt_id is None

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t4)
    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{batch_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["status"] == "applied"
    assert _event_row(store_access_db, stale_event_id).source_receipt_id is None
    assert _active_event_ids_by_receipt(store_access_db, care.store_a, "RCPT-BATCH-STALE") == []
    link_events = _active_event_ids_by_receipt(store_access_db, care.store_a, "RCPT-BATCH-LINK")
    assert len(link_events) == 1
    assert (
        _history_event(care, patient_id, link_events[0])["dispensed_medications"][0]["brand_name"]
        == "先行紐付け薬"
    )


def test_issue1058_legacy_csv_ledger_with_whitespace_protects_latest_receipt(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """回帰: result_receipts 未保持の空白付き旧 CSV 台帳でも最新受付が保護される。"""
    t1 = datetime(2026, 2, 6, 9, 0, 0, tzinfo=JAPAN_TIME)
    t2 = datetime(2026, 2, 6, 10, 0, 0, tzinfo=JAPAN_TIME)
    t3 = datetime(2026, 2, 6, 11, 0, 0, tzinfo=JAPAN_TIME)

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1)
    stale_u = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id="RCPT-WS-001",
                received_at="2026-02-06T09:30:00+09:00",
                drug_name="旧上書き薬",
            )
        ),
        file_name="U_20260206101.csv",
    )
    assert stale_u.status_code == 422
    stale_ledger_id = stale_u.json()["details"]["import_file_id"]

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t2)
    padded_header = _CSV_HEADER.replace("receipt_id", " receipt_id ")
    padded_row = _csv_row(
        receipt_id=" RCPT-WS-001 ",
        received_at="2026-02-06T09:30:00+09:00",
        drug_name="最新保護薬",
    )
    newer_a = _post_csv(
        care.writer,
        care.store_a,
        f"\ufeff\n{padded_header}\n{padded_row}\n",
        file_name="A_20260206102.csv",
    )
    assert newer_a.status_code == 200, newer_a.text
    newer_ledger_id = newer_a.headers["X-Nsips-Import-File-Id"]
    event_id = newer_a.json()["results"][0]["event_id"]
    patient_id = newer_a.json()["results"][0]["patient_id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.update(nsips_import_files_table)
                .where(nsips_import_files_table.c.id == newer_ledger_id)
                .values(result_receipts=None)
            )
    finally:
        engine.dispose()

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t3)
    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{stale_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["status"] == "applied"
    assert [
        m["brand_name"] for m in _history_event(care, patient_id, event_id)["dispensed_medications"]
    ] == ["最新保護薬"]


@pytest.mark.parametrize("fmt", ["json", "csv"])
@pytest.mark.parametrize("conflict_kind", ["date", "patient"])
def test_issue1058_active_conflict_not_hidden_by_newer_applied_ledger(
    care: CareScenario,
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
    fmt: str,
    conflict_kind: str,
) -> None:
    """回帰: 過去の適用済み台帳があっても有効な同番号受付との衝突は 409 を返す。"""
    t1 = datetime(2026, 2, 7, 9, 0, 0, tzinfo=JAPAN_TIME)
    t2 = datetime(2026, 2, 7, 10, 0, 0, tzinfo=JAPAN_TIME)
    t3 = datetime(2026, 2, 7, 11, 0, 0, tzinfo=JAPAN_TIME)
    t4 = datetime(2026, 2, 7, 12, 0, 0, tzinfo=JAPAN_TIME)
    t5 = datetime(2026, 2, 7, 13, 0, 0, tzinfo=JAPAN_TIME)
    receipt_id = f"RCPT-CONF-{fmt}-{conflict_kind}"

    # 別患者衝突用に2人目の登録済み患者を用意する。
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1 - timedelta(hours=1))
    other_pat_res = _post_csv(
        care.writer,
        care.store_a,
        _csv(
            _csv_row(
                receipt_id=f"RCPT-OTHER-{fmt}-{conflict_kind}",
                received_at="2026-02-07T08:00:00+09:00",
                rececon_id=f"R-OTHER-{fmt}-{conflict_kind}",
                insurance_symbol="333303",
                insurance_number="00000003",
                patient_name="別患者 次郎",
            )
        ),
        file_name=f"A_202602070{fmt[0]}{conflict_kind[0]}.csv",
    )
    assert other_pat_res.status_code == 200, other_pat_res.text
    other_patient_id = other_pat_res.json()["results"][0]["patient_id"]

    # t1: 未来時刻で失敗する古い台帳（P1 / 2026-02-07）
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t1)
    stale_res = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="U",
        file_id=f"202602071{fmt[0]}{conflict_kind[0]}",
        receipt_id=receipt_id,
        received_at="2026-02-07T09:30:00+09:00",
    )
    assert stale_res.status_code == 422
    stale_ledger_id = stale_res.json()["details"]["import_file_id"]

    # t2: 同日・同患者で適用 → t3: D で紐付け解除（e1 は履歴として残る）
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t2)
    applied_old = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="A",
        file_id=f"202602072{fmt[0]}{conflict_kind[0]}",
        receipt_id=receipt_id,
        received_at="2026-02-07T09:30:00+09:00",
    )
    assert applied_old.status_code == 200, applied_old.text
    old_event_id = _extract_event_id(fmt, applied_old)

    monkeypatch.setattr(SystemClock, "now", lambda _clock: t3)
    deleted_old = _post_by_format(
        care.writer,
        care.store_a,
        fmt,
        op_char="D",
        file_id=f"202602073{fmt[0]}{conflict_kind[0]}",
        receipt_id=receipt_id,
        received_at="2026-02-07T09:30:00+09:00",
    )
    assert deleted_old.status_code == 200, deleted_old.text
    assert _event_row(store_access_db, old_event_id).source_receipt_id is None

    # t4: 同じ受付番号で別日または別患者の有効な受付を作成（e2）
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t4)
    conflict_dt = (
        "2026-02-06T09:30:00+09:00" if conflict_kind == "date" else "2026-02-07T09:30:00+09:00"
    )
    if fmt == "json":
        active_patient = _PATIENT if conflict_kind == "date" else other_patient_id
        conflict_res = _post_json(
            care.writer,
            care.store_a,
            patient_id=active_patient,
            receipt_id=receipt_id,
            received_at=conflict_dt,
            file_name=f"A_202602074{fmt[0]}{conflict_kind[0]}.json",
        )
    else:
        conflict_row = (
            _csv_row(receipt_id=receipt_id, received_at=conflict_dt)
            if conflict_kind == "date"
            else _csv_row(
                receipt_id=receipt_id,
                received_at=conflict_dt,
                rececon_id=f"R-OTHER-{fmt}-{conflict_kind}",
                insurance_symbol="333303",
                insurance_number="00000003",
                patient_name="別患者 次郎",
            )
        )
        conflict_res = _post_csv(
            care.writer,
            care.store_a,
            _csv(conflict_row),
            file_name=f"A_202602074{fmt[0]}{conflict_kind[0]}.csv",
        )
    assert conflict_res.status_code == 200, conflict_res.text
    active_event_id = _extract_event_id(fmt, conflict_res)
    assert active_event_id != old_event_id
    before_active = _event_row(store_access_db, active_event_id)

    # t5: t1 の旧台帳再処理は、t2 の過去台帳に隠れず有効受付 e2 との衝突 409 を返す。
    monkeypatch.setattr(SystemClock, "now", lambda _clock: t5)
    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{stale_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 409, reprocessed.text
    assert _event_row(store_access_db, old_event_id).source_receipt_id is None
    after_active = _event_row(store_access_db, active_event_id)
    assert after_active.source_receipt_id == receipt_id
    assert after_active.version == before_active.version
    assert after_active.occurred_at == before_active.occurred_at


@pytest.mark.parametrize(
    ("ledger_id", "legacy_file_name", "legacy_file_id"),
    [
        ("imp-legacy-underscore", "A_123.json", "_123"),
        ("imp-legacy-long", f"A{'b' * 128}.json", "b" * 128),
    ],
)
def test_legacy_persisted_file_id_can_be_viewed_and_reprocessed(
    care: CareScenario,
    store_access_db: Path,
    ledger_id: str,
    legacy_file_name: str,
    legacy_file_id: str,
) -> None:
    """旧規約で永続化済みの file_id（先頭 _ / 128文字）を詳細閲覧・再処理できること。"""
    payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": f"RCPT-{ledger_id}",
            "patientId": _PATIENT,
            "receivedAt": "2026-02-01T10:00:00+09:00",
        }
    )
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.insert(nsips_import_files_table).values(
                    id=ledger_id,
                    tenant_id="corp-a",
                    store_id=care.store_a,
                    file_name=legacy_file_name,
                    file_id=legacy_file_id,
                    operation="create",
                    status="failed",
                    is_bulk=False,
                    received_at="2026-02-01T01:00:00+00:00",
                    received_at_utc="2026-02-01T01:00:00+00:00",
                    raw_payload=payload,
                    target_event_id=None,
                    target_event_ids=[],
                    processed_at="2026-02-01T01:00:01+00:00",
                    failure_reason="一時的な失敗",
                    failure_code="TEMP",
                    failure_details={"kind": "conflict"},
                    result_receipts=None,
                    retention_until=None,
                    payload_format="json",
                    patient_id=_PATIENT,
                    recorded_by=care.writer_id,
                )
            )
    finally:
        engine.dispose()

    detail = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["file_id"] == legacy_file_id
    assert detail.json()["status"] == "failed"

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["file_id"] == legacy_file_id
    assert reprocessed.json()["status"] == "applied"
    assert reprocessed.json()["target_event_id"] is not None


def test_legacy_prefixed_file_id_resend_is_idempotent_and_distinguishes_separator(
    care: CareScenario,
    store_access_db: Path,
) -> None:
    """旧規約 file_id（_123 / -123）の再送が冪等になり、区切り違いで誤衝突しないこと。"""
    # 先に通常の A_123.json を登録して実イベントを用意する
    seed = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-LEGACY-RESEND-123",
        received_at="2026-02-01T10:00:00+09:00",
        file_name="A_123seed.json",
    )
    assert seed.status_code == 200, seed.text
    event_id = seed.json()["id"]
    payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": "RCPT-LEGACY-RESEND-123",
            "patientId": _PATIENT,
            "receivedAt": "2026-02-01T10:00:00+09:00",
        }
    )

    # DB に旧規約 file_id="_123" の applied 台帳行を直接投入する
    legacy_ledger_id = "imp-legacy-resend-underscore"
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.insert(nsips_import_files_table).values(
                    id=legacy_ledger_id,
                    tenant_id="corp-a",
                    store_id=care.store_a,
                    file_name="A_123.json",
                    file_id="_123",
                    operation="create",
                    status="applied",
                    is_bulk=False,
                    received_at="2026-02-01T01:00:00+00:00",
                    received_at_utc="2026-02-01T01:00:00+00:00",
                    raw_payload=payload,
                    target_event_id=event_id,
                    target_event_ids=[event_id],
                    processed_at="2026-02-01T01:00:01+00:00",
                    failure_reason=None,
                    failure_code=None,
                    failure_details=None,
                    result_receipts=[
                        {"receipt_id": "RCPT-LEGACY-RESEND-123", "event_id": event_id}
                    ],
                    retention_until=None,
                    payload_format="json",
                    patient_id=_PATIENT,
                    recorded_by=care.writer_id,
                )
            )
    finally:
        engine.dispose()

    before_ledgers = _ledger_count(store_access_db, care.store_a)
    before_events = _event_count(store_access_db, care.store_a)

    # 1. A_123.json 再送 -> 旧規約 "_123" にヒットして冪等返却（二重登録なし）
    resend_underscore = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-LEGACY-RESEND-123",
        received_at="2026-02-01T10:00:00+09:00",
        file_name="A_123.json",
    )
    assert resend_underscore.status_code == 200, resend_underscore.text
    assert resend_underscore.headers.get("X-Nsips-Import-File-Id") == legacy_ledger_id
    assert resend_underscore.json()["id"] == event_id
    assert _ledger_count(store_access_db, care.store_a) == before_ledgers
    assert _event_count(store_access_db, care.store_a) == before_events

    # 2. A-123.json（区切り違い）は "_123" に誤衝突せず独立台帳として登録される
    hyphen = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-LEGACY-HYPHEN-123",
        received_at="2026-02-01T10:00:00+09:00",
        file_name="A-123.json",
    )
    assert hyphen.status_code == 200, hyphen.text
    assert hyphen.headers.get("X-Nsips-Import-File-Id") != legacy_ledger_id

    # 3. 適用済み旧行 "_123" がある状態で B_123.json -> update / is_bulk=True になる
    bulk_after_legacy = _post_json(
        care.writer,
        care.store_a,
        receipt_id="RCPT-LEGACY-RESEND-123",
        received_at="2026-02-01T11:00:00+09:00",
        file_name="B_123.json",
    )
    assert bulk_after_legacy.status_code == 200, bulk_after_legacy.text
    bulk_id = bulk_after_legacy.headers.get("X-Nsips-Import-File-Id")
    assert bulk_id
    bulk_ledger = _get_ledger(care, bulk_id)
    assert bulk_ledger["operation"] == "update"
    assert bulk_ledger["is_bulk"] is True
    assert bulk_ledger["target_event_id"] == event_id

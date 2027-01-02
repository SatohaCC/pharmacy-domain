"""新構造 NSIPS JSON 取込 API の統合テスト（Issue #1071 / AC-01〜AC-03）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.persistence.database import (
    care_events_table,
    create_app_engine,
    nsips_import_files_table,
)
from tests.integration.test_medication_history_api import (
    _API,
    CareScenario,
    _grant,
    _login,
    _staff,
)
from tests.integration.test_medication_history_api import (
    care as care,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db


def _structured_body(
    file_name: str,
    *,
    symbol: str = "1234",
    number: str = "567890",
    name: str = "山田 太郎",
    drug_name: str = "アムロジピン錠5mg",
    dispensing_date: str = "2026-02-01",
    include_patient: bool = True,
    include_prescription: bool = True,
) -> dict[str, object]:
    body: dict[str, object] = {"file_name": file_name}
    if include_patient:
        body["patient"] = {
            "insurance_symbol": symbol,
            "insurance_number": number,
            "name": name,
            "kana": "ヤマダ タロウ",
            "date_of_birth": "1980-04-01",
            "sex": "male",
            "address": "東京都千代田区千代田1-1",
            "local_patient_number": "P000123",
        }
    if include_prescription:
        body["prescription"] = {
            "institution_name": "サンプル内科クリニック",
            "department_name": "内科",
            "prescriber_name": "佐藤 花子",
            "prescription_date": dispensing_date,
            "dispensing_date": dispensing_date,
            "rp_groups": [
                {
                    "rp_number": 1,
                    "dosage_form_code": "1",
                    "usage_name": "1日3回 毎食後",
                    "dispensing_quantity": 14,
                    "drugs": [
                        {
                            "drug_code": "620000001",
                            "drug_name": drug_name,
                            "dosage": "1錠",
                            "days_supply": 14,
                        }
                    ],
                }
            ],
        }
    body["billing"] = {"points": []}
    return body


def _confirm_event(care: CareScenario, event_id: str, *, draft_text: str) -> None:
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
    confirmer = TestClient(care.app, headers={"Origin": "http://testserver"})
    _login(confirmer, "corp-a", f"confirmer-{event_id[:8]}")
    confirm = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirm.status_code == 200, confirm.text


def test_structured_create_idempotent_update_and_logical_delete(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-01 / AC-03: create→同一再送 already_applied→update→delete の一連が HTTP 201 で動く。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    create_body = _structured_body("A_20260201-0001.json")

    created = care.writer.post(url, json=create_body)
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["file_id"] == "20260201-0001"
    assert data["operation"] == "create"
    assert data["status"] == "applied"
    assert data["already_applied"] is False
    assert data["reception_id"]
    assert data["patient_id"]
    reception_id = data["reception_id"]

    # 生 raw_payload が逐語保存されていること（INV-E1）
    engine = create_app_engine(str(store_access_db))
    with engine.connect() as conn:
        ledger_row = (
            conn.execute(
                sa.select(nsips_import_files_table).where(
                    nsips_import_files_table.c.id == created.headers["X-Nsips-Import-File-Id"]
                )
            )
            .mappings()
            .one()
        )
    assert json.loads(ledger_row["raw_payload"]) == create_body

    # 同一内容再送は already_applied=True で無変更応答（INV-S1）
    resent = care.writer.post(url, json=create_body)
    assert resent.status_code == 201, resent.text
    assert resent.json()["already_applied"] is True
    assert resent.json()["reception_id"] == reception_id

    # update で処方内容を全量置換
    update_body = _structured_body("U_20260201-0001.json", drug_name="ロサルタン錠50mg")
    updated = care.writer.post(url, json=update_body)
    assert updated.status_code == 201, updated.text
    assert updated.json()["operation"] == "update"
    assert updated.json()["status"] == "applied"
    assert updated.json()["reception_id"] == reception_id

    # delete は patient/prescription なしで論理取消（物理削除しない）
    deleted = care.writer.post(url, json={"file_name": "D_20260201-0001.json"})
    assert deleted.status_code == 201, deleted.text
    assert deleted.json()["operation"] == "delete"
    assert deleted.json()["status"] == "applied"

    with engine.connect() as conn:
        event_row = (
            conn.execute(sa.select(care_events_table).where(care_events_table.c.id == reception_id))
            .mappings()
            .one()
        )
    assert event_row["source_receipt_id"] is None


def test_structured_update_respects_nsips_change_policy_reopen_and_keep(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-01 / INV-E4: 確定済み受付の update は REOPEN / KEEP_COMPLETED 方針に従って遷移する。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    # 既定 REOPEN 方針: 確定済みイベントが差分確認待ち（reopen_pending=True）へ戻る
    created = care.writer.post(url, json=_structured_body("A_20260202-0001.json"))
    assert created.status_code == 201, created.text
    event_id = created.json()["reception_id"]
    _confirm_event(care, event_id, draft_text="初回指導記録")

    updated = care.writer.post(
        url,
        json=_structured_body("U_20260202-0001.json", drug_name="カンデサルタン錠8mg"),
    )
    assert updated.status_code == 201, updated.text
    assert updated.json()["status"] == "applied"

    engine = create_app_engine(str(store_access_db))
    with engine.connect() as conn:
        row = (
            conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
            .mappings()
            .one()
        )
    assert row["reopen_pending"] in (True, 1)

    # KEEP_COMPLETED 方針: 完了を維持したまま変更表示（nsips_change_visible=True）を残す
    saved_settings = care.admin.put(
        f"{_API}/settings/stores/{care.store_a}",
        json={
            "version": None,
            "checklists": {},
            "nsips_change_policy": "keep_completed",
        },
    )
    assert saved_settings.status_code == 200, saved_settings.text

    created_keep = care.writer.post(url, json=_structured_body("A_20260202-0002.json"))
    assert created_keep.status_code == 201, created_keep.text
    keep_event_id = created_keep.json()["reception_id"]
    _confirm_event(care, keep_event_id, draft_text="完了維持確認")

    updated_keep = care.writer.post(
        url,
        json=_structured_body("U_20260202-0002.json", drug_name="バルサルタン錠80mg"),
    )
    assert updated_keep.status_code == 201, updated_keep.text
    assert updated_keep.json()["status"] == "applied"

    with engine.connect() as conn:
        keep_row = (
            conn.execute(
                sa.select(care_events_table).where(care_events_table.c.id == keep_event_id)
            )
            .mappings()
            .one()
        )
    assert keep_row["reopen_pending"] in (False, 0)
    assert keep_row["nsips_change_visible"] in (True, 1)
    assert keep_row["confirmed_at"] is not None


def test_applied_ledger_rejects_different_payload_without_overwriting_original(
    care: CareScenario, store_access_db: Path
) -> None:
    """INV-E1: 適用済み台帳への異内容再送は 409 で拒否し、元の raw_payload を破壊しない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    original_body = _structured_body("A_20260205-0001.json", drug_name="アムロジピン錠5mg")
    created = care.writer.post(url, json=original_body)
    assert created.status_code == 201, created.text
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    # キー順・空白違いの論理同一 JSON は already_applied=True で無変更応答
    reordered_raw = json.dumps(original_body, sort_keys=True, indent=2, ensure_ascii=False)
    same_logical = care.writer.post(
        url,
        content=reordered_raw.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert same_logical.status_code == 201, same_logical.text
    assert same_logical.json()["already_applied"] is True

    # 異なる内容の再送は 409 競合となり、原本 raw_payload は保持される
    conflict_body = _structured_body("A_20260205-0001.json", drug_name="別の薬剤99mg")
    conflict = care.writer.post(url, json=conflict_body)
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["code"] == "NSIPS_ALREADY_APPLIED_CONFLICT"

    engine = create_app_engine(str(store_access_db))
    with engine.connect() as conn:
        row = (
            conn.execute(
                sa.select(nsips_import_files_table).where(
                    nsips_import_files_table.c.id == ledger_id
                )
            )
            .mappings()
            .one()
        )
    assert json.loads(row["raw_payload"]) == original_body


def test_update_changing_only_dose_frequency_or_quantity_is_applied(
    care: CareScenario, store_access_db: Path
) -> None:
    """INV-E4 / Codex P1: dosage_quantity・single_dose_amount・daily_frequency 変更が反映される。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    base_body = _structured_body("A_20260206-0001.json")
    rx = base_body["prescription"]
    assert isinstance(rx, dict)
    rp = rx["rp_groups"][0]
    rp["daily_frequency"] = 1
    rp["drugs"][0]["dosage_quantity"] = 14.0
    rp["drugs"][0]["single_dose_amount"] = 1.0

    created = care.writer.post(url, json=base_body)
    assert created.status_code == 201, created.text
    event_id = created.json()["reception_id"]
    _confirm_event(care, event_id, draft_text="初回")

    # daily_frequency / single_dose_amount / dosage_quantity のみ変更した U_ を送信
    update_body = json.loads(json.dumps(base_body))
    update_body["file_name"] = "U_20260206-0001.json"
    update_body["prescription"]["rp_groups"][0]["daily_frequency"] = 3
    update_body["prescription"]["rp_groups"][0]["drugs"][0]["dosage_quantity"] = 42.0
    update_body["prescription"]["rp_groups"][0]["drugs"][0]["single_dose_amount"] = 2.0

    updated = care.writer.post(url, json=update_body)
    assert updated.status_code == 201, updated.text
    assert updated.json()["status"] == "applied"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert row["reopen_pending"] in (True, 1)
    assert row["nsips_receipt_version"] == 2
    raw_meds = row["dispensed_medications"]
    med = json.loads(raw_meds)[0] if isinstance(raw_meds, str) else raw_meds[0]
    assert med["frequency_per_day"] == "3"
    assert med["dispensed_quantity"] == "42.0"
    assert med["dose_per_time"] == "2.0"


def test_structured_missing_fields_and_early_update_delete_return_201_failed(
    care: CareScenario,
) -> None:
    """AC-01 / AC-03: 必須欠落・先着 update/delete は台帳 failed 記録のうえ HTTP 201 で返す。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    missing = care.writer.post(
        url,
        json=_structured_body("A_20260203-0001.json", include_patient=False),
    )
    assert missing.status_code == 201, missing.text
    assert missing.json()["status"] == "failed"
    assert missing.json()["error_text"]

    early_update = care.writer.post(url, json=_structured_body("U_20260203-0002.json"))
    assert early_update.status_code == 201, early_update.text
    assert early_update.json()["status"] == "failed"
    assert early_update.json()["error_text"]

    early_delete = care.writer.post(url, json={"file_name": "D_20260203-0003.json"})
    assert early_delete.status_code == 201, early_delete.text
    assert early_delete.json()["status"] == "failed"
    assert early_delete.json()["error_text"]


def test_structured_rejects_invalid_filename_400_and_legacy_v1_422(care: CareScenario) -> None:
    """AC-01 / AC-02: ファイル名不正は HTTP 400、旧 demo v1 JSON は HTTP 422 で拒否する。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    bad_name = care.writer.post(url, json=_structured_body("Z_20260204-0001.json"))
    assert bad_name.status_code == 400, bad_name.text
    assert bad_name.json()["code"] == "NSIPS_INVALID_FILENAME"

    legacy = care.writer.post(
        url,
        json={
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": "demo-001",
            "receivedAt": "2026-02-04T10:00:00+09:00",
        },
    )
    assert legacy.status_code == 422, legacy.text

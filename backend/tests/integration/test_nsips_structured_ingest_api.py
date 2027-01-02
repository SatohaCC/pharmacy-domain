"""新構造 NSIPS JSON 取込 API の統合テスト（Issue #1071 / AC-01〜AC-03）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.medication_history.entities import CareEvent
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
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
    address: str = "東京都千代田区千代田1-1",
    drug_code: str = "620000001",
    drug_name: str = "アムロジピン錠5mg",
    dosage: str = "1錠",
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
            "address": address,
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
                            "drug_code": drug_code,
                            "drug_name": drug_name,
                            "dosage": dosage,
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


def test_structured_accepts_255_char_address_and_120_char_drug_fields(
    care: CareScenario, store_access_db: Path
) -> None:
    """Issue #1076 AC-01: 統一上限（住所255文字・薬剤明細120文字）の正当なJSONが正常適用される。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    long_address = "東" * 255
    res = care.writer.post(
        url,
        json=_structured_body(
            "A_20260207-0001.json",
            symbol="2255",
            number="900255",
            address=long_address,
            drug_code="C" * 120,
            drug_name="薬" * 120,
            dosage="用" * 120,
        ),
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["status"] == "applied"
    patient_id = data["patient_id"]
    assert patient_id

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            profile_row = (
                conn.execute(
                    sa.select(care_patient_profiles_table).where(
                        care_patient_profiles_table.c.patient_id == patient_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert profile_row["address"] == long_address


@pytest.mark.parametrize(
    ("file_name", "address", "drug_code", "drug_name", "dosage"),
    [
        ("A_20260207-0101.json", "東" * 256, "620000001", "アムロジピン錠5mg", "1錠"),
        ("A_20260207-0102.json", "東京都千代田区千代田1-1", "620000001", "", "1錠"),
        ("A_20260207-0103.json", "東京都千代田区千代田1-1", "620000001", "   ", "1錠"),
        ("A_20260207-0104.json", "東京都千代田区千代田1-1", "620000001", "薬" * 121, "1錠"),
        ("A_20260207-0105.json", "東京都千代田区千代田1-1", "C" * 121, "アムロジピン錠5mg", "1錠"),
        (
            "A_20260207-0106.json",
            "東京都千代田区千代田1-1",
            "620000001",
            "アムロジピン錠5mg",
            "用" * 121,
        ),
    ],
)
def test_structured_invalid_address_and_drug_fields_record_failed_ledger(
    care: CareScenario,
    store_access_db: Path,
    file_name: str,
    address: str,
    drug_code: str,
    drug_name: str,
    dosage: str,
) -> None:
    """Issue #1076 AC-01: 住所超過・薬剤明細の空/超過値は422ロールバックせず台帳 failed で返す。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    res = care.writer.post(
        url,
        json=_structured_body(
            file_name,
            address=address,
            drug_code=drug_code,
            drug_name=drug_name,
            dosage=dosage,
        ),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "failed"
    assert body["error_text"]
    ledger_id = res.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            ledger_row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == ledger_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert ledger_row["status"] == "failed"
    assert ledger_row["failure_reason"]


def test_structured_ingest_and_reprocess_capture_domain_error_into_failed_ledger(
    care: CareScenario, store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #1076 AC-02: 取込・再処理で DomainError 発生時も台帳 failed として捕捉・記録する。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    created = care.writer.post(url, json=_structured_body("A_20260208-0001.json"))
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "applied"

    def _raise_conflict(*_args: object, **_kwargs: object) -> CareEvent:
        raise DomainConflictError("薬歴の版が更新済みです。")

    monkeypatch.setattr(CareEvent, "apply_nsips_change", _raise_conflict)

    # 1. 新構造 JSON 取込経路: DomainConflictError がロールバックされず HTTP 201 + failed になる
    failed_update = care.writer.post(
        url,
        json=_structured_body("U_20260208-0001.json", drug_name="ロサルタン錠50mg"),
    )
    assert failed_update.status_code == 201, failed_update.text
    assert failed_update.json()["status"] == "failed"
    assert failed_update.json()["error_text"] == "受付データの競合が発生しました。"
    failed_ledger_id = failed_update.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row_after_ingest = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == failed_ledger_id
                    )
                )
                .mappings()
                .one()
            )
        assert row_after_ingest["status"] == "failed"
        assert row_after_ingest["failure_reason"] == "受付データの競合が発生しました。"

        # 2. 再処理経路（DomainConflictError）: 台帳 failed を維持・更新した上で HTTP 409 を返す
        reprocess_url = f"{_API}/stores/{care.store_a}/nsips-imports/{failed_ledger_id}/reprocess"
        reprocess_conflict = care.writer.post(reprocess_url)
        assert reprocess_conflict.status_code == 409, reprocess_conflict.text
        assert reprocess_conflict.json()["details"]["import_file_id"] == failed_ledger_id

        with engine.connect() as conn:
            row_after_conflict = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == failed_ledger_id
                    )
                )
                .mappings()
                .one()
            )
        assert row_after_conflict["status"] == "failed"
        assert row_after_conflict["failure_reason"] == "受付データの競合が発生しました。"

        # 3. 再処理経路（DomainValidationError）: 台帳 failed を更新した上で HTTP 422 を返す
        def _raise_validation(*_args: object, **_kwargs: object) -> CareEvent:
            raise DomainValidationError("NSIPS 受信版は1以上で指定してください。")

        monkeypatch.setattr(CareEvent, "apply_nsips_change", _raise_validation)
        reprocess_validation = care.writer.post(reprocess_url)
        assert reprocess_validation.status_code == 422, reprocess_validation.text
        assert reprocess_validation.json()["details"]["import_file_id"] == failed_ledger_id

        with engine.connect() as conn:
            row_after_validation = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == failed_ledger_id
                    )
                )
                .mappings()
                .one()
            )
        assert row_after_validation["status"] == "failed"
        assert row_after_validation["failure_reason"] == "受付データの形式が正しくありません。"
    finally:
        engine.dispose()


def test_insurance_matching_is_tenant_scoped_across_stores_and_isolated_across_tenants(
    care: CareScenario,
) -> None:
    """#1077 AC-01/AC-02: 同一法人A/B店舗は同一患者へ突合し、別法人とは分離する。"""
    body_a = _structured_body(
        "A_tenant-scope-001.json",
        symbol="9999",
        number="111222",
    )
    patient_a = body_a["patient"]
    assert isinstance(patient_a, dict)
    patient_a["local_patient_number"] = "LOC-A1"

    first = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body_a)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "applied"
    patient_id_a = first.json()["patient_id"]
    assert patient_id_a

    # 同一法人の別店舗で同一保険証・別レセコン番号 → 同一患者IDに突合される
    body_b = _structured_body(
        "A_tenant-scope-002.json",
        symbol="9999",
        number="111222",
    )
    patient_b = body_b["patient"]
    assert isinstance(patient_b, dict)
    patient_b["local_patient_number"] = "LOC-B1"

    second = care.writer.post(f"{_API}/stores/{care.store_b}/nsips-import", json=body_b)
    assert second.status_code == 201, second.text
    assert second.json()["status"] == "applied"
    assert second.json()["patient_id"] == patient_id_a

    # 別法人の店舗で同一保険証 → 別法人の新規患者として分離される
    foreign_writer_id, _ = _staff(care.tenant_b, "foreign-writer")
    assert (
        _grant(
            care.tenant_b, foreign_writer_id, "medication_history_write", care.foreign_store
        ).status_code
        == 200
    )
    foreign_writer = TestClient(care.app, headers={"Origin": "http://testserver"})
    _login(foreign_writer, "corp-b", "foreign-writer")
    other_body = _structured_body(
        "A_tenant-scope-003.json",
        symbol="9999",
        number="111222",
    )
    other = foreign_writer.post(f"{_API}/stores/{care.foreign_store}/nsips-import", json=other_body)
    assert other.status_code == 201, other.text
    assert other.json()["status"] == "applied"
    assert other.json()["patient_id"] != patient_id_a


def test_local_patient_number_conflict_records_failed_and_backfills_when_missing(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1077 AC-03/AC-04: local_patient_number 衝突は failed/conflict、未紐付けは後追い紐付け。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    # 1. まず local_patient_number なしで患者1を登録
    no_local = _structured_body("A_local-num-001.json", symbol="5001", number="000001")
    patient_1 = no_local["patient"]
    assert isinstance(patient_1, dict)
    del patient_1["local_patient_number"]
    res1 = care.writer.post(url, json=no_local)
    assert res1.status_code == 201, res1.text
    assert res1.json()["status"] == "applied"
    patient_id_1 = res1.json()["patient_id"]

    # 2. 同じ保険証で local_patient_number="SHARED-LOC" を受信 → 患者1へ後追い紐付けされる
    with_local = _structured_body("A_local-num-002.json", symbol="5001", number="000001")
    patient_1_local = with_local["patient"]
    assert isinstance(patient_1_local, dict)
    patient_1_local["local_patient_number"] = "SHARED-LOC"
    res2 = care.writer.post(url, json=with_local)
    assert res2.status_code == 201, res2.text
    assert res2.json()["status"] == "applied"
    assert res2.json()["patient_id"] == patient_id_1

    # 3. 別の保険証（新規患者）で同じ "SHARED-LOC" を受信 → HTTP 500 にならず failed/conflict
    conflict_body = _structured_body("A_local-num-003.json", symbol="5002", number="000002")
    patient_2 = conflict_body["patient"]
    assert isinstance(patient_2, dict)
    patient_2["local_patient_number"] = "SHARED-LOC"
    res3 = care.writer.post(url, json=conflict_body)
    assert res3.status_code == 201, res3.text
    assert res3.json()["status"] == "failed"
    conflict_ledger_id = res3.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == conflict_ledger_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    details = (
        json.loads(row["failure_details"])
        if isinstance(row["failure_details"], str)
        else row["failure_details"]
    )
    assert details["kind"] == "conflict"


def test_link_external_id_translates_integrity_error_to_conflict(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1077 並行対策: link_external_id の一意制約違反が ApplicationConflictError へ変換される。"""
    from datetime import UTC, datetime

    from app.application.foundation.errors import ApplicationConflictError
    from app.domain.auth.identifiers import TenantId
    from app.domain.foundation.primitives import AwareDatetime
    from app.domain.medication_history.identifiers import CarePatientId
    from app.domain.store.identifiers import StoreId
    from app.infrastructure.persistence.medication_history_repository import (
        SqlAlchemyMedicationHistoryRepository,
    )

    body = _structured_body("A_link-conflict-001.json", symbol="7777", number="888999")
    created = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body)
    assert created.status_code == 201 and created.json()["status"] == "applied"
    patient_id = created.json()["patient_id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            tenant_id = conn.execute(
                sa.select(nsips_import_files_table.c.tenant_id).where(
                    nsips_import_files_table.c.file_id == "link-conflict-001"
                )
            ).scalar_one()
            repo = SqlAlchemyMedicationHistoryRepository(conn)
            with pytest.raises(ApplicationConflictError, match="保険証"):
                repo.link_external_id(
                    TenantId(str(tenant_id)),
                    StoreId(care.store_b),
                    "insurance",
                    "7777",
                    "888999",
                    CarePatientId(patient_id),
                    AwareDatetime(datetime.now(UTC)),
                )
    finally:
        engine.dispose()

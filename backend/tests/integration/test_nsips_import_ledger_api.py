"""NSIPS 取込台帳・操作種別（A_/U_/B_/D_）・再送冪等・再処理・認可の API 統合テスト。

NSIPS は CSV に一本化されており、本番 Composition Root に登録された検証用 21 列レイアウト経由で
`POST /nsips-csv-import`・台帳詳細・再処理・並行排他を検証する。
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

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
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity"
)


def _csv_payload(
    receipt_id: str,
    *,
    rececon_id: str = "P000123",
    symbol: str = "1234",
    number: str = "567890",
    name: str = "山田 太郎",
    drug_name: str = "アムロジピン錠5mg",
    received_at: str = "2026-02-01T10:00:00+09:00",
    prescription_date: str = "2026-02-01",
) -> str:
    row = (
        f"{rececon_id},{name},ヤマダ タロウ,1980-04-01,male,"
        f"{symbol},{number},東京都千代田区千代田1-1,{receipt_id},{received_at},"
        f"サンプル内科クリニック,内科,佐藤 花子,{prescription_date},"
        f"620000001,{drug_name},1錠,1,3,14,42"
    )
    return f"{_HEADER}\n{row}\n"


def _post_csv(client: TestClient, store_id: str, payload: str, *, file_name: str):
    return client.post(
        f"{_API}/stores/{store_id}/nsips-csv-import",
        json={"payload": payload, "file_name": file_name},
    )


def test_ledger_persists_raw_payload_and_is_idempotent_per_store(
    care: CareScenario,
) -> None:
    """台帳生データ保存・同一店舗再送冪等・別店舗独立を検証する。"""
    payload = _csv_payload("RCPT-LEDGER-001")
    first = _post_csv(care.writer, care.store_a, payload, file_name="A_ledger-001.csv")
    assert first.status_code == 200, first.text
    ledger_id = first.headers["X-Nsips-Import-File-Id"]
    assert first.json()["results"][0]["applied"] == "created"

    resend = _post_csv(care.writer, care.store_a, payload, file_name="A_ledger-001.csv")
    assert resend.status_code == 200, resend.text
    assert resend.headers["X-Nsips-Import-File-Id"] == ledger_id
    assert resend.json()["results"][0]["applied"] == "skipped"
    assert resend.json()["results"][0]["event_id"] == first.json()["results"][0]["event_id"]

    other_store = _post_csv(care.writer, care.store_b, payload, file_name="A_ledger-001.csv")
    assert other_store.status_code == 200, other_store.text
    assert other_store.headers["X-Nsips-Import-File-Id"] != ledger_id
    assert other_store.json()["results"][0]["applied"] == "created"
    # 保険記号・番号突合は法人スコープ共通のため同一 patient_id になる（#1077）。
    assert (
        other_store.json()["results"][0]["patient_id"] == first.json()["results"][0]["patient_id"]
    )

    detail = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}")
    assert detail.status_code == 200, detail.text
    assert detail.headers.get("Cache-Control") == "private, no-store"
    assert detail.json()["raw_payload"] == payload
    assert detail.json()["operation"] == "create"
    assert detail.json()["status"] == "applied"
    assert detail.json()["is_bulk"] is False


def test_bulk_prefix_switches_between_create_and_update(
    care: CareScenario, store_access_db: Path
) -> None:
    """B_ 初回は create+is_bulk=True、A_ 適用済み後の B_ は update+is_bulk=True。"""
    bulk_first = _post_csv(
        care.writer, care.store_a, _csv_payload("RCPT-BULK-SOLO"), file_name="B_bulk-only.csv"
    )
    assert bulk_first.status_code == 200, bulk_first.text
    bulk_ledger_id = bulk_first.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == bulk_ledger_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert row["operation"] == "create"
    assert row["is_bulk"] in (True, 1)

    reg = _post_csv(
        care.writer, care.store_a, _csv_payload("RCPT-BULK-AFTER"), file_name="A_bulk-after.csv"
    )
    assert reg.status_code == 200, reg.text
    bulk_upd = _post_csv(
        care.writer,
        care.store_a,
        _csv_payload("RCPT-BULK-AFTER", drug_name="ロサルタン錠50mg"),
        file_name="B_bulk-after.csv",
    )
    assert bulk_upd.status_code == 200, bulk_upd.text
    assert bulk_upd.json()["results"][0]["event_id"] == reg.json()["results"][0]["event_id"]
    assert bulk_upd.json()["results"][0]["applied"] == "overwrote"

    bulk_upd_id = bulk_upd.headers["X-Nsips-Import-File-Id"]
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            upd_row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == bulk_upd_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert upd_row["operation"] == "update"
    assert upd_row["is_bulk"] in (True, 1)


@pytest.mark.parametrize(
    "invalid_name",
    [
        "Z_20260201.csv",
        "A20260201.csv",
        "A_20260201.pdf",
        "A__bad.csv",
        "../A_20260201.csv",
    ],
)
def test_invalid_filename_returns_400_without_creating_ledger(
    care: CareScenario, store_access_db: Path, invalid_name: str
) -> None:
    """ファイル名不正は NSIPS_INVALID_FILENAME / HTTP 400 で拒否し台帳を作らない。"""
    response = _post_csv(
        care.writer, care.store_a, _csv_payload("RCPT-BAD"), file_name=invalid_name
    )
    assert response.status_code == 400, response.text
    assert response.json()["code"] == "NSIPS_INVALID_FILENAME"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            count = conn.execute(
                sa.select(sa.func.count()).select_from(nsips_import_files_table)
            ).scalar_one()
    finally:
        engine.dispose()
    assert count == 0


def test_failed_delete_can_be_reprocessed_after_create_arrives(
    care: CareScenario, store_access_db: Path
) -> None:
    """先着 D_ は 404 で台帳に残り、create 到着後に reprocess で論理取消される。"""
    payload = _csv_payload("RCPT-REPROC-001")
    early = _post_csv(care.writer, care.store_a, payload, file_name="D_reproc-001.csv")
    assert early.status_code == 404, early.text
    failed_ledger_id = early.json()["details"]["import_file_id"]

    created = _post_csv(care.writer, care.store_a, payload, file_name="A_reproc-001.csv")
    assert created.status_code == 200, created.text
    event_id = created.json()["results"][0]["event_id"]

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{failed_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["status"] == "applied"
    assert reprocessed.json()["target_event_id"] == event_id

    # 適用済み台帳の再処理は 409 で拒否
    again = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{failed_ledger_id}/reprocess"
    )
    assert again.status_code == 409, again.text


def test_ledger_detail_hides_other_tenant_and_denies_unauthorized_user(
    care: CareScenario,
) -> None:
    """台帳閲覧は他法人・別店舗を 404 で隠蔽し、権限なしユーザーを 403 で拒否する。"""
    created = _post_csv(
        care.writer, care.store_a, _csv_payload("RCPT-RBAC-001"), file_name="A_rbac-001.csv"
    )
    assert created.status_code == 200, created.text
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    assert (
        care.writer.get(f"{_API}/stores/{care.foreign_store}/nsips-imports/{ledger_id}").status_code
        == 404
    )
    assert (
        care.writer.get(f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_id}").status_code
        == 403
    )

    no_perm_id, _ = _staff(care.admin, "no-ledger-perm")
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as no_perm:
        _login(no_perm, "corp-a", "no-ledger-perm")
        assert (
            no_perm.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}").status_code
            == 403
        )
    assert (
        _grant(care.admin, no_perm_id, "medication_history_read", care.store_a).status_code == 200
    )


def test_ledger_get_denied_responses_carry_no_store_header(care: CareScenario) -> None:
    """台帳閲覧の拒否応答（403 / 404）にも private, no-store を付与する。"""
    created = _post_csv(
        care.writer, care.store_a, _csv_payload("RCPT-NOSTORE-001"), file_name="A_nostore-001.csv"
    )
    assert created.status_code == 200, created.text
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    denied_404 = care.writer.get(f"{_API}/stores/{care.foreign_store}/nsips-imports/{ledger_id}")
    assert denied_404.status_code == 404
    assert denied_404.headers.get("Cache-Control") == "private, no-store"

    denied_403 = care.writer.get(f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_id}")
    assert denied_403.status_code == 403
    assert denied_403.headers.get("Cache-Control") == "private, no-store"


def test_reprocess_endpoint_requires_store_write_and_redacts_raw_without_read(
    care: CareScenario,
) -> None:
    """再処理は write 権限必須で、read 権限なしの場合は raw_payload を空文字で非露出にする。"""
    payload = _csv_payload("RCPT-REDACT-001")
    early = _post_csv(care.writer, care.store_a, payload, file_name="D_redact-001.csv")
    assert early.status_code == 404
    failed_id = early.json()["details"]["import_file_id"]

    assert (
        _post_csv(care.writer, care.store_a, payload, file_name="A_redact-001.csv").status_code
        == 200
    )

    write_only_id, _ = _staff(care.admin, "reproc-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as write_only:
        _login(write_only, "corp-a", "reproc-write-only")
        reprocessed = write_only.post(
            f"{_API}/stores/{care.store_a}/nsips-imports/{failed_id}/reprocess"
        )
        assert reprocessed.status_code == 200, reprocessed.text
        assert reprocessed.json()["status"] == "applied"
        assert reprocessed.json()["raw_payload"] == ""


def test_concurrent_same_key_ingest_is_idempotent(
    care: CareScenario, store_access_db: Path
) -> None:
    """同一キーの並行送信でも二重台帳・二重受付にならず冪等に完了する。"""
    payload = _csv_payload("RCPT-CONC-001")

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                _post_csv, care.writer, care.store_a, payload, file_name="A_concurrent-001.csv"
            )
            for _ in range(2)
        ]
        first, second = (f.result() for f in futures)

    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["results"][0]["event_id"] == second.json()["results"][0]["event_id"]
    assert first.headers["X-Nsips-Import-File-Id"] == second.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            ledger_count = conn.execute(
                sa.select(sa.func.count())
                .select_from(nsips_import_files_table)
                .where(nsips_import_files_table.c.file_id == "concurrent-001")
            ).scalar_one()
    finally:
        engine.dispose()
    assert ledger_count == 1


def test_reprocessing_older_failed_delete_does_not_unlink_newer_bulk_update(
    care: CareScenario, store_access_db: Path
) -> None:
    """古い failed D_ 再処理で最新 B_ 適用済みの受付が誤取消されない。"""
    base = _csv_payload("RCPT-ORDER-001", drug_name="初期A薬")
    early_d = _post_csv(care.writer, care.store_a, base, file_name="D_order-001.csv")
    assert early_d.status_code == 404
    d_ledger_id = early_d.json()["details"]["import_file_id"]

    created = _post_csv(care.writer, care.store_a, base, file_name="A_order-001.csv")
    assert created.status_code == 200
    event_id = created.json()["results"][0]["event_id"]

    bulk_u = _post_csv(
        care.writer,
        care.store_a,
        _csv_payload("RCPT-ORDER-001", drug_name="最新B薬"),
        file_name="B_order-001.csv",
    )
    assert bulk_u.status_code == 200

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{d_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text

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
    assert row["source_receipt_id"] == "RCPT-ORDER-001"
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "最新B薬"

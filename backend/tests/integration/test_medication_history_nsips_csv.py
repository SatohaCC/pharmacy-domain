"""NSIPS CSV 取込 API の統合テスト（Issue #1071 / #1083）。

既定の CSV パーサはレイアウト未登録（空レジストリ）のため、旧固定 22 列 CSV は
`NSIPS_CSV_UNSUPPORTED_COLUMNS` で拒否され、台帳へ失敗が記録される。
また、テスト専用のレイアウトを差し込んだフィクスチャで CSV の適用・再送・上書き・
論理削除・受信順スキップ・失敗再送・再処理の回帰を保護する。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.application.nsips.reception import (
    CsvRowError,
    NsipsCsvDrugRow,
    NsipsCsvReceipt,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.nsips.csv_parser import NsipsCsvLayout, VersionedNsipsCsvParser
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
    _save,
    _staff,
)
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_LEGACY_22_CSV = (
    ",".join(f"col{i}" for i in range(22)) + "\n" + ",".join(f"val{i}" for i in range(22)) + "\n"
)

# 本番の未登録 22 列レイアウトと区別するため、テスト専用レイアウトは 21 列で定義する。
_TEST_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity"
)

_ROW_A = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,female,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30"
)

_ROW_B = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,female,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "2233445,ロスバスタチン錠2.5mg,朝食後,1錠,1回,30日,30"
)

_ROW_A_CHANGED = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,female,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,14日,14"
)

_ROW_C_NEW_INSURANCE = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,female,"
    "999999,11111111,東京都新宿区1-2-3,RCPT-002,2026-03-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30"
)

_ROW_D_OTHER_PATIENT = (
    "R002,佐藤 太郎,サトウ タロウ,1970-05-05,male,"
    "777777,22222222,東京都新宿区4-5-6,RCPT-010,2026-03-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30"
)

_ROW_E_CONFLICT = (
    "R002,山田 花子,ヤマダ ハナコ,1980-01-01,female,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-011,2026-03-02T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-02,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30"
)


def _parse_test_csv_rows(records: list[list[str]]) -> ParsedNsipsCsv:
    """テスト専用の 21 列 CSV レイアウトを ParsedNsipsCsv へ変換する。"""
    data_rows = records[1:]
    grouped: dict[str, list[tuple[int, list[str]]]] = {}
    errors: list[CsvRowError] = []
    for row_no, cols in enumerate(data_rows, start=2):
        try:
            date.fromisoformat(cols[3])
            datetime.fromisoformat(cols[9])
            date.fromisoformat(cols[13])
        except ValueError:
            errors.append(
                CsvRowError(row=row_no, column="date", reason="日付または日時の形式が不正です。")
            )
            continue
        grouped.setdefault(cols[8], []).append((row_no, cols))
    if errors:
        raise NsipsCsvValidationError("CSVの検証に失敗しました。", row_errors=tuple(errors))
    receipts: list[NsipsCsvReceipt] = []
    for receipt_id, items in grouped.items():
        first_row, head = items[0]
        drugs = tuple(
            NsipsCsvDrugRow(
                drug_code=cols[14],
                drug_name=cols[15],
                dosage=cols[16],
                dose_per_time=cols[17],
                frequency_per_day=cols[18],
                days=cols[19],
                dispensed_quantity=cols[20],
            )
            for _, cols in items
        )
        receipts.append(
            NsipsCsvReceipt(
                receipt_id=receipt_id,
                received_at=datetime.fromisoformat(head[9]),
                rececon_patient_id=head[0],
                patient_name=head[1],
                patient_name_kana=head[2],
                birth_date=date.fromisoformat(head[3]),
                sex=head[4],
                insurance_symbol=head[5],
                insurance_number=head[6],
                address=head[7],
                institution_name=head[10],
                department_name=head[11],
                prescriber_name=head[12],
                prescription_date=date.fromisoformat(head[13]),
                drugs=drugs,
                first_row=first_row,
            )
        )
    return ParsedNsipsCsv(receipts=tuple(receipts), row_count=len(data_rows))


def _csv(*rows: str) -> str:
    return "\n".join([_TEST_HEADER, *rows]) + "\n"


def _post_csv(client: TestClient, store: str, payload: str, *, file_name: str | None = None):
    body: dict[str, object] = {"payload": payload}
    if file_name is not None:
        body["file_name"] = file_name
    return client.post(f"{_API}/stores/{store}/nsips-csv-import", json=body)


@pytest.fixture
def csv_care(care: CareScenario) -> CareScenario:
    """本番既定を汚さずテスト専用 21 列レイアウトを登録したサービスを使う。"""
    service = care.app.state.nsips_import_service
    service._csv_parser = VersionedNsipsCsvParser(
        layouts={
            21: NsipsCsvLayout(
                version="test-21col",
                column_count=21,
                parse_rows=_parse_test_csv_rows,
            )
        }
    )
    return care


def _confirm_event_with_pharmacist(care: CareScenario, event_id: str, login_id: str) -> TestClient:
    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "CSV取込の記載"}},
    )
    assert draft.status_code == 200, draft.text
    confirmer_id, confirmer_staff_id = _staff(care.admin, login_id)
    today = datetime.now(JAPAN_TIME).date()
    saved = care.admin.post(
        f"/api/tenant/staff/{confirmer_staff_id}/qualifications",
        json={
            "kind": "保険薬剤師",
            "identifier": f"CSV-{login_id}",
            "experience_years": "1",
            "valid_from": (today - timedelta(days=2)).isoformat(),
            "valid_to": None,
        },
    )
    assert saved.status_code == 201, saved.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"Origin": "http://testserver"})
    _login(confirmer, "corp-a", login_id)
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmer


def test_csv_import_rejects_unregistered_22_column_csv_and_records_failed_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-04: 旧固定 22 列 CSV は未登録バージョンとして拒否され台帳 failed に残る。"""
    response = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-csv-import",
        json={"payload": _LEGACY_22_CSV, "file_name": "A_legacy-22col.csv"},
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    import_file_id = response.json()["details"]["import_file_id"]
    assert import_file_id

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == import_file_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()

    assert row["status"] == "failed"
    assert row["failure_reason"] == "CSVの列数が未登録のバージョンです。"


def test_csv_import_rejects_invalid_filename_with_400_and_unauthorized_store_with_403(
    care: CareScenario,
) -> None:
    """AC-04 / INV-A1: CSV 取込もファイル名不正 400・他法人店舗 403 を維持する。"""
    bad_name = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-csv-import",
        json={"payload": _LEGACY_22_CSV, "file_name": "Z_bad-name.csv"},
    )
    assert bad_name.status_code == 400, bad_name.text
    assert bad_name.json()["code"] == "NSIPS_INVALID_FILENAME"

    forbidden = care.writer.post(
        f"{_API}/stores/{care.foreign_store}/nsips-csv-import",
        json={"payload": _LEGACY_22_CSV, "file_name": "A_other.csv"},
    )
    assert forbidden.status_code == 403, forbidden.text


def test_csv_import_creates_patient_matches_existing_and_rejects_rececon_conflict(
    csv_care: CareScenario,
) -> None:
    """AC-01 / INV-S1 / INV-X1: 新規患者作成・保険証変更時のレセコンID突合・衝突 409 を検証。"""
    first = _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_A, _ROW_B))
    assert first.status_code == 200, first.text
    result = first.json()["results"][0]
    assert result["receipt_id"] == "RCPT-001"
    assert result["applied"] == "created"
    assert result["created_patient"] is True
    assert result["version"] == 1
    assert isinstance(result["public_ref"], str) and len(result["public_ref"]) >= 8

    # 保険記号・番号変更後も同一 rececon_patient_id なら同じ患者へ突合される。
    insurance_changed = _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_C_NEW_INSURANCE))
    assert insurance_changed.status_code == 200, insurance_changed.text
    matched = insurance_changed.json()["results"][0]
    assert matched["applied"] == "created"
    assert matched["created_patient"] is False
    assert matched["patient_id"] == result["patient_id"]

    # 別患者へ既紐付けの rececon_patient_id が届いた場合は 409 競合。
    other = _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_D_OTHER_PATIENT))
    assert other.status_code == 200, other.text
    conflicted = _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_E_CONFLICT))
    assert conflicted.status_code == 409, conflicted.text


def test_csv_import_idempotent_resend_and_overwrite_policies(
    csv_care: CareScenario,
) -> None:
    """AC-02 / INV-E4: 同一内容スキップ・REOPEN・再完了・KEEP_COMPLETED を検証。"""
    first = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="A_csv-policy-01.csv"
    )
    assert first.status_code == 200, first.text
    event_id = first.json()["results"][0]["event_id"]
    patient_id = first.json()["results"][0]["patient_id"]

    # 同一ファイル名の再送は冪等に skipped を返す。
    resent = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="A_csv-policy-01.csv"
    )
    assert resent.status_code == 200, resent.text
    assert resent.json()["results"][0]["applied"] == "skipped"
    assert resent.json()["results"][0]["event_id"] == event_id

    # 確定後に内容変更を上書きすると REOPEN 方針では差分確認待ちへ戻る。
    confirmer = _confirm_event_with_pharmacist(csv_care, event_id, "csv-reopen-confirmer")
    overwritten = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A_CHANGED), file_name="U_csv-policy-01.csv"
    )
    assert overwritten.status_code == 200, overwritten.text
    assert overwritten.json()["results"][0]["applied"] == "overwrote"
    base_version = overwritten.json()["results"][0]["version"]

    reopen_history = csv_care.writer.post(
        f"{_API}/stores/{csv_care.store_a}/patient-history",
        json={"patient_id": patient_id},
    )
    assert reopen_history.status_code == 200, reopen_history.text
    reopen_event = next(e for e in reopen_history.json()["events"] if e["id"] == event_id)
    assert reopen_event["reopen_pending"] is True

    # 差分確認のみで再完了できる。
    recompleted = confirmer.post(
        f"{_API}/stores/{csv_care.store_a}/events/{event_id}/nsips-recomplete",
        json={"receipt_version": 2, "base_version": base_version},
    )
    assert recompleted.status_code == 200, recompleted.text
    assert recompleted.json()["reopen_pending"] is False

    # KEEP_COMPLETED 方針では確定状態を維持したまま nsips_change_visible のみ立てる。
    assert _save(csv_care.admin, "corporation", None, {}, "keep_completed").status_code == 200
    keep_row = _ROW_A.replace("RCPT-001", "RCPT-KEEP").replace(
        "2026-02-01T10:00:00+09:00", "2026-02-02T10:00:00+09:00"
    )
    keep_changed = _ROW_A_CHANGED.replace("RCPT-001", "RCPT-KEEP").replace(
        "2026-02-01T10:00:00+09:00", "2026-02-02T10:00:00+09:00"
    )
    created_keep = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(keep_row), file_name="A_csv-keep-01.csv"
    )
    assert created_keep.status_code == 200, created_keep.text
    keep_event_id = created_keep.json()["results"][0]["event_id"]
    _confirm_event_with_pharmacist(csv_care, keep_event_id, "csv-keep-confirmer")

    updated_keep = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(keep_changed), file_name="U_csv-keep-01.csv"
    )
    assert updated_keep.status_code == 200, updated_keep.text
    assert updated_keep.json()["results"][0]["applied"] == "overwrote"

    keep_history = csv_care.writer.post(
        f"{_API}/stores/{csv_care.store_a}/patient-history",
        json={"patient_id": patient_id},
    )
    assert keep_history.status_code == 200, keep_history.text
    keep_event = next(e for e in keep_history.json()["events"] if e["id"] == keep_event_id)
    assert keep_event["reopen_pending"] is False
    assert keep_event["nsips_change_visible"] is True
    assert keep_event["confirmed_at"] is not None


def test_csv_import_logical_delete_and_newer_applied_guard(
    csv_care: CareScenario, store_access_db: Path
) -> None:
    """AC-02 / AC-03 / INV-E1: 失敗再現・reprocess による D_ 論理削除・受信順スキップを検証。"""
    # 先着 D_ は対象不存在で 404 となり台帳に failed/not_found が保存される。
    early_delete = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="D_csv-order-01.csv"
    )
    assert early_delete.status_code == 404, early_delete.text
    delete_ledger_id = early_delete.json()["details"]["import_file_id"]

    # 登録到着後でも、同一 D_ の再送は再処理せず保存済み 404 を返す。
    created = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="A_csv-order-01.csv"
    )
    assert created.status_code == 200, created.text
    event_id = created.json()["results"][0]["event_id"]

    resent_delete = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="D_csv-order-01.csv"
    )
    assert resent_delete.status_code == 404, resent_delete.text
    assert resent_delete.json()["details"]["import_file_id"] == delete_ledger_id

    # より新しい B_ で別薬剤へ更新する。
    latest_row = _ROW_A.replace("アムロジピン錠5mg", "最新バルサルタン錠80mg")
    latest_bulk = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(latest_row), file_name="B_csv-order-01.csv"
    )
    assert latest_bulk.status_code == 200, latest_bulk.text

    # 新しい B_ 適用済みの後に古い failed D_ を再処理しても受信順ガードで論理取消されない。
    reprocessed_delete = csv_care.writer.post(
        f"{_API}/stores/{csv_care.store_a}/nsips-imports/{delete_ledger_id}/reprocess"
    )
    assert reprocessed_delete.status_code == 200, reprocessed_delete.text
    assert reprocessed_delete.json()["status"] == "applied"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            preserved_row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert preserved_row["source_receipt_id"] == "RCPT-001"

    # 新しい D_（最新時刻）で論理削除すると source_receipt_id が解除される。
    new_delete = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="D_csv-order-02.csv"
    )
    assert new_delete.status_code == 200, new_delete.text
    assert new_delete.json()["results"][0]["applied"] == "deleted"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            deleted_row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert deleted_row["source_receipt_id"] is None


def test_csv_import_conflict_failure_can_be_reprocessed_on_resend_and_rejects_future_datetime(
    csv_care: CareScenario,
) -> None:
    """AC-03 / INV-E3: 競合失敗の再送再処理・未来受付日時拒否・行別エラー記録を検証。"""
    # 未来の受付日時は 422 で拒否される（INV-E3）。
    future_row = _ROW_A.replace("2026-02-01T10:00:00+09:00", "2099-02-01T10:00:00+09:00")
    future_resp = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(future_row), file_name="A_csv-future-01.csv"
    )
    assert future_resp.status_code == 422, future_resp.text
    assert future_resp.json()["errors"]

    # 同一 file_name の未来日時再送は再処理せず保存済み失敗を再現する。
    future_resent = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_A), file_name="A_csv-future-01.csv"
    )
    assert future_resent.status_code == 422, future_resent.text
    assert (
        future_resent.json()["details"]["import_file_id"]
        == future_resp.json()["details"]["import_file_id"]
    )

    # 競合失敗（rececon 衝突 409）は同一 file_name の修正再送で再処理して成功する。
    assert _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_A)).status_code == 200
    assert (
        _post_csv(csv_care.writer, csv_care.store_a, _csv(_ROW_D_OTHER_PATIENT)).status_code == 200
    )
    conflict_resp = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(_ROW_E_CONFLICT), file_name="A_csv-conflict-01.csv"
    )
    assert conflict_resp.status_code == 409, conflict_resp.text
    conflict_ledger_id = conflict_resp.json()["details"]["import_file_id"]

    fixed_row = _ROW_E_CONFLICT.replace("R002,", "R001,")
    retried = _post_csv(
        csv_care.writer, csv_care.store_a, _csv(fixed_row), file_name="A_csv-conflict-01.csv"
    )
    assert retried.status_code == 200, retried.text
    assert retried.headers["X-Nsips-Import-File-Id"] == conflict_ledger_id
    assert retried.json()["results"][0]["applied"] == "created"

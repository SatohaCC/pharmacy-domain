"""NSIPS CSV 取込 API の統合テスト（Issue #1071 / AC-02・AC-04）。

既定の CSV パーサはレイアウト未登録（空レジストリ）のため、旧固定 22 列 CSV は
`NSIPS_CSV_UNSUPPORTED_COLUMNS` で拒否され、台帳へ失敗が記録される。
"""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa

from app.infrastructure.persistence.database import (
    create_app_engine,
    nsips_import_files_table,
)
from tests.integration.test_medication_history_api import _API, CareScenario
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_LEGACY_22_CSV = (
    ",".join(f"col{i}" for i in range(22)) + "\n" + ",".join(f"val{i}" for i in range(22)) + "\n"
)


def test_csv_import_rejects_unregistered_22_column_csv_and_records_failed_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-02 / AC-04: 旧固定 22 列 CSV は未登録バージョンとして拒否され台帳 failed に残る。"""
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
    """AC-01 / INV-A1: CSV 取込もファイル名不正 400・他法人店舗 403 を維持する。"""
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

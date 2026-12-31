"""CSV 列数によるバージョン判定・委譲パーサの単体テスト（AC-05 / INV-X1）。"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.application.medication_history.reception import (
    NsipsCsvReceipt,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)
from app.infrastructure.nsips.csv_parser import CSV_VERSION_CONVERTERS, VersionedNsipsCsvParser

_V1_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)
_V1_ROW = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)


def test_versioned_csv_parser_registers_22_column_demo_v1_and_parses() -> None:
    assert 22 in CSV_VERSION_CONVERTERS
    parsed = VersionedNsipsCsvParser().parse(f"{_V1_HEADER}\n{_V1_ROW}\n")

    assert parsed.row_count == 1
    assert len(parsed.receipts) == 1
    assert parsed.receipts[0].receipt_id == "RCPT-001"


def test_versioned_csv_parser_dispatches_to_converter_registered_for_column_count() -> None:
    # 準備: 3 列版の仮変換関数を登録する
    dispatched: list[list[list[str]]] = []

    def _convert_v2(records: list[list[str]]) -> ParsedNsipsCsv:
        dispatched.append(records)
        return ParsedNsipsCsv(
            receipts=(
                NsipsCsvReceipt(
                    receipt_id=records[1][0],
                    received_at=datetime(2026, 2, 1, 1, 0, tzinfo=UTC),
                    rececon_patient_id="R999",
                    patient_name="検証 太郎",
                    patient_name_kana="ケンショウ タロウ",
                    birth_date=None,
                    sex="male",
                    insurance_symbol="111",
                    insurance_number="222",
                    address="",
                    institution_name="",
                    department_name="",
                    prescriber_name="",
                    prescription_date=None,
                    first_row=2,
                ),
            ),
            row_count=1,
        )

    parser = VersionedNsipsCsvParser(converters={3: _convert_v2})

    # 操作: 3 列の CSV を渡す
    parsed = parser.parse("col1,col2,col3\nRCPT-V2,x,y\n")

    # 検証: 列数 3 に登録した変換関数へ委譲される
    assert len(dispatched) == 1
    assert parsed.receipts[0].receipt_id == "RCPT-V2"


def test_versioned_csv_parser_rejects_unregistered_column_count() -> None:
    # 反証テスト: 未登録の列数（5 列）は形式エラーとして拒否される
    five_col_csv = "c1,c2,c3,c4,c5\nv1,v2,v3,v4,v5\n"

    with pytest.raises(NsipsCsvValidationError) as exc_info:
        VersionedNsipsCsvParser().parse(five_col_csv)

    assert exc_info.value.code == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    assert exc_info.value.details.get("column_count") == 5


def test_versioned_csv_parser_converts_csv_error_to_validation_error() -> None:
    # 反証テスト: csv.reader 自体の構文エラーは未処理例外でなく検証エラーになる
    with pytest.raises(NsipsCsvValidationError):
        VersionedNsipsCsvParser().parse(f"col1,{'x' * 200_000},col3\nv1,v2,v3\n")


def test_nsips_parsers_are_isolated_under_infrastructure_nsips() -> None:
    # AC-05: application 層は infrastructure.nsips へ直接依存しない
    app_dir = Path(__file__).resolve().parents[2] / "app" / "application" / "medication_history"
    for py_file in app_dir.glob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        assert "app.infrastructure.nsips" not in source

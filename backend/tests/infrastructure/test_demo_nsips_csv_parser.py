"""NSIPSのCSVパーサー（v1・固定22列）の単体テスト。"""

import pytest

from app.application.foundation.errors import ApplicationValidationError
from app.infrastructure.demo_nsips_csv_parser import DemoNsipsCsvParser, parse_nsips_csv

_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)

_ROW_A = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)

_ROW_B = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "2233445,ロスバスタチン錠2.5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)


def _csv(*rows: str) -> str:
    return "\n".join([_HEADER, *rows]) + "\n"


def test_parse_groups_rows_by_receipt() -> None:
    parsed = parse_nsips_csv(_csv(_ROW_A, _ROW_B))

    assert parsed.row_count == 2
    assert len(parsed.receipts) == 1
    receipt = parsed.receipts[0]
    assert receipt.receipt_id == "RCPT-001"
    assert receipt.first_row == 2
    assert receipt.patient_name == "山田 花子"
    assert receipt.sex == "female"
    assert [drug.drug_code for drug in receipt.drugs] == ["1234567", "2233445"]


def test_parse_accepts_naive_datetime_as_jst() -> None:
    row = _ROW_A.replace("2026-02-01T10:00:00+09:00", "2026-02-01T10:00:00")

    parsed = parse_nsips_csv(_csv(row))

    assert parsed.receipts[0].received_at.utcoffset() is not None


def test_parse_skips_blank_lines_without_shifting_row_numbers() -> None:
    parsed = parse_nsips_csv("\n" + _HEADER + "\n\n" + _ROW_A + "\n")

    assert parsed.row_count == 1
    assert parsed.receipts[0].first_row == 2


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "rececon_patient_id\nR001\n",
        _csv(_ROW_A.replace("1980-01-01", "not-a-date")),
        _csv(_ROW_A.replace("2026-02-01T10:00:00+09:00", "not-a-datetime")),
        _csv(_ROW_A.replace(",女,", ",男性,")),
        _csv(_ROW_A.replace("RCPT-001", "")),
        _csv(_ROW_A.replace("1234567,アムロジピン錠5mg", "1234567,")),
        _csv(_ROW_A + ",extra"),
    ],
)
def test_parse_rejects_invalid_data(payload: str) -> None:
    with pytest.raises(ApplicationValidationError):
        parse_nsips_csv(payload)


def test_parse_rejects_mismatched_patient_within_receipt() -> None:
    other = _ROW_B.replace("123456,78901234", "999999,11111111")

    with pytest.raises(ApplicationValidationError, match="検証に失敗"):
        parse_nsips_csv(_csv(_ROW_A, other))


def test_parse_reports_file_row_numbers() -> None:
    bad = _ROW_A.replace("1980-01-01", "not-a-date")

    try:
        parse_nsips_csv(_csv(_ROW_A, bad))
    except ApplicationValidationError as exc:
        assert exc.details["error_count"] == 1
        from app.application.medication_history.reception import NsipsCsvValidationError

        assert isinstance(exc, NsipsCsvValidationError)
        assert [(err.row, err.column) for err in exc.row_errors] == [(3, "birth_date")]
    else:
        raise AssertionError("検証エラーが発生しませんでした。")


def test_parse_rejects_too_many_rows() -> None:
    rows = [_ROW_A.replace("RCPT-001", f"RCPT-{index:04d}") for index in range(1001)]

    with pytest.raises(ApplicationValidationError, match="上限"):
        parse_nsips_csv(_csv(*rows))


def test_parser_class_delegates_to_function() -> None:
    assert DemoNsipsCsvParser().parse(_csv(_ROW_A)).row_count == 1

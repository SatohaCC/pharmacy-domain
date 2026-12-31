"""NSIPS ファイル名操作判定パーサの単体テスト（AC-02 / INV-T1 / INV-X1）。"""

import pytest

from app.application.foundation.errors import ApplicationValidationError
from app.infrastructure.nsips.filename import DefaultNsipsFileNameParser, parse_nsips_file_name


@pytest.mark.parametrize(
    ("file_name", "expected_operation", "expected_file_id"),
    [
        ("A20260201001.csv", "register", "20260201001"),
        ("U20260201001.csv", "update", "20260201001"),
        ("D20260201001.csv", "delete", "20260201001"),
        ("B20260201001.csv", "bulk", "20260201001"),
        ("A20260201-01_a.json", "register", "20260201-01_a"),
        ("U99999", "update", "99999"),
    ],
)
def test_parse_nsips_file_name_classifies_operation_and_file_id(
    file_name: str, expected_operation: str, expected_file_id: str
) -> None:
    parsed = DefaultNsipsFileNameParser().parse(file_name)

    assert parsed.file_name == file_name
    assert parsed.operation == expected_operation
    assert parsed.file_id == expected_file_id


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        "X20260201001.csv",
        "R20260201001.csv",
        "a20260201001.csv",
        "u20260201001.csv",
        "120260201001.csv",
        "A.csv",
        "A",
        "A20260201001.",
        "../A20260201001.csv",
        "sub/A20260201001.csv",
        "sub\\A20260201001.csv",
        "A20260201 001.csv",
        "A20260201\x00.csv",
        "A20260201.001.csv",
    ],
)
def test_parse_nsips_file_name_rejects_unknown_operation_and_invalid_names(
    invalid_name: str,
) -> None:
    # 反証テスト（INV-T1）: 未知操作文字・不正命名は register と誤認せず例外で拒否される
    with pytest.raises(ApplicationValidationError) as exc_info:
        parse_nsips_file_name(invalid_name)

    assert exc_info.value.code == "NSIPS_INVALID_FILENAME"

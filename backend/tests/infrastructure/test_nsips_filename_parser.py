"""NSIPS ファイル名操作判定パーサの単体テスト（AC-01 / AC-02 / INV-T1 / INV-X1）。"""

import pytest

from app.application.foundation.errors import ApplicationValidationError
from app.infrastructure.nsips.filename import DefaultNsipsFileNameParser, parse_nsips_file_name


@pytest.mark.parametrize(
    ("file_name", "expected_operation", "expected_file_id", "expected_is_bulk"),
    [
        ("A_20260722-0001.xml", "create", "20260722-0001", False),
        ("a-20260722.001.json", "create", "20260722.001", False),
        ("U_20260722-0001.csv", "update", "20260722-0001", False),
        ("u-20260722_a.XML", "update", "20260722_a", False),
        ("D-20260722.dat", "delete", "20260722", False),
        ("d_20260722.TXT", "delete", "20260722", False),
        ("B_20260722-0001.txt", "create", "20260722-0001", True),
        ("b-20260722.JSON", "create", "20260722", True),
    ],
)
def test_parse_nsips_file_name_classifies_operation_file_id_and_is_bulk(
    file_name: str,
    expected_operation: str,
    expected_file_id: str,
    expected_is_bulk: bool,
) -> None:
    parsed = DefaultNsipsFileNameParser().parse(file_name)

    assert parsed.file_name == file_name
    assert parsed.operation == expected_operation
    assert parsed.file_id == expected_file_id
    assert parsed.is_bulk is expected_is_bulk


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        "A20260201001.csv",
        "U20260201001.json",
        "D20260201001.xml",
        "B20260201001.txt",
        "U_99999",
        "A_001.pdf",
        "X_20260201001.csv",
        "R_20260201001.json",
        "1_20260201001.csv",
        "A_.csv",
        "A_.001.json",
        "A_-001.json",
        "A__001.json",
        "A_20260201001.",
        "../A_20260201001.csv",
        "sub/A_20260201001.csv",
        "sub\\A_20260201001.csv",
        "A_20260201 001.csv",
        "A_20260201\x00.csv",
        f"A_{'x' * 101}.json",
    ],
)
def test_parse_nsips_file_name_rejects_unknown_operation_and_invalid_names(
    invalid_name: str,
) -> None:
    # 反証テスト（INV-T1）: 未知操作文字・不正命名は create と誤認せず例外で拒否される
    with pytest.raises(ApplicationValidationError) as exc_info:
        parse_nsips_file_name(invalid_name)

    assert exc_info.value.code == "NSIPS_INVALID_FILENAME"

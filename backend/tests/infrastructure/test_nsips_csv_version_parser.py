"""NSIPS CSV レイアウト登録フレームワークの単体テスト（AC-04 / INV-T1）。"""

import pytest

from app.application.nsips.reception import NsipsCsvValidationError, ParsedNsipsCsv
from app.infrastructure.nsips.csv_parser import NsipsCsvLayout, VersionedNsipsCsvParser


def _dummy_layout(column_count: int = 3) -> NsipsCsvLayout:
    return NsipsCsvLayout(
        version=f"test-v{column_count}",
        column_count=column_count,
        parse_rows=lambda records: ParsedNsipsCsv(receipts=(), row_count=len(records)),
    )


def test_default_parser_rejects_unregistered_22_column_csv() -> None:
    """既定の CSV パーサはレイアウト未登録であり、旧固定 22 列 CSV を拒否する。"""
    parser = VersionedNsipsCsvParser()
    header = ",".join(f"c{i}" for i in range(22))
    row = ",".join(f"v{i}" for i in range(22))

    with pytest.raises(NsipsCsvValidationError) as exc_info:
        parser.parse(f"{header}\n{row}\n")

    assert exc_info.value.code == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    assert exc_info.value.details["column_count"] == 22


def test_parser_strips_bom_ignores_blank_lines_and_delegates_to_registered_layout() -> None:
    """BOM 除去・空行除外のうえで列数一致する登録済みレイアウトへ委譲する。"""
    captured: list[list[str]] = []

    def _capture(records: list[list[str]]) -> ParsedNsipsCsv:
        captured.extend(records)
        return ParsedNsipsCsv(receipts=(), row_count=len(records))

    parser = VersionedNsipsCsvParser(
        layouts={3: NsipsCsvLayout(version="test-3col", column_count=3, parse_rows=_capture)}
    )
    payload = "\ufeffa,b,c\n\n   ,  ,  \n1,2,3\n"

    parsed = parser.parse(payload)

    assert parsed.row_count == 2
    assert captured == [["a", "b", "c"], ["1", "2", "3"]]


def test_parser_rejects_column_count_mismatch_across_rows() -> None:
    """全行の列数が一致しない場合は NSIPS_CSV_INVALID で拒否する。"""
    parser = VersionedNsipsCsvParser(layouts={3: _dummy_layout(3)})

    with pytest.raises(NsipsCsvValidationError) as exc_info:
        parser.parse("a,b,c\n1,2\n")

    assert exc_info.value.code == "NSIPS_CSV_INVALID"
    assert len(exc_info.value.row_errors) == 1
    assert exc_info.value.row_errors[0].row == 2


def test_parser_rejects_empty_csv_and_invalid_delimiter() -> None:
    """空 CSV・空白のみ CSV および 2 文字以上の区切り文字を拒否する。"""
    parser = VersionedNsipsCsvParser()

    with pytest.raises(NsipsCsvValidationError):
        parser.parse("\ufeff\n   \n")

    with pytest.raises(ValueError):
        VersionedNsipsCsvParser(delimiter=",,")


def test_parser_supports_dynamic_layout_registration_and_custom_delimiter() -> None:
    """register() によるレイアウト追加とタブ区切り指定が機能する。"""
    parser = VersionedNsipsCsvParser(delimiter="\t")
    parser.register(_dummy_layout(2))

    parsed = parser.parse("k1\tk2\nv1\tv2\n")
    assert parsed.row_count == 2


def test_parser_rejects_mismatched_key_and_duplicate_registration() -> None:
    """キーと column_count の不一致および重複登録を ValueError で拒否する。"""
    with pytest.raises(ValueError):
        VersionedNsipsCsvParser(layouts={22: _dummy_layout(10)})

    parser = VersionedNsipsCsvParser(layouts={3: _dummy_layout(3)})
    with pytest.raises(ValueError):
        parser.register(_dummy_layout(3))

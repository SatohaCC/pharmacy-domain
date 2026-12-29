"""薬歴本文の検索構文・照合・抜粋を検証する。"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.medication_history.value_objects import (
    TextSearchQuery,
    normalize_text_for_keyword_search,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('"せき あり"', True),
        ('"せき なし"', False),
        ('"あり 発熱"', False),
        ("せき　発熱", True),
        ("せき anD 発熱", True),
        ("頭痛 oR 発熱", True),
        ("せき AND 頭痛 OR 発熱", True),
        ("せき OR 頭痛 AND めまい", True),
        ("頭痛 OR せき AND めまい", False),
        ('"and" "or"', True),
        ("ａｂｃ", True),
    ],
)
def test_query_matches_normalized_entries(raw: str, expected: bool) -> None:
    entries = {"S": "せき\n  あり ＡＢＣ", "O": "発熱 AND OR"}
    assert TextSearchQuery.parse(raw).matches(entries) is expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "　\t",
        "あ" * 201,
        '"未閉鎖',
        '""',
        '"　 "',
        "AND",
        "oR",
        "OR foo",
        "foo AND",
        "foo AND OR bar",
        "foo OR OR bar",
        'foo"bar"',
        '"a""b"',
        '"a"b',
        " ".join(["語"] * 21),
    ],
)
def test_invalid_query_is_rejected(raw: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        TextSearchQuery.parse(raw)
    assert exc.value.code == "INVALID_SEARCH_QUERY"


def test_limits_are_inclusive_and_raw_query_is_hidden() -> None:
    assert TextSearchQuery.parse("語" * 200).matches({"S": "語" * 200})
    query = TextSearchQuery.parse(" ".join(["個別検索語"] * 20))
    assert query.matches({"S": "個別検索語"})
    assert "個別検索語" not in repr(query)


def test_excerpt_keeps_original_text_and_prefers_first_matching_item() -> None:
    query = TextSearchQuery.parse("吐き気 AND せき")
    entries = {"未一致": "頭痛", "S": "前" * 140 + "<b>せき</b>" + "後" * 140, "O": "吐き気"}
    item, excerpt = query.find_excerpt(entries)
    assert item == "S"
    assert len(excerpt) == 120
    assert excerpt.startswith("…") and excerpt.endswith("…")
    assert "<b>せき</b>" in excerpt


def test_excerpt_preserves_whitespace_and_compatibility_characters() -> None:
    query = TextSearchQuery.parse('"ガ abc"')
    original = "前" * 120 + "ｶﾞ\r\n　ＡＢＣ" + "後" * 120
    item, excerpt = query.find_excerpt({"S": original}, max_length=32)
    assert item == "S"
    assert "ｶﾞ\r\n　ＡＢＣ" in excerpt
    assert len(excerpt) <= 32


@given(st.text(alphabet="あいうがカタカナABC１２３ﾊﾟ", max_size=40))
def test_normalization_collapses_whitespace_and_is_idempotent(text: str) -> None:
    normalized = normalize_text_for_keyword_search(f"　{text}\t\n  ＡＢＣ ")
    assert normalized == normalize_text_for_keyword_search(f"{text} abc")
    assert normalized == normalize_text_for_keyword_search(normalized)
    assert normalized.endswith("abc")

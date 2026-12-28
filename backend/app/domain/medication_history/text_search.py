"""薬歴本文の検索条件と有効本文からの抜粋。"""

import re
import string
import unicodedata
from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Self

from app.domain.foundation.exceptions import DomainValidationError

_TRANSLATION = {
    **{code: code + 0x60 for code in range(0x3041, 0x3097)},
    **str.maketrans(string.ascii_uppercase, string.ascii_lowercase),
}
_TOKENS = re.compile(r'"[^"]*"|[^\s"]+|"')

# OR の各枝は AND で結んだ語句またはフレーズの組。
type _Expression = tuple[tuple[str, ...], ...]


def normalize_text_for_keyword_search(text: str) -> str:
    """照合用に文字種と連続する空白をそろえる。"""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_TRANSLATION).split())


def _invalid_query() -> DomainValidationError:
    return DomainValidationError(
        "本文キーワードは200文字・20トークン以内で、引用符と AND・OR の指定を確認してください。",
        code="INVALID_SEARCH_QUERY",
    )


def _parse_expression(raw: str) -> _Expression:
    tokens = list(_TOKENS.finditer(raw))
    if not 1 <= len(tokens) <= 20:
        raise _invalid_query()

    alternatives: list[tuple[str, ...]] = []
    terms: list[str] = []
    needs_term = True
    previous_end = -1
    for token in tokens:
        value = token.group()
        if value == '"' or token.start() == previous_end:
            raise _invalid_query()
        previous_end = token.end()
        quoted = value.startswith('"')
        term = normalize_text_for_keyword_search(value[1:-1] if quoted else value)
        if not term:
            raise _invalid_query()
        if not quoted and term in ("and", "or"):
            if needs_term:
                raise _invalid_query()
            if term == "or":
                alternatives.append(tuple(terms))
                terms.clear()
            needs_term = True
        else:
            terms.append(term)
            needs_term = False
    if needs_term:
        raise _invalid_query()
    return (*alternatives, tuple(terms))


def _excerpt(original: str, match_at: int, term_length: int, max_length: int) -> str:
    if len(original) <= max_length:
        return original
    if max_length <= 1:
        return "…"[: max(0, max_length)]
    if max_length == 2:
        return original[:1] + "…"

    def normalized_prefix_length(end: int) -> int:
        return len(normalize_text_for_keyword_search(original[:end]))

    # 正規化で文字数が変わるため、先頭からの照合位置を原文の位置へ戻す。
    positions = range(1, len(original) + 1)
    match_start = bisect_right(positions, match_at, key=normalized_prefix_length)
    match_end = bisect_right(positions, match_at + term_length - 1, key=normalized_prefix_length)
    context = max(0, (max_length - 2 - (match_end - match_start + 1)) // 2)
    start = max(0, min(match_start - context, len(original) - max_length + 1))
    prefix = "…" if start else ""
    end = start + max_length - len(prefix)
    suffix = "…" if end < len(original) else ""
    return prefix + original[start : end - len(suffix)] + suffix


@dataclass(frozen=True, slots=True)
class TextSearchQuery:
    """本文の語句・フレーズを AND と OR で組み合わせる検索条件。"""

    raw: str = field(repr=False)
    _expression: _Expression = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.raw) > 200:
            raise _invalid_query()
        object.__setattr__(self, "_expression", _parse_expression(self.raw))

    @classmethod
    def parse(cls, raw: str) -> Self:
        return cls(raw)

    def _matching_terms(self, texts: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(
            term
            for branch in self._expression
            if all(any(term in text for text in texts) for term in branch)
            for term in branch
        )

    def matches(self, entries: Mapping[str, str]) -> bool:
        """各語句は一項目内で照合し、AND は項目をまたいで評価する。"""
        texts = tuple(normalize_text_for_keyword_search(text) for text in entries.values())
        return bool(self._matching_terms(texts))

    def find_excerpt(self, entries: Mapping[str, str], max_length: int = 120) -> tuple[str, str]:
        """成立した条件の語句を最初に含む項目から原文の抜粋を返す。"""
        texts = tuple(normalize_text_for_keyword_search(text) for text in entries.values())
        terms = self._matching_terms(texts)
        for (item, original), text in zip(entries.items(), texts, strict=True):
            hit = min(
                ((pos, term) for term in terms if (pos := text.find(term)) >= 0),
                default=None,
            )
            if hit is not None:
                pos, term = hit
                return item, _excerpt(original, pos, len(term), max_length)
        return "", ""

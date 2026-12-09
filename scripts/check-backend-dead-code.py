"""バックエンドの未使用コード（関数・メソッド・クラス・import・到達不能コード等）を検出する。"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from vulture import Vulture  # type: ignore[import-untyped]

# デコレータ経由でフレームワークに登録されるハンドラは静的参照されないため除外する。
DEFAULT_IGNORE_DECORATORS = [
    "@*router.*",
    "@*.exception_handler",
    "@event.listens_for*",
]

# Python / Pydantic / SQLAlchemy / DomainPrimitive の規約上、名前で参照される識別子を除外する。
DEFAULT_IGNORE_NAMES = [
    "exc_val",
    "exc_tb",
    "model_config",
    "_value_",
    "format",
    "isolation_level",
    "from_value",
]

# 関数・メソッド・クラス・import・到達不能コードは 60% 以上で検出する。
STRUCTURAL_TYPES = frozenset({"function", "method", "class", "import", "unreachable"})


@dataclass(frozen=True)
class DeadCodeFinding:
    """検出された未使用コードの 1 件を表す。"""

    filename: str
    lineno: int
    typ: str
    message: str
    confidence: int


def find_dead_code(paths: Sequence[str | Path]) -> list[DeadCodeFinding]:
    """指定パス配下を vulture で走査し、閾値を満たす未使用コードを返す。"""
    vulture = Vulture(
        ignore_names=DEFAULT_IGNORE_NAMES,
        ignore_decorators=DEFAULT_IGNORE_DECORATORS,
    )
    vulture.scavenge([str(path) for path in paths])

    findings: list[DeadCodeFinding] = []
    for item in vulture.get_unused_code(min_confidence=60, sort_by_size=False):
        if item.typ not in STRUCTURAL_TYPES and item.confidence < 80:
            continue
        findings.append(
            DeadCodeFinding(
                filename=str(item.filename),
                lineno=int(item.first_lineno),
                typ=str(item.typ),
                message=str(item.message),
                confidence=int(item.confidence),
            )
        )
    return findings


def main(argv: Sequence[str] | None = None) -> int:
    """CLI エントリポイント。既定で backend/app を検査する。"""
    targets = list(argv) if argv else [str(Path(__file__).resolve().parent.parent / "backend" / "app")]
    findings = find_dead_code(targets)
    if findings:
        for finding in findings:
            print(
                f"{finding.filename}:{finding.lineno}: {finding.message} ({finding.confidence}% confidence)",
                file=sys.stderr,
            )
        return 1

    print("バックエンドの未使用コードは検出されませんでした。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

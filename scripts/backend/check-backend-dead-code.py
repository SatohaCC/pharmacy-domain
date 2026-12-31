"""Python コードの未使用コード（関数・メソッド・クラス・import・到達不能コード等）を検出する。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from vulture import Vulture  # type: ignore[import-untyped]

DEFAULT_CONFIG_PATH = "scripts/config/dead-code.config.json"

# 設定ファイル未指定・未存在時の汎用デフォルト（フレームワーク固有除外を持たない）。
DEFAULT_IGNORE_DECORATORS: tuple[str, ...] = ()
DEFAULT_IGNORE_NAMES: tuple[str, ...] = ()

# 関数・メソッド・クラス・import・到達不能コードは min_confidence 以上で検出する。
STRUCTURAL_TYPES = frozenset({"function", "method", "class", "import", "unreachable"})


@dataclass(frozen=True)
class DeadCodeConfig:
    """未使用コード検査の設定。"""

    default_targets: tuple[str, ...]
    ignore_decorators: tuple[str, ...]
    ignore_names: tuple[str, ...]
    min_confidence: int
    non_structural_min_confidence: int
    ignore_names_by_path: tuple[tuple[str, tuple[str, ...]], ...] = ()


@dataclass(frozen=True)
class DeadCodeFinding:
    """検出された未使用コードの 1 件を表す。"""

    filename: str
    lineno: int
    typ: str
    message: str
    confidence: int


def _validate_rel_path(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} は空でない相対パス文字列で指定してください。")
    if "\\" in value:
        raise ValueError(f"{field_name} にバックスラッシュは使用できません: {value}")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise ValueError(f"{field_name} に絶対パスは使用できません: {value}")
    normalized = PurePosixPath(value).as_posix()
    if normalized in ("", ".") or ".." in PurePosixPath(normalized).parts:
        raise ValueError(f"{field_name} がリポジトリ外を参照しています: {value}")
    return normalized


def _resolve_inside_root(root_real: Path, rel_path: str) -> Path:
    full_path = (root_real / rel_path).resolve()
    if full_path == root_real or not full_path.is_relative_to(root_real):
        raise ValueError(f"パスがルート外を指しています: {rel_path}")
    current = root_real
    for part in PurePosixPath(rel_path).parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ValueError(f"シンボリックリンクは許可されていません: {rel_path}")
        if current.exists():
            resolved = current.resolve()
            if not resolved.is_relative_to(root_real):
                raise ValueError(f"パスがルート外を指しています: {rel_path}")
    return full_path


def _read_string_tuple(value: object, field_name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"{field_name} は空でない文字列配列で指定してください。")
    return tuple(value)


def _read_confidence(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 100):
        raise ValueError(f"{field_name} は 0〜100 の整数で指定してください。")
    return value


def load_dead_code_config(root: str | Path, config_path: str | None = None) -> DeadCodeConfig:
    """設定 JSON を読み込んで検証する。`config_path` 明示時は欠落をエラーにする。"""
    root_real = Path(root).resolve()
    explicit = config_path is not None
    rel_path = _validate_rel_path(
        config_path if config_path is not None else DEFAULT_CONFIG_PATH, "configPath"
    )
    full_path = _resolve_inside_root(root_real, rel_path)
    if not full_path.exists():
        if explicit:
            raise ValueError(f"設定ファイルが見つかりません: {rel_path}")
        return DeadCodeConfig(
            default_targets=("backend/app",),
            ignore_decorators=DEFAULT_IGNORE_DECORATORS,
            ignore_names=DEFAULT_IGNORE_NAMES,
            min_confidence=60,
            non_structural_min_confidence=80,
        )
    if not full_path.is_file():
        raise ValueError(f"設定ファイルが通常ファイルではありません: {rel_path}")
    try:
        raw = json.loads(full_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"設定 JSON の解析に失敗しました ({rel_path}): {error}") from error
    if not isinstance(raw, dict):
        # 設定検証のエラー契約を呼び出し元・テスト全体で ValueError に統一する。
        raise ValueError(f"設定 JSON はオブジェクトである必要があります: {rel_path}")  # noqa: TRY004

    if "defaultTargets" in raw:
        raw_targets = _read_string_tuple(raw["defaultTargets"], "defaultTargets")
        default_targets = tuple(
            _validate_rel_path(item, f"defaultTargets[{idx}]")
            for idx, item in enumerate(raw_targets)
        )
    else:
        default_targets = ("backend/app",)

    for target in default_targets:
        _resolve_inside_root(root_real, target)

    ignore_decorators = (
        DEFAULT_IGNORE_DECORATORS
        if "ignoreDecorators" not in raw
        else _read_string_tuple(raw["ignoreDecorators"], "ignoreDecorators")
    )
    ignore_names = (
        DEFAULT_IGNORE_NAMES
        if "ignoreNames" not in raw
        else _read_string_tuple(raw["ignoreNames"], "ignoreNames")
    )
    min_confidence = (
        60
        if "minConfidence" not in raw
        else _read_confidence(raw["minConfidence"], "minConfidence")
    )
    non_structural_min_confidence = (
        80
        if "nonStructuralMinConfidence" not in raw
        else _read_confidence(raw["nonStructuralMinConfidence"], "nonStructuralMinConfidence")
    )
    ignore_names_by_path: tuple[tuple[str, tuple[str, ...]], ...] = ()
    if "ignoreNamesByPath" in raw:
        raw_scoped = raw["ignoreNamesByPath"]
        if not isinstance(raw_scoped, dict) or not all(
            isinstance(path, str) and isinstance(names, list) for path, names in raw_scoped.items()
        ):
            raise ValueError("ignoreNamesByPath はパス->名前配列のオブジェクトで指定してください。")
        ignore_names_by_path = tuple(
            (
                _validate_rel_path(path, "ignoreNamesByPath"),
                _read_string_tuple(names, "ignoreNamesByPath"),
            )
            for path, names in raw_scoped.items()
        )
    return DeadCodeConfig(
        default_targets=default_targets,
        ignore_decorators=ignore_decorators,
        ignore_names=ignore_names,
        min_confidence=min_confidence,
        non_structural_min_confidence=non_structural_min_confidence,
        ignore_names_by_path=ignore_names_by_path,
    )


def _is_scoped_ignored(
    finding_filename: str,
    finding_message: str,
    ignore_names_by_path: Sequence[tuple[str, Sequence[str]]],
) -> bool:
    """パス限定の除外対象（ファイルと名前の組）に一致する検出かどうかを返す。"""
    matched = re.search(r"'([^']+)'", finding_message)
    if matched is None:
        return False
    name = matched.group(1)
    normalized = finding_filename.replace("\\", "/")
    return any(
        name in names and (normalized == path or normalized.endswith("/" + path))
        for path, names in ignore_names_by_path
    )


def find_dead_code(
    paths: Sequence[str | Path],
    *,
    ignore_names: Sequence[str] = DEFAULT_IGNORE_NAMES,
    ignore_decorators: Sequence[str] = DEFAULT_IGNORE_DECORATORS,
    min_confidence: int = 60,
    non_structural_min_confidence: int = 80,
    ignore_names_by_path: Sequence[tuple[str, Sequence[str]]] = (),
) -> list[DeadCodeFinding]:
    """指定パス配下を vulture で走査し、閾値を満たす未使用コードを返す。"""
    vulture = Vulture(
        ignore_names=list(ignore_names),
        ignore_decorators=list(ignore_decorators),
    )
    vulture.scavenge([str(path) for path in paths])

    findings: list[DeadCodeFinding] = []
    for item in vulture.get_unused_code(min_confidence=min_confidence, sort_by_size=False):
        if item.typ not in STRUCTURAL_TYPES and item.confidence < non_structural_min_confidence:
            continue
        if _is_scoped_ignored(str(item.filename), str(item.message), ignore_names_by_path):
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
    """CLI エントリポイント。既定でリポジトリルートの設定に従い検査する。"""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="リポジトリルートディレクトリ",
    )
    parser.add_argument(
        "--config", type=str, default=None, help="設定 JSON ファイル（ルート相対パス）"
    )
    parser.add_argument(
        "targets", nargs="*", help="検査対象パス（未指定時は設定の defaultTargets）"
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        config = load_dead_code_config(root, args.config)
    except ValueError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1

    targets = (
        [Path(target) for target in args.targets]
        if args.targets
        else [root / target for target in config.default_targets]
    )
    findings = find_dead_code(
        targets,
        ignore_names=config.ignore_names,
        ignore_decorators=config.ignore_decorators,
        min_confidence=config.min_confidence,
        non_structural_min_confidence=config.non_structural_min_confidence,
        ignore_names_by_path=config.ignore_names_by_path,
    )
    if findings:
        for finding in findings:
            print(
                f"{finding.filename}:{finding.lineno}: {finding.message} "
                f"({finding.confidence}% confidence)",
                file=sys.stderr,
            )
        return 1

    print("未使用コードは検出されませんでした。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

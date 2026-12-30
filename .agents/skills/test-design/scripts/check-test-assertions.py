"""Python テストの弱いアサーション（監査件数の下限/非ゼロ断定・重複 `any()`）を検出する。

Python の `ast` / `tokenize` により以下を検出する。
1. `audit-count-gte`: 監査件数に対する `>=` / `>` / `!= 0` / 真偽値のみの弱い断定。
2. `multi-any-same-iterable`: 同一テスト関数内で同じコレクションに対し
   正の `assert any(...)` を 2 回以上繰り返すパターン。
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
import tokenize
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

AssertionViolationKind = Literal["audit-count-gte", "multi-any-same-iterable"]


@dataclass(frozen=True)
class AssertionProblem:
    """検出された弱いテストアサーションの 1 件を表す。"""

    file: str
    line: int
    kind: AssertionViolationKind
    message: str


DEFAULT_CONFIG_PATH = ".agents/project/config/assertions.config.json"
DEFAULT_TESTS_DIR = "backend/tests"

# 設定ファイル未指定・未存在時の汎用デフォルト（プロジェクト固有ラチェットを持たない）。
LEGACY_AUDIT_GTE_LIMITS: Mapping[str, int] = {}
LEGACY_MULTI_ANY_LIMITS: Mapping[str, int] = {}


@dataclass(frozen=True)
class AssertionsConfig:
    """弱いテストアサーション検査の設定。"""

    default_target: str
    audit_gte_limits: Mapping[str, int]
    multi_any_limits: Mapping[str, int]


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


def _parse_limits_map(value: object, field_name: str) -> dict[str, int]:
    if not isinstance(value, dict):
        # 設定検証のエラー契約を呼び出し元・テスト全体で ValueError に統一する。
        raise ValueError(f"{field_name} はオブジェクトで指定してください。")  # noqa: TRY004
    result: dict[str, int] = {}
    for key, limit in value.items():
        rel = _validate_rel_path(key, f"{field_name} のキー")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError(f"{field_name}[{rel}] は 0 以上の整数で指定してください。")
        result[rel] = limit
    return result


def load_assertions_config(root: str | Path, config_path: str | None = None) -> AssertionsConfig:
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
        return AssertionsConfig(
            default_target=DEFAULT_TESTS_DIR,
            audit_gte_limits={},
            multi_any_limits={},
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
    default_target = (
        DEFAULT_TESTS_DIR
        if "defaultTarget" not in raw
        else _validate_rel_path(raw["defaultTarget"], "defaultTarget")
    )
    audit_limits = (
        {}
        if "legacyAuditGteLimits" not in raw
        else _parse_limits_map(raw["legacyAuditGteLimits"], "legacyAuditGteLimits")
    )
    any_limits = (
        {}
        if "legacyMultiAnyLimits" not in raw
        else _parse_limits_map(raw["legacyMultiAnyLimits"], "legacyMultiAnyLimits")
    )
    _resolve_inside_root(root_real, default_target)
    for key in audit_limits:
        _resolve_inside_root(root_real, key)
    for key in any_limits:
        _resolve_inside_root(root_real, key)
    return AssertionsConfig(
        default_target=default_target,
        audit_gte_limits=audit_limits,
        multi_any_limits=any_limits,
    )


AUDIT_GTE_SUPPRESS = re.compile(r"#\s*allow-weak-audit-count\s*:\s*\S")
MULTI_ANY_SUPPRESS = re.compile(r"#\s*allow-multi-any\s*:\s*\S")

_NON_CODE_TOKEN_TYPES = frozenset(
    {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENCODING,
        tokenize.ENDMARKER,
    }
)


def _extract_comment_info(source: str) -> tuple[dict[int, str], set[int]]:
    """ソースから行番号ごとのコメント文字列と、コードトークンを含む行番号集合を抽出する。"""
    comments_by_line: dict[int, str] = {}
    code_lines: set[int] = set()
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                comments_by_line[tok.start[0]] = tok.string
            elif tok.type not in _NON_CODE_TOKEN_TYPES:
                start_line = tok.start[0]
                end_line = tok.end[0]
                for ln in range(start_line, end_line + 1):
                    code_lines.add(ln)
    except tokenize.TokenError:
        # 構文エラーがある場合は後段の ast.parse に任せる。
        pass
    return comments_by_line, code_lines


def _collect_applicable_comments(
    node: ast.Assert,
    comments_by_line: Mapping[int, str],
    code_lines: set[int],
) -> list[str]:
    """当該 assert 文の行範囲および直前のコメント専用行ブロックからコメントを収集する。

    直前行にコード（例: 別の assert 文）とその末尾コメントがある場合は、
    そのコメントが次の assert に漏洩しないよう対象外とする。
    """
    start_line = node.lineno
    end_line = node.end_lineno if node.end_lineno is not None else start_line

    comments: list[str] = []
    # 直前の連続するコメント専用行を遡って収集する。
    prev_line = start_line - 1
    while prev_line >= 1 and prev_line in comments_by_line and prev_line not in code_lines:
        comments.append(comments_by_line[prev_line])
        prev_line -= 1

    # assert 文自身の行範囲にあるインライン・行コメントを収集する。
    for ln in range(start_line, end_line + 1):
        comment = comments_by_line.get(ln)
        if comment is not None:
            comments.append(comment)

    return comments


def _has_suppression(comments: Sequence[str], pattern: re.Pattern[str]) -> bool:
    """収集済みコメント群に理由付きの抑制コメントが含まれるかを判定する。"""
    return any(pattern.search(comment) is not None for comment in comments)


def _expr_mentions_audit(expr: ast.expr) -> bool:
    """式が監査（audit）に関連する識別子・属性・辞書キーを参照しているか判定する。

    文字列リテラル単独（例: `"audit"`）や assert 失敗メッセージは対象外とする。
    """
    for node in ast.walk(expr):
        if isinstance(node, ast.Name) and "audit" in node.id.lower():
            return True
        if isinstance(node, ast.Attribute) and "audit" in node.attr.lower():
            return True
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
            and "audit" in node.slice.value.lower()
        ):
            return True
    return False


_AUDIT_COUNT_WORD_RE = re.compile(r"(?:counts?|total|num|size)")
_AUDIT_LEN_WORD_RE = re.compile(r"(?:^|_)len(?:$|_)")


def _is_audit_count_expr(expr: ast.expr) -> bool:
    """式が監査件数（count / len 等）を表す値式であるかを判定する。

    `audit_log.created_at` のような時刻属性比較や、比較・論理式自体は対象外とする。
    """
    if isinstance(expr, ast.Call):
        if (
            isinstance(expr.func, ast.Name)
            and expr.func.id == "len"
            and len(expr.args) == 1
            and not expr.keywords
        ):
            return _expr_mentions_audit(expr.args[0])
    elif isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
        return _is_audit_count_expr(expr.left) or _is_audit_count_expr(expr.right)
    elif not isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript)):
        return False

    names: list[str] = []
    for node in ast.walk(expr):
        if isinstance(node, ast.Name):
            names.append(node.id.lower())
        elif isinstance(node, ast.Attribute):
            names.append(node.attr.lower())
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        ):
            names.append(node.slice.value.lower())

    has_audit = any("audit" in name for name in names)
    has_count_vocab = any(
        _AUDIT_COUNT_WORD_RE.search(name) is not None or _AUDIT_LEN_WORD_RE.search(name) is not None
        for name in names
    )
    return has_audit and has_count_vocab


def _is_zero_literal(expr: ast.expr) -> bool:
    """数値リテラル 0（単項符号付きを含む）かどうかを判定する。"""
    if isinstance(expr, ast.Constant):
        return (
            isinstance(expr.value, (int, float))
            and not isinstance(expr.value, bool)
            and expr.value == 0
        )
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub)):
        return _is_zero_literal(expr.operand)
    return False


def _has_positive_audit_count_truthiness(expr: ast.expr) -> bool:
    """監査件数式を非ゼロの真偽値として直接断定しているか判定する。"""
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        # 二重否定 `not not x` のみ非ゼロ断定として検査し、単一 `not x`（0件確認）は許容する。
        if isinstance(expr.operand, ast.UnaryOp) and isinstance(expr.operand.op, ast.Not):
            return _has_positive_audit_count_truthiness(expr.operand.operand)
        return False
    if isinstance(expr, ast.BoolOp):
        return any(_has_positive_audit_count_truthiness(value) for value in expr.values)
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id == "bool"
        and len(expr.args) == 1
        and not expr.keywords
    ):
        return _has_positive_audit_count_truthiness(expr.args[0])
    return _is_audit_count_expr(expr)


def _is_weak_audit_count_assert(test_expr: ast.expr) -> bool:
    """assert の条件式に監査件数の弱い下限・非ゼロ断定が含まれるか判定する。"""
    for node in ast.walk(test_expr):
        if not isinstance(node, ast.Compare):
            continue
        operands: list[ast.expr] = [node.left, *node.comparators]
        for idx, op in enumerate(node.ops):
            lhs = operands[idx]
            rhs = operands[idx + 1]
            if isinstance(op, (ast.GtE, ast.Gt)) and _is_audit_count_expr(lhs):
                return True
            if isinstance(op, (ast.LtE, ast.Lt)) and _is_audit_count_expr(rhs):
                return True
            if isinstance(op, ast.NotEq) and (
                (_is_audit_count_expr(lhs) and _is_zero_literal(rhs))
                or (_is_zero_literal(lhs) and _is_audit_count_expr(rhs))
            ):
                return True
    return _has_positive_audit_count_truthiness(test_expr)


def _extract_any_iterable_from_call(call: ast.Call) -> str | None:
    """`any(... for x in <iterable> ...)` 呼び出しから最外周の反復対象式を取り出す。"""
    if not (isinstance(call.func, ast.Name) and call.func.id == "any"):
        return None
    if len(call.args) != 1 or call.keywords:
        return None
    arg = call.args[0]
    if isinstance(arg, (ast.GeneratorExp, ast.ListComp, ast.SetComp)) and arg.generators:
        return ast.unparse(arg.generators[0].iter)
    return None


def _is_bool_constant(expr: ast.expr, expected: bool) -> bool:
    """式が指定のブールリテラル（True/False）であるか判定する。"""
    return isinstance(expr, ast.Constant) and expr.value is expected


def _collect_positive_any_iterables(expr: ast.expr) -> list[str]:
    """assert 条件式から否定（`not`）されていない `any(...)` の反復対象式をすべて抽出する。

    `BoolOp`、二重否定（`not not`）、`bool()` ラップ、`== True` / `is True` / `!= False` 等の
    直接比較を展開する。変数代入経由の `assert a and b` はデータフロー解析を要するため対象外。
    """
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        if isinstance(expr.operand, ast.UnaryOp) and isinstance(expr.operand.op, ast.Not):
            return _collect_positive_any_iterables(expr.operand.operand)
        return []
    if isinstance(expr, ast.BoolOp):
        result: list[str] = []
        for value in expr.values:
            result.extend(_collect_positive_any_iterables(value))
        return result
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
        op = expr.ops[0]
        lhs = expr.left
        rhs = expr.comparators[0]
        if isinstance(op, (ast.Eq, ast.Is)):
            if _is_bool_constant(rhs, True):
                return _collect_positive_any_iterables(lhs)
            if _is_bool_constant(lhs, True):
                return _collect_positive_any_iterables(rhs)
        elif isinstance(op, (ast.NotEq, ast.IsNot)):
            if _is_bool_constant(rhs, False):
                return _collect_positive_any_iterables(lhs)
            if _is_bool_constant(lhs, False):
                return _collect_positive_any_iterables(rhs)
        return []
    if isinstance(expr, ast.Call):
        if (
            isinstance(expr.func, ast.Name)
            and expr.func.id == "bool"
            and len(expr.args) == 1
            and not expr.keywords
        ):
            return _collect_positive_any_iterables(expr.args[0])
        iterable = _extract_any_iterable_from_call(expr)
        return [iterable] if iterable is not None else []
    return []


ScopeKey = tuple[tuple[str, int], ...]


class _AssertScanner(ast.NodeVisitor):
    """関数・メソッドスコープを追跡しながら assert 文を走査するビジター。"""

    def __init__(
        self,
        rel_posix: str,
        comments_by_line: Mapping[int, str],
        code_lines: set[int],
    ) -> None:
        self._rel_posix = rel_posix
        self._comments_by_line = comments_by_line
        self._code_lines = code_lines
        self._scope_stack: list[tuple[str, int]] = []
        self.audit_gte: list[AssertionProblem] = []
        self.any_groups: dict[tuple[ScopeKey, str], list[int]] = defaultdict(list)

    @property
    def _current_scope(self) -> ScopeKey:
        return tuple(self._scope_stack)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope_stack.append((node.name, node.lineno))
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope_stack.append((node.name, node.lineno))
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scope_stack.append((node.name, node.lineno))
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_Assert(self, node: ast.Assert) -> None:
        comments = _collect_applicable_comments(node, self._comments_by_line, self._code_lines)

        if not _has_suppression(comments, AUDIT_GTE_SUPPRESS) and _is_weak_audit_count_assert(
            node.test
        ):
            self.audit_gte.append(
                AssertionProblem(
                    file=self._rel_posix,
                    line=node.lineno,
                    kind="audit-count-gte",
                    message=(
                        "監査件数の弱い下限・非ゼロ断定"
                        "（`>=` / `>` / `!= 0` / 真偽値）を検出しました。"
                        "厳密件数（`==`）と監査内容（種別・対象・根拠等）を検証してください"
                        "（やむを得ない場合は `# allow-weak-audit-count: <理由>` を明記）。"
                    ),
                )
            )

        if not _has_suppression(comments, MULTI_ANY_SUPPRESS):
            scope = self._current_scope
            for iterable in _collect_positive_any_iterables(node.test):
                self.any_groups[(scope, iterable)].append(node.lineno)

        self.generic_visit(node)


def scan_python_test_assertions(rel_posix: str, source: str) -> list[AssertionProblem]:
    """単一 Python テストファイルから弱いアサーション候補をすべて検出する。"""
    tree = ast.parse(source, filename=rel_posix)
    comments_by_line, code_lines = _extract_comment_info(source)

    scanner = _AssertScanner(rel_posix, comments_by_line, code_lines)
    scanner.visit(tree)

    multi_any: list[AssertionProblem] = []
    for (scope, iterable), lines in scanner.any_groups.items():
        if len(lines) < 2:
            continue
        scope_label = ".".join(name for name, _ in scope) if scope else "<module>"
        total = len(lines)
        for occurrence_index, lineno in enumerate(lines[1:], start=2):
            multi_any.append(
                AssertionProblem(
                    file=rel_posix,
                    line=lineno,
                    kind="multi-any-same-iterable",
                    message=(
                        f"関数 `{scope_label}` 内で同一コレクション `{iterable}` に対し "
                        f"`assert any(...)` が {total} 回使用されています"
                        f"（{occurrence_index} 回目）。"
                        "条件が別行に逆転しても通る恐れがあるため行単位で特定して検証してください"
                        "（正当な場合は `# allow-multi-any: <理由>` を明記）。"
                    ),
                )
            )

    return [*scanner.audit_gte, *multi_any]


def check_test_assertions(
    root: str | Path,
    *,
    files: Sequence[Path] | None = None,
    audit_gte_limits: Mapping[str, int] | None = None,
    multi_any_limits: Mapping[str, int] | None = None,
    config_path: str | None = None,
    default_target: str | None = None,
) -> list[AssertionProblem]:
    """テストディレクトリ配下を走査し、ラチェット上限を超える弱いアサーションを報告する。"""
    root_path = Path(root).resolve()
    if audit_gte_limits is None or multi_any_limits is None or default_target is None:
        config = load_assertions_config(root_path, config_path)
        effective_target = default_target if default_target is not None else config.default_target
        effective_audit_limits = (
            audit_gte_limits if audit_gte_limits is not None else config.audit_gte_limits
        )
        effective_any_limits = (
            multi_any_limits if multi_any_limits is not None else config.multi_any_limits
        )
    else:
        effective_target = default_target
        effective_audit_limits = audit_gte_limits
        effective_any_limits = multi_any_limits

    tests_dir = root_path / effective_target
    py_files = (
        files
        if files is not None
        else sorted(
            path
            for path in tests_dir.rglob("*.py")
            if (
                "__pycache__" not in (rel_parts := path.relative_to(tests_dir).parts)
                and not any(part.startswith(".") for part in rel_parts)
            )
        )
    )

    violations: list[AssertionProblem] = []
    for file_path in py_files:
        rel_posix = file_path.relative_to(root_path).as_posix()
        source = file_path.read_text(encoding="utf-8")
        found = scan_python_test_assertions(rel_posix, source)

        audit_gte = [item for item in found if item.kind == "audit-count-gte"]
        multi_any = [item for item in found if item.kind == "multi-any-same-iterable"]

        audit_limit = effective_audit_limits.get(rel_posix, 0)
        if len(audit_gte) > audit_limit:
            violations.extend(audit_gte[audit_limit:])

        any_limit = effective_any_limits.get(rel_posix, 0)
        if len(multi_any) > any_limit:
            violations.extend(multi_any[any_limit:])

    return violations


def main(argv: Sequence[str] | None = None) -> int:
    """CLI エントリポイント。既定でリポジトリルートの設定に従いテストを検査する。"""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument(
        "--config", type=str, default=None, help="設定 JSON ファイル（ルート相対パス）"
    )
    parser.add_argument("--files", nargs="+", type=Path, help="リポジトリルート相対または絶対パス")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        config = load_assertions_config(root, args.config)
    except ValueError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1

    tests_dir = (root / config.default_target).resolve()
    if args.files is None and not tests_dir.is_dir():
        print(f"検査対象ディレクトリが見つかりません: {tests_dir}", file=sys.stderr)
        return 1
    files: list[Path] | None = None
    if args.files is not None:
        files = sorted({(root / path).resolve() for path in args.files})
        for path in files:
            if not path.is_relative_to(tests_dir) or path.suffix != ".py" or not path.is_file():
                parser.error(
                    f"{config.default_target} 配下の既存 Python ファイルを指定してください: {path}"
                )
    try:
        problems = check_test_assertions(
            root,
            files=files,
            audit_gte_limits=config.audit_gte_limits,
            multi_any_limits=config.multi_any_limits,
            default_target=config.default_target,
        )
    except SyntaxError as error:
        print(
            f"{error.filename}:{error.lineno}: [syntax-error] {error.msg}。"
            "Python の構文を修正してください。",
            file=sys.stderr,
        )
        return 1
    except (OSError, UnicodeError, tokenize.TokenError) as error:
        print(
            f"[read-error] {error}。対象ファイルと文字コードを確認してください。", file=sys.stderr
        )
        return 1
    if problems:
        for problem in problems:
            print(
                f"{problem.file}:{problem.line}: [{problem.kind}] {problem.message}",
                file=sys.stderr,
            )
        print(f"{len(problems)} 件の弱いテストアサーションを検出しました。", file=sys.stderr)
        return 1

    print("弱い監査件数・重複 any() アサーションの新規混入は検出されませんでした。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

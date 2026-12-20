"""バックエンドテストの弱いアサーション（監査件数の下限/非ゼロ断定・重複 `any()`）を検出する。

Issue #543（対策 C）の機械的検証として、Python の `ast` / `tokenize` により以下を検出する。
1. `audit-count-gte`（INV-E6）: 監査件数に対する `>=` / `>` / `!= 0` / 真偽値のみの弱い断定。
2. `multi-any-same-iterable`（INV-T1）: 同一テスト関数内で同じコレクションに対し
   正の `assert any(...)` を 2 回以上繰り返すパターン（#529 型）。
"""

from __future__ import annotations

import argparse
import ast
import io
import re
import sys
import tokenize
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

AssertionViolationKind = Literal["audit-count-gte", "multi-any-same-iterable"]


@dataclass(frozen=True)
class AssertionProblem:
    """検出された弱いテストアサーションの 1 件を表す。"""

    file: str
    line: int
    kind: AssertionViolationKind
    message: str


# 既存テストに残る監査件数の弱い下限・非ゼロ断定の上限（ラチェット）。
# 新規ファイルおよび上限超過の追加を機械的に禁止する。
# 運用上は既存違反を削減した際に上限を下げること。
# 置き換え防止も必要になった場合は行内容ベース許可リストへの移行を検討する。
LEGACY_AUDIT_GTE_LIMITS: Mapping[str, int] = {
    "backend/tests/integration/test_facility_standards_api.py": 2,
    "backend/tests/integration/test_periodic_reports_api.py": 2,
    "backend/tests/integration/test_pharmacist_regulatory_notices_api.py": 2,
    "backend/tests/integration/test_public_program_designations_api.py": 1,
    "backend/tests/integration/test_reimbursement_master_rollouts_api.py": 2,
}

# 既存テストに残る同一コレクションへの複数 `assert any(...)` の上限（ラチェット）。
# 同一関数・同一コレクションの 2 回目以降の各出現を 1 件として数え、新規混入および回数増加を防ぐ。
LEGACY_MULTI_ANY_LIMITS: Mapping[str, int] = {
    "backend/tests/integration/test_observability.py": 1,
    "backend/tests/integration/test_opentelemetry.py": 1,
    "backend/tests/integration/test_staff_api.py": 1,
}

AUDIT_GTE_SUPPRESS = re.compile(r"#\s*allow-weak-audit-count\s*:\s*\S")
FRONTEND_AUDIT_GTE_SUPPRESS = re.compile(r"//\s*allow-weak-audit-count\s*:\s*\S")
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


Env = Mapping[str, ast.expr]


def _resolve_name(
    expr: ast.expr, env: Env, depth: int = 0, seen: frozenset[str] = frozenset()
) -> ast.expr:
    """変数経由の迂回を塞ぐため、単純代入された名前を代入式へ解決する（#628）。"""
    if depth > 8:
        return expr
    if isinstance(expr, ast.Name) and expr.id in env and expr.id not in seen:
        return _resolve_name(env[expr.id], env, depth + 1, seen | {expr.id})
    return expr


def _expr_mentions_audit(
    expr: ast.expr, env: Env | None = None, seen: frozenset[str] = frozenset()
) -> bool:
    """式が監査（audit）に関連する識別子・属性・辞書キーを参照しているか判定する。

    文字列リテラル単独（例: `"audit"`）や assert 失敗メッセージは対象外とする。
    変数経由（`m = audit_logs` の `len(m)`）も代入を辿って判定する。
    """
    env = env or {}
    expr = _resolve_name(expr, env)
    for node in ast.walk(expr):
        if isinstance(node, ast.Name):
            if "audit" in node.id.lower():
                return True
            if (
                node.id in env
                and node.id not in seen
                and _expr_mentions_audit(env[node.id], env, seen | {node.id})
            ):
                return True
        elif isinstance(node, ast.Attribute) and "audit" in node.attr.lower():
            return True
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
            and "audit" in node.slice.value.lower()
        ):
            return True
    return False


_AUDIT_COUNT_WORD_RE = re.compile(r"(?:counts?|total|num|size)")
_AUDIT_LEN_WORD_RE = re.compile(r"(?:^|_)len(?:$|_)")


def _callable_name(func: ast.expr, env: Env) -> str:
    """呼び出し対象の名前を別名解決して返す（`counter = len`、`alias = _audit_count`）。"""
    resolved = _resolve_name(func, env) if isinstance(func, ast.Name) else func
    if isinstance(resolved, ast.Name):
        return resolved.id.lower()
    if isinstance(resolved, ast.Attribute):
        return resolved.attr.lower()
    return ""


def _is_audit_count_expr(expr: ast.expr, env: Env | None = None) -> bool:
    """式が監査件数（count / len 等）を表す値式であるかを判定する。

    `audit_log.created_at` のような時刻属性比較や、比較・論理式自体は対象外とする。
    変数経由・別名経由（`n = len(audit_logs)`、`counter = len`）も解決する。
    """
    env = env or {}
    expr = _resolve_name(expr, env)
    if isinstance(expr, ast.Call):
        func_name = _callable_name(expr.func, env)
        if func_name == "len" and len(expr.args) == 1 and not expr.keywords:
            return _expr_mentions_audit(expr.args[0], env)
        if func_name == "__len__" and isinstance(expr.func, ast.Attribute):
            return _expr_mentions_audit(expr.func.value, env)
        return "audit" in func_name and _AUDIT_COUNT_WORD_RE.search(func_name) is not None
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
        return _is_audit_count_expr(expr.left, env) or _is_audit_count_expr(expr.right, env)
    if not isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript)):
        return False

    names: list[str] = []
    for node in ast.walk(expr):
        if isinstance(node, ast.Name):
            names.append(node.id.lower())
            if node.id in env:
                names.append(ast.unparse(env[node.id]).lower())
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


def _is_one_literal(expr: ast.expr) -> bool:
    return (
        isinstance(expr, ast.Constant)
        and isinstance(expr.value, (int, float))
        and not isinstance(expr.value, bool)
        and expr.value == 1
    )


def _unwrap_bool(expr: ast.expr) -> ast.expr:
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id == "bool"
        and len(expr.args) == 1
        and not expr.keywords
    ):
        return expr.args[0]
    return expr


def _compare_is_weak_positive(op: ast.cmpop, lhs: ast.expr, rhs: ast.expr, env: Env) -> bool:
    if isinstance(op, (ast.GtE, ast.Gt)) and _is_audit_count_expr(lhs, env):
        return True
    if isinstance(op, (ast.LtE, ast.Lt)) and _is_audit_count_expr(rhs, env):
        return True
    if isinstance(op, ast.NotEq) and (
        (_is_audit_count_expr(lhs, env) and _is_zero_literal(rhs))
        or (_is_zero_literal(lhs) and _is_audit_count_expr(rhs, env))
    ):
        return True
    if isinstance(op, ast.NotIn) and _is_audit_count_expr(lhs, env):
        return isinstance(rhs, (ast.Tuple, ast.List, ast.Set)) and any(
            _is_zero_literal(elt) for elt in rhs.elts
        )
    return False


def _compare_is_zero_assertion(op: ast.cmpop, lhs: ast.expr, rhs: ast.expr, env: Env) -> bool:
    """件数が 0 であることの断定か（否定されると非ゼロの弱い断定になる）。"""
    if isinstance(op, ast.Eq) and (
        (_is_audit_count_expr(lhs, env) and _is_zero_literal(rhs))
        or (_is_zero_literal(lhs) and _is_audit_count_expr(rhs, env))
    ):
        return True
    if isinstance(op, ast.Lt) and _is_audit_count_expr(lhs, env) and _is_one_literal(rhs):
        return True
    if isinstance(op, ast.LtE) and _is_audit_count_expr(lhs, env) and _is_zero_literal(rhs):
        return True
    if isinstance(op, ast.Gt) and _is_one_literal(lhs) and _is_audit_count_expr(rhs, env):
        return True
    return isinstance(op, ast.GtE) and _is_zero_literal(lhs) and _is_audit_count_expr(rhs, env)


def _is_weak_audit_count_assert(
    test_expr: ast.expr, env: Env | None = None, positive: bool = True
) -> bool:
    """assert の条件式に監査件数の弱い下限・非ゼロ断定が含まれるか判定する。

    否定形（`not (n == 0)`）、`bool()` 比較（`bool(n) == True`）、
    変数・別名経由も同じ断定として扱う（#628）。
    """
    env = env or {}
    expr = _resolve_name(test_expr, env) if isinstance(test_expr, ast.Name) else test_expr
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return _is_weak_audit_count_assert(expr.operand, env, not positive)
    if isinstance(expr, ast.BoolOp):
        return any(_is_weak_audit_count_assert(value, env, positive) for value in expr.values)
    if isinstance(expr, ast.Compare):
        operands: list[ast.expr] = [expr.left, *expr.comparators]
        for idx, op in enumerate(expr.ops):
            lhs, rhs = operands[idx], operands[idx + 1]
            # bool() 比較・真偽値比較は内側の真偽値断定として展開する
            for side, other in ((lhs, rhs), (rhs, lhs)):
                if isinstance(other, ast.Constant) and isinstance(other.value, bool):
                    truthy = other.value if isinstance(op, (ast.Eq, ast.Is)) else not other.value
                    effective_positive = positive if truthy else not positive
                    inner = _unwrap_bool(side)
                    if effective_positive and _is_audit_count_expr(inner, env):
                        return True
                    if _is_weak_audit_count_assert(side, env, effective_positive):
                        return True
            if positive and _compare_is_weak_positive(op, lhs, rhs, env):
                return True
            if not positive and _compare_is_zero_assertion(op, lhs, rhs, env):
                return True
        return False
    if positive:
        return _is_audit_count_expr(_unwrap_bool(expr), env)
    return False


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


def _collect_positive_any_iterables(
    expr: ast.expr,
    env: Env | None = None,
    seen: frozenset[str] = frozenset(),
) -> list[str]:
    """assert 条件式から否定（`not`）されていない `any(...)` の反復対象式をすべて抽出する。

    `BoolOp`、二重否定（`not not`）、`bool()` ラップ、`== True` / `is True` / `!= False` 等の
    直接比較を展開する。変数代入経由（`a = any(...)` の `assert a`）も代入を辿る。
    """
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        if isinstance(expr.operand, ast.UnaryOp) and isinstance(expr.operand.op, ast.Not):
            return _collect_positive_any_iterables(expr.operand.operand, env, seen)
        return []
    if isinstance(expr, ast.BoolOp):
        result: list[str] = []
        for value in expr.values:
            result.extend(_collect_positive_any_iterables(value, env, seen))
        return result
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
        op = expr.ops[0]
        lhs = expr.left
        rhs = expr.comparators[0]
        if isinstance(op, (ast.Eq, ast.Is)):
            if _is_bool_constant(rhs, True):
                return _collect_positive_any_iterables(lhs, env, seen)
            if _is_bool_constant(lhs, True):
                return _collect_positive_any_iterables(rhs, env, seen)
        elif isinstance(op, (ast.NotEq, ast.IsNot)):
            if _is_bool_constant(rhs, False):
                return _collect_positive_any_iterables(lhs, env)
            if _is_bool_constant(lhs, False):
                return _collect_positive_any_iterables(rhs, env)
        return []
    if isinstance(expr, ast.Call):
        if (
            isinstance(expr.func, ast.Name)
            and expr.func.id == "bool"
            and len(expr.args) == 1
            and not expr.keywords
        ):
            return _collect_positive_any_iterables(expr.args[0], env, seen)
        iterable = _extract_any_iterable_from_call(expr)
        return [iterable] if iterable is not None else []
    if isinstance(expr, ast.Name) and env and expr.id in env and expr.id not in seen:
        return _collect_positive_any_iterables(env[expr.id], env, seen | {expr.id})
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
        # 単純代入・import 別名を辿るためのスコープ別環境（#628）
        self._env_stack: list[dict[str, ast.expr]] = [{}]
        self.audit_gte: list[AssertionProblem] = []
        self.any_groups: dict[tuple[ScopeKey, str], list[int]] = defaultdict(list)

    @property
    def _current_scope(self) -> ScopeKey:
        return tuple(self._scope_stack)

    @property
    def _env(self) -> dict[str, ast.expr]:
        return self._env_stack[-1]

    def _enter_scope(self, name: str, lineno: int, node: ast.AST) -> None:
        self._scope_stack.append((name, lineno))
        self._env_stack.append(dict(self._env))
        self.generic_visit(node)
        self._env_stack.pop()
        self._scope_stack.pop()

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name.split(".")[0]
            if bound != alias.name.split(".")[0]:
                self._env[bound] = ast.Name(id=alias.name.split(".")[0], ctx=ast.Load())

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name
            if bound != alias.name:
                self._env[bound] = ast.Name(id=alias.name, ctx=ast.Load())

    def _record_assignment(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name):
            if not (isinstance(value, ast.Name) and value.id == target.id):
                self._env[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, ast.Tuple):
            for elt, val in zip(target.elts, value.elts, strict=False):
                self._record_assignment(elt, val)

    def visit_Assign(self, node: ast.Assign) -> None:
        self.generic_visit(node)
        for target in node.targets:
            self._record_assignment(target, node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self.generic_visit(node)
        if node.value is not None:
            self._record_assignment(node.target, node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            self._env.pop(node.target.id, None)

    def visit_For(self, node: ast.For) -> None:
        for target in ast.walk(node.target):
            if isinstance(target, ast.Name):
                self._env.pop(target.id, None)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._enter_scope(node.name, node.lineno, node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._enter_scope(node.name, node.lineno, node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._enter_scope(node.name, node.lineno, node)

    def visit_Assert(self, node: ast.Assert) -> None:
        comments = _collect_applicable_comments(node, self._comments_by_line, self._code_lines)

        if not _has_suppression(comments, AUDIT_GTE_SUPPRESS) and _is_weak_audit_count_assert(
            node.test, self._env
        ):
            self.audit_gte.append(
                AssertionProblem(
                    file=self._rel_posix,
                    line=node.lineno,
                    kind="audit-count-gte",
                    message=(
                        "監査件数の弱い下限・非ゼロ断定"
                        "（`>=` / `>` / `!= 0` / 真偽値）を検出しました（INV-E6）。"
                        "厳密件数（`==`）と監査内容（種別・対象・根拠等）を検証してください"
                        "（やむを得ない場合は `# allow-weak-audit-count: <理由>` を明記）。"
                    ),
                )
            )

        if not _has_suppression(comments, MULTI_ANY_SUPPRESS):
            scope = self._current_scope
            for iterable in _collect_positive_any_iterables(node.test, self._env):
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
                        f"（{occurrence_index} 回目 / INV-T1）。"
                        "条件が別行に逆転しても通る恐れがあるため行単位で特定して検証してください"
                        "（正当な場合は `# allow-multi-any: <理由>` を明記）。"
                    ),
                )
            )

    return [*scanner.audit_gte, *multi_any]


_FRONTEND_WEAK_MATCHERS = ("toBeGreaterThan", "toBeGreaterThanOrEqual", "toBeTruthy")
_AUDIT_WORD_RE = re.compile(r"audit", re.IGNORECASE)
_COUNT_WORD_RE = re.compile(r"(?:length|counts?|total|size)", re.IGNORECASE)


def _balanced_argument(source: str, open_index: int) -> tuple[str, int] | None:
    """`expect(` の開き括弧から対応する引数文字列と閉じ位置を返す。"""
    depth = 0
    quote = ""
    i = open_index
    while i < len(source):
        ch = source[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "'\"`":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return source[open_index + 1 : i], i
        i += 1
    return None


def _mask_frontend_source(source: str) -> tuple[str, dict[int, list[str]]]:
    """コメントと文字列を空白化し、行コメントを行番号ごとに返す。"""
    out = list(source)
    comments: dict[int, list[str]] = {}
    line = 1
    index = 0
    frames: list[dict[str, int | str | bool]] = [
        {"kind": "code", "interpolation": False, "brace_depth": 0}
    ]

    def blank(position: int) -> None:
        if out[position] != "\n":
            out[position] = " "

    while index < len(source):
        ch = source[index]
        next_ch = source[index + 1] if index + 1 < len(source) else ""
        frame = frames[-1]
        if frame["kind"] == "template":
            if ch == "\\":
                blank(index)
                index += 1
                if index < len(source):
                    if source[index] == "\n":
                        line += 1
                    blank(index)
                    index += 1
                continue
            if ch == "`":
                blank(index)
                frames.pop()
                index += 1
                continue
            if ch == "$" and next_ch == "{":
                blank(index)
                blank(index + 1)
                frames.append({"kind": "code", "interpolation": True, "brace_depth": 0})
                index += 2
                continue
            if ch == "\n":
                line += 1
            blank(index)
            index += 1
            continue

        if ch == "`":
            blank(index)
            frames.append({"kind": "template"})
            index += 1
            continue
        if ch in "'\"`":
            quote = ch
            blank(index)
            index += 1
            while index < len(source):
                current = source[index]
                if current == "\\":
                    blank(index)
                    index += 1
                    if index < len(source):
                        blank(index)
                        if source[index] == "\n":
                            line += 1
                        index += 1
                    continue
                if current == quote:
                    blank(index)
                    index += 1
                    break
                if current == "\n":
                    line += 1
                blank(index)
                index += 1
            continue
        if ch == "/" and next_ch == "/":
            start = index
            start_line = line
            while index < len(source) and source[index] != "\n":
                blank(index)
                index += 1
            comments.setdefault(start_line, []).append(source[start:index])
            continue
        if ch == "/" and next_ch == "*":
            start_line = line
            start = index
            while index < len(source):
                if source[index] == "\n":
                    line += 1
                if source[index] == "*" and index + 1 < len(source) and source[index + 1] == "/":
                    blank(index)
                    blank(index + 1)
                    index += 2
                    break
                blank(index)
                index += 1
            comment = source[start:index]
            for offset, comment_line in enumerate(comment.splitlines() or [comment]):
                comments.setdefault(start_line + offset, []).append(comment_line)
            continue
        if frame["interpolation"] and ch == "{":
            frame["brace_depth"] = int(frame["brace_depth"]) + 1
        elif frame["interpolation"] and ch == "}":
            if int(frame["brace_depth"]) == 0:
                frames.pop()
                index += 1
                continue
            frame["brace_depth"] = int(frame["brace_depth"]) - 1
        if ch == "\n":
            line += 1
        index += 1
    return "".join(out), comments


def scan_frontend_test_assertions(rel_posix: str, source: str) -> list[AssertionProblem]:
    """frontend テストの弱い監査件数断定を検出する（#628）。

    `expect(auditLogs.length).toBeGreaterThan(0)`、変数経由、
    `.not.toBe(0)`、`.toBeTruthy()` を対象とする。
    """
    problems: list[AssertionProblem] = []
    masked, comments = _mask_frontend_source(source)
    audit_count_vars: set[str] = set()
    audit_collection_vars: set[str] = set()
    assign_re = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*([^;]+);")
    for match in assign_re.finditer(masked):
        name, rhs = match.group(1), masked[match.start(2) : match.end(2)]
        if _AUDIT_WORD_RE.search(rhs) and _COUNT_WORD_RE.search(rhs):
            audit_count_vars.add(name)
        elif _AUDIT_WORD_RE.search(rhs):
            audit_collection_vars.add(name)

    def is_audit_count_arg(arg: str) -> bool:
        stripped = arg.strip()
        if stripped in audit_count_vars:
            return True
        member = re.fullmatch(r"([A-Za-z_$][\w$]*)\.(?:length|count|total|size)", stripped)
        if member and member.group(1) in audit_collection_vars:
            return True
        return bool(_AUDIT_WORD_RE.search(arg) and _COUNT_WORD_RE.search(arg))

    for match in re.finditer(r"\bexpect\s*\(", masked):
        parsed = _balanced_argument(masked, match.end() - 1)
        if parsed is None:
            continue
        masked_arg, close_index = parsed
        rest = masked[close_index + 1 :]
        matcher = re.match(
            r"\s*\.(not\s*\.\s*)?(toBeGreaterThanOrEqual|toBeGreaterThan|toBeTruthy|toBe|toEqual)\s*\(([^)]*)\)",
            rest,
        )
        if matcher is None:
            continue
        negated = matcher.group(1) is not None
        name = matcher.group(2)
        matcher_arg = matcher.group(3).strip()
        weak = (
            (not negated and name in _FRONTEND_WEAK_MATCHERS)
            or (negated and name in {"toBe", "toEqual"} and matcher_arg == "0")
            or (not negated and name in {"toBe", "toEqual"} and matcher_arg == "true")
        )
        if not weak or not is_audit_count_arg(masked_arg):
            continue
        line = masked.count("\n", 0, match.start()) + 1
        context = [*comments.get(line - 1, []), *comments.get(line, [])]
        if any(FRONTEND_AUDIT_GTE_SUPPRESS.search(text) for text in context):
            continue
        problems.append(
            AssertionProblem(
                file=rel_posix,
                line=line,
                kind="audit-count-gte",
                message=(
                    "監査件数の弱い下限・非ゼロ断定を検出しました（INV-E6）。"
                    "厳密件数と監査内容を検証してください"
                    "（やむを得ない場合は `// allow-weak-audit-count: <理由>` を明記）。"
                ),
            )
        )
    return problems


def check_test_assertions(
    root: str | Path,
    *,
    files: Sequence[Path] | None = None,
    audit_gte_limits: Mapping[str, int] = LEGACY_AUDIT_GTE_LIMITS,
    multi_any_limits: Mapping[str, int] = LEGACY_MULTI_ANY_LIMITS,
) -> list[AssertionProblem]:
    """backend / frontend テストを走査し、ラチェット上限を超える弱いアサーションを報告する。"""
    root_path = Path(root)
    tests_dir = root_path / "backend" / "tests"
    if files is not None:
        target_files = list(files)
    else:
        target_files = sorted(
            path
            for path in tests_dir.rglob("*.py")
            if (
                "__pycache__" not in (rel_parts := path.relative_to(tests_dir).parts)
                and not any(part.startswith(".") for part in rel_parts)
            )
        )
        # frontend 側も無検査にしない（#628）
        frontend_dir = root_path / "frontend"
        if frontend_dir.is_dir():
            target_files += sorted(
                path
                for pattern in ("src/**/*.test.ts", "src/**/*.test.tsx", "e2e/**/*.spec.ts")
                for path in frontend_dir.glob(pattern)
                if "node_modules" not in path.parts
            )

    violations: list[AssertionProblem] = []
    for file_path in target_files:
        rel_posix = file_path.relative_to(root_path).as_posix()
        source = file_path.read_text(encoding="utf-8")
        found = (
            scan_python_test_assertions(rel_posix, source)
            if file_path.suffix == ".py"
            else scan_frontend_test_assertions(rel_posix, source)
        )

        audit_gte = [item for item in found if item.kind == "audit-count-gte"]
        multi_any = [item for item in found if item.kind == "multi-any-same-iterable"]

        audit_limit = audit_gte_limits.get(rel_posix, 0)
        if len(audit_gte) > audit_limit:
            violations.extend(audit_gte[audit_limit:])

        any_limit = multi_any_limits.get(rel_posix, 0)
        if len(multi_any) > any_limit:
            violations.extend(multi_any[any_limit:])

    return violations


def main(argv: Sequence[str] | None = None) -> int:
    """CLI エントリポイント。既定で backend / frontend テストを検査する。"""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--files", nargs="+", type=Path, help="リポジトリルート相対または絶対パス")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    tests_dir = root / "backend" / "tests"
    if args.files is None and not tests_dir.is_dir():
        print(f"検査対象ディレクトリが見つかりません: {tests_dir}", file=sys.stderr)
        return 1
    files: list[Path] | None = None
    if args.files is not None:
        files = sorted({(root / path).resolve() for path in args.files})
        for path in files:
            is_backend = path.is_relative_to(tests_dir) and path.suffix == ".py"
            is_frontend = path.is_relative_to(root / "frontend") and (
                ".test." in path.name or ".spec." in path.name
            )
            if not (is_backend or is_frontend) or not path.is_file():
                parser.error(
                    f"backend/tests または frontend テストの既存ファイルを指定してください: {path}"
                )
    try:
        problems = check_test_assertions(root, files=files)
    except SyntaxError as error:
        print(
            f"{error.filename}:{error.lineno}: [syntax-error] {error.msg}。Python の構文を修正してください。",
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

"""バックエンドテストの弱いアサーション（監査件数 `>=`・重複 `any()`）を検出する。

Issue #543（対策 C）の機械的検証として、Python の `ast` / `tokenize` により以下を検出する。
1. `audit-count-gte`（INV-E6）: 監査件数に対する `>=`（および `1 <= ...`）のみの弱い断定。
2. `multi-any-same-iterable`（INV-T1）: 同一テスト関数内で同じコレクションに対し
   正の `assert any(...)` を 2 回以上繰り返すパターン（#529 型）。
"""

from __future__ import annotations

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


# 既存テストに残る監査件数 `>=` 断定の上限（ラチェット）。
# 新規ファイルおよび上限超過の追加を機械的に禁止する（削減した場合は上限を下げる）。
LEGACY_AUDIT_GTE_LIMITS: Mapping[str, int] = {
    "backend/tests/integration/test_facility_standards_api.py": 2,
    "backend/tests/integration/test_periodic_reports_api.py": 2,
    "backend/tests/integration/test_pharmacist_regulatory_notices_api.py": 1,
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


def _is_numeric_literal(expr: ast.expr) -> bool:
    """数値リテラル（単項符号付きを含む）かどうかを判定する。"""
    if isinstance(expr, ast.Constant):
        return isinstance(expr.value, (int, float)) and not isinstance(expr.value, bool)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub)):
        return _is_numeric_literal(expr.operand)
    return False


def _is_audit_count_gte(test_expr: ast.expr) -> bool:
    """assert の条件式に監査件数の `>=`（または数値 `<=` 監査式）比較が含まれるか判定する。"""
    for node in ast.walk(test_expr):
        if not isinstance(node, ast.Compare):
            continue
        operands: list[ast.expr] = [node.left, *node.comparators]
        for idx, op in enumerate(node.ops):
            lhs = operands[idx]
            rhs = operands[idx + 1]
            if isinstance(op, ast.GtE) and _expr_mentions_audit(lhs):
                return True
            if isinstance(op, ast.LtE) and _is_numeric_literal(lhs) and _expr_mentions_audit(rhs):
                return True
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


def _collect_positive_any_iterables(expr: ast.expr) -> list[str]:
    """assert 条件式から否定（`not`）されていない `any(...)` の反復対象式をすべて抽出する。"""
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return []
    if isinstance(expr, ast.BoolOp):
        result: list[str] = []
        for value in expr.values:
            result.extend(_collect_positive_any_iterables(value))
        return result
    if isinstance(expr, ast.Call):
        iterable = _extract_any_iterable_from_call(expr)
        return [iterable] if iterable is not None else []
    return []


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
        self._scope_stack: list[str] = []
        self.audit_gte: list[AssertionProblem] = []
        self.any_groups: dict[tuple[str, str], list[int]] = defaultdict(list)

    @property
    def _current_scope(self) -> str:
        return ".".join(self._scope_stack) if self._scope_stack else "<module>"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_Assert(self, node: ast.Assert) -> None:
        comments = _collect_applicable_comments(node, self._comments_by_line, self._code_lines)

        if not _has_suppression(comments, AUDIT_GTE_SUPPRESS) and _is_audit_count_gte(node.test):
            self.audit_gte.append(
                AssertionProblem(
                    file=self._rel_posix,
                    line=node.lineno,
                    kind="audit-count-gte",
                    message=(
                        "監査件数の `>=` 断定を検出しました（INV-E6）。"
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
        total = len(lines)
        for occurrence_index, lineno in enumerate(lines[1:], start=2):
            multi_any.append(
                AssertionProblem(
                    file=rel_posix,
                    line=lineno,
                    kind="multi-any-same-iterable",
                    message=(
                        f"関数 `{scope}` 内で同一コレクション `{iterable}` に対し "
                        f"`assert any(...)` が {total} 回使用されています"
                        f"（{occurrence_index} 回目 / INV-T1）。"
                        "条件が別行に逆転しても通る恐れがあるため行単位で特定して検証してください"
                        "（正当な場合は `# allow-multi-any: <理由>` を明記）。"
                    ),
                )
            )

    return [*scanner.audit_gte, *multi_any]


def check_test_assertions(
    root: str | Path,
    *,
    audit_gte_limits: Mapping[str, int] = LEGACY_AUDIT_GTE_LIMITS,
    multi_any_limits: Mapping[str, int] = LEGACY_MULTI_ANY_LIMITS,
) -> list[AssertionProblem]:
    """`backend/tests/` 配下を走査し、ラチェット上限を超える弱いアサーションを報告する。"""
    root_path = Path(root)
    tests_dir = root_path / "backend" / "tests"
    if not tests_dir.exists():
        return []

    py_files = sorted(
        path
        for path in tests_dir.rglob("*.py")
        if (
            "__pycache__" not in (rel_parts := path.relative_to(tests_dir).parts)
            and not any(part.startswith(".") for part in rel_parts)
        )
    )

    violations: list[AssertionProblem] = []
    for file_path in py_files:
        rel_posix = file_path.relative_to(root_path).as_posix()
        source = file_path.read_text(encoding="utf-8")
        found = scan_python_test_assertions(rel_posix, source)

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
    """CLI エントリポイント。既定でリポジトリルートの `backend/tests/` を検査する。"""
    root = Path(argv[0]) if argv else Path(__file__).resolve().parent.parent
    tests_dir = root / "backend" / "tests"
    if not tests_dir.exists():
        print(f"検査対象ディレクトリが見つかりません: {tests_dir}", file=sys.stderr)
        return 1
    problems = check_test_assertions(root)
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

"""バックエンドの重要モジュールに対する AST ミューテーションテストを実行する。"""

from __future__ import annotations

import argparse
import ast
import copy
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_CMP_SWAPS: dict[type[ast.cmpop], tuple[type[ast.cmpop], str]] = {
    ast.Lt: (ast.LtE, "< -> <="),
    ast.LtE: (ast.Lt, "<= -> <"),
    ast.Gt: (ast.GtE, "> -> >="),
    ast.GtE: (ast.Gt, ">= -> >"),
    ast.Eq: (ast.NotEq, "== -> !="),
    ast.NotEq: (ast.Eq, "!= -> =="),
    ast.Is: (ast.IsNot, "is -> is not"),
    ast.IsNot: (ast.Is, "is not -> is"),
}

_BOOL_SWAPS: dict[type[ast.boolop], tuple[type[ast.boolop], str]] = {
    ast.And: (ast.Or, "and -> or"),
    ast.Or: (ast.And, "or -> and"),
}


@dataclass(frozen=True)
class Mutant:
    """単一箇所を書き換えたミュータント候補。"""

    lineno: int
    description: str
    mutated_source: str


@dataclass(frozen=True)
class MutationReport:
    """ミューテーションテストの集計結果。"""

    target: str
    total: int
    killed: int
    survived: list[Mutant]

    @property
    def kill_rate(self) -> float:
        """ミュータントの検出率（%）を返す。"""
        if self.total == 0:
            return 100.0
        return (self.killed / self.total) * 100.0


def generate_mutants(source: str) -> list[Mutant]:
    """Python ソースの AST から単一箇所のミュータント候補を列挙する。"""
    tree = ast.parse(source)
    specs: list[tuple[int, str, int, int | None]] = []

    for node_index, node in enumerate(ast.walk(tree)):
        if isinstance(node, ast.Compare):
            for op_index, op in enumerate(node.ops):
                if type(op) in _CMP_SWAPS:
                    _, label = _CMP_SWAPS[type(op)]
                    specs.append((node_index, label, node.lineno, op_index))
        elif isinstance(node, ast.BoolOp) and type(node.op) in _BOOL_SWAPS:
            _, label = _BOOL_SWAPS[type(node.op)]
            specs.append((node_index, label, node.lineno, None))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            label = "True -> False" if node.value else "False -> True"
            specs.append((node_index, label, node.lineno, None))

    mutants: list[Mutant] = []
    for node_index, label, lineno, mutation_op_index in specs:
        cloned = copy.deepcopy(tree)
        _apply_mutation(cloned, node_index=node_index, op_index=mutation_op_index)
        mutants.append(
            Mutant(
                lineno=lineno,
                description=label,
                mutated_source=ast.unparse(cloned) + "\n",
            )
        )
    return mutants


def _apply_mutation(tree: ast.AST, *, node_index: int, op_index: int | None) -> None:
    target = next(
        (node for idx, node in enumerate(ast.walk(tree)) if idx == node_index),
        None,
    )
    if target is None:
        return
    if isinstance(target, ast.Compare) and op_index is not None:
        new_op_cls, _ = _CMP_SWAPS[type(target.ops[op_index])]
        target.ops[op_index] = new_op_cls()
    elif isinstance(target, ast.BoolOp):
        new_bool_cls, _ = _BOOL_SWAPS[type(target.op)]
        target.op = new_bool_cls()
    elif isinstance(target, ast.Constant) and isinstance(target.value, bool):
        target.value = not target.value


def _run_pytest_with_overlay(
    *,
    overlay_root: Path,
    backend_root: Path,
    test_paths: Sequence[str],
    timeout_seconds: int,
) -> bool:
    # 子プロセス pytest へ実行環境のパスや設定を引き継ぐ CLI スクリプトのため許可する。
    env = dict(os.environ)  # noqa: TID251
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{overlay_root}{os.pathsep}{existing_pythonpath}"
        if existing_pythonpath
        else str(overlay_root)
    )
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        "-n",
        "0",
        "--no-header",
        "-x",
        *test_paths,
    ]
    completed = subprocess.run(
        cmd,
        # overlay_root 内に app と tests を配置して実行し、元リポジトリを参照させない。
        cwd=str(overlay_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    return completed.returncode == 0


def run_mutation_suite(
    *,
    backend_root: Path,
    target_relative: str,
    test_paths: Sequence[str],
    max_mutants: int | None = None,
    timeout_seconds: int = 30,
) -> MutationReport:
    """対象ファイルからミュータントを生成し、テストスイートで検出力を測定する。"""
    rel_path = Path(target_relative)
    app_root = (backend_root / "app").resolve()
    target_file = (backend_root / rel_path).resolve()
    if rel_path.is_absolute() or not target_file.is_relative_to(app_root):
        raise ValueError(
            f"target_relative は backend/app 配下の相対パスである必要があります: {target_relative}"
        )
    if not target_file.is_file():
        raise FileNotFoundError(f"対象ファイルが見つかりません: {target_file}")

    original_source = target_file.read_text(encoding="utf-8")
    mutants = generate_mutants(original_source)
    if max_mutants is not None:
        mutants = mutants[:max_mutants]

    with tempfile.TemporaryDirectory(prefix="pharmacy-mutation-") as temp_dir:
        overlay_root = Path(temp_dir)
        shutil.copytree(
            backend_root / "app",
            overlay_root / "app",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        if (backend_root / "tests").is_dir():
            shutil.copytree(
                backend_root / "tests",
                overlay_root / "tests",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        if (backend_root / "migrations").is_dir():
            shutil.copytree(
                backend_root / "migrations",
                overlay_root / "migrations",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        if (backend_root / "alembic.ini").is_file():
            shutil.copy2(backend_root / "alembic.ini", overlay_root / "alembic.ini")
        overlay_target = (overlay_root / rel_path).resolve()
        if not overlay_target.is_relative_to(overlay_root.resolve()):
            raise ValueError(f"出力先パスがオーバーレイ範囲外です: {target_relative}")

        # 実行前に無変更状態でテストが通過することを確認する。
        if not _run_pytest_with_overlay(
            overlay_root=overlay_root,
            backend_root=backend_root,
            test_paths=test_paths,
            timeout_seconds=timeout_seconds,
        ):
            raise RuntimeError(
                "ベースラインのテストが失敗したためミューテーション検証を中断しました。"
            )

        killed = 0
        survived: list[Mutant] = []
        for mutant in mutants:
            overlay_target.write_text(mutant.mutated_source, encoding="utf-8")
            try:
                passed = _run_pytest_with_overlay(
                    overlay_root=overlay_root,
                    backend_root=backend_root,
                    test_paths=test_paths,
                    timeout_seconds=timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                # タイムアウト（無限ループ等）も異常検出（killed）として扱う。
                passed = False

            if passed:
                survived.append(mutant)
            else:
                killed += 1

    return MutationReport(
        target=target_relative,
        total=len(mutants),
        killed=killed,
        survived=survived,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI エントリポイント。"""
    parser = argparse.ArgumentParser(
        description="バックエンド向け AST ミューテーションテストを実行する"
    )
    parser.add_argument(
        "--target",
        required=True,
        help="backend/ からの対象ファイル相対パス（例: app/domain/foundation/value_objects.py）",
    )
    parser.add_argument(
        "--tests",
        nargs="+",
        required=True,
        help="backend/ からの対象テストパス",
    )
    parser.add_argument(
        "--max-mutants", type=int, default=None, help="実行するミュータント数の上限"
    )
    parser.add_argument(
        "--timeout", type=int, default=30, help="1 ミュータントあたりのタイムアウト秒数"
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    backend_root = Path(__file__).resolve().parents[2] / "backend"
    report = run_mutation_suite(
        backend_root=backend_root,
        target_relative=args.target,
        test_paths=args.tests,
        max_mutants=args.max_mutants,
        timeout_seconds=args.timeout,
    )
    print(
        f"Mutation Report ({report.target}): "
        f"killed={report.killed}/{report.total} ({report.kill_rate:.1f}%), "
        f"survived={len(report.survived)}"
    )
    for mutant in report.survived:
        print(f"  SURVIVED {report.target}:{mutant.lineno}: {mutant.description}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

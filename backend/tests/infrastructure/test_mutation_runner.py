"""AST ミューテーション実行基盤（run-backend-mutation.py）の単体テスト。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


def _load_mutation_module() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため
    script_path = (
        Path(__file__).resolve().parents[3] / "scripts" / "backend" / "run-backend-mutation.py"
    )
    spec = importlib.util.spec_from_file_location("run_backend_mutation", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_generate_mutants_enumerates_comparisons_and_booleans() -> None:
    """比較演算子・ネストした論理演算子・真偽値リテラルのミュータント候補を列挙できること。"""
    runner = _load_mutation_module()
    mutants = runner.generate_mutants(
        "def in_range(x: int, a: bool, b: bool, c: bool) -> bool:\n"
        "    return x >= 0 and (a and b or c) and True\n"
    )
    descriptions = [m.description for m in mutants]
    sources = [m.mutated_source for m in mutants]
    assert ">= -> >" in descriptions
    assert descriptions.count("and -> or") >= 2
    assert "or -> and" in descriptions
    assert "True -> False" in descriptions
    # 内側の `or` のみが `and` へ変異したソースが含まれること。
    assert any(" or " not in src for src in sources)


def test_run_mutation_suite_rejects_path_traversal(tmp_path: Path) -> None:
    """backend/app 外を指す target_relative は ValueError で拒否されること。"""
    import pytest

    runner = _load_mutation_module()
    backend_root = tmp_path / "backend"
    (backend_root / "app").mkdir(parents=True)
    with pytest.raises(ValueError, match="backend/app 配下"):
        runner.run_mutation_suite(
            backend_root=backend_root,
            target_relative="../outside.py",
            test_paths=["tests/test_sample.py"],
        )


def test_run_mutation_suite_reports_killed_and_survived(tmp_path: Path) -> None:
    """一時プロジェクト上で killed / survived と kill_rate を集計できること。"""
    runner = _load_mutation_module()
    backend_root = tmp_path / "backend"
    pkg_dir = backend_root / "app"
    tests_dir = backend_root / "tests"
    pkg_dir.mkdir(parents=True)
    tests_dir.mkdir(parents=True)

    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "sample_rule.py").write_text(
        "def is_positive(x: int) -> bool:\n    return x > 0\n",
        encoding="utf-8",
    )
    (tests_dir / "test_sample_rule.py").write_text(
        "from app.sample_rule import is_positive\n\n"
        "def test_positive() -> None:\n"
        "    assert is_positive(1) is True\n"
        "    assert is_positive(0) is False\n",
        encoding="utf-8",
    )

    report = runner.run_mutation_suite(
        backend_root=backend_root,
        target_relative="app/sample_rule.py",
        test_paths=["tests/test_sample_rule.py"],
    )
    assert report.total == 1
    assert report.killed == 1
    assert report.survived == []
    assert report.kill_rate == 100.0


def test_run_mutation_suite_copies_alembic_dependencies(tmp_path: Path) -> None:
    """DB 統合テスト向けに alembic.ini と migrations がオーバーレイへコピーされること。"""
    runner = _load_mutation_module()
    backend_root = tmp_path / "backend"
    pkg_dir = backend_root / "app"
    tests_dir = backend_root / "tests"
    migrations_dir = backend_root / "migrations"
    pkg_dir.mkdir(parents=True)
    tests_dir.mkdir(parents=True)
    migrations_dir.mkdir(parents=True)

    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "rule.py").write_text("def ok() -> bool:\n    return True\n", encoding="utf-8")
    (backend_root / "alembic.ini").write_text("[alembic]\n", encoding="utf-8")
    (migrations_dir / "env.py").write_text("# migration\n", encoding="utf-8")
    (tests_dir / "test_migration_overlay.py").write_text(
        "from pathlib import Path\n"
        "from app.rule import ok\n\n"
        "def test_overlay_has_alembic() -> None:\n"
        "    root = Path(__file__).resolve().parents[1]\n"
        "    assert (root / 'alembic.ini').is_file()\n"
        "    assert (root / 'migrations' / 'env.py').is_file()\n"
        "    assert ok() is True\n",
        encoding="utf-8",
    )

    report = runner.run_mutation_suite(
        backend_root=backend_root,
        target_relative="app/rule.py",
        test_paths=["tests/test_migration_overlay.py"],
    )
    assert report.total == 1
    assert report.killed == 1

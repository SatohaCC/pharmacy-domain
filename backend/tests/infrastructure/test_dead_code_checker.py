"""バックエンドのデッドコード検査スクリプト（check-backend-dead-code.py）のテスト。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


def _load_checker_module() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "check-backend-dead-code.py"
    spec = importlib.util.spec_from_file_location("check_backend_dead_code", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_detects_unused_function_and_accepts_used_code(tmp_path: Path) -> None:
    """未使用関数を検出し、参照されている正規コードでは検出 0 件となること。"""
    checker = _load_checker_module()

    dead_file = tmp_path / "dead_sample.py"
    dead_file.write_text(
        "def unused_helper() -> int:\n    return 1\n",
        encoding="utf-8",
    )
    findings = checker.find_dead_code([dead_file])
    assert any("unused_helper" in finding.message for finding in findings)

    live_file = tmp_path / "live_sample.py"
    live_file.write_text(
        "def _used_helper() -> int:\n    return 42\n\nRESULT = _used_helper()\n",
        encoding="utf-8",
    )
    assert checker.find_dead_code([live_file]) == []

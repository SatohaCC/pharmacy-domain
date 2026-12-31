"""バックエンドのデッドコード検査スクリプト（check-backend-dead-code.py）のテスト。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest


def _load_checker_module() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため
    script_path = (
        Path(__file__).resolve().parents[3] / "scripts" / "backend" / "check-backend-dead-code.py"
    )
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


def test_dead_code_config_applies_ignores_and_rejects_invalid_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-06: カスタム設定の除外識別子・デコレータを反映し、不正・欠落設定を拒否すること。"""
    checker = _load_checker_module()
    app_dir = tmp_path / "pkg"
    app_dir.mkdir(parents=True)
    target = app_dir / "sample.py"
    target.write_text(
        "@custom_hook\n"
        "def hook_handler() -> int:\n"
        "    return 1\n\n"
        "def special_name() -> int:\n"
        "    return 2\n",
        encoding="utf-8",
    )

    config_dir = tmp_path / "scripts" / "config"
    config_dir.mkdir(parents=True)
    config_file = config_dir / "dead-code.config.json"
    config_file.write_text(
        json.dumps(
            {
                "defaultTargets": ["pkg"],
                "ignoreDecorators": ["@custom_hook"],
                "ignoreNames": ["special_name"],
                "minConfidence": 60,
                "nonStructuralMinConfidence": 80,
            }
        ),
        encoding="utf-8",
    )
    assert (
        checker.main(["--root", str(tmp_path), "--config", "scripts/config/dead-code.config.json"])
        == 0
    )

    # 除外なしでは検出される
    empty_cfg = config_dir / "empty.json"
    empty_cfg.write_text(json.dumps({"defaultTargets": ["pkg"]}), encoding="utf-8")
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/empty.json"]) == 1

    # 欠落・不正 JSON・パストラバーサルは非ゼロ終了
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/missing.json"]) == 1
    assert capsys.readouterr().err != ""

    broken_cfg = config_dir / "broken.json"
    broken_cfg.write_text("{ invalid", encoding="utf-8")
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/broken.json"]) == 1

    escape_cfg = config_dir / "escape.json"
    escape_cfg.write_text(json.dumps({"defaultTargets": ["../outside"]}), encoding="utf-8")
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/escape.json"]) == 1
    assert checker.main(["--root", str(tmp_path), "--config", "../escape.json"]) == 1

    # パス限定の除外は対象ファイルのみに効き、別ファイルの同名定義は検出される
    scoped_cfg = config_dir / "scoped.json"
    scoped_cfg.write_text(
        json.dumps(
            {
                "defaultTargets": ["pkg"],
                "ignoreDecorators": ["@custom_hook"],
                "ignoreNamesByPath": {"pkg/sample.py": ["special_name"]},
            }
        ),
        encoding="utf-8",
    )
    other_file = app_dir / "other.py"
    other_file.write_text(
        "def special_name() -> int:\n    return 3\n",
        encoding="utf-8",
    )
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/scoped.json"]) == 1
    other_file.unlink()
    assert checker.main(["--root", str(tmp_path), "--config", "scripts/config/scoped.json"]) == 0

    # 設定内 defaultTargets のシンボリックリンク経由ルート外参照を拒否する
    repo_root = tmp_path / "repo"
    (repo_root / "scripts" / "config").mkdir(parents=True)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (outside_dir / "ext_dead.py").write_text(
        "def unused() -> int:\n    return 1\n", encoding="utf-8"
    )
    link_path = repo_root / "ext_pkg"
    try:
        link_path.symlink_to(outside_dir, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            pytest.skip("シンボリックリンクを作成できない環境")
        import _winapi

        _winapi.CreateJunction(str(outside_dir), str(link_path))

    sym_cfg = repo_root / "scripts" / "config" / "sym.json"
    sym_cfg.write_text(json.dumps({"defaultTargets": ["ext_pkg"]}), encoding="utf-8")
    assert checker.main(["--root", str(repo_root), "--config", "scripts/config/sym.json"]) == 1
    assert capsys.readouterr().err != ""

"""弱いテストアサーション検査スクリプト（check-test-assertions.py）の単体・統合テスト。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest


def test_cli_checks_only_selected_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """指定対象だけを検査し、未指定時は全体を検査する。"""
    checker = _load_checker_module()
    tests = tmp_path / "backend" / "tests"
    tests.mkdir(parents=True)
    (tests / "test_clean.py").write_text("assert len(audit_logs) == 1\n", encoding="utf-8")
    (tests / "test_weak.py").write_text("assert len(audit_logs) > 0\n", encoding="utf-8")

    assert checker.main([str(tmp_path), "--files", "backend/tests/test_clean.py"]) == 0
    assert capsys.readouterr().err == ""
    assert checker.main([str(tmp_path), "--files", "backend/tests/test_weak.py"]) == 1
    diagnostic = capsys.readouterr().err
    assert "backend/tests/test_weak.py:1: [audit-count-gte]" in diagnostic
    assert "test_clean.py" not in diagnostic
    assert checker.main([str(tmp_path)]) == 1


def test_cli_rejects_invalid_selected_files(tmp_path: Path) -> None:
    """--files の不正なパスは argparse のエラーとして失敗すること。"""
    checker = _load_checker_module()
    tests = tmp_path / "backend" / "tests"
    tests.mkdir(parents=True)
    invalid = tmp_path / "outside.txt"
    invalid.write_text("not a Python test\n", encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        checker.main([str(tmp_path), "--files", str(invalid)])

    assert error.value.code == 2


def test_cli_summarizes_syntax_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """選択されたテストファイルの構文エラーを要約して失敗すること。"""
    checker = _load_checker_module()
    test_file = tmp_path / "backend" / "tests" / "test_broken.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_broken(:\n    pass\n", encoding="utf-8")

    assert checker.main([str(tmp_path), "--files", "backend/tests/test_broken.py"]) == 1
    assert "[syntax-error]" in capsys.readouterr().err


def _load_checker_module() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため
    script_path = (
        Path(__file__).resolve().parents[3]
        / ".agents"
        / "skills"
        / "test-design"
        / "scripts"
        / "check-test-assertions.py"
    )
    spec = importlib.util.spec_from_file_location("check_test_assertions", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_detects_audit_count_gte_variants() -> None:
    """監査件数の `>=`・`>`・`!= 0`・真偽値断定・逆向き比較を漏れなく検出すること。"""
    checker = _load_checker_module()
    source = """
def test_variants(db, audit_logs, payload, stats, audit_before) -> None:
    assert _audit_count(db, "action") >= 1
    assert len(audit_logs) >= 2
    assert payload["audit_count"] >= 1
    assert stats.audit_count >= 1
    assert 1 <= _audit_count(db, "action")
    assert 1 <= len(audit_logs) <= 5
    assert _audit_count(db, "action") > 0
    assert len(audit_logs) > 0
    assert 0 < _audit_count(db, "action")
    assert _audit_count(db, "action") > audit_before
    assert stats.audit_count != 0
    assert 0 != len(audit_logs)
    assert len(audit_logs)
    assert bool(_audit_count(db, "action"))
    assert not not len(audit_logs)
"""
    problems = checker.scan_python_test_assertions("backend/tests/test_sample.py", source)
    assert [(p.kind, p.line) for p in problems] == [("audit-count-gte", ln) for ln in range(3, 18)]


def test_allows_exact_audit_count_messages_and_strings() -> None:
    """厳密件数、0件否定、上限・時刻比較、失敗メッセージ・文字列・docstring を誤検知しないこと。"""
    checker = _load_checker_module()
    source = '''
def test_safe(db, row, audit_log, audit_logs, start_at, audit_summary) -> None:
    """
    assert audit_count >= 1
    assert any(r["a"] for r in rows)
    assert any(r["b"] for r in rows)
    """
    fixture_code = """
assert _audit_count(db, "x") >= 1
"""
    assert fixture_code != ""
    assert _audit_count(db, "action") == 1
    assert not len(audit_logs)
    assert not _audit_count(db, "action")
    assert len(audit_logs) <= 5
    assert row.created_at >= start_at, "audit timestamp mismatch"
    assert audit_log.created_at >= start_at
    assert "a >= b" in audit_summary
    assert len("audit") >= 1
'''
    problems = checker.scan_python_test_assertions("backend/tests/test_sample.py", source)
    assert problems == []


def test_audit_suppression_comment_rules_and_non_leak() -> None:
    """理由付き抑制のみ許可し、空理由と前行末尾コメントの次行漏洩を拒否すること。"""
    checker = _load_checker_module()
    source = """
def test_suppression(db, audit_logs) -> None:
    assert _audit_count(db, "ok_inline") >= 1  # allow-weak-audit-count: 並行ワーカーの別監査あり
    assert _audit_count(db, "leaked_next") >= 1
    # allow-weak-audit-count: 直前のコメント専用行による抑制
    assert len(audit_logs) >= 1
    assert _audit_count(db, "empty_reason") >= 1  # allow-weak-audit-count:
    assert _audit_count(db, "spaces_only") >= 1  # allow-weak-audit-count:   
"""
    problems = checker.scan_python_test_assertions("backend/tests/test_sample.py", source)
    assert [(p.kind, p.line) for p in problems] == [
        ("audit-count-gte", 4),
        ("audit-count-gte", 7),
        ("audit-count-gte", 8),
    ]


def test_detects_multi_any_same_iterable_variants() -> None:
    """#529 型・3 回以上の重複・複数行・複合式・ネスト内包表記を検出すること。"""
    checker = _load_checker_module()
    source = """
def test_classic_and_third(rows) -> None:
    assert any(r["id"] == "1" for r in rows)
    assert any(r["id"] == "2" for r in rows)
    assert any(r["id"] == "3" for r in rows)

def test_multiline_paren_and_backslash(items) -> None:
    assert (
        any(x["code"] == "A" for x in items)
    )
    assert \\
        any(x["code"] == "B" for x in items)

def test_compound_bool_op(records) -> None:
    assert any(r["k"] == 1 for r in records) and any(r["k"] == 2 for r in records)

def test_nested_generator_extracts_outer_iterable(rows, expected_a, expected_b) -> None:
    assert any(all(f in row["flags"] for f in expected_a) for row in rows)
    assert any(all(f in row["flags"] for f in expected_b) for row in rows)

def test_list_comprehension_in_any(entries) -> None:
    assert any([e["a"] for e in entries])
    assert any([e["b"] for e in entries])

def test_wrapped_any_expressions(rows) -> None:
    assert any(r["id"] == "1" for r in rows) == True
    assert bool(any(r["id"] == "2" for r in rows))
    assert not not any(r["id"] == "3" for r in rows)
    assert any(r["id"] == "4" for r in rows) is True
    assert any(r["id"] == "5" for r in rows) != False
"""
    problems = checker.scan_python_test_assertions("backend/tests/test_sample.py", source)
    assert [(p.kind, p.line) for p in problems] == [
        ("multi-any-same-iterable", 4),
        ("multi-any-same-iterable", 5),
        ("multi-any-same-iterable", 11),
        ("multi-any-same-iterable", 15),
        ("multi-any-same-iterable", 19),
        ("multi-any-same-iterable", 23),
        ("multi-any-same-iterable", 27),
        ("multi-any-same-iterable", 28),
        ("multi-any-same-iterable", 29),
        ("multi-any-same-iterable", 30),
    ]
    nested_problem = next(p for p in problems if p.line == 19)
    assert "`rows`" in nested_problem.message
    assert "expected" not in nested_problem.message


def test_allows_safe_any_patterns_distinct_scopes_and_suppression() -> None:
    """`not any()`、異なる引数、別関数・別クラスメソッド、理由付き抑制を正しく区別すること。"""
    checker = _load_checker_module()
    source = """
def test_positive_and_negative(rows) -> None:
    assert any(r["ok"] for r in rows)
    assert not any(r["ng"] for r in rows)
    assert not (any(r["bad"] for r in rows))

def test_distinct_query_args(client, url) -> None:
    assert any(r["id"] == "1" for r in client.get(url, params={"as_of": "2025-03-31"}).json())
    assert any(r["id"] == "2" for r in client.get(url, params={"as_of": "2025-04-01"}).json())

def test_first_scope(rows) -> None:
    assert any(r["id"] == "1" for r in rows)

def test_second_scope(rows) -> None:
    assert any(r["id"] == "2" for r in rows)

async def test_async_scope_a(rows) -> None:
    assert any(r["id"] == "1" for r in rows)

async def test_async_scope_b(rows) -> None:
    assert any(r["id"] == "2" for r in rows)

class TestGroupedMethods:
    def test_method_a(self, rows) -> None:
        assert any(r["id"] == "1" for r in rows)

    def test_method_b(self, rows) -> None:
        assert any(r["id"] == "2" for r in rows)

def test_multi_any_suppression_and_non_leak(rows) -> None:
    assert any(r["id"] == "1" for r in rows)  # allow-multi-any: 1回目のみ対象外
    assert any(r["id"] == "2" for r in rows)
    assert any(r["id"] == "3" for r in rows)
    # allow-multi-any: 独立した別要素の存在確認
    assert any(r["id"] == "4" for r in rows)
    assert any(r["id"] == "5" for r in rows)  # allow-multi-any:

def test_redefined(rows) -> None:
    assert any(r["id"] == "1" for r in rows)

def test_redefined(rows) -> None:
    assert any(r["id"] == "2" for r in rows)
"""
    problems = checker.scan_python_test_assertions("backend/tests/test_sample.py", source)
    # test_multi_any_suppression_and_non_leak で 1行目と4行目は抑制され、
    # 2行目(32)・3行目(33)・空理由の5行目(36)が残るため 2 回目(33)と 3 回目(36)が検出される。
    assert [(p.kind, p.line) for p in problems] == [
        ("multi-any-same-iterable", 33),
        ("multi-any-same-iterable", 36),
    ]


def test_ratchet_enforces_audit_gte_and_multi_any_limits(tmp_path: Path) -> None:
    """`audit_gte_limits` と `multi_any_limits` の双方で上限一致は通過・上限超過は失敗すること。"""
    checker = _load_checker_module()
    test_file = tmp_path / "backend" / "tests" / "test_ratchet.py"
    test_file.parent.mkdir(parents=True)
    rel = "backend/tests/test_ratchet.py"

    # 基準状態: audit-count-gte が 1 件、multi-any-same-iterable が 1 件（any 2 回）
    base_source = """
def test_base(db, rows) -> None:
    assert _audit_count(db, "a") >= 1
    assert any(r["a"] == 1 for r in rows)
    assert any(r["b"] == 2 for r in rows)
"""
    test_file.write_text(base_source, encoding="utf-8")

    # 上限ちょうどなら通過
    assert (
        checker.check_test_assertions(
            tmp_path,
            audit_gte_limits={rel: 1},
            multi_any_limits={rel: 1},
        )
        == []
    )

    # 上限なしなら両方検出
    no_limit_problems = checker.check_test_assertions(
        tmp_path,
        audit_gte_limits={},
        multi_any_limits={},
    )
    assert [p.kind for p in no_limit_problems] == ["audit-count-gte", "multi-any-same-iterable"]

    # 監査 >= と 3 回目の any() を追加すると両方ラチェット超過で失敗する。
    expanded_source = (
        base_source
        + """    assert _audit_count(db, "b") >= 1
    assert any(r["c"] == 3 for r in rows)
"""
    )
    test_file.write_text(expanded_source, encoding="utf-8")
    over_limit = checker.check_test_assertions(
        tmp_path,
        audit_gte_limits={rel: 1},
        multi_any_limits={rel: 1},
    )
    assert [(p.kind, p.line) for p in over_limit] == [
        ("audit-count-gte", 6),
        ("multi-any-same-iterable", 7),
    ]


def test_hidden_ancestor_directory_is_not_skipped_and_missing_root_fails(tmp_path: Path) -> None:
    """`.worktree` 等の隠し親ディレクトリ配下も検出し、不在ルートは CLI 失敗すること。"""
    checker = _load_checker_module()
    repo_root = tmp_path / ".worktree" / "repo"
    target = repo_root / "backend" / "tests" / "test_in_worktree.py"
    target.parent.mkdir(parents=True)
    target.write_text(
        "def test_bad(db) -> None:\n    assert _audit_count(db, 'a') >= 1\n",
        encoding="utf-8",
    )
    # tests 配下の隠しディレクトリは除外されること。
    hidden_test = repo_root / "backend" / "tests" / ".hidden" / "test_ignored.py"
    hidden_test.parent.mkdir(parents=True)
    hidden_test.write_text(
        "def test_ignored(db) -> None:\n    assert _audit_count(db, 'b') >= 1\n",
        encoding="utf-8",
    )

    problems = checker.check_test_assertions(repo_root, audit_gte_limits={}, multi_any_limits={})
    assert [(p.file, p.kind, p.line) for p in problems] == [
        ("backend/tests/test_in_worktree.py", "audit-count-gte", 2),
    ]
    assert checker.main([str(tmp_path / "does_not_exist")]) == 1


def test_real_repository_passes_assertion_checker() -> None:
    """現在のリポジトリ全体（本テストファイル自身を含む）がラチェット付き検査を通過すること。"""
    checker = _load_checker_module()
    repo_root = Path(__file__).resolve().parents[3]
    assert checker.check_test_assertions(repo_root) == []


def test_assertions_config_ratchet_and_invalid_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-05: カスタム設定のラチェット上限を反映し、上限超過・不正・欠落設定を拒否すること。"""
    checker = _load_checker_module()
    tests_dir = tmp_path / "pkg" / "tests"
    tests_dir.mkdir(parents=True)
    target = tests_dir / "test_legacy.py"
    target.write_text(
        "def test_a(audit_logs) -> None:\n    assert len(audit_logs) >= 1\n",
        encoding="utf-8",
    )

    cfg_dir = tmp_path / ".agents" / "project" / "config"
    cfg_dir.mkdir(parents=True)
    ok_cfg = cfg_dir / "assertions.config.json"
    ok_cfg.write_text(
        json.dumps(
            {
                "defaultTarget": "pkg/tests",
                "legacyAuditGteLimits": {"pkg/tests/test_legacy.py": 1},
                "legacyMultiAnyLimits": {},
            }
        ),
        encoding="utf-8",
    )
    assert (
        checker.main([str(tmp_path), "--config", ".agents/project/config/assertions.config.json"])
        == 0
    )

    # 違反増加は上限超過として拒否される
    target.write_text(
        "def test_a(audit_logs) -> None:\n"
        "    assert len(audit_logs) >= 1\n"
        "    assert len(audit_logs) > 0\n",
        encoding="utf-8",
    )
    assert (
        checker.main([str(tmp_path), "--config", ".agents/project/config/assertions.config.json"])
        == 1
    )
    assert "audit-count-gte" in capsys.readouterr().err

    # 欠落・不正 JSON・負の上限・パストラバーサルは非ゼロ終了
    assert checker.main([str(tmp_path), "--config", ".agents/project/config/missing.json"]) == 1
    broken_cfg = cfg_dir / "broken.json"
    broken_cfg.write_text("{ broken", encoding="utf-8")
    assert checker.main([str(tmp_path), "--config", ".agents/project/config/broken.json"]) == 1
    neg_cfg = cfg_dir / "neg.json"
    neg_cfg.write_text(
        json.dumps({"legacyAuditGteLimits": {"pkg/tests/test_legacy.py": -1}}),
        encoding="utf-8",
    )
    assert checker.main([str(tmp_path), "--config", ".agents/project/config/neg.json"]) == 1
    escape_cfg = cfg_dir / "escape.json"
    escape_cfg.write_text(json.dumps({"defaultTarget": "../outside"}), encoding="utf-8")
    assert checker.main([str(tmp_path), "--config", ".agents/project/config/escape.json"]) == 1
    assert checker.main([str(tmp_path), "--config", "../outside.json"]) == 1

    # 設定内パス（defaultTarget / ラチェットキー）のシンボリックリンク経由ルート外参照を拒否する
    repo_root = tmp_path / "repo"
    (repo_root / ".agents" / "project" / "config").mkdir(parents=True)
    (repo_root / "pkg" / "tests").mkdir(parents=True)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (outside_dir / "test_ext.py").write_text("assert len(audit_logs) >= 1\n", encoding="utf-8")
    link_path = repo_root / "ext_tests"
    try:
        link_path.symlink_to(outside_dir, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            pytest.skip("シンボリックリンクを作成できない環境")
        import _winapi

        _winapi.CreateJunction(str(outside_dir), str(link_path))

    sym_target_cfg = repo_root / ".agents" / "project" / "config" / "sym-target.json"
    sym_target_cfg.write_text(json.dumps({"defaultTarget": "ext_tests"}), encoding="utf-8")
    assert checker.main([str(repo_root), "--config", ".agents/project/config/sym-target.json"]) == 1
    assert capsys.readouterr().err != ""

    sym_key_cfg = repo_root / ".agents" / "project" / "config" / "sym-key.json"
    sym_key_cfg.write_text(
        json.dumps(
            {
                "defaultTarget": "pkg/tests",
                "legacyAuditGteLimits": {"ext_tests/test_ext.py": 1},
            }
        ),
        encoding="utf-8",
    )
    assert checker.main([str(repo_root), "--config", ".agents/project/config/sym-key.json"]) == 1
    assert capsys.readouterr().err != ""

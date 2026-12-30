"""Application import 契約検査スクリプト（check-application-import-contracts.py）のテスト。"""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from typing import Any

import grimp
import pytest


def _load_checker_module() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため。
    script_path = (
        Path(__file__).resolve().parents[3]
        / ".agents"
        / "skills"
        / "ddd-onion-bestpractices"
        / "scripts"
        / "check-application-import-contracts.py"
    )
    spec = importlib.util.spec_from_file_location("check_application_import_contracts", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_EXISTING_NINE_NAMES = (
    "Domain layer must remain pure",
    "Application layer must not depend on outer layers or frameworks",
    "Presentation layer must not depend on Domain, Infrastructure, or Composition Root",
    "Presentation layer may only import Application public contracts",
    "Application public contracts must remain self-contained",
    "Infrastructure layer must not depend on Presentation or FastAPI",
    "Domain foundation must not depend on other domain contexts",
    "Domain contexts may only import identifiers from other domain contexts",
    "Domain identifiers must only depend on domain foundation",
)

_FOUNDATION_FIXED = (
    "app.application.foundation -> app.domain.foundation",
    "app.application.foundation -> app.domain.foundation.**",
    "app.application.foundation.** -> app.domain.foundation",
    "app.application.foundation.** -> app.domain.foundation.**",
)

_REINFORCEMENT_SOURCES = (
    "app.application.*.contracts",
    "app.application.*.contracts.**",
)
_REINFORCEMENT_FIXED = tuple(
    f"{source} -> {destination}"
    for source in _REINFORCEMENT_SOURCES
    for destination in (
        "app.application.foundation.errors",
        "app.application.*.contracts",
        "app.application.*.contracts.**",
    )
)

# 正常系で使う厳密免除（store → corporate の Domain 非 ID）とその実 import 辺。
_NORMAL_STRICT_SRC = "app.application.store.commands"
_NORMAL_STRICT_DST = "app.domain.corporate.entities"
_NORMAL_STRICT_EDGE = (_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST)


def _fixed_business_ignores(context: str) -> tuple[str, ...]:
    """業務コンテキスト契約の固定ルール 18 件を順序付きで生成する。"""
    sources = (f"app.application.{context}", f"app.application.{context}.**")
    destinations = (
        f"app.domain.{context}",
        f"app.domain.{context}.**",
        "app.domain.foundation",
        "app.domain.foundation.**",
        "app.application.foundation",
        "app.application.foundation.**",
        "app.domain.*.identifiers",
        "app.application.*.contracts",
        "app.application.*.contracts.**",
    )
    return tuple(f"{source} -> {destination}" for source in sources for destination in destinations)


def _ignores_toml(entries: list[tuple[str, str]]) -> str:
    """(免除式, インラインコメント) の列から ignore_imports の TOML 行を生成する。"""
    lines = ["ignore_imports = ["]
    for expr, comment in entries:
        suffix = f" {comment}" if comment else ""
        lines.append(f'    "{expr}",{suffix}')
    lines.append("]")
    return "\n".join(lines)


def _existing_contracts_toml(omit: tuple[str, ...] = ()) -> str:
    """既存 9 契約の最小ブロックを生成する（名前の存在だけを検査対象にする）。"""
    blocks: list[str] = []
    for name in _EXISTING_NINE_NAMES:
        if name in omit:
            continue
        blocks.append(
            "[[tool.importlinter.contracts]]\n"
            f'name = "{name}"\n'
            'type = "forbidden"\n'
            'source_modules = ["app.domain"]\n'
            'forbidden_modules = ["app.application"]'
        )
    return "\n".join(blocks)


def _foundation_toml(extra_ignores: tuple[str, ...] = ()) -> str:
    """基底契約ブロックを生成する（固定許可 4 件 + 追加免除）。"""
    entries = [(expr, "") for expr in (*_FOUNDATION_FIXED, *extra_ignores)]
    return (
        "[[tool.importlinter.contracts]]\n"
        'name = "Application foundation must not depend on other contexts"\n'
        'type = "forbidden"\n'
        'source_modules = ["app.application.foundation"]\n'
        'forbidden_modules = ["app.domain.*", "app.application.*"]\n'
        f"{_ignores_toml(entries)}"
    )


def _reinforcement_toml(extra_ignores: tuple[str, ...] = ()) -> str:
    """公開契約自己完結強化契約ブロックを生成する（固定許可 6 件 + 追加免除）。"""
    entries = [(expr, "") for expr in (*_REINFORCEMENT_FIXED, *extra_ignores)]
    return (
        "[[tool.importlinter.contracts]]\n"
        'name = "Application public contracts must only depend on foundation errors '
        'and public contracts"\n'
        'type = "forbidden"\n'
        'source_modules = ["app.application.*.contracts", "app.application.*.contracts.**"]\n'
        'forbidden_modules = ["app.domain.*", "app.application.*"]\n'
        f"{_ignores_toml(entries)}"
    )


def _business_toml(
    context: str,
    strict_entries: list[tuple[str, str, str]] | None = None,
    extra_ignores: tuple[str, ...] = (),
    *,
    allow_indirect: bool = False,
    forbidden: tuple[str, ...] = ("app.domain.*", "app.application.*"),
) -> str:
    """業務コンテキスト契約ブロックを生成する。

    strict_entries は (import元, import先, インラインコメント) の列。
    """
    entries: list[tuple[str, str]] = [(expr, "") for expr in _fixed_business_ignores(context)]
    for importer, imported, comment in strict_entries or []:
        entries.append((f"{importer} -> {imported}", comment))
    entries.extend((expr, "") for expr in extra_ignores)
    forbidden_toml = ", ".join(f'"{item}"' for item in forbidden)
    lines = [
        "[[tool.importlinter.contracts]]",
        f'name = "Application {context} context may only import identifiers and public '
        'contracts from other contexts"',
        'type = "forbidden"',
        f'source_modules = ["app.application.{context}"]',
        f"forbidden_modules = [{forbidden_toml}]",
    ]
    if allow_indirect:
        lines.append("allow_indirect_imports = true")
    lines.append(_ignores_toml(entries))
    lines.append('unmatched_ignore_imports_alerting = "error"')
    return "\n".join(lines)


def _make_toml(
    *,
    business_contexts: tuple[str, ...] = ("auth", "store"),
    strict_by_context: dict[str, list[tuple[str, str, str]]] | None = None,
    extra_ignores_by_context: dict[str, tuple[str, ...]] | None = None,
    foundation_extra: tuple[str, ...] = (),
    reinforcement_extra: tuple[str, ...] = (),
    omit_existing: tuple[str, ...] = (),
    allow_indirect_context: str | None = None,
    forbidden_override: dict[str, tuple[str, ...]] | None = None,
) -> str:
    """最小構成の pyproject.toml テキストを組み立てる。"""
    strict_by_context = strict_by_context or {}
    extra_ignores_by_context = extra_ignores_by_context or {}
    forbidden_override = forbidden_override or {}
    blocks = [
        '[tool.importlinter]\nroot_package = "app"\ninclude_external_packages = true',
        _existing_contracts_toml(omit_existing),
        _foundation_toml(foundation_extra),
    ]
    for context in business_contexts:
        blocks.append(
            _business_toml(
                context,
                strict_by_context.get(context),
                extra_ignores_by_context.get(context, ()),
                allow_indirect=context == allow_indirect_context,
                forbidden=forbidden_override.get(context, ("app.domain.*", "app.application.*")),
            )
        )
    blocks.append(_reinforcement_toml(reinforcement_extra))
    return "\n\n".join(blocks) + "\n"


def _make_application_dir(
    tmp_path: Path,
    contexts: tuple[str, ...] = ("foundation", "auth", "store"),
    direct_files: tuple[str, ...] = (),
) -> Path:
    """backend/app/application 相当のディレクトリ構成を tmp_path 配下に作る。"""
    application_dir = tmp_path / "backend" / "app" / "application"
    application_dir.mkdir(parents=True)
    (application_dir / "__init__.py").write_text("", encoding="utf-8")
    for context in contexts:
        package_dir = application_dir / context
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("", encoding="utf-8")
    for filename in direct_files:
        (application_dir / filename).write_text("", encoding="utf-8")
    return application_dir


def _make_graph(edges: tuple[tuple[str, str], ...] = ()) -> grimp.ImportGraph:
    """合成 grimp グラフを作る（辺の両端モジュールも登録する）。"""
    graph = grimp.ImportGraph()
    for importer, imported in edges:
        graph.add_module(importer)
        graph.add_module(imported)
        graph.add_import(importer=importer, imported=imported)
    return graph


def _normal_toml() -> str:
    """正常系の TOML（厳密免除 1 件に追跡コメント付き）を生成する。"""
    return _make_toml(
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        }
    )


def _check(tmp_path: Path, toml_text: str, graph: grimp.ImportGraph) -> list[str]:
    """最小構成の application ディレクトリで検査を実行する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path)
    violations: list[str] = checker.check_application_import_contracts(
        toml_text, application_dir, graph
    )
    return violations


def test_valid_minimal_configuration_has_no_violations(tmp_path: Path) -> None:
    """AC-01/AC-05 正常系: 最小構成 TOML + 実辺のある厳密免除で違反 0 件になる。"""
    violations = _check(tmp_path, _normal_toml(), _make_graph((_NORMAL_STRICT_EDGE,)))
    assert violations == []


def test_detects_contract_missing_for_new_context(tmp_path: Path) -> None:
    """AC-01 反証: 新規コンテキストのディレクトリだけ追加されると契約漏れを検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "clinic"))
    violations = checker.check_application_import_contracts(
        _normal_toml(), application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )
    assert any("clinic" in violation for violation in violations)


def test_detects_leftover_contract_for_deleted_context(tmp_path: Path) -> None:
    """AC-01 反証: 削除済みコンテキストの契約が残ると残骸として検出する。"""
    toml_text = _make_toml(
        business_contexts=("auth", "store", "legacy"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("legacy" in violation for violation in violations)


def test_detects_direct_python_file_under_application(tmp_path: Path) -> None:
    """AC-01 反証: application 直下に __init__.py 以外の .py があると検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, direct_files=("stray.py",))
    violations = checker.check_application_import_contracts(
        _normal_toml(), application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )
    assert any("stray.py" in violation for violation in violations)


def test_detects_missing_existing_nine_contract(tmp_path: Path) -> None:
    """AC-01 反証: 既存 9 契約のいずれかが欠落すると検出する。"""
    toml_text = _make_toml(
        omit_existing=("Domain identifiers must only depend on domain foundation",),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any(
        "Domain identifiers must only depend on domain foundation" in violation
        for violation in violations
    )


def test_detects_allow_indirect_imports_enabled(tmp_path: Path) -> None:
    """AC-01 反証: 新規契約で allow_indirect_imports = true を有効化すると検出する。"""
    toml_text = _make_toml(
        allow_indirect_context="store",
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("allow_indirect_imports" in violation for violation in violations)


def test_detects_wildcard_exemption_in_business_contract(tmp_path: Path) -> None:
    """AC-05 反証: ワイルドカード付き免除が混入すると検出する。"""
    toml_text = _make_toml(
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
        extra_ignores_by_context={
            "store": ("app.application.store.** -> app.domain.corporate.entities",),
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("ワイルドカード" in violation for violation in violations)


@pytest.mark.parametrize(
    ("foundation_extra", "reinforcement_extra"),
    [
        (("app.application.foundation -> app.domain.store.entities",), ()),
        ((), ("app.application.*.contracts -> app.domain.store.entities",)),
    ],
)
def test_detects_exemption_in_foundation_or_reinforcement_contract(
    tmp_path: Path,
    foundation_extra: tuple[str, ...],
    reinforcement_extra: tuple[str, ...],
) -> None:
    """AC-05 反証: 基底契約・公開契約強化契約へ厳密免除を混入させると検出する。"""
    toml_text = _make_toml(
        foundation_extra=foundation_extra,
        reinforcement_extra=reinforcement_extra,
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("固定ルール外の免除" in violation for violation in violations)


@pytest.mark.parametrize(
    "comment",
    [
        "",
        "# #0 追跡する",
        "# #123abc 追跡する",
        "# #832 親 Issue を追跡する",
        "# #851 対象 Issue 自身を追跡する",
    ],
)
def test_detects_invalid_tracking_issue_comment(tmp_path: Path, comment: str) -> None:
    """AC-05 反証: 追跡番号欠落・#0・#123abc のコメントでは検出される。"""
    toml_text = _make_toml(
        strict_by_context={"store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, comment)]}
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("追跡 Issue 番号" in violation for violation in violations)


def test_detects_single_quoted_exemption_without_tracking_comment(tmp_path: Path) -> None:
    """AC-05 反証: TOML 単一引用符で書かれた追跡コメントなし免除も検出する。"""
    toml_text = _normal_toml()
    double_quoted_line = (
        f'    "{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}", # #999 是正を追跡する'
    )
    single_quoted_line = f"    '{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}',"
    assert double_quoted_line in toml_text
    mutated = toml_text.replace(double_quoted_line, single_quoted_line)
    violations = _check(tmp_path, mutated, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("追跡 Issue 番号" in violation for violation in violations)


def test_detects_indented_header_exemption_without_tracking_comment(tmp_path: Path) -> None:
    """AC-05 反証: 契約ヘッダーを字下げし追跡コメントを消した免除も検出する。

    ヘッダー前の空白は TOML として許容され、設定全体の解析結果は変わらない。
    そのためブロック抽出だけに依存すると免除が素通りする。設定全体から
    取得した厳密免除に追跡コメントを対応付けられない場合は失敗させる。
    """
    normal = _normal_toml()
    store_name = (
        'name = "Application store context may only import identifiers and public '
        'contracts from other contexts"'
    )
    header = "[[tool.importlinter.contracts]]\n"
    header_pos = normal.rindex(header, 0, normal.index(store_name))
    mutated = normal[:header_pos] + "  " + normal[header_pos:]
    with_comment = f'    "{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}", # #999 是正を追跡する'
    without_comment = f'    "{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}",'
    assert with_comment in mutated
    mutated = mutated.replace(with_comment, without_comment)
    assert tomllib.loads(mutated) == tomllib.loads(normal)

    violations = _check(tmp_path, mutated, _make_graph((_NORMAL_STRICT_EDGE,)))

    assert any("追跡 Issue 番号" in violation for violation in violations)


def _replace_store_contract_header(toml_text: str, header_line: str) -> str:
    """store 契約ブロックのヘッダー行を指定行に置換する。"""
    store_name = (
        'name = "Application store context may only import identifiers and public '
        'contracts from other contexts"'
    )
    header = "[[tool.importlinter.contracts]]\n"
    header_pos = toml_text.rindex(header, 0, toml_text.index(store_name))
    return toml_text[:header_pos] + header_line + toml_text[header_pos + len(header) :]


def test_indented_header_with_valid_tracking_comment_has_no_violations(tmp_path: Path) -> None:
    """AC-05 正常系: 字下げヘッダー＋有効な追跡コメントでは違反ゼロになる。

    ヘッダー字下げ対応を戻すとブロックを抽出できず、設定全体の厳密免除に
    追跡コメントを対応付けられなくなり違反が復活するため、このケースで固定する。
    """
    normal = _normal_toml()
    mutated = _replace_store_contract_header(normal, "  [[tool.importlinter.contracts]]\n")
    assert tomllib.loads(mutated) == tomllib.loads(normal)

    violations = _check(tmp_path, mutated, _make_graph((_NORMAL_STRICT_EDGE,)))

    assert violations == []


def test_detects_untracked_exemption_when_contract_block_cannot_be_extracted(
    tmp_path: Path,
) -> None:
    """AC-05 反証: ブロック抽出できないヘッダー形式でも未追跡免除を検出する。

    `[[ tool.importlinter.contracts ]]` のような空白を含むヘッダーは TOML として
    有効だが生テキストのブロック抽出では拾えない。設定全体からの照合を戻すと
    ブロック側の厳密免除だけを見るようになり検出できなくなるため固定する。
    """
    checker = _load_checker_module()
    normal = _normal_toml()
    mutated = _replace_store_contract_header(normal, "[[ tool.importlinter.contracts ]]\n")
    with_comment = f'    "{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}", # #999 是正を追跡する'
    without_comment = f'    "{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}",'
    assert with_comment in mutated
    mutated = mutated.replace(with_comment, without_comment)
    assert tomllib.loads(mutated) == tomllib.loads(normal)
    # 前提: 抽出側では store 契約ブロックを拾えない（再現条件の確認）。
    extracted = "\n".join(checker._extract_contract_blocks(mutated))
    assert f"{_NORMAL_STRICT_SRC} -> {_NORMAL_STRICT_DST}" not in extracted

    violations = _check(tmp_path, mutated, _make_graph((_NORMAL_STRICT_EDGE,)))

    assert any(
        "追跡 Issue 番号" in violation and _NORMAL_STRICT_SRC in violation
        for violation in violations
    )


def test_detects_ghost_business_contracts_with_non_application_source(tmp_path: Path) -> None:
    """AC-05 反証: 実在しない ghost の業務契約が起点によらず拒否される。

    独立レビュー再現の固定: 規約名（ghost）・source_modules = ["app.domain.auth"]・
    allow_indirect_imports = true の契約を 2 件加えると、間接 import 有効化、
    契約名重複、実在コンテキストに対応しない業務契約として検出される。
    """
    ghost_block = (
        "[[tool.importlinter.contracts]]\n"
        'name = "Application ghost context may only import identifiers and public '
        'contracts from other contexts"\n'
        'type = "forbidden"\n'
        'source_modules = ["app.domain.auth"]\n'
        'forbidden_modules = ["app.domain.*", "app.application.*"]\n'
        "allow_indirect_imports = true\n"
        "ignore_imports = []\n"
    )
    toml_text = f"{_normal_toml()}\n{ghost_block}\n{ghost_block}\n"

    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))

    assert any(
        "allow_indirect_imports" in violation and "ghost" in violation for violation in violations
    )
    # allow-multi-any: 契約名重複の検出を独立に確認する。
    assert any("重複" in violation and "ghost" in violation for violation in violations)
    # allow-multi-any: 実在しないコンテキストの業務契約である検出を独立に確認する。
    assert any(
        "実在しないコンテキストの業務契約が残っています" in violation and "ghost" in violation
        for violation in violations
    )


def test_detects_underscore_prefixed_application_context_without_contract(tmp_path: Path) -> None:
    """AC-01 反証: `_` 始まりの Application コンテキストも契約未定義として検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "_new_ctx"))
    violations = checker.check_application_import_contracts(
        _normal_toml(), application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )
    assert any("_new_ctx" in violation for violation in violations)


def test_detects_underscore_prefixed_domain_context_missing_from_forbidden(tmp_path: Path) -> None:
    """AC-01 反証: `_` 始まりの Domain コンテキストが明示列挙から漏れていれば検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path)
    domain_dir = application_dir.parent / "domain"
    for context in ("foundation", "auth", "_new_ctx"):
        package_dir = domain_dir / context
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("", encoding="utf-8")
    toml_text = _make_toml(
        forbidden_override={
            "store": ("app.domain.auth", "app.application.auth"),
        },
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )
    assert any("forbidden_modules" in violation for violation in violations)


def test_detects_unnecessary_exemption_to_allowed_destination(tmp_path: Path) -> None:
    """AC-05 反証: identifiers 等の許可先への厳密免除は不要免除として検出する。"""
    allowed_dst = "app.domain.corporate.identifiers"
    toml_text = _make_toml(
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, allowed_dst, "# #999 是正を追跡する")],
        }
    )
    graph = _make_graph(((_NORMAL_STRICT_SRC, allowed_dst),))
    violations = _check(tmp_path, toml_text, graph)
    assert any("不要" in violation for violation in violations)


def test_detects_stale_exemption_not_in_graph(tmp_path: Path) -> None:
    """AC-06 反証: グラフ上に存在しない厳密免除は stale exemption として検出する。"""
    violations = _check(tmp_path, _normal_toml(), _make_graph())
    assert any("stale" in violation for violation in violations)


def test_detects_duplicate_strict_exemption(tmp_path: Path) -> None:
    """AC-05 反証: 同一の厳密免除対が重複すると検出する。"""
    entry = (_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")
    toml_text = _make_toml(strict_by_context={"store": [entry, entry]})
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("重複" in violation for violation in violations)


def test_detects_invalid_forbidden_modules(tmp_path: Path) -> None:
    """AC-01 反証: forbidden_modules が規約どおりでないと検出する。"""
    toml_text = _make_toml(
        forbidden_override={"store": ("app.domain.*",)},
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = _check(tmp_path, toml_text, _make_graph((_NORMAL_STRICT_EDGE,)))
    assert any("forbidden_modules" in violation for violation in violations)


def test_main_returns_zero_for_valid_and_one_for_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLI: 正常構成では 0、追跡コメントなしの厳密免除では 1 を返す。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path)
    assert application_dir.is_dir()
    pyproject_path = tmp_path / "backend" / "pyproject.toml"
    pyproject_path.write_text(_normal_toml(), encoding="utf-8")
    graph = _make_graph((_NORMAL_STRICT_EDGE,))
    assert checker.main(["--root", str(tmp_path)], graph=graph) == 0

    invalid_toml = _make_toml(
        strict_by_context={"store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "")]}
    )
    pyproject_path.write_text(invalid_toml, encoding="utf-8")
    assert checker.main(["--root", str(tmp_path)], graph=graph) == 1
    assert capsys.readouterr().err != ""


def test_contract_name_and_structural_matching_do_not_depend_on_regex_patterns(
    tmp_path: Path,
) -> None:
    """AC-01: 契約名照合・構造許可判定が正規表現定数に依存せず実ディレクトリ名で突合される。"""
    checker = _load_checker_module()
    assert not hasattr(checker, "_BUSINESS_CONTRACT_NAME_PATTERN")
    assert not hasattr(checker, "_STRUCTURAL_PATTERN")

    # 英大文字と数字を含むコンテキスト名（[a-z0-9_]+ でも一致しない形）でも照合対象になる。
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "OAuth2"))
    toml_text = _make_toml(
        business_contexts=("auth", "store", "OAuth2"),
        allow_indirect_context="OAuth2",
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )

    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any(
        "allow_indirect_imports" in violation and "OAuth2" in violation for violation in violations
    )


def test_detects_allow_indirect_imports_enabled_for_numeric_context(tmp_path: Path) -> None:
    """AC-02/INV-T1 反証: 数字入りコンテキスト（oauth2）の allow_indirect_imports を検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "oauth2"))
    toml_text = _make_toml(
        business_contexts=("auth", "store", "oauth2"),
        allow_indirect_context="oauth2",
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )

    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any(
        "allow_indirect_imports" in violation and "oauth2" in violation for violation in violations
    )


def test_detects_duplicate_contract_name_for_numeric_context(tmp_path: Path) -> None:
    """AC-02/AC-05 反証: 数字入りコンテキスト（oauth2）の契約名重複を検出する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "oauth2"))
    base_toml = _make_toml(
        business_contexts=("auth", "store", "oauth2"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    duplicated_toml = f"{base_toml}\n{_business_toml('oauth2')}\n"

    violations = checker.check_application_import_contracts(
        duplicated_toml, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any(
        "新規契約名が重複しています" in violation and "oauth2" in violation
        for violation in violations
    )


@pytest.mark.parametrize(
    "structural_expr",
    [
        "app.application.oauth2 -> app.domain.*.identifiers",
        "app.application.oauth2.** -> app.domain.*.identifiers",
        "app.application.oauth2 -> app.application.*.contracts",
        "app.application.oauth2.** -> app.application.*.contracts",
        "app.application.oauth2 -> app.application.*.contracts.**",
        "app.application.oauth2.** -> app.application.*.contracts.**",
    ],
)
def test_allows_structural_allowance_for_numeric_context(
    tmp_path: Path, structural_expr: str
) -> None:
    """AC-03/INV-T1 正常系: 実在する数字入りコンテキストの公開境界構造許可を許可する。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "oauth2"))
    toml_text = _make_toml(
        business_contexts=("auth", "store", "oauth2"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
        extra_ignores_by_context={"store": (structural_expr,)},
    )

    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert violations == []


def test_rejects_structural_allowance_for_nonexistent_context(tmp_path: Path) -> None:
    """AC-03/INV-T1 反証: 実ディレクトリに存在しないコンテキスト名の構造許可は許可しない。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store"))
    toml_text = _make_toml(
        business_contexts=("auth", "store"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
        extra_ignores_by_context={
            "store": ("app.application.ghost.** -> app.domain.*.identifiers",),
        },
    )

    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any("ghost" in violation for violation in violations)


@pytest.mark.parametrize(
    "invalid_expr",
    [
        "app.application.oauth2.** -> app.domain.*.entities",
        "app.application.oauth2 -> app.application.*.ports",
        "app.application.oauth2 -> app.domain.store.entities",
    ],
)
def test_rejects_non_public_boundary_expression_for_numeric_context(
    tmp_path: Path, invalid_expr: str
) -> None:
    """AC-03 反証: 数字入りコンテキストでも公開境界外の表現は構造許可しない。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "oauth2"))
    toml_text = _make_toml(
        business_contexts=("auth", "store", "oauth2"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
        extra_ignores_by_context={"store": (invalid_expr,)},
    )

    violations = checker.check_application_import_contracts(
        toml_text, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any(invalid_expr in violation for violation in violations)


def test_underscore_prefixed_context_with_digits_is_matched_for_contract_checks(
    tmp_path: Path,
) -> None:
    """AC-04: `_` 始まりかつ数字入りのコンテキストでも実在すれば契約名照合の対象になる。"""
    checker = _load_checker_module()
    application_dir = _make_application_dir(tmp_path, ("foundation", "auth", "store", "_v2_ctx"))
    valid_toml = _make_toml(
        business_contexts=("auth", "store", "_v2_ctx"),
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    assert (
        checker.check_application_import_contracts(
            valid_toml, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
        )
        == []
    )

    indirect_toml = _make_toml(
        business_contexts=("auth", "store", "_v2_ctx"),
        allow_indirect_context="_v2_ctx",
        strict_by_context={
            "store": [(_NORMAL_STRICT_SRC, _NORMAL_STRICT_DST, "# #999 是正を追跡する")],
        },
    )
    violations = checker.check_application_import_contracts(
        indirect_toml, application_dir, _make_graph((_NORMAL_STRICT_EDGE,))
    )

    assert any(
        "allow_indirect_imports" in violation and "_v2_ctx" in violation for violation in violations
    )

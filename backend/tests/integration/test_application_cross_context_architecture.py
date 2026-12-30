"""Application 層コンテキスト間境界の import-linter 契約および設計ルール検証テスト。"""

import copy
import importlib.util
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_BACKEND_ARCH_DOC_PATH = (
    _REPO_ROOT
    / ".agents"
    / "skills"
    / "ddd-onion-bestpractices"
    / "references"
    / "backend-architecture.md"
)

_EXISTING_NINE_CONTRACT_NAMES = (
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

_CURRENT_BUSINESS_CONTEXTS = (
    "auth",
    "corporate",
    "facility_compliance",
    "medication_history",
    "staff",
    "store",
    "tenant_access",
)
_CURRENT_ALL_CONTEXTS = (*_CURRENT_BUSINESS_CONTEXTS, "foundation")

# 現行 main（Issue #851 着手時点）でのユニーク違反モジュール対の上限（ラチェット）。
# Domain 非ID 48 件 + Application 非契約 27 件 = 75 ユニーク対（AST 上は 76 import 文）。
_MAX_EXEMPTED_VIOLATION_PAIRS = 75

_ALLOWED_STRUCTURAL_IGNORES = frozenset(
    {
        "app.** -> app.domain.*.identifiers",
        "app.** -> app.application.*.contracts",
        "app.** -> app.application.*.contracts.**",
    }
)
_ALLOWED_FOUNDATION_IGNORES = frozenset(
    {
        "app.application.foundation -> app.domain.foundation",
        "app.application.foundation -> app.domain.foundation.**",
        "app.application.foundation.** -> app.domain.foundation",
        "app.application.foundation.** -> app.domain.foundation.**",
    }
)
_NON_TRACKING_ISSUE_NUMBERS = frozenset({832, 851})


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter が受け取る文字列表現へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_importlinter_config() -> tuple[dict[str, object], list[dict[str, object]]]:
    """backend/pyproject.toml から [tool.importlinter] のセッション設定と契約一覧を読み込む。"""
    raw_document: object = tomllib.loads(_PYPROJECT_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw_document, dict), "pyproject.toml のルートが辞書ではありません。"

    tool_section: object = raw_document.get("tool")
    assert isinstance(tool_section, dict), "pyproject.toml に [tool] セクションがありません。"

    importlinter_section: object = tool_section.get("importlinter")
    assert isinstance(importlinter_section, dict), (
        "pyproject.toml に [tool.importlinter] セクションがありません。"
    )

    raw_contracts: object = importlinter_section.get("contracts")
    assert isinstance(raw_contracts, list), (
        "pyproject.toml に [[tool.importlinter.contracts]] がありません。"
    )

    contracts: list[dict[str, object]] = []
    for item in raw_contracts:
        assert isinstance(item, dict), "import-linter 契約定義が辞書形式ではありません。"
        contracts.append({str(key): value for key, value in item.items()})

    session_options: dict[str, object] = {
        str(key): _normalize_option_value(value)
        for key, value in importlinter_section.items()
        if key != "contracts"
    }
    if "root_packages" not in session_options:
        root_package = session_options.pop("root_package", None)
        assert isinstance(root_package, str), (
            "[tool.importlinter] に root_package が文字列で定義されていません。"
        )
        session_options["root_packages"] = [root_package]

    return session_options, contracts


def _load_application_import_checker() -> Any:  # noqa: ANN401 - 動的ロードするスクリプトに静的型がないため。
    """check-application-import-contracts.py を動的ロードする。"""
    script_path = (
        _REPO_ROOT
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


def _find_application_context_contract(
    contracts: list[dict[str, object]],
    context: str,
) -> dict[str, object]:
    """source_modules == ['app.application.<context>'] の forbidden 契約を 1 件特定する。"""
    target_source = [f"app.application.{context}"]
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden" and contract.get("source_modules") == target_source
    ]
    assert len(matched) == 1, (
        f"source_modules={target_source!r} を持つ Application コンテキスト間契約が "
        f"1 件定義されている必要があります（実測: {len(matched)} 件）。"
    )
    return matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    """TOML 契約定義から ForbiddenContract 実体を生成する。"""
    contract_name = contract_config.get("name")
    assert isinstance(contract_name, str), "契約名 name が文字列ではありません。"
    assert contract_config.get("type") == "forbidden", (
        f"契約 {contract_name!r} の type が 'forbidden' ではありません: "
        f"{contract_config.get('type')!r}"
    )

    contract_options: dict[str, object] = {
        key: _normalize_option_value(value)
        for key, value in contract_config.items()
        if key not in {"name", "type", "id"}
    }
    return ForbiddenContract(
        name=contract_name,
        session_options=dict(session_options),
        contract_options=contract_options,
    )


def _extract_invalid_edges(result: ContractCheck) -> set[tuple[str, str]]:
    """ContractCheck.metadata['invalid_chains'] から違反エッジ (importer, imported) を抽出する。"""
    raw_invalid_chains: object = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_invalid_chains, list), (
        "ContractCheck.metadata['invalid_chains'] がリストではありません。"
    )

    edges: set[tuple[str, str]] = set()
    for chain_group in raw_invalid_chains:
        if not isinstance(chain_group, dict):
            continue
        chains: object = chain_group.get("chains", [])
        if not isinstance(chains, list):
            continue
        for chain in chains:
            if not isinstance(chain, list):
                continue
            for link in chain:
                if not isinstance(link, dict):
                    continue
                importer: object = link.get("importer")
                imported: object = link.get("imported")
                if isinstance(importer, str) and isinstance(imported, str):
                    edges.add((importer, imported))
    return edges


def _assert_indirect_imports_not_allowed(contract_config: dict[str, object]) -> None:
    """契約設定で allow_indirect_imports が有効化されていないことを検証する。"""
    value = contract_config.get("allow_indirect_imports")
    assert value is not True, "allow_indirect_imports を有効化してはいけません。"
    assert not (isinstance(value, str) and value.lower() == "true"), (
        "allow_indirect_imports を有効化してはいけません。"
    )


def _discover_layer_contexts(layer_name: str) -> set[str]:
    """backend/app/<layer_name>/ 配下の実在コンテキストディレクトリ名を列挙する。"""
    layer_dir = _BACKEND_ROOT / "app" / layer_name
    contexts: set[str] = set()
    for entry in layer_dir.iterdir():
        if not entry.is_dir() or entry.name == "__pycache__":
            continue
        if any(entry.rglob("*.py")):
            contexts.add(entry.name)
    return contexts


def _find_missing_context_coverage(
    contracts: list[dict[str, object]],
    application_contexts: set[str],
    domain_contexts: set[str],
) -> list[str]:
    """実在コンテキスト一覧と import-linter 契約を突合し、未網羅の欠落項目を返す。"""
    issues: list[str] = []
    contracts_by_source: dict[str, dict[str, object]] = {}
    for contract in contracts:
        if contract.get("type") != "forbidden":
            continue
        source_modules = contract.get("source_modules")
        if isinstance(source_modules, list) and len(source_modules) == 1:
            source = str(source_modules[0])
            if source.startswith("app.application.") and source.count(".") == 2:
                contracts_by_source[source] = contract

    non_foundation_domain = domain_contexts - {"foundation"}
    non_foundation_app = application_contexts - {"foundation"}

    for ctx in sorted(application_contexts):
        source = f"app.application.{ctx}"
        matched_contract = contracts_by_source.get(source)
        if matched_contract is None:
            issues.append(f"契約未定義: {source}")
            continue
        raw_forbidden = matched_contract.get("forbidden_modules")
        if not isinstance(raw_forbidden, list):
            issues.append(f"forbidden_modules 未定義: {source}")
            continue
        forbidden = {str(item) for item in raw_forbidden}

        expected_domain_targets = (
            non_foundation_domain if ctx == "foundation" else non_foundation_domain - {ctx}
        )
        expected_app_targets = (
            non_foundation_app if ctx == "foundation" else non_foundation_app - {ctx}
        )

        if "app.domain.*" not in forbidden:
            for other in sorted(expected_domain_targets):
                if f"app.domain.{other}" not in forbidden:
                    issues.append(f"forbidden_modules 漏れ: {source} -> app.domain.{other}")
        if "app.application.*" not in forbidden:
            for other in sorted(expected_app_targets):
                if f"app.application.{other}" not in forbidden:
                    issues.append(f"forbidden_modules 漏れ: {source} -> app.application.{other}")

    return issues


def _collect_actual_cross_context_violations(
    graph: grimp.ImportGraph,
) -> set[tuple[str, str]]:
    """実グラフから Application 層業務コンテキストの非ID・非契約クロス import を抽出する。"""
    violations: set[tuple[str, str]] = set()
    for importer in sorted(m for m in graph.modules if m.startswith("app.application.")):
        src_parts = importer.split(".")
        if len(src_parts) < 3 or src_parts[2] == "foundation":
            continue
        src_ctx = src_parts[2]
        for imported in sorted(graph.find_modules_directly_imported_by(importer)):
            if not (imported.startswith("app.domain.") or imported.startswith("app.application.")):
                continue
            dst_parts = imported.split(".")
            if len(dst_parts) < 3:
                continue
            dst_layer, dst_ctx = dst_parts[1], dst_parts[2]
            if dst_ctx in {src_ctx, "foundation"}:
                continue
            if dst_layer == "domain" and len(dst_parts) == 4 and dst_parts[3] == "identifiers":
                continue
            if dst_layer == "application" and len(dst_parts) >= 4 and dst_parts[3] == "contracts":
                continue
            violations.add((importer, imported))
    return violations


def _is_structural_allowance(expr: str) -> bool:
    """identifiers / contracts 公開境界の構造許可表現か判定する。"""
    if expr in _ALLOWED_STRUCTURAL_IGNORES:
        return True
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.[a-z_]+)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_contract_raw_blocks(pyproject_text: str) -> list[str]:
    """pyproject.toml から各 [[tool.importlinter.contracts]] 生テキストブロックを抽出する。

    TOML ではテーブルヘッダー前の空白が許容されるため、行頭の空白を許して抽出する
    （検査スクリプト側の抽出と対応させる）。
    """
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    blocks: list[str] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(pyproject_text)
        # 次の別トップレベルセクション（[tool.xxx] 等）が始まる場合はそこで打ち切る。
        chunk = pyproject_text[start:end]
        first_line_end = chunk.find("\n") + 1
        next_section = re.search(
            r"(?m)^[ \t]*\[(?![ \t]*\[tool\.importlinter\.contracts\]\])",
            chunk[first_line_end:],
        )
        if next_section is not None:
            chunk = chunk[: first_line_end + next_section.start()]
        blocks.append(chunk)
    return blocks


def _extract_section_three(doc_text: str) -> str:
    """backend-architecture.md の §3（## 3. 〜 ## 4. 直前）を切り出す。"""
    match = re.search(r"(?ms)^## 3\..*?(?=^## 4\.|\Z)", doc_text)
    assert match is not None, "backend-architecture.md に '## 3.' セクションが見つかりません。"
    return match.group(0)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_importlinter_defines_application_cross_context_contracts_for_all_contexts() -> None:
    """AC-01: 既存 9 契約を維持しつつ全 Application コンテキスト（8 契約）が定義されている。"""
    _, contracts = _load_importlinter_config()
    defined_names = {str(contract.get("name", "")) for contract in contracts}

    for existing_name in _EXISTING_NINE_CONTRACT_NAMES:
        assert existing_name in defined_names, f"既存契約 {existing_name!r} が失われています。"

    seen_names: set[str] = set()
    for ctx in _CURRENT_ALL_CONTEXTS:
        contract_config = _find_application_context_contract(contracts, ctx)
        _assert_indirect_imports_not_allowed(contract_config)
        contract_name = str(contract_config.get("name", ""))
        assert contract_name not in seen_names, f"契約名が重複しています: {contract_name!r}"
        seen_names.add(contract_name)


def test_application_cross_context_contracts_reconcile_with_discovered_contexts() -> None:
    """AC-01: 実在コンテキストとの突合に漏れがなく、仮想新コンテキスト追加時は漏れを検出する。"""
    _, contracts = _load_importlinter_config()
    app_contexts = _discover_layer_contexts("application")
    domain_contexts = _discover_layer_contexts("domain")

    actual_gaps = _find_missing_context_coverage(contracts, app_contexts, domain_contexts)
    assert actual_gaps == [], f"Application 契約にコンテキスト網羅漏れがあります: {actual_gaps}"

    virtual_gaps = _find_missing_context_coverage(
        contracts,
        app_contexts | {"new_virtual_ctx"},
        domain_contexts | {"new_virtual_ctx"},
    )
    assert any("new_virtual_ctx" in gap for gap in virtual_gaps), (
        "新規コンテキスト追加時の契約漏れ検出が機能していません。"
    )


@pytest.mark.parametrize(
    "forbidden_target",
    [
        "app.domain.corporate.entities",
        "app.domain.corporate.value_objects",
        "app.domain.auth.primitives",
        "app.domain.corporate.repositories",
        "app.domain.corporate.services",
        "app.domain.corporate.exceptions",
        "app.domain.corporate.primitives",
        "app.domain.corporate",
    ],
)
def test_application_context_contract_rejects_cross_context_domain_non_identifier_imports(
    app_import_graph: grimp.ImportGraph,
    forbidden_target: str,
) -> None:
    """AC-02: 他コンテキスト Domain の identifiers 以外への直接 import は失敗し違反経路が返る。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "store"),
    )
    graph = copy.deepcopy(app_import_graph)
    importer = "app.application.store.commands"
    graph.add_import(importer=importer, imported=forbidden_target)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {forbidden_target} が違反として検出されません。"
    assert (importer, forbidden_target) in _extract_invalid_edges(result)


def test_application_context_contract_rejects_indirect_domain_import_via_app_domain(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02: app.domain を経由する間接 import も Application コンテキスト契約で拒否される。"""
    session_options, contracts = _load_importlinter_config()
    contract_config = _find_application_context_contract(contracts, "store")
    _assert_indirect_imports_not_allowed(contract_config)
    contract = _build_forbidden_contract(session_options, contract_config)
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer="app.application.store.commands", imported="app.domain")
    graph.add_import(importer="app.domain", imported="app.domain.corporate.value_objects")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "app.domain 経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.application.store.commands", "app.domain") in invalid_edges
    assert ("app.domain", "app.domain.corporate.value_objects") in invalid_edges


@pytest.mark.parametrize(
    "forbidden_target",
    [
        "app.application.corporate.ports",
        "app.application.tenant_access.service",
        "app.application.corporate.mappers",
        "app.application.corporate.commands",
        "app.application.corporate.queries",
        "app.application.corporate",
    ],
)
def test_application_context_contract_rejects_cross_context_application_non_contract_imports(
    app_import_graph: grimp.ImportGraph,
    forbidden_target: str,
) -> None:
    """AC-03: 他コンテキスト Application の contracts 以外（私的関数含む）の import は失敗する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "store"),
    )
    graph = copy.deepcopy(app_import_graph)
    importer = "app.application.store.commands"
    graph.add_import(importer=importer, imported=forbidden_target)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {forbidden_target} が違反として検出されません。"
    assert (importer, forbidden_target) in _extract_invalid_edges(result)


def test_application_context_contract_rejects_indirect_application_import_via_app_application(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-03: app.application 経由の間接 import も Application コンテキスト契約で拒否される。"""
    session_options, contracts = _load_importlinter_config()
    contract_config = _find_application_context_contract(contracts, "store")
    _assert_indirect_imports_not_allowed(contract_config)
    contract = _build_forbidden_contract(session_options, contract_config)
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer="app.application.store.commands", imported="app.application")
    graph.add_import(importer="app.application", imported="app.application.corporate.ports")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "app.application 経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.application.store.commands", "app.application") in invalid_edges
    assert ("app.application", "app.application.corporate.ports") in invalid_edges


def test_application_context_contract_allows_identifiers_contracts_foundation_and_self_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-04: identifiers / contracts / foundation（domain・app）/ 自コンテキスト内は通過する。"""
    session_options, contracts = _load_importlinter_config()
    store_contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "store"),
    )
    auth_contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "auth"),
    )

    store_graph = copy.deepcopy(app_import_graph)
    for importer, imported in (
        ("app.application.store.commands", "app.domain.auth.identifiers"),
        ("app.application.store.commands", "app.application.corporate.contracts"),
        ("app.application.store", "app.domain.auth.identifiers"),
        ("app.application.store", "app.application.corporate.contracts"),
        ("app.application.store.commands", "app.application.corporate.contracts.submodule"),
        ("app.application.store", "app.application.corporate.contracts.submodule"),
        ("app.application.store.commands", "app.domain.foundation"),
        ("app.application.store.commands", "app.domain.foundation.value_objects"),
        ("app.application.store.commands", "app.application.foundation"),
        ("app.application.store.commands", "app.application.foundation.errors"),
        ("app.application.store.commands", "app.domain.store.entities"),
        ("app.application.store.commands", "app.application.store.mappers"),
    ):
        store_graph.add_import(importer=importer, imported=imported)

    auth_graph = copy.deepcopy(app_import_graph)
    auth_graph.add_import(
        importer="app.application.auth.commands",
        imported="app.domain.store.identifiers",
    )

    store_result = store_contract.check(store_graph, verbose=False)
    auth_result = auth_contract.check(auth_graph, verbose=False)

    assert store_result.kept is True, f"許可経路が拒否されました（store）: {store_result.metadata}"
    assert auth_result.kept is True, f"許可経路が拒否されました（auth）: {auth_result.metadata}"


def test_application_context_contract_passes_when_structural_allowance_has_no_matches(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01/AC-06: 構造許可の一致がゼロでも MissingImport にならず通過する。"""
    session_options, contracts = _load_importlinter_config()
    auth_contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "auth"),
    )
    graph = copy.deepcopy(app_import_graph)
    for importer in sorted(m for m in graph.modules if m.startswith("app.application.auth")):
        for imported in sorted(graph.find_modules_directly_imported_by(importer)):
            dst_parts = imported.split(".")
            if (
                len(dst_parts) >= 4
                and dst_parts[1] == "application"
                and dst_parts[3] == "contracts"
            ):
                graph.remove_import(importer=importer, imported=imported)

    result = auth_contract.check(graph, verbose=False)

    assert result.kept is True, f"構造許可の一致ゼロで拒否されました: {result.metadata}"


def test_application_foundation_contract_allows_foundation_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-04: application.foundation は domain.foundation と自配下のみ参照でき他免除を持たない。"""
    session_options, contracts = _load_importlinter_config()
    foundation_config = _find_application_context_contract(contracts, "foundation")

    raw_ignores = foundation_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignore_set = {str(item) for item in raw_ignores}
    assert ignore_set.issubset(_ALLOWED_FOUNDATION_IGNORES), (
        f"foundation 契約に foundation 以外の免除が含まれています: "
        f"{sorted(ignore_set - _ALLOWED_FOUNDATION_IGNORES)}"
    )

    contract = _build_forbidden_contract(session_options, foundation_config)
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer="app.application.foundation.audit", imported="app.domain.foundation")
    graph.add_import(
        importer="app.application.foundation.audit",
        imported="app.domain.foundation.value_objects",
    )
    graph.add_import(
        importer="app.application.foundation.audit",
        imported="app.application.foundation.ports",
    )

    result = contract.check(graph, verbose=False)

    assert result.kept is True, f"foundation 内参照が誤って拒否されました: {result.metadata}"


@pytest.mark.parametrize(
    ("importer", "imported", "virtual_modules"),
    [
        ("app.application.foundation.errors", "app.domain.store.identifiers", ()),
        ("app.application.foundation.errors", "app.domain.corporate.value_objects", ()),
        ("app.application.foundation.errors", "app.application.store.contracts", ()),
        ("app.application.foundation.errors", "app.application.tenant_access.service", ()),
        (
            "app.application.foundation.errors",
            "app.domain.new_ctx.identifiers",
            ("app.domain.new_ctx", "app.domain.new_ctx.identifiers"),
        ),
        (
            "app.application.foundation.errors",
            "app.application.new_ctx.contracts",
            ("app.application.new_ctx", "app.application.new_ctx.contracts"),
        ),
    ],
)
def test_application_foundation_contract_rejects_other_contexts(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
    virtual_modules: tuple[str, ...],
) -> None:
    """AC-04: application.foundation から他コンテキスト（仮想新コンテキスト含む）は失敗する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "foundation"),
    )
    graph = copy.deepcopy(app_import_graph)
    for module_name in virtual_modules:
        graph.add_module(module_name)
    graph.add_import(importer=importer, imported=imported)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {imported} が違反として検出されません。"
    assert (importer, imported) in _extract_invalid_edges(result)


def test_application_foundation_contract_rejects_indirect_import_via_app_application(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-04: application.foundation から app.application 経由の間接 import も拒否される。"""
    session_options, contracts = _load_importlinter_config()
    foundation_config = _find_application_context_contract(contracts, "foundation")
    _assert_indirect_imports_not_allowed(foundation_config)
    contract = _build_forbidden_contract(session_options, foundation_config)
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer="app.application.foundation.errors", imported="app.application")
    graph.add_import(importer="app.application", imported="app.application.store.commands")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "foundation からの間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.application.foundation.errors", "app.application") in invalid_edges
    assert ("app.application", "app.application.store.commands") in invalid_edges


def test_actual_app_graph_passes_all_application_cross_context_contracts(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-05: 現行の実装グラフが全 Application コンテキスト間契約（8 契約）を通過する。"""
    session_options, contracts = _load_importlinter_config()
    for ctx in _CURRENT_ALL_CONTEXTS:
        contract = _build_forbidden_contract(
            session_options,
            _find_application_context_contract(contracts, ctx),
        )
        result = contract.check(copy.deepcopy(app_import_graph), verbose=False)
        assert result.kept is True, (
            f"app.application.{ctx} 契約が現行グラフで違反しました: {result.metadata}"
        )


def test_application_exemptions_are_exact_module_pairs_matching_current_violations(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-05 / INV-C1: 免除はワイルドカードなしの正確な対のみで現行違反集合と一致する。"""
    _, contracts = _load_importlinter_config()
    configured_exemptions: set[tuple[str, str]] = set()
    duplicates: list[str] = []

    for ctx in _CURRENT_BUSINESS_CONTEXTS:
        contract_config = _find_application_context_contract(contracts, ctx)
        raw_ignores = contract_config.get("ignore_imports") or []
        assert isinstance(raw_ignores, list)
        ctx_prefix = f"app.application.{ctx}"

        for raw_entry in raw_ignores:
            expr = str(raw_entry)
            if _is_structural_allowance(expr):
                continue
            assert "*" not in expr, (
                f"app.application.{ctx} の個別免除にワイルドカードは使用できません: {expr!r}"
            )
            parts = [part.strip() for part in expr.split("->")]
            assert len(parts) == 2 and parts[0] and parts[1], (
                f"個別免除の形式が不正です（'importer -> imported' 必須）: {expr!r}"
            )
            importer, imported = parts[0], parts[1]
            assert importer == ctx_prefix or importer.startswith(f"{ctx_prefix}."), (
                f"app.application.{ctx} 契約に他コンテキスト起点の免除が混在しています: {expr!r}"
            )
            pair = (importer, imported)
            if pair in configured_exemptions:
                duplicates.append(expr)
            configured_exemptions.add(pair)

    assert duplicates == [], f"重複した個別免除があります: {duplicates}"
    assert len(configured_exemptions) <= _MAX_EXEMPTED_VIOLATION_PAIRS, (
        f"個別免除件数が現行上限 {_MAX_EXEMPTED_VIOLATION_PAIRS} 件を超えています: "
        f"{len(configured_exemptions)} 件"
    )

    actual_violations = _collect_actual_cross_context_violations(app_import_graph)
    assert configured_exemptions == actual_violations, (
        f"個別免除と現行違反エッジが一致しません。"
        f"免除漏れ={sorted(actual_violations - configured_exemptions)}, "
        f"過剰免除={sorted(configured_exemptions - actual_violations)}"
    )


def test_application_exemption_groups_have_tracking_issue_comments_in_pyproject() -> None:
    """AC-05: pyproject.toml 上の全個別免除グループに後続追跡 Issue 番号付きコメントがある。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    for ctx in _CURRENT_BUSINESS_CONTEXTS:
        _find_application_context_contract(contracts, ctx)

    blocks = _extract_contract_raw_blocks(pyproject_text)
    business_sources = {f"app.application.{ctx}" for ctx in _CURRENT_BUSINESS_CONTEXTS}
    checked_contracts: set[str] = set()
    missing_tracking_comments: list[str] = []

    for block in blocks:
        parsed = tomllib.loads(block)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if not contract_list:
            continue
        contract = contract_list[0]
        source_modules = contract.get("source_modules")
        if not (isinstance(source_modules, list) and len(source_modules) == 1):
            continue
        source = str(source_modules[0])
        if source not in business_sources:
            continue
        checked_contracts.add(source)

        in_ignores = False
        active_group_issues: set[int] = set()
        for line in block.splitlines():
            stripped = line.strip()
            if not in_ignores:
                if re.match(r"^ignore_imports\s*=\s*\[", stripped):
                    in_ignores = True
                continue
            if stripped.startswith("]"):
                break
            if not stripped:
                active_group_issues = set()
                continue
            if stripped.startswith("#"):
                found = {
                    int(num)
                    for num in re.findall(r"#(\d+)", stripped)
                    if int(num) not in _NON_TRACKING_ISSUE_NUMBERS
                }
                if found:
                    active_group_issues |= found
                continue

            entry_match = re.match(r"""^(?:"([^"]+)"|'([^']+)')\s*,?(?:\s*#(.*))?$""", stripped)
            if entry_match is None:
                continue
            expr = entry_match.group(1) or entry_match.group(2) or ""
            if _is_structural_allowance(expr):
                continue
            inline_comment = entry_match.group(3) or ""
            inline_issues = {
                int(num)
                for num in re.findall(r"#(\d+)", inline_comment)
                if int(num) not in _NON_TRACKING_ISSUE_NUMBERS
            }
            if not (active_group_issues or inline_issues):
                missing_tracking_comments.append(f"{source}: {expr}")

    assert checked_contracts == business_sources, (
        f"pyproject.toml から業務コンテキスト契約ブロックをすべて検出できませんでした: "
        f"不足={sorted(business_sources - checked_contracts)}"
    )
    assert missing_tracking_comments == [], (
        f"後続追跡 Issue 番号コメント（#832/#851 以外）のない免除があります: "
        f"{missing_tracking_comments}"
    )


@pytest.mark.parametrize("indent", [" ", "  "])
def test_extract_contract_raw_blocks_follows_indented_store_header(indent: str) -> None:
    """AC-05 反証: 字下げした store 契約ヘッダーでもブロック抽出が追随する。

    検査スクリプト側の字下げ対応と対で、統合テスト側のブロック抽出が
    字下げヘッダーを見失わないことを固定する。
    """
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    store_name = (
        'name = "Application store context may only import identifiers and public '
        'contracts from other contexts"'
    )
    header = "[[tool.importlinter.contracts]]\n"
    header_pos = pyproject_text.rindex(header, 0, pyproject_text.index(store_name))
    mutated = pyproject_text[:header_pos] + indent + pyproject_text[header_pos:]
    assert tomllib.loads(mutated) == tomllib.loads(pyproject_text)

    blocks = _extract_contract_raw_blocks(mutated)

    store_blocks: list[str] = []
    for block in blocks:
        parsed = tomllib.loads(block)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if contract_list and contract_list[0].get("source_modules") == ["app.application.store"]:
            store_blocks.append(block)
    assert len(store_blocks) == 1


def _inject_strict_exemption(
    pyproject_text: str, context: str, importer: str, imported: str
) -> str:
    """指定コンテキストの契約 ignore_imports に厳密免除を 1 件注入して返す。

    注入先の特定は契約名アンカーのみに依存し、現行の個別免除の有無には
    依存しない（陳腐化した免除をテスト内で組み立てるため）。
    """
    lines = pyproject_text.splitlines(keepends=True)
    contract_name = (
        f'name = "Application {context} context may only import identifiers and public '
        'contracts from other contexts"'
    )
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == contract_name),
        None,
    )
    assert name_index is not None, f"契約名 {contract_name!r} を持つブロックが見つかりません。"
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None, (
        f"app.application.{context} の ignore_imports が見つかりません。"
    )
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None, (
        f"app.application.{context} の ignore_imports 終了行がありません。"
    )
    # #999 は検証用の追跡番号（#832/#851 は追跡として認められないため使わない）。
    lines.insert(closing_index, f'    "{importer} -> {imported}", # #999 陳腐化検証用\n')
    return "".join(lines)


@pytest.mark.parametrize(
    ("ctx", "stale_importer", "stale_imported"),
    [
        ("auth", "app.application.auth.commands", "app.domain.corporate.entities"),
        (
            "medication_history",
            "app.application.medication_history.service",
            "app.application.corporate.service",
        ),
    ],
)
def test_stale_exemption_is_detected_by_checker_script(
    app_import_graph: grimp.ImportGraph,
    ctx: str,
    stale_importer: str,
    stale_imported: str,
) -> None:
    """AC-06: 陳腐化した厳密免除は検査スクリプトが stale exemption として検出する。

    構造許可は一致ゼロでも import-linter を通過するため、陳腐化検出は
    import-linter の MissingImport ではなく検査スクリプトが担う。

    陳腐化した免除は現行の免除対象辺に依存せずテスト内で組み立てる。
    現行辺の存在を前提にすると、import と免除を正しく同時に削除した際に
    前提崩れで失敗し、陳腐化検出自体を検証できなくなるためである。
    """
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    application_dir = _BACKEND_ROOT / "app" / "application"
    graph = copy.deepcopy(app_import_graph)
    # 注入する免除に対応する辺をグラフ上に存在しない状態にする（存在が前提ではない）。
    try:
        edge_exists = graph.direct_import_exists(importer=stale_importer, imported=stale_imported)
    except Exception:
        edge_exists = False
    if edge_exists:
        graph.remove_import(importer=stale_importer, imported=stale_imported)
    try:
        remaining = graph.direct_import_exists(importer=stale_importer, imported=stale_imported)
    except Exception:
        remaining = False
    assert not remaining, (
        f"注入する陳腐化免除の辺がグラフ上に残っています: {stale_importer} -> {stale_imported}"
    )
    mutated_text = _inject_strict_exemption(pyproject_text, ctx, stale_importer, stale_imported)

    violations = checker.check_application_import_contracts(mutated_text, application_dir, graph)

    assert any(
        "stale" in violation and stale_importer in violation and stale_imported in violation
        for violation in violations
    ), f"陳腐化した免除が検出されませんでした: {violations}"


@pytest.mark.parametrize(
    ("importer", "imported"),
    [
        ("app.application.store.commands", "app.domain.corporate.value_objects"),
        ("app.application.store.commands", "app.application.tenant_access.service"),
    ],
)
def test_falsification_existing_nine_contracts_miss_application_cross_context_violations(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-07 / INV-T1: 違反 import は既存 9 契約だけでは通過し、新規契約を含めると失敗する。"""
    session_options, contracts = _load_importlinter_config()
    existing_configs = [
        contract
        for contract in contracts
        if str(contract.get("name", "")) in _EXISTING_NINE_CONTRACT_NAMES
    ]
    assert len(existing_configs) == len(_EXISTING_NINE_CONTRACT_NAMES)

    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=importer, imported=imported)

    for existing_config in existing_configs:
        existing_contract = _build_forbidden_contract(session_options, existing_config)
        existing_result = existing_contract.check(copy.deepcopy(mutated_graph), verbose=False)
        assert existing_result.kept is True, (
            f"反証前提崩れ: 既存契約 {existing_config.get('name')!r} が "
            f"{importer} -> {imported} を既に拒否しました。"
        )

    store_contract = _build_forbidden_contract(
        session_options,
        _find_application_context_contract(contracts, "store"),
    )
    new_result = store_contract.check(copy.deepcopy(mutated_graph), verbose=False)
    assert new_result.kept is False, (
        f"新規 Application 契約が {importer} -> {imported} を拒否しません。"
    )
    assert (importer, imported) in _extract_invalid_edges(new_result)


def test_backend_architecture_doc_documents_application_cross_context_rules() -> None:
    """AC-08: backend-architecture.md §3 に決定事項 1〜7 のルールが明文化されている。"""
    section_three = _extract_section_three(_BACKEND_ARCH_DOC_PATH.read_text(encoding="utf-8"))

    # 決定事項 1・2: identifiers.py と contracts.py（将来パッケージ化時の配下）のみ許可
    assert "identifiers.py" in section_three
    assert "contracts.py" in section_three
    # 決定事項 3: 他コンテキスト Application 内部モジュール・私的関数（_）禁止
    assert "私的" in section_three
    # 決定事項 4: domain/foundation と application/foundation の共有・逆依存禁止
    assert "domain/foundation" in section_three
    assert "application/foundation" in section_three
    # 決定事項 5・6: import-linter 強制・正確な対免除・ワイルドカード禁止・追跡 Issue・stale 検出
    assert "import-linter" in section_three
    assert "ignore_imports" in section_three
    assert "ワイルドカード" in section_three
    assert "stale" in section_three.lower() or "unmatched_ignore_imports_alerting" in section_three
    assert "追跡" in section_three and "Issue" in section_three

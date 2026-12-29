"""オニオンアーキテクチャ層境界および Domain コンテキスト間境界の統合チェック。"""

import ast
import copy
import tomllib
from enum import StrEnum
from pathlib import Path

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

import app.domain.facility_compliance.value_objects as facility_compliance_vo
from app.domain.corporate.value_objects import CorporateRelationType

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"

_FOUNDATION_CONTRACT_NAME = "Domain foundation must not depend on other domain contexts"
_DOMAIN_CONTEXTS_CONTRACT_NAME = (
    "Domain contexts may only import identifiers from other domain contexts"
)
_IDENTIFIERS_CONTRACT_NAME = "Domain identifiers must only depend on domain foundation"
_EXISTING_CONTRACT_NAMES = (
    "Domain layer must remain pure",
    "Application layer must not depend on outer layers or frameworks",
    "Presentation layer must not depend on Domain, Infrastructure, or Composition Root",
    "Presentation layer may only import Application public contracts",
    "Application public contracts must remain self-contained",
    "Infrastructure layer must not depend on Presentation or FastAPI",
)
_EXPECTED_DOMAIN_IGNORE_IMPORTS = {
    "app.domain.** -> app.domain.foundation",
    "app.domain.** -> app.domain.foundation.**",
    "app.domain.** -> app.domain.*.identifiers",
}
_EXPECTED_IDENTIFIERS_IGNORE_IMPORTS = {
    "app.domain.*.identifiers -> app.domain.foundation",
    "app.domain.*.identifiers -> app.domain.foundation.**",
}
_PREEXISTING_VIOLATION_IMPORTER = "app.domain.facility_compliance.value_objects"
_PREEXISTING_VIOLATION_IMPORTED = "app.domain.corporate.value_objects"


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


def _find_contract_config(
    contracts: list[dict[str, object]],
    contract_name: str,
) -> dict[str, object]:
    """契約名で契約設定を検索し、未定義なら明示的な AssertionError で失敗させる。"""
    for contract in contracts:
        if contract.get("name") == contract_name:
            return contract
    defined_names = [str(contract.get("name", "")) for contract in contracts]
    raise AssertionError(
        f"import-linter 契約 {contract_name!r} が backend/pyproject.toml に定義されていません。"
        f"定義済み契約: {defined_names}"
    )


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


def _clone_clean_graph(base_graph: grimp.ImportGraph) -> grimp.ImportGraph:
    """個別検証用にグラフを複製し、既存違反 1 件が残っている場合のみ事前除去する。"""
    graph = copy.deepcopy(base_graph)
    if graph.direct_import_exists(
        importer=_PREEXISTING_VIOLATION_IMPORTER,
        imported=_PREEXISTING_VIOLATION_IMPORTED,
    ):
        graph.remove_import(
            importer=_PREEXISTING_VIOLATION_IMPORTER,
            imported=_PREEXISTING_VIOLATION_IMPORTED,
        )
    return graph


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_error_modules_respect_onion_layer_boundaries() -> None:
    def imported_modules(rel_path: str) -> set[str]:
        tree = ast.parse((_BACKEND_ROOT / rel_path).read_text(encoding="utf-8"))
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                modules.add(node.module)
        return modules

    domain_imports = imported_modules("app/domain/foundation/exceptions.py")
    assert all(
        not mod.startswith(("app.", "fastapi", "pydantic", "sqlalchemy")) for mod in domain_imports
    )

    app_error_imports = imported_modules("app/application/foundation/errors.py")
    assert all(not mod.startswith("app.domain") for mod in app_error_imports)

    for presentation_file in (
        "app/presentation/dto/error.py",
        "app/presentation/error_presenter.py",
        "app/presentation/error_handlers.py",
    ):
        imports = imported_modules(presentation_file)
        assert all(not mod.startswith("app.domain") for mod in imports), presentation_file


def test_importlinter_defines_domain_cross_context_contracts_with_common_rules() -> None:
    """AC-01・AC-04: 新規 3 契約の共通ルール定義と既存 6 契約の維持を検証する。"""
    _, contracts = _load_importlinter_config()
    defined_names = {str(contract.get("name", "")) for contract in contracts}

    foundation_contract = _find_contract_config(contracts, _FOUNDATION_CONTRACT_NAME)
    contexts_contract = _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME)
    identifiers_contract = _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME)

    for existing_name in _EXISTING_CONTRACT_NAMES:
        assert existing_name in defined_names, f"既存契約 {existing_name!r} が失われています。"

    assert foundation_contract.get("type") == "forbidden"
    assert foundation_contract.get("source_modules") == ["app.domain.foundation"]
    assert foundation_contract.get("forbidden_modules") == ["app.domain.*"]
    assert not foundation_contract.get("ignore_imports"), (
        "foundation 契約に ignore_imports を設定してはいけません。"
    )

    assert contexts_contract.get("type") == "forbidden"
    assert contexts_contract.get("source_modules") == ["app.domain.*"]
    assert contexts_contract.get("forbidden_modules") == ["app.domain.*"]
    raw_ignores = contexts_contract.get("ignore_imports")
    assert isinstance(raw_ignores, list), "コンテキスト間契約に ignore_imports がありません。"
    ignore_strings = [str(item) for item in raw_ignores]
    assert set(ignore_strings) == _EXPECTED_DOMAIN_IGNORE_IMPORTS
    assert len(ignore_strings) == len(_EXPECTED_DOMAIN_IGNORE_IMPORTS)

    assert identifiers_contract.get("type") == "forbidden"
    assert identifiers_contract.get("source_modules") == ["app.domain.*.identifiers"]
    assert identifiers_contract.get("forbidden_modules") == ["app.domain", "app.domain.**"]
    assert identifiers_contract.get("as_packages") is False
    raw_identifier_ignores = identifiers_contract.get("ignore_imports")
    assert isinstance(raw_identifier_ignores, list), (
        "identifiers 契約に ignore_imports がありません。"
    )
    identifier_ignore_strings = [str(item) for item in raw_identifier_ignores]
    assert set(identifier_ignore_strings) == _EXPECTED_IDENTIFIERS_IGNORE_IMPORTS
    assert len(identifier_ignore_strings) == len(_EXPECTED_IDENTIFIERS_IGNORE_IMPORTS)

    for contract_config in (foundation_contract, contexts_contract, identifiers_contract):
        _assert_indirect_imports_not_allowed(contract_config)


@pytest.mark.parametrize(
    "forbidden_target",
    [
        "app.domain.corporate.value_objects",
        "app.domain.auth.entities",
        "app.domain.corporate",
        "app.domain.staff.primitives",
        "app.domain.medication_history.repositories",
        "app.domain.corporate.services",
        "app.domain.auth.exceptions",
    ],
)
def test_domain_context_contract_rejects_cross_context_non_identifier_imports(
    app_import_graph: grimp.ImportGraph,
    forbidden_target: str,
) -> None:
    """AC-02・AC-06: 他コンテキストの非 identifiers import を契約失敗かつ違反経路付きで検出する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    importer = "app.domain.store.entities"
    graph.add_import(importer=importer, imported=forbidden_target)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {forbidden_target} が違反として検出されません。"
    assert (importer, forbidden_target) in _extract_invalid_edges(result)


def test_domain_context_contract_allows_cross_context_identifiers_and_intra_context_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-03: 他コンテキストの identifiers と自コンテキスト内 import は契約通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    allowed_edges = (
        ("app.domain.store.entities", "app.domain.auth.identifiers"),
        ("app.domain.store", "app.domain.corporate.identifiers"),
        ("app.domain.store.entities", "app.domain.store.value_objects"),
        ("app.domain.store.services", "app.domain.store.repositories"),
    )
    for importer, imported in allowed_edges:
        graph.add_import(importer=importer, imported=imported)

    result = contract.check(graph, verbose=False)

    assert result.kept is True, f"許可経路が誤って違反判定されました: {result.metadata}"


def test_domain_context_contract_allows_imports_to_foundation(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-04: 他コンテキストから foundation および配下モジュールへの import は通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(importer="app.domain.store.entities", imported="app.domain.foundation")
    graph.add_import(
        importer="app.domain.store.entities",
        imported="app.domain.foundation.value_objects",
    )

    result = contract.check(graph, verbose=False)

    assert result.kept is True, f"foundation 参照が誤って違反判定されました: {result.metadata}"


@pytest.mark.parametrize(
    ("importer", "imported", "virtual_modules"),
    [
        ("app.domain.foundation.value_objects", "app.domain.store.identifiers", ()),
        ("app.domain.foundation.primitives", "app.domain.corporate.value_objects", ()),
        (
            "app.domain.foundation",
            "app.domain.new_ctx.identifiers",
            ("app.domain.new_ctx", "app.domain.new_ctx.identifiers"),
        ),
    ],
)
def test_foundation_contract_rejects_imports_to_other_domain_contexts(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
    virtual_modules: tuple[str, ...],
) -> None:
    """AC-04: foundation から他コンテキスト（仮想新コンテキスト含む）への import は失敗する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _FOUNDATION_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    for module_name in virtual_modules:
        graph.add_module(module_name)
    graph.add_import(importer=importer, imported=imported)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {imported} が違反として検出されません。"
    assert (importer, imported) in _extract_invalid_edges(result)


def test_domain_context_contract_applies_common_rule_to_new_virtual_context(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01: 仮想の新規コンテキスト追加時も共通ルールで identifiers 許可・VO 禁止となる。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME),
    )
    allowed_graph = _clone_clean_graph(app_import_graph)
    allowed_graph.add_module("app.domain.new_ctx")
    allowed_graph.add_module("app.domain.new_ctx.entities")
    allowed_graph.add_import(
        importer="app.domain.new_ctx.entities",
        imported="app.domain.store.identifiers",
    )

    forbidden_graph = copy.deepcopy(allowed_graph)
    forbidden_graph.add_import(
        importer="app.domain.new_ctx.entities",
        imported="app.domain.store.value_objects",
    )

    allowed_result = contract.check(allowed_graph, verbose=False)
    forbidden_result = contract.check(forbidden_graph, verbose=False)

    assert allowed_result.kept is True, (
        f"新規コンテキストの identifiers 参照が拒否されました: {allowed_result.metadata}"
    )
    assert forbidden_result.kept is False, "新規コンテキストの他 VO 参照が検出されません。"
    assert (
        "app.domain.new_ctx.entities",
        "app.domain.store.value_objects",
    ) in _extract_invalid_edges(forbidden_result)


def test_actual_app_graph_passes_all_domain_cross_context_contracts(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-05: 現在の実 app グラフが新規 3 契約をすべて通過することを検証する。"""
    session_options, contracts = _load_importlinter_config()
    foundation_contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _FOUNDATION_CONTRACT_NAME),
    )
    contexts_contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME),
    )
    identifiers_contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME),
    )

    foundation_result = foundation_contract.check(copy.deepcopy(app_import_graph), verbose=False)
    contexts_result = contexts_contract.check(copy.deepcopy(app_import_graph), verbose=False)
    identifiers_result = identifiers_contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert foundation_result.kept is True, (
        f"foundation 契約に違反があります: {foundation_result.metadata}"
    )
    assert contexts_result.kept is True, (
        f"コンテキスト間契約に違反があります: {contexts_result.metadata}"
    )
    assert identifiers_result.kept is True, (
        f"identifiers 契約に違反があります: {identifiers_result.metadata}"
    )


def test_facility_compliance_value_objects_does_not_import_corporate_value_objects(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-05: facility_compliance.value_objects が corporate.value_objects を直接 import しない。"""
    direct_imports = app_import_graph.find_modules_directly_imported_by(
        _PREEXISTING_VIOLATION_IMPORTER
    )

    assert _PREEXISTING_VIOLATION_IMPORTED not in direct_imports, (
        f"{_PREEXISTING_VIOLATION_IMPORTER} が {_PREEXISTING_VIOLATION_IMPORTED} を"
        "直接 import しています。"
    )


def test_group_relation_kind_matches_corporate_relation_type_values() -> None:
    """AC-05: GroupRelationKind が定義され、CorporateRelationType と全メンバー値が一致する。"""
    expected_values = {member.value for member in CorporateRelationType}

    group_relation_kind: object = getattr(facility_compliance_vo, "GroupRelationKind", None)

    assert isinstance(group_relation_kind, type) and issubclass(group_relation_kind, StrEnum), (
        "app.domain.facility_compliance.value_objects に StrEnum の "
        "GroupRelationKind が定義されていません。"
    )
    actual_values = {member.value for member in group_relation_kind}
    assert actual_values == expected_values


@pytest.mark.parametrize(
    "forbidden_target",
    [
        "app.domain.corporate.value_objects",
        "app.domain.corporate",
        "app.domain",
        "app.domain.store.identifiers",
    ],
)
def test_identifiers_contract_rejects_non_foundation_imports(
    app_import_graph: grimp.ImportGraph,
    forbidden_target: str,
) -> None:
    """レビュー Blocking #1: identifiers から foundation 以外への import は失敗する。"""
    session_options, contracts = _load_importlinter_config()
    identifiers_config = _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME)
    _assert_indirect_imports_not_allowed(identifiers_config)
    contract = _build_forbidden_contract(session_options, identifiers_config)
    graph = _clone_clean_graph(app_import_graph)
    importer = "app.domain.corporate.identifiers"
    graph.add_import(importer=importer, imported=forbidden_target)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, f"{importer} -> {forbidden_target} が違反として検出されません。"
    assert (importer, forbidden_target) in _extract_invalid_edges(result)


def test_identifiers_contract_allows_foundation_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #1: identifiers から foundation 配下への import は通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(
        importer="app.domain.corporate.identifiers",
        imported="app.domain.foundation.primitives",
    )

    result = contract.check(graph, verbose=False)

    assert result.kept is True, f"foundation 参照が誤って違反判定されました: {result.metadata}"


def test_identifiers_contract_applies_to_new_virtual_context(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #1: 仮想の新規コンテキストの identifiers も共通ルールで禁止される。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME),
    )
    graph = _clone_clean_graph(app_import_graph)
    graph.add_module("app.domain.new_ctx")
    graph.add_module("app.domain.new_ctx.identifiers")
    graph.add_module("app.domain.new_ctx.value_objects")
    graph.add_import(
        importer="app.domain.new_ctx.identifiers",
        imported="app.domain.new_ctx.value_objects",
    )

    result = contract.check(graph, verbose=False)

    assert result.kept is False, (
        "新規コンテキストの identifiers から自 VO への import が検出されません。"
    )
    assert (
        "app.domain.new_ctx.identifiers",
        "app.domain.new_ctx.value_objects",
    ) in _extract_invalid_edges(result)


def test_domain_context_contract_rejects_indirect_import_via_app_domain(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #2: app.domain 経由の間接 import はコンテキスト間契約で失敗する。"""
    session_options, contracts = _load_importlinter_config()
    contexts_config = _find_contract_config(contracts, _DOMAIN_CONTEXTS_CONTRACT_NAME)
    _assert_indirect_imports_not_allowed(contexts_config)
    contract = _build_forbidden_contract(session_options, contexts_config)
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(importer="app.domain.store.entities", imported="app.domain")
    graph.add_import(importer="app.domain", imported="app.domain.corporate.value_objects")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "app.domain 経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.domain.store.entities", "app.domain") in invalid_edges
    assert ("app.domain", "app.domain.corporate.value_objects") in invalid_edges


def test_foundation_contract_rejects_indirect_import_via_app_domain(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #2: app.domain を経由する 2 段間接 import も foundation 契約で失敗する。"""
    session_options, contracts = _load_importlinter_config()
    foundation_config = _find_contract_config(contracts, _FOUNDATION_CONTRACT_NAME)
    _assert_indirect_imports_not_allowed(foundation_config)
    contract = _build_forbidden_contract(session_options, foundation_config)
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(importer="app.domain.foundation.value_objects", imported="app.domain")
    graph.add_import(importer="app.domain", imported="app.domain.store.identifiers")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "app.domain 経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.domain.foundation.value_objects", "app.domain") in invalid_edges
    assert ("app.domain", "app.domain.store.identifiers") in invalid_edges


def test_identifiers_contract_rejects_indirect_import_via_app_domain(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #2: app.domain 経由の間接 import は identifiers 契約で失敗する。"""
    session_options, contracts = _load_importlinter_config()
    identifiers_config = _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME)
    _assert_indirect_imports_not_allowed(identifiers_config)
    contract = _build_forbidden_contract(session_options, identifiers_config)
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(importer="app.domain.corporate.identifiers", imported="app.domain")
    graph.add_import(importer="app.domain", imported="app.domain.corporate.value_objects")

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "app.domain 経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert ("app.domain.corporate.identifiers", "app.domain") in invalid_edges
    assert ("app.domain", "app.domain.corporate.value_objects") in invalid_edges


def test_identifiers_contract_rejects_indirect_import_via_neutral_module(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """レビュー Blocking #2: 中立モジュール経由の間接 import は identifiers 契約で失敗する。"""
    session_options, contracts = _load_importlinter_config()
    identifiers_config = _find_contract_config(contracts, _IDENTIFIERS_CONTRACT_NAME)
    _assert_indirect_imports_not_allowed(identifiers_config)
    contract = _build_forbidden_contract(session_options, identifiers_config)
    graph = _clone_clean_graph(app_import_graph)
    graph.add_import(
        importer="app.domain.corporate.identifiers",
        imported="app.application.foundation.errors",
    )
    graph.add_import(
        importer="app.application.foundation.errors",
        imported="app.domain.corporate.value_objects",
    )

    result = contract.check(graph, verbose=False)

    assert result.kept is False, "中立モジュール経由の間接 import が検出されません。"
    invalid_edges = _extract_invalid_edges(result)
    assert (
        "app.domain.corporate.identifiers",
        "app.application.foundation.errors",
    ) in invalid_edges
    assert (
        "app.application.foundation.errors",
        "app.domain.corporate.value_objects",
    ) in invalid_edges

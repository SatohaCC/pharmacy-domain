"""Issue #879: store → facility_compliance.ports 直接 import 是正の検証テスト。"""

from __future__ import annotations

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

_STORE_SOURCE_MODULE = "app.application.store"
_FACILITY_COMPLIANCE_PREFIX = "app.application.facility_compliance"
_FACILITY_COMPLIANCE_PORTS = "app.application.facility_compliance.ports"

_TARGET_IMPORTERS = (
    "app.application.store.pharmacy_recognition_service",
    "app.application.store.public_program_designation_service",
)
_TARGET_PAIRS: tuple[tuple[str, str], ...] = tuple(
    (importer, _FACILITY_COMPLIANCE_PORTS) for importer in _TARGET_IMPORTERS
)
_TARGET_EXEMPTION_EXPRESSIONS: frozenset[str] = frozenset(
    f"{importer} -> {imported}" for importer, imported in _TARGET_PAIRS
)


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter の受け取り形式へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_importlinter_config() -> tuple[dict[str, object], list[dict[str, object]]]:
    """backend/pyproject.toml から import-linter のセッション設定と契約一覧を読み込む。"""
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


def _find_store_contract(contracts: list[dict[str, object]]) -> dict[str, object]:
    """source_modules == ['app.application.store'] の forbidden 契約を 1 件特定する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden"
        and contract.get("source_modules") == [_STORE_SOURCE_MODULE]
    ]
    assert len(matched) == 1, (
        f"source_modules={[_STORE_SOURCE_MODULE]!r} の Application 契約が "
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
        f"契約 {contract_name!r} の type が 'forbidden' ではありません。"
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


def _extract_store_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から app.application.store 契約の生テキストブロックを 1 件抽出する。"""
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    store_blocks: list[str] = []

    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(pyproject_text)
        chunk = pyproject_text[start:end]
        first_line_end = chunk.find("\n") + 1
        next_section = re.search(
            r"(?m)^[ \t]*\[(?![ \t]*\[tool\.importlinter\.contracts\]\])",
            chunk[first_line_end:],
        )
        if next_section is not None:
            chunk = chunk[: first_line_end + next_section.start()]
        parsed = tomllib.loads(chunk)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if contract_list and contract_list[0].get("source_modules") == [_STORE_SOURCE_MODULE]:
            store_blocks.append(chunk)

    assert len(store_blocks) == 1, (
        f"pyproject.toml から {_STORE_SOURCE_MODULE} 契約ブロックを 1 件特定できませんでした"
        f"（実測: {len(store_blocks)} 件）。"
    )
    return store_blocks[0]


def _ensure_store_exemptions(
    pyproject_text: str,
    pairs: tuple[tuple[str, str], ...],
) -> str:
    """store 契約の ignore_imports に指定ペアが 1 回ずつ含まれる TOML テキストを返す。"""
    _, contracts = _load_importlinter_config()
    store_contract = _find_store_contract(contracts)
    raw_ignores = store_contract.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    existing_ignores = {str(item) for item in raw_ignores}

    missing_expressions = [
        f"{importer} -> {imported}"
        for importer, imported in pairs
        if f"{importer} -> {imported}" not in existing_ignores
    ]
    if not missing_expressions:
        return pyproject_text

    contract_name = str(store_contract.get("name", ""))
    lines = pyproject_text.splitlines(keepends=True)
    name_line = f'name = "{contract_name}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == name_line),
        None,
    )
    assert name_index is not None, f"契約名 {contract_name!r} が見つかりません。"
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None, "store 契約の ignore_imports が見つかりません。"
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None, "store 契約の ignore_imports 終了行が見つかりません。"

    injected_lines = [f'    "{expr}", # #879\n' for expr in missing_expressions]
    lines[closing_index:closing_index] = injected_lines
    return "".join(lines)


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


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """実アプリの grimp import グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


@pytest.mark.parametrize("importer", _TARGET_IMPORTERS)
def test_store_target_services_do_not_import_facility_compliance_ports_in_graph(
    app_import_graph: grimp.ImportGraph,
    importer: str,
) -> None:
    """AC-01 / INV-C1: 対象 2 サービスが facility_compliance.ports を直接 import しない。"""
    has_direct_import = app_import_graph.direct_import_exists(
        importer=importer,
        imported=_FACILITY_COMPLIANCE_PORTS,
    )

    assert has_direct_import is False, (
        f"対象モジュール対の直接 import が残存しています: "
        f"{importer} -> {_FACILITY_COMPLIANCE_PORTS}"
    )


def test_store_application_context_has_no_non_contract_imports_to_facility_compliance(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: store 配下の全モジュールから facility_compliance 非公開への依存がない。"""
    violations: list[tuple[str, str]] = []
    for importer in sorted(app_import_graph.modules):
        if importer != _STORE_SOURCE_MODULE and not importer.startswith(f"{_STORE_SOURCE_MODULE}."):
            continue
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported != _FACILITY_COMPLIANCE_PREFIX and not imported.startswith(
                f"{_FACILITY_COMPLIANCE_PREFIX}."
            ):
                continue
            if imported == f"{_FACILITY_COMPLIANCE_PREFIX}.contracts" or imported.startswith(
                f"{_FACILITY_COMPLIANCE_PREFIX}.contracts."
            ):
                continue
            violations.append((importer, imported))

    assert violations == [], (
        "app.application.store から app.application.facility_compliance の非公開モジュールへの"
        f"直接 import が残存しています: {violations}"
    )


def test_store_importlinter_contract_passes_without_879_exemptions(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: #879 の免除 2 件を外した store 契約が実グラフを通過する。"""
    session_options, contracts = _load_importlinter_config()
    store_config = copy.deepcopy(_find_store_contract(contracts))
    raw_ignores = store_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    store_config["ignore_imports"] = [
        str(entry) for entry in raw_ignores if str(entry) not in _TARGET_EXEMPTION_EXPRESSIONS
    ]
    contract = _build_forbidden_contract(session_options, store_config)

    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "#879 の免除を外した状態で app.application.store 契約が失敗しました。"
        f"違反エッジ: {sorted(_extract_invalid_edges(result))}"
    )


def test_pyproject_removes_879_exemptions_and_adds_no_facility_compliance_exemption() -> None:
    """AC-02 / INV-C1: pyproject.toml から #879 の免除と追跡コメントが削除されている。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    store_config = _find_store_contract(contracts)
    raw_ignores = store_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignore_strings = [str(entry) for entry in raw_ignores]

    remaining_target_exemptions = [
        entry for entry in ignore_strings if entry in _TARGET_EXEMPTION_EXPRESSIONS
    ]
    assert remaining_target_exemptions == [], (
        f"backend/pyproject.toml に #879 の免除行が残存しています: {remaining_target_exemptions}"
    )

    fc_exemptions: list[str] = []
    for entry in ignore_strings:
        parts = [part.strip() for part in entry.split(" -> ")]
        if len(parts) != 2:
            continue
        imported = parts[1]
        if imported == _FACILITY_COMPLIANCE_PREFIX or imported.startswith(
            f"{_FACILITY_COMPLIANCE_PREFIX}."
        ):
            fc_exemptions.append(entry)
    assert fc_exemptions == [], (
        "app.application.store 契約に facility_compliance 向けの免除が残存・追加されています: "
        f"{fc_exemptions}"
    )

    store_block = _extract_store_contract_raw_block(pyproject_text)
    assert re.search(r"#879(?![0-9A-Za-z_])", store_block) is None, (
        "backend/pyproject.toml の store 契約ブロックに #879 の追跡コメントが残存しています。"
    )


@pytest.mark.parametrize("importer", _TARGET_IMPORTERS)
def test_store_importlinter_contract_rejects_reintroduced_facility_compliance_ports_import(
    app_import_graph: grimp.ImportGraph,
    importer: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 現行 store 契約が対象 import の再導入を拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(session_options, _find_store_contract(contracts))
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer=importer, imported=_FACILITY_COMPLIANCE_PORTS)

    result = contract.check(graph, verbose=False)

    assert result.kept is False, (
        f"現行 pyproject.toml の store 契約が {importer} -> {_FACILITY_COMPLIANCE_PORTS} を"
        "拒否しません（免除が残存しています）。"
    )
    assert (importer, _FACILITY_COMPLIANCE_PORTS) in _extract_invalid_edges(result)


def test_checker_script_detects_reintroduced_879_exemptions_as_stale_and_passes_actual_config(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 現行設定が検査を通過し、#879 免除を残すと stale exemption で失敗する。"""
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    application_dir = _BACKEND_ROOT / "app" / "application"

    actual_violations = checker.check_application_import_contracts(
        pyproject_text,
        application_dir,
        app_import_graph,
    )
    assert actual_violations == [], (
        f"現行 pyproject.toml に対する契約検査スクリプトが失敗しました: {actual_violations}"
    )

    mutated_text = _ensure_store_exemptions(pyproject_text, _TARGET_PAIRS)
    stale_violations = checker.check_application_import_contracts(
        mutated_text,
        application_dir,
        app_import_graph,
    )
    stale_messages = [v for v in stale_violations if "stale" in v.lower()]
    detected_pairs = {
        (importer, imported)
        for importer, imported in _TARGET_PAIRS
        if any(f"{importer} -> {imported}" in message for message in stale_messages)
    }

    assert detected_pairs == set(_TARGET_PAIRS), (
        "#879 の免除を残した場合に対象 2 件が stale exemption として検出されませんでした。"
        f"未検出={sorted(set(_TARGET_PAIRS) - detected_pairs)}, 実測違反={stale_violations}"
    )

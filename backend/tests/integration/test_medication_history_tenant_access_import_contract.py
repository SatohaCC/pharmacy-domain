"""Issue #907: medication_history → tenant_access（計3対）の import 是正検証テスト。"""

import copy
import importlib.util
import re
import sys
import tomllib
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol, cast

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

from app.application.tenant_access.contracts import (
    StoreAccessModeLiteral,
    TenantOperationLiteral,
    is_tenant_operation_allowed_in_store_mode,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import is_off_hours_jst

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_APPLICATION_DIR = _BACKEND_ROOT / "app" / "application"
_CHECKER_SCRIPT_PATH = (
    _REPO_ROOT
    / ".agents"
    / "skills"
    / "ddd-onion-bestpractices"
    / "scripts"
    / "check-application-import-contracts.py"
)

_MH_CONTRACT_SOURCE = "app.application.medication_history"
_MH_CONTRACT_NAME = (
    "Application medication_history context may only import identifiers and public "
    "contracts from other contexts"
)
_TARGET_EDGES: tuple[tuple[str, str], ...] = (
    ("app.application.medication_history.service", "app.application.tenant_access.service"),
    ("app.application.medication_history.service", "app.domain.tenant_access.entities"),
    ("app.application.medication_history.service", "app.domain.tenant_access.value_objects"),
)
_TARGET_EXEMPTIONS = frozenset(f"{importer} -> {imported}" for importer, imported in _TARGET_EDGES)

# #907 是正後の全業務コンテキスト個別免除総数の上限（是正前 53 件から 3 件削減）。
_MAX_TOTAL_EXEMPTIONS_AFTER_907 = 50


class _ApplicationImportCheckerModule(Protocol):
    """動的ロードした Application import 契約検査スクリプトの最小型契約。"""

    def check_application_import_contracts(
        self,
        pyproject_text: str,
        application_dir: Path,
        graph: grimp.ImportGraph,
    ) -> list[str]: ...


def _normalize_option_value(value: object) -> object:
    if isinstance(value, bool):
        return str(value)
    return value


def _load_importlinter_config() -> tuple[dict[str, object], list[dict[str, object]]]:
    raw_document: object = tomllib.loads(_PYPROJECT_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw_document, dict)
    tool_section: object = raw_document.get("tool")
    assert isinstance(tool_section, dict)
    importlinter_section: object = tool_section.get("importlinter")
    assert isinstance(importlinter_section, dict)
    raw_contracts: object = importlinter_section.get("contracts")
    assert isinstance(raw_contracts, list)
    contracts: list[dict[str, object]] = []
    for item in raw_contracts:
        assert isinstance(item, dict)
        contracts.append({str(key): value for key, value in item.items()})
    session_options: dict[str, object] = {
        str(key): _normalize_option_value(value)
        for key, value in importlinter_section.items()
        if key != "contracts"
    }
    if "root_packages" not in session_options:
        root_package = session_options.pop("root_package", None)
        assert isinstance(root_package, str)
        session_options["root_packages"] = [root_package]
    return session_options, contracts


def _find_mh_contract(contracts: list[dict[str, object]]) -> dict[str, object]:
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden"
        and contract.get("source_modules") == [_MH_CONTRACT_SOURCE]
    ]
    assert len(matched) == 1
    return matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    contract_name = contract_config.get("name")
    assert isinstance(contract_name, str)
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
    raw_invalid_chains: object = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_invalid_chains, list)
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


def _is_structural_allowance(expr: str) -> bool:
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.[a-z_]+)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_mh_contract_raw_block(pyproject_text: str) -> str:
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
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
        parsed: dict[str, object] = tomllib.loads(chunk)
        tool_section = parsed.get("tool")
        importlinter_section = (
            tool_section.get("importlinter") if isinstance(tool_section, dict) else None
        )
        contract_list = (
            importlinter_section.get("contracts")
            if isinstance(importlinter_section, dict)
            else None
        )
        if (
            isinstance(contract_list, list)
            and contract_list
            and isinstance(contract_list[0], dict)
            and contract_list[0].get("source_modules") == [_MH_CONTRACT_SOURCE]
        ):
            return chunk
    raise AssertionError("medication_history 契約ブロックを検出できませんでした。")


def _inject_target_exemptions(pyproject_text: str) -> str:
    lines = pyproject_text.splitlines(keepends=True)
    name_line = f'name = "{_MH_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == name_line),
        None,
    )
    assert name_index is not None
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None
    for exemption in sorted(_TARGET_EXEMPTIONS):
        lines.insert(closing_index, f'    "{exemption}", # #907\n')
    return "".join(lines)


def _load_application_import_checker() -> _ApplicationImportCheckerModule:
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_for_issue_907", _CHECKER_SCRIPT_PATH
    )
    assert spec is not None
    loader = spec.loader
    assert loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    loader.exec_module(module)
    return cast(_ApplicationImportCheckerModule, module)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_medication_history_has_no_direct_import_to_tenant_access_internal_modules(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: medication_history から tenant_access 内部への直接 import が 0 件。"""
    mh_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _MH_CONTRACT_SOURCE or module.startswith(f"{_MH_CONTRACT_SOURCE}.")
    )
    internal_edges: list[tuple[str, str]] = []
    for importer in mh_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            parts = imported.split(".")
            if len(parts) < 4 or parts[0] != "app" or parts[2] != "tenant_access":
                continue
            if parts[1] == "application" and parts[3] == "contracts":
                continue
            if parts[1] == "domain" and parts[3] == "identifiers":
                continue
            internal_edges.append((importer, imported))
    assert internal_edges == [], (
        "app.application.medication_history から tenant_access の非契約・非 identifiers "
        f"モジュールへの直接 import が残っています: {internal_edges}"
    )


def test_pyproject_removes_issue_907_exemptions_without_adding_new_exemptions() -> None:
    """AC-02 / INV-C1: #868・#869 免除が削除され、新規免除が増設されていない。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    mh_contract = _find_mh_contract(contracts)
    mh_block = _extract_mh_contract_raw_block(pyproject_text)
    raw_mh_ignores = mh_contract.get("ignore_imports") or []
    assert isinstance(raw_mh_ignores, list)
    mh_strict_exemptions = {
        str(entry) for entry in raw_mh_ignores if not _is_structural_allowance(str(entry))
    }
    total_strict_exemptions = 0
    for contract in contracts:
        sources = contract.get("source_modules")
        if not (isinstance(sources, list) and len(sources) == 1):
            continue
        source = str(sources[0])
        if not source.startswith("app.application.") or source == "app.application.foundation":
            continue
        if source.count(".") != 2:
            continue
        ignores = contract.get("ignore_imports") or []
        assert isinstance(ignores, list)
        total_strict_exemptions += sum(
            1 for entry in ignores if not _is_structural_allowance(str(entry))
        )
    assert mh_strict_exemptions == set(), (
        f"medication_history 契約に個別免除が残っています: {sorted(mh_strict_exemptions)}"
    )
    assert re.search(r"#86[89](?![0-9A-Za-z_])", mh_block) is None
    assert total_strict_exemptions <= _MAX_TOTAL_EXEMPTIONS_AFTER_907, (
        f"全業務コンテキストの個別免除総数が上限 {_MAX_TOTAL_EXEMPTIONS_AFTER_907} 件を"
        f"超えています（実測: {total_strict_exemptions} 件）。"
    )


def test_medication_history_contract_passes_without_tenant_access_exemptions(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: 免除なしの medication_history 契約で実グラフが通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(session_options, _find_mh_contract(contracts))
    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)
    assert result.kept is True, (
        "免除なしで medication_history の import-linter 契約が失敗しました: "
        f"{sorted(_extract_invalid_edges(result))}"
    )


@pytest.mark.parametrize(("importer", "imported"), _TARGET_EDGES)
def test_medication_history_real_contract_rejects_reintroduced_tenant_access_import(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 実契約が対象 import 3対の再発をそれぞれ拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(session_options, _find_mh_contract(contracts))
    mutated_graph = copy.deepcopy(app_import_graph)
    for module in (importer, imported):
        if module not in mutated_graph.modules:
            mutated_graph.add_module(module)
    mutated_graph.add_import(importer=importer, imported=imported)
    result = contract.check(mutated_graph, verbose=False)
    assert result.kept is False
    assert (importer, imported) in _extract_invalid_edges(result)


def test_checker_script_flags_reintroduced_issue_907_exemptions_as_stale(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 検査スクリプトが現行構成を通過し、免除残存を stale 検出する。"""
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    current_violations = checker.check_application_import_contracts(
        pyproject_text, _APPLICATION_DIR, app_import_graph
    )
    reintroduced_violations = checker.check_application_import_contracts(
        _inject_target_exemptions(pyproject_text), _APPLICATION_DIR, app_import_graph
    )
    assert current_violations == [], f"現行構成で検査違反が発生しています: {current_violations}"
    for importer, imported in _TARGET_EDGES:
        assert any(
            "stale" in violation and importer in violation and imported in violation
            for violation in reintroduced_violations
        ), f"{importer} -> {imported} の免除残存を stale 検出できませんでした。"


@pytest.mark.parametrize(
    ("operation", "mode", "expected"),
    [
        ("medication_history_read", "full", True),
        ("medication_history_write", "full", True),
        ("medication_history_confirm", "full", True),
        ("store_settings_manage", "full", True),
        ("personal_settings_manage", "full", True),
        ("medication_history_read", "read_only", True),
        ("medication_history_write", "read_only", False),
        ("medication_history_confirm", "read_only", False),
        ("store_settings_manage", "read_only", False),
        ("personal_settings_manage", "read_only", False),
        ("medication_history_read", "denied", False),
        ("medication_history_write", "denied", False),
        ("medication_history_confirm", "denied", False),
        ("store_settings_manage", "denied", False),
        ("personal_settings_manage", "denied", False),
    ],
)
def test_tenant_operation_store_mode_policy_is_unchanged(
    operation: TenantOperationLiteral,
    mode: StoreAccessModeLiteral,
    expected: bool,
) -> None:
    """AC-03 / INV-A1: 公開契約の店舗モード判定が従前の Domain 判定と一致する。"""
    assert is_tenant_operation_allowed_in_store_mode(operation, mode) is expected


@pytest.mark.parametrize(
    ("hour_jst", "minute", "expected"),
    [(21, 59, False), (22, 0, True), (5, 59, True), (6, 0, False)],
)
def test_off_hours_jst_boundaries_are_unchanged(
    hour_jst: int,
    minute: int,
    expected: bool,
) -> None:
    """AC-03: foundation へ移した営業時間外判定の境界（22:00〜05:59）が不変である。"""
    jst = timezone(timedelta(hours=9))
    at = AwareDatetime(datetime(2026, 1, 15, hour_jst, minute, tzinfo=jst).astimezone(UTC))
    assert is_off_hours_jst(at) is expected

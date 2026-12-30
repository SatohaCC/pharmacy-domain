"""Issue #866: medication_history → staff（Application 非契約）の import 是正検証テスト。"""

import copy
import importlib.util
import re
import sys
import tomllib
from pathlib import Path
from typing import Protocol, cast

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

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
_TARGET_IMPORTER = "app.application.medication_history.ports"
_TARGET_IMPORTED = "app.application.staff.ports"
_TARGET_EXEMPTION = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"

# Issue #866 の対象外として残る medication_history 契約の既存免除 4 件（#867・#868・#869）。
_REMAINING_ALLOWED_MH_EXEMPTIONS = frozenset(
    {
        "app.application.medication_history.service -> app.domain.store.value_objects",
        "app.application.medication_history.service -> app.application.tenant_access.service",
        "app.application.medication_history.service -> app.domain.tenant_access.entities",
        "app.application.medication_history.service -> app.domain.tenant_access.value_objects",
    }
)

# #851 基準（75 件）から Issue #866 の 1 件を削減した全業務コンテキスト免除数の上限。
_MAX_TOTAL_EXEMPTIONS_AFTER_866 = 74

_ALLOWED_STRUCTURAL_IGNORES = frozenset(
    {
        "app.** -> app.domain.*.identifiers",
        "app.** -> app.application.*.contracts",
        "app.** -> app.application.*.contracts.**",
    }
)


class _ApplicationImportCheckerModule(Protocol):
    """動的ロードした Application import 契約検査スクリプトの最小型契約。"""

    def check_application_import_contracts(
        self,
        pyproject_text: str,
        application_dir: Path,
        graph: grimp.ImportGraph,
    ) -> list[str]: ...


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


def _find_mh_contract(contracts: list[dict[str, object]]) -> dict[str, object]:
    """medication_history の Application コンテキスト間契約を 1 件特定する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden"
        and contract.get("source_modules") == [_MH_CONTRACT_SOURCE]
    ]
    assert len(matched) == 1, (
        f"source_modules=[{_MH_CONTRACT_SOURCE!r}] の契約が 1 件必要です"
        f"（実測: {len(matched)} 件）。"
    )
    return matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    """TOML 契約定義から ForbiddenContract 実体を生成する。"""
    contract_name = contract_config.get("name")
    assert isinstance(contract_name, str), "契約名 name が文字列ではありません。"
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


def _extract_mh_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から medication_history 契約の生テキストブロックを抽出する。"""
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
        parsed = tomllib.loads(chunk)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if contract_list and contract_list[0].get("source_modules") == [_MH_CONTRACT_SOURCE]:
            return chunk
    raise AssertionError(
        "pyproject.toml から medication_history 契約ブロックを検出できませんでした。"
    )


def _inject_target_exemption_if_absent(pyproject_text: str) -> str:
    """medication_history 契約の ignore_imports に対象免除（#866）がなければ注入する。"""
    mh_block = _extract_mh_contract_raw_block(pyproject_text)
    parsed = tomllib.loads(mh_block)
    ignores = parsed["tool"]["importlinter"]["contracts"][0].get("ignore_imports", [])
    if _TARGET_EXEMPTION in ignores:
        return pyproject_text

    lines = pyproject_text.splitlines(keepends=True)
    name_line = f'name = "{_MH_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == name_line),
        None,
    )
    assert name_index is not None, f"契約名 {name_line!r} が見つかりません。"
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None, "medication_history 契約の ignore_imports が見つかりません。"
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None, (
        "medication_history 契約の ignore_imports 終了行がありません。"
    )
    lines.insert(closing_index, f'    "{_TARGET_EXEMPTION}", # #866\n')
    return "".join(lines)


def _load_application_import_checker() -> _ApplicationImportCheckerModule:
    """check-application-import-contracts.py を動的ロードする。"""
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_for_issue_866", _CHECKER_SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(_ApplicationImportCheckerModule, module)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_medication_history_has_no_direct_import_to_staff_internal_modules(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: medication_history から staff 内部への直接 import が 0 件である。"""
    # Arrange
    mh_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _MH_CONTRACT_SOURCE or module.startswith(f"{_MH_CONTRACT_SOURCE}.")
    )

    # Act
    staff_internal_edges: list[tuple[str, str]] = []
    ports_cross_context_edges: list[tuple[str, str]] = []
    for importer in mh_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            parts = imported.split(".")
            if len(parts) < 3 or parts[0] != "app":
                continue
            layer, ctx = parts[1], parts[2]
            if layer == "application" and ctx == "staff":
                is_public_contract = len(parts) >= 4 and parts[3] == "contracts"
                if not is_public_contract:
                    staff_internal_edges.append((importer, imported))
            if importer == _TARGET_IMPORTER and layer in {"domain", "application"}:
                if ctx in {"medication_history", "foundation"}:
                    continue
                if layer == "domain" and len(parts) == 4 and parts[3] == "identifiers":
                    continue
                if layer == "application" and len(parts) >= 4 and parts[3] == "contracts":
                    continue
                ports_cross_context_edges.append((importer, imported))

    # Assert
    assert staff_internal_edges == [], (
        "app.application.medication_history から app.application.staff の非契約モジュールへの"
        f"直接 import が残っています: {staff_internal_edges}"
    )
    assert ports_cross_context_edges == [], (
        f"{_TARGET_IMPORTER} に他コンテキストの非 identifiers / 非 contracts への"
        f"直接 import が残っています: {ports_cross_context_edges}"
    )


def test_pyproject_removes_issue_866_exemption_without_adding_new_exemptions() -> None:
    """AC-02 / INV-C1: pyproject.toml から #866 免除が削除され、新規免除が増設されていない。"""
    # Arrange
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    mh_contract = _find_mh_contract(contracts)
    mh_block = _extract_mh_contract_raw_block(pyproject_text)

    # Act
    raw_mh_ignores = mh_contract.get("ignore_imports") or []
    assert isinstance(raw_mh_ignores, list)
    mh_strict_exemptions = {
        str(entry) for entry in raw_mh_ignores if not _is_structural_allowance(str(entry))
    }
    staff_non_contract_exemptions: list[str] = []
    for entry in sorted(mh_strict_exemptions):
        parts = [part.strip() for part in entry.split("->")]
        if len(parts) != 2:
            continue
        imported = parts[1]
        is_staff_context = imported == "app.application.staff" or imported.startswith(
            "app.application.staff."
        )
        is_staff_contract = imported == "app.application.staff.contracts" or imported.startswith(
            "app.application.staff.contracts."
        )
        if is_staff_context and not is_staff_contract:
            staff_non_contract_exemptions.append(entry)
    unexpected_mh_exemptions = sorted(mh_strict_exemptions - _REMAINING_ALLOWED_MH_EXEMPTIONS)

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

    # Assert
    assert _TARGET_EXEMPTION not in mh_strict_exemptions, (
        f"対象免除が backend/pyproject.toml に残っています: {_TARGET_EXEMPTION}"
    )
    assert staff_non_contract_exemptions == [], (
        "medication_history 契約に staff 非契約向けの免除が残っています: "
        f"{staff_non_contract_exemptions}"
    )
    assert re.search(r"#866(?![0-9A-Za-z_])", mh_block) is None, (
        "backend/pyproject.toml の medication_history 契約ブロックに "
        "#866 の追跡コメントが残っています。"
    )
    assert unexpected_mh_exemptions == [], (
        "medication_history 契約に許可外の新しい個別免除が追加されています: "
        f"{unexpected_mh_exemptions}"
    )
    assert total_strict_exemptions <= _MAX_TOTAL_EXEMPTIONS_AFTER_866, (
        f"全業務コンテキストの個別免除総数が上限 {_MAX_TOTAL_EXEMPTIONS_AFTER_866} 件を"
        f"超えています（実測: {total_strict_exemptions} 件）。"
        "他コンテキストへの免除付け替えを確認してください。"
    )


def test_medication_history_contract_passes_without_staff_ports_exemption(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: 対象免除を外した medication_history 契約で実グラフが違反なく通過する。"""
    # Arrange
    session_options, contracts = _load_importlinter_config()
    mh_contract_config = copy.deepcopy(_find_mh_contract(contracts))
    raw_ignores = mh_contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    mh_contract_config["ignore_imports"] = [
        entry for entry in raw_ignores if str(entry) != _TARGET_EXEMPTION
    ]
    contract = _build_forbidden_contract(session_options, mh_contract_config)

    # Act
    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    # Assert
    assert result.kept is True, (
        "対象免除なしで medication_history の import-linter 契約が失敗しました: "
        f"{sorted(_extract_invalid_edges(result))}"
    )


def test_medication_history_real_contract_rejects_reintroduced_staff_ports_import(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / AC-02 / INV-T1: 実 pyproject.toml の契約が対象 import の再発を確実に拒否する。"""
    # Arrange
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(session_options, _find_mh_contract(contracts))
    mutated_graph = copy.deepcopy(app_import_graph)
    if _TARGET_IMPORTER not in mutated_graph.modules:
        mutated_graph.add_module(_TARGET_IMPORTER)
    if _TARGET_IMPORTED not in mutated_graph.modules:
        mutated_graph.add_module(_TARGET_IMPORTED)
    mutated_graph.add_import(importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED)

    # Act
    result = contract.check(mutated_graph, verbose=False)

    # Assert
    assert result.kept is False, (
        "実 pyproject.toml の medication_history 契約が "
        f"{_TARGET_EXEMPTION} の再注入を拒否できませんでした（免除が残っている可能性があります）。"
    )
    assert (_TARGET_IMPORTER, _TARGET_IMPORTED) in _extract_invalid_edges(result)


def test_checker_script_flags_reintroduced_issue_866_exemption_as_stale(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 検査スクリプトが現行構成を通過し、#866 免除の残存を stale 検出する。"""
    # Arrange
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    text_with_target_exemption = _inject_target_exemption_if_absent(pyproject_text)

    # Act
    current_violations = checker.check_application_import_contracts(
        pyproject_text, _APPLICATION_DIR, app_import_graph
    )
    reintroduced_violations = checker.check_application_import_contracts(
        text_with_target_exemption, _APPLICATION_DIR, app_import_graph
    )

    # Assert
    assert current_violations == [], (
        f"現行 pyproject.toml で検査スクリプト違反が発生しています: {current_violations}"
    )
    assert any(
        "stale" in violation and _TARGET_IMPORTER in violation and _TARGET_IMPORTED in violation
        for violation in reintroduced_violations
    ), (
        f"対象免除（{_TARGET_EXEMPTION}）を残した状態で検査スクリプトが stale exemption を"
        f"検出しませんでした（実グラフに対象 import が残存しています）: {reintroduced_violations}"
    )

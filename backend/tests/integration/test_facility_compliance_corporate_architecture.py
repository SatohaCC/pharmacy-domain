"""Issue #864: facility_compliance → corporate Application 非契約 import 是正の回帰・反証テスト。"""

import ast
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
_SERVICE_FILE_PATH = _BACKEND_ROOT / "app" / "application" / "facility_compliance" / "service.py"

_FACILITY_COMPLIANCE_SOURCE = "app.application.facility_compliance"
_FACILITY_COMPLIANCE_CONTRACT_NAME = (
    "Application facility_compliance context may only import identifiers and public "
    "contracts from other contexts"
)
_TARGET_IMPORTER = "app.application.facility_compliance.service"
_TARGET_IMPORTED = "app.application.corporate.ports"
_TARGET_EXEMPTION_EXPR = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"

_ALLOWED_STRUCTURAL_IGNORES = frozenset(
    {
        "app.** -> app.domain.*.identifiers",
        "app.** -> app.application.*.contracts",
        "app.** -> app.application.*.contracts.**",
    }
)


class _ApplicationImportChecker(Protocol):
    """検査スクリプト check_application_import_contracts の公開関数契約。"""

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


def _find_facility_compliance_contract(
    contracts: list[dict[str, object]],
) -> dict[str, object]:
    """facility_compliance コンテキストの Application forbidden 契約を 1 件特定する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden"
        and contract.get("source_modules") == [_FACILITY_COMPLIANCE_SOURCE]
    ]
    assert len(matched) == 1, (
        f"source_modules=[{_FACILITY_COMPLIANCE_SOURCE!r}] の契約が 1 件必要です"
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


def _is_allowed_corporate_boundary(imported: str) -> bool:
    """facility_compliance Application 層から corporate への許可済み公開境界か判定する。"""
    return (
        imported == "app.domain.corporate.identifiers"
        or imported == "app.application.corporate.contracts"
        or imported.startswith("app.application.corporate.contracts.")
    )


def _extract_contract_raw_blocks(pyproject_text: str) -> list[str]:
    """pyproject.toml から各 [[tool.importlinter.contracts]] 生テキストブロックを抽出する。"""
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    blocks: list[str] = []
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
        blocks.append(chunk)
    return blocks


def _find_facility_compliance_raw_block(pyproject_text: str) -> str:
    """facility_compliance 契約の生テキストブロックを 1 件特定する。"""
    matched_blocks: list[str] = []
    for block in _extract_contract_raw_blocks(pyproject_text):
        parsed = tomllib.loads(block)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if contract_list and contract_list[0].get("source_modules") == [
            _FACILITY_COMPLIANCE_SOURCE
        ]:
            matched_blocks.append(block)
    assert len(matched_blocks) == 1, (
        f"pyproject.toml から {_FACILITY_COMPLIANCE_SOURCE} 契約ブロックを"
        f" 1 件特定できませんでした（実測: {len(matched_blocks)} 件）。"
    )
    return matched_blocks[0]


def _ensure_864_exemption_present(pyproject_text: str) -> str:
    """facility_compliance 契約に #864 免除行が無い場合のみ再注入した TOML を返す。"""
    block = _find_facility_compliance_raw_block(pyproject_text)
    parsed = tomllib.loads(block)
    contract = parsed["tool"]["importlinter"]["contracts"][0]
    existing_ignores = [str(item) for item in (contract.get("ignore_imports") or [])]
    if _TARGET_EXEMPTION_EXPR in existing_ignores:
        return pyproject_text

    lines = pyproject_text.splitlines(keepends=True)
    name_line = f'name = "{_FACILITY_COMPLIANCE_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == name_line),
        None,
    )
    assert name_index is not None, f"契約名 {name_line!r} を持つブロックが見つかりません。"
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None, (
        f"{_FACILITY_COMPLIANCE_SOURCE} の ignore_imports が見つかりません。"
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
        f"{_FACILITY_COMPLIANCE_SOURCE} の ignore_imports 終了行がありません。"
    )
    lines.insert(closing_index, f'    "{_TARGET_EXEMPTION_EXPR}", # #864\n')
    return "".join(lines)


def _load_application_import_checker() -> _ApplicationImportChecker:
    """check-application-import-contracts.py を動的ロードする。"""
    script_path = (
        _REPO_ROOT
        / ".agents"
        / "skills"
        / "ddd-onion-bestpractices"
        / "scripts"
        / "check-application-import-contracts.py"
    )
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_864", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(_ApplicationImportChecker, module)


def _collect_service_corporate_ports_ast_imports() -> list[tuple[int, str]]:
    """facility_compliance/service.py の AST から corporate.ports への import 文を列挙する。"""
    source = _SERVICE_FILE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(_SERVICE_FILE_PATH))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == _TARGET_IMPORTED or alias.name.startswith(f"{_TARGET_IMPORTED}."):
                    found.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0:
                if module == _TARGET_IMPORTED or module.startswith(f"{_TARGET_IMPORTED}."):
                    found.append((node.lineno, module))
                elif module == "app.application.corporate":
                    for alias in node.names:
                        if alias.name == "ports":
                            found.append((node.lineno, f"{module}.{alias.name}"))
            elif node.level == 2:
                # backend/app/application/facility_compliance/service.py から 2 階層上は
                # app.application を指す。
                if module == "corporate.ports" or module.startswith("corporate.ports."):
                    found.append((node.lineno, f"..{module}"))
                elif module == "corporate":
                    for alias in node.names:
                        if alias.name == "ports":
                            found.append((node.lineno, "..corporate.ports"))
    return found


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_facility_compliance_service_does_not_import_corporate_ports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: facility_compliance.service から corporate.ports への直接 import が無い。"""
    direct_imports = app_import_graph.find_modules_directly_imported_by(_TARGET_IMPORTER)
    ast_imports = _collect_service_corporate_ports_ast_imports()

    assert _TARGET_IMPORTED not in direct_imports, (
        f"{_TARGET_IMPORTER} が {_TARGET_IMPORTED} を直接 import しています。"
    )
    assert ast_imports == [], (
        f"service.py の AST に {_TARGET_IMPORTED} への import 文が残っています: {ast_imports}"
    )


def test_facility_compliance_application_imports_from_corporate_are_limited_to_public_boundaries(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: facility_compliance 配下から corporate への直接 import は公開境界のみ。"""
    disallowed_edges: list[tuple[str, str]] = []
    fc_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _FACILITY_COMPLIANCE_SOURCE
        or module.startswith(f"{_FACILITY_COMPLIANCE_SOURCE}.")
    )
    assert fc_modules, f"{_FACILITY_COMPLIANCE_SOURCE} 配下のモジュールが見つかりません。"

    for importer in fc_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            is_corporate_module = (
                imported == "app.application.corporate"
                or imported.startswith("app.application.corporate.")
                or imported == "app.domain.corporate"
                or imported.startswith("app.domain.corporate.")
            )
            if is_corporate_module and not _is_allowed_corporate_boundary(imported):
                disallowed_edges.append((importer, imported))

    assert disallowed_edges == [], (
        "facility_compliance Application 層から corporate への許可外直接 import が残っています: "
        f"{disallowed_edges}"
    )


def test_facility_compliance_importlinter_contract_passes_without_864_exemption(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: #864 免除を除いた import-linter 契約で実グラフが通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract_config = copy.deepcopy(_find_facility_compliance_contract(contracts))
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    contract_config["ignore_imports"] = [
        str(entry) for entry in raw_ignores if str(entry) != _TARGET_EXEMPTION_EXPR
    ]
    contract = _build_forbidden_contract(session_options, contract_config)

    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        f"#864 免除なしで facility_compliance 契約が失敗しました: {result.metadata}"
    )


def test_pyproject_removes_864_exemption_and_adds_no_corporate_exemption() -> None:
    """AC-02 / INV-C1: pyproject.toml から #864 免除行と追跡コメントが削除され新規免除も無い。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    fc_contract = _find_facility_compliance_contract(contracts)
    raw_fc_ignores = fc_contract.get("ignore_imports") or []
    assert isinstance(raw_fc_ignores, list)
    fc_ignores = [str(entry) for entry in raw_fc_ignores]

    remaining_corporate_exemptions: list[str] = []
    for contract in contracts:
        raw_ignores = contract.get("ignore_imports") or []
        if not isinstance(raw_ignores, list):
            continue
        for raw_entry in raw_ignores:
            expr = str(raw_entry)
            if _is_structural_allowance(expr):
                continue
            parts = [part.strip() for part in expr.split("->")]
            if len(parts) != 2:
                continue
            importer, imported = parts
            is_fc_importer = importer == _FACILITY_COMPLIANCE_SOURCE or importer.startswith(
                f"{_FACILITY_COMPLIANCE_SOURCE}."
            )
            is_corporate_imported = (
                imported == "app.application.corporate"
                or imported.startswith("app.application.corporate.")
                or imported == "app.domain.corporate"
                or imported.startswith("app.domain.corporate.")
            )
            if is_fc_importer and is_corporate_imported:
                remaining_corporate_exemptions.append(expr)

    fc_raw_block = _find_facility_compliance_raw_block(pyproject_text)
    has_tracking_864_comment = re.search(r"#864(?![0-9A-Za-z_])", fc_raw_block) is not None

    assert _TARGET_EXEMPTION_EXPR not in fc_ignores, (
        f"pyproject.toml に {_TARGET_EXEMPTION_EXPR!r} の免除行が残っています。"
    )
    assert remaining_corporate_exemptions == [], (
        "pyproject.toml に facility_compliance → corporate の個別免除が残っています: "
        f"{remaining_corporate_exemptions}"
    )
    assert not has_tracking_864_comment, (
        "pyproject.toml の facility_compliance 契約に追跡コメント #864 が残っています。"
    )


def test_importlinter_contract_rejects_reintroduced_service_to_corporate_ports_import(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / AC-02 / INV-T1: 免除削除後の実契約は対象違反の再注入を import-linter で拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_facility_compliance_contract(contracts),
    )
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        f"実 pyproject.toml の契約が再注入した違反 {_TARGET_EXEMPTION_EXPR!r} を"
        "拒否しませんでした（免除削除漏れまたは契約弱化の疑い）。"
    )
    assert (_TARGET_IMPORTER, _TARGET_IMPORTED) in _extract_invalid_edges(result)


def test_checker_script_reports_stale_exemption_if_864_exemption_remains(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 864 免除が残存すると検査スクリプトが stale exemption として検出する。"""
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    application_dir = _BACKEND_ROOT / "app" / "application"
    text_with_exemption = _ensure_864_exemption_present(pyproject_text)

    actual_violations = checker.check_application_import_contracts(
        pyproject_text,
        application_dir,
        app_import_graph,
    )
    stale_violations = checker.check_application_import_contracts(
        text_with_exemption,
        application_dir,
        app_import_graph,
    )

    assert actual_violations == [], (
        f"実 pyproject.toml に Application 契約違反があります: {actual_violations}"
    )
    stale_matches = [
        violation
        for violation in stale_violations
        if "stale" in violation and _TARGET_IMPORTER in violation and _TARGET_IMPORTED in violation
    ]
    assert len(stale_matches) == 1, (
        f"免除行 {_TARGET_EXEMPTION_EXPR!r} の残存が stale exemption として"
        f" 1 件検出される必要があります（実測違反: {stale_violations}）。"
    )

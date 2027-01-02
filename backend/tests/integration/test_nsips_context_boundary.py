"""Issue #978: NSIPS 取込台帳コンテキスト（domain/nsips・application/nsips）境界検証テスト。

対象: AC-01・AC-02・AC-05・AC-06 および INV-T1（import-linter 契約反証）。
"""

import ast
import copy
import tomllib
from pathlib import Path

import check_application_import_contracts as checker
import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_APP_DIR = _BACKEND_ROOT / "app"
_DOMAIN_NSIPS_DIR = _APP_DIR / "domain" / "nsips"
_DOMAIN_MH_DIR = _APP_DIR / "domain" / "medication_history"
_APPLICATION_DIR = _APP_DIR / "application"
_APP_NSIPS_DIR = _APPLICATION_DIR / "nsips"
_APP_MH_DIR = _APPLICATION_DIR / "medication_history"
_INFRA_NSIPS_DIR = _APP_DIR / "infrastructure" / "nsips"
_GLOSSARY_PATH = _REPO_ROOT / "docs" / "pharmacy" / "05-pharmaceutical-care" / "glossary.md"

_NSIPS_CONTRACT_SOURCE = "app.application.nsips"
_NSIPS_CONTRACT_NAME = (
    "Application nsips context may only import identifiers and public contracts from other contexts"
)
_DOMAIN_CONTEXTS_CONTRACT_NAME = (
    "Domain contexts may only import identifiers from other domain contexts"
)

_MOVED_DOMAIN_TYPES: dict[str, tuple[str, ...]] = {
    "identifiers.py": ("NsipsImportFileId",),
    "primitives.py": ("NsipsFileName", "NsipsFileId", "NsipsFailureReason"),
    "value_objects.py": ("NsipsOperation", "NsipsImportStatus"),
    "entities.py": ("NsipsImportFile",),
}
_RETAINED_MH_NSIPS_TYPES: dict[str, tuple[str, ...]] = {
    "primitives.py": ("NsipsReceiptVersion",),
    "value_objects.py": ("NsipsChangePolicy", "NsipsDifferenceConfirmation"),
}
_MOVED_SERVICE_METHODS = (
    "import_reception",
    "import_csv_reception",
    "get_nsips_import_file",
    "reprocess_nsips_import_file",
)
_RETAINED_MH_NSIPS_METHODS = (
    "record_nsips_change",
    "reconfirm_nsips_difference",
)
_MOVED_LEDGER_REPO_METHODS = (
    "add_nsips_import_file",
    "update_nsips_import_file",
    "get_nsips_import_file",
    "get_nsips_import_file_by_key",
    "find_newer_applied_target",
)


def _top_level_class_names(path: Path) -> set[str]:
    """指定 Python ファイルのトップレベルクラス定義名を返す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {node.name for node in tree.body if isinstance(node, ast.ClassDef)}


def _top_level_function_names(path: Path) -> set[str]:
    """指定 Python ファイルのトップレベル関数定義名を返す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _class_method_names(path: Path, class_name: str) -> set[str]:
    """指定クラスに定義されたメソッド名を返す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return {
                member.name
                for member in node.body
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
    raise AssertionError(f"{path} にクラス {class_name} が定義されていません。")


def _imported_modules(path: Path) -> set[str]:
    """指定 Python ファイルが直接 import しているモジュール名一覧を返す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter が受け取る文字列表現へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_importlinter_config() -> tuple[dict[str, object], list[dict[str, object]]]:
    """backend/pyproject.toml から [tool.importlinter] のセッション設定と契約一覧を読み込む。"""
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


def _find_contract_by_name(contracts: list[dict[str, object]], name: str) -> dict[str, object]:
    """指定名の import-linter 契約を 1 件特定する。"""
    matched = [contract for contract in contracts if contract.get("name") == name]
    assert len(matched) == 1, f"契約 {name!r} が 1 件定義されている必要があります。"
    return matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    """TOML 契約定義から ForbiddenContract 実体を生成する。"""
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
    """ContractCheck.metadata['invalid_chains'] から違反エッジを抽出する。"""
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


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """実アプリの grimp import グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_ac01_nsips_domain_types_moved_out_of_medication_history() -> None:
    """AC-01: 台帳固有 7 型が domain/nsips/ にあり medication_history/ から消えている。"""
    assert _DOMAIN_NSIPS_DIR.is_dir(), "backend/app/domain/nsips/ ディレクトリが存在しません。"

    for filename, expected_types in _MOVED_DOMAIN_TYPES.items():
        nsips_file = _DOMAIN_NSIPS_DIR / filename
        mh_file = _DOMAIN_MH_DIR / filename
        assert nsips_file.is_file(), f"domain/nsips/{filename} が存在しません。"
        nsips_classes = _top_level_class_names(nsips_file)
        mh_classes = _top_level_class_names(mh_file)
        for type_name in expected_types:
            assert type_name in nsips_classes, (
                f"{type_name} が domain/nsips/{filename} にありません。"
            )
            assert type_name not in mh_classes, (
                f"{type_name} が domain/medication_history/{filename} に残存しています。"
            )

    for filename, retained_types in _RETAINED_MH_NSIPS_TYPES.items():
        mh_classes = _top_level_class_names(_DOMAIN_MH_DIR / filename)
        for type_name in retained_types:
            assert type_name in mh_classes, (
                f"CareEvent 側概念 {type_name} が domain/medication_history/{filename} に"
                "残っていません。"
            )

    glossary_text = _GLOSSARY_PATH.read_text(encoding="utf-8")
    for filename, expected_types in _MOVED_DOMAIN_TYPES.items():
        for type_name in expected_types:
            assert f"`{type_name}`" in glossary_text
            assert f"`nsips/{filename}`" in glossary_text, (
                f"用語集で {type_name} の配置欄が nsips/{filename} へ更新されていません。"
            )


def test_ac02_filename_parser_in_infrastructure_and_application_has_protocols_only() -> None:
    """AC-02: ファイル名判定は infrastructure/nsips/ にあり application 層は Protocol のみ。"""
    nsips_reception = _APP_NSIPS_DIR / "reception.py"
    mh_reception = _APP_MH_DIR / "reception.py"
    infra_filename = _INFRA_NSIPS_DIR / "filename.py"

    assert nsips_reception.is_file(), "application/nsips/reception.py が存在しません。"
    assert not mh_reception.exists(), (
        "application/medication_history/reception.py が残存しています。"
    )

    reception_funcs = _top_level_function_names(nsips_reception)
    reception_classes = _top_level_class_names(nsips_reception)
    assert "parse_nsips_file_name" not in reception_funcs, (
        "application/nsips/reception.py にファイル名判定の実ロジックが残っています。"
    )
    assert "ReceptionFileNameParser" not in reception_classes, (
        "application/nsips/reception.py に既定パーサ実装が残っています。"
    )
    assert {"ParsedNsipsFileName", "NsipsFileNameParser", "ReceptionParser", "NsipsCsvParser"} <= (
        reception_classes
    )

    infra_imports = _imported_modules(infra_filename)
    assert not any(mod.startswith("app.application.medication_history") for mod in infra_imports), (
        f"infrastructure/nsips/filename.py が medication_history へ依存しています: {infra_imports}"
    )
    assert "parse_nsips_file_name" in _top_level_function_names(infra_filename)
    assert "DefaultNsipsFileNameParser" in _top_level_class_names(infra_filename)
    assert "app.domain.nsips.primitives" in infra_imports, (
        "infrastructure/nsips/filename.py が domain/nsips/primitives.py を使って検証していません。"
    )

    for py_file in _APP_NSIPS_DIR.glob("*.py"):
        imports = _imported_modules(py_file)
        assert not any(mod.startswith("app.infrastructure") for mod in imports), (
            f"{py_file} が infrastructure 層へ依存しています: {imports}"
        )


def test_ac05_nsips_only_references_medication_history_identifiers_and_contracts(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-05: NSIPS から薬歴内部への直接参照がなく、import-linter 契約が網羅されている。"""
    domain_nsips_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == "app.domain.nsips" or module.startswith("app.domain.nsips.")
    )
    app_nsips_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _NSIPS_CONTRACT_SOURCE or module.startswith(f"{_NSIPS_CONTRACT_SOURCE}.")
    )
    assert domain_nsips_modules, "app.domain.nsips モジュールが import グラフに存在しません。"
    assert app_nsips_modules, "app.application.nsips モジュールが import グラフに存在しません。"

    for importer in domain_nsips_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported.startswith("app.domain.medication_history"):
                assert imported == "app.domain.medication_history.identifiers", (
                    f"domain/nsips から薬歴の identifiers 以外へ直接依存しています: "
                    f"{importer} -> {imported}"
                )

    for importer in app_nsips_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported.startswith("app.domain.medication_history"):
                assert imported == "app.domain.medication_history.identifiers", (
                    f"application/nsips から薬歴 Domain の identifiers 以外へ依存しています: "
                    f"{importer} -> {imported}"
                )
            if imported.startswith("app.application.medication_history"):
                assert imported == "app.application.medication_history.contracts", (
                    f"application/nsips から薬歴 Application の contracts 以外へ依存しています: "
                    f"{importer} -> {imported}"
                )

    session_options, contracts = _load_importlinter_config()
    nsips_contract_config = _find_contract_by_name(contracts, _NSIPS_CONTRACT_NAME)
    nsips_contract = _build_forbidden_contract(session_options, nsips_contract_config)
    result = nsips_contract.check(copy.deepcopy(app_import_graph), verbose=False)
    assert result.kept is True, (
        f"app.application.nsips の import-linter 契約が違反しました: "
        f"{sorted(_extract_invalid_edges(result))}"
    )

    checker_violations = checker.check_application_import_contracts(
        _PYPROJECT_PATH.read_text(encoding="utf-8"),
        _APPLICATION_DIR,
        copy.deepcopy(app_import_graph),
    )
    assert checker_violations == [], (
        f"Application import 契約網羅検査で違反が発生しました: {checker_violations}"
    )


@pytest.mark.parametrize(
    ("contract_name", "importer", "imported"),
    [
        (
            _DOMAIN_CONTEXTS_CONTRACT_NAME,
            "app.domain.nsips.entities",
            "app.domain.medication_history.entities",
        ),
        (
            _NSIPS_CONTRACT_NAME,
            "app.application.nsips.service",
            "app.domain.medication_history.entities",
        ),
        (
            _NSIPS_CONTRACT_NAME,
            "app.application.nsips.service",
            "app.application.medication_history.ports",
        ),
    ],
)
def test_ac05_falsification_importlinter_rejects_nsips_to_medication_history_internals(
    app_import_graph: grimp.ImportGraph,
    contract_name: str,
    importer: str,
    imported: str,
) -> None:
    """AC-05 / INV-T1: NSIPS → 薬歴内部への禁止 import を注入すると実契約が拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_contract_by_name(contracts, contract_name),
    )
    assert importer in app_import_graph.modules, (
        f"検証対象モジュール {importer} が実アプリに存在しません。"
    )
    assert imported in app_import_graph.modules, (
        f"禁止先モジュール {imported} が実アプリに存在しません。"
    )
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=importer, imported=imported)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        f"契約 {contract_name!r} が {importer} -> {imported} を拒否しません。"
    )
    assert (importer, imported) in _extract_invalid_edges(result)


def test_ac06_nsips_application_service_separated_from_medication_history() -> None:
    """AC-06: 取込・台帳・再処理が application/nsips/ にあり薬歴側から消えている。"""
    nsips_service_file = _APP_NSIPS_DIR / "service.py"
    nsips_contracts_file = _APP_NSIPS_DIR / "contracts.py"
    nsips_ports_file = _APP_NSIPS_DIR / "ports.py"
    mh_service_file = _APP_MH_DIR / "service.py"
    mh_ports_file = _APP_MH_DIR / "ports.py"

    assert nsips_service_file.is_file(), "application/nsips/service.py が存在しません。"
    assert nsips_contracts_file.is_file(), "application/nsips/contracts.py が存在しません。"
    assert nsips_ports_file.is_file(), "application/nsips/ports.py が存在しません。"

    nsips_service_methods = _class_method_names(nsips_service_file, "NsipsImportService")
    mh_service_methods = _class_method_names(mh_service_file, "MedicationHistoryService")
    mh_repo_methods = _class_method_names(mh_ports_file, "MedicationHistoryRepository")

    for method in _MOVED_SERVICE_METHODS:
        assert method in nsips_service_methods, (
            f"NsipsImportService に {method} が定義されていません。"
        )
        assert method not in mh_service_methods, (
            f"MedicationHistoryService に台帳処理 {method} が残存しています。"
        )

    for method in _RETAINED_MH_NSIPS_METHODS:
        assert method in mh_service_methods, (
            f"CareEvent 操作 {method} が MedicationHistoryService に残っていません。"
        )

    for method in _MOVED_LEDGER_REPO_METHODS:
        assert method not in mh_repo_methods, (
            f"MedicationHistoryRepository に台帳メソッド {method} が残存しています。"
        )

    assert "NsipsImportPort" in _top_level_class_names(nsips_contracts_file)
    assert "NsipsImportFileRepository" in _top_level_class_names(nsips_ports_file)
    assert "NsipsUnitOfWork" in _top_level_class_names(nsips_ports_file)

    ledger_repo_methods = _class_method_names(nsips_ports_file, "NsipsImportFileRepository")
    assert "find_newer_applied_target" in ledger_repo_methods, (
        "NsipsImportFileRepository に find_newer_applied_target が定義されていません。"
    )
    assert "find_active_applied_nsips_registration" not in ledger_repo_methods, (
        "NsipsImportFileRepository に旧 find_active_applied_nsips_registration が残存しています。"
    )
    gateway_methods = _class_method_names(nsips_ports_file, "NsipsCareReceptionGateway")
    assert {"lookup_csv_patient", "find_reception"} <= gateway_methods, (
        "NsipsCareReceptionGateway に lookup_csv_patient / find_reception が定義されていません。"
    )
    assert "get_event_summary_by_receipt" not in gateway_methods, (
        "NsipsCareReceptionGateway に旧 get_event_summary_by_receipt が残存しています。"
    )

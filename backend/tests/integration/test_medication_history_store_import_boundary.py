"""Issue #867: medication_history -> store（Domain 非ID）import 境界是正の検証テスト。"""

import copy
import importlib.util
import re
import sys
import tomllib
from datetime import timedelta, timezone
from pathlib import Path
from typing import Protocol, cast

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

import app.domain.foundation.value_objects as foundation_vo
import app.domain.store.value_objects as store_vo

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

_MH_SOURCE = "app.application.medication_history"
_MH_CONTRACT_NAME = (
    "Application medication_history context may only import identifiers and public "
    "contracts from other contexts"
)
_TARGET_IMPORTER = "app.application.medication_history.service"
_TARGET_IMPORTED = "app.domain.store.value_objects"
_TARGET_EXEMPTION_EXPR = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"
_STORE_DOMAIN_ROOT = "app.domain.store"
_ALLOWED_STORE_DOMAIN_MODULE = "app.domain.store.identifiers"


class _ApplicationImportChecker(Protocol):
    """Application import 契約検査スクリプトの公開関数プロトコル。"""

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


def _find_medication_history_contract(contracts: list[dict[str, object]]) -> dict[str, object]:
    """medication_history コンテキストの forbidden 契約を 1 件特定する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden" and contract.get("source_modules") == [_MH_SOURCE]
    ]
    assert len(matched) == 1, (
        f"source_modules=[{_MH_SOURCE!r}] を持つ Application 契約が "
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


def _is_store_domain_non_identifier_module(module_name: str) -> bool:
    """app.domain.store 配下のうち identifiers 以外のモジュールか判定する。"""
    if module_name == _STORE_DOMAIN_ROOT:
        return True
    return (
        module_name.startswith(f"{_STORE_DOMAIN_ROOT}.")
        and module_name != _ALLOWED_STORE_DOMAIN_MODULE
    )


def _is_store_domain_non_identifier_exemption(expression: str) -> bool:
    """免除式が app.domain.store の非 identifiers モジュールを対象としているか判定する。"""
    parts = [part.strip() for part in expression.split("->")]
    if len(parts) != 2:
        return False
    return _is_store_domain_non_identifier_module(parts[1])


def _extract_medication_history_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から medication_history 契約の生テキストブロックを抽出する。"""
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    matched_blocks: list[str] = []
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
        if contract_list and contract_list[0].get("source_modules") == [_MH_SOURCE]:
            matched_blocks.append(chunk)
    assert len(matched_blocks) == 1, (
        f"pyproject.toml から medication_history 契約ブロックを 1 件特定できませんでした"
        f"（実測: {len(matched_blocks)} 件）。"
    )
    return matched_blocks[0]


def _ensure_issue_867_exemption_in_pyproject(pyproject_text: str) -> str:
    """medication_history 契約に Issue #867 の厳密免除が 1 件含まれる TOML テキストを返す。"""
    raw_block = _extract_medication_history_contract_raw_block(pyproject_text)
    parsed = tomllib.loads(raw_block)
    ignores = parsed["tool"]["importlinter"]["contracts"][0].get("ignore_imports", [])
    if _TARGET_EXEMPTION_EXPR in ignores:
        return pyproject_text

    lines = pyproject_text.splitlines(keepends=True)
    contract_name_line = f'name = "{_MH_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == contract_name_line),
        None,
    )
    assert name_index is not None, f"契約名 {contract_name_line!r} が見つかりません。"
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
        "medication_history 契約の ignore_imports 終了行が見つかりません。"
    )
    lines.insert(closing_index, f'    "{_TARGET_EXEMPTION_EXPR}", # #867\n')
    return "".join(lines)


def _load_application_import_checker() -> _ApplicationImportChecker:
    """check-application-import-contracts.py を動的ロードする。"""
    module_name = "check_application_import_contracts_issue_867"
    spec = importlib.util.spec_from_file_location(module_name, _CHECKER_SCRIPT_PATH)
    assert spec is not None and spec.loader is not None, (
        f"検査スクリプトを読み込めません: {_CHECKER_SCRIPT_PATH}"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    assert callable(getattr(module, "check_application_import_contracts", None)), (
        "検査スクリプトに check_application_import_contracts 関数が見つかりません。"
    )
    return cast(_ApplicationImportChecker, module)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_medication_history_application_has_no_non_identifier_store_domain_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """TC-01 (AC-01 / INV-C1): 薬歴 Application 配下に store Domain 非ID import がない。"""
    mh_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _MH_SOURCE or module.startswith(f"{_MH_SOURCE}.")
    )
    assert mh_modules, f"{_MH_SOURCE} 配下のモジュールがグラフから検出されませんでした。"

    forbidden_edges = [
        (importer, imported)
        for importer in mh_modules
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer))
        if _is_store_domain_non_identifier_module(imported)
    ]

    assert forbidden_edges == [], (
        "app.application.medication_history 配下に app.domain.store の identifiers 以外への"
        f"直接 import が残存しています: {forbidden_edges}"
    )


def test_medication_history_importlinter_contract_passes_without_issue_867_exemption(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """TC-02 (AC-01 / INV-T1): #867 免除を除いた import-linter 契約が実グラフで通過する。"""
    session_options, contracts = _load_importlinter_config()
    contract_config = copy.deepcopy(_find_medication_history_contract(contracts))
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    contract_config["ignore_imports"] = [
        entry for entry in raw_ignores if not _is_store_domain_non_identifier_exemption(str(entry))
    ]
    contract = _build_forbidden_contract(session_options, contract_config)

    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "#867 の免除を除いた medication_history 契約が実グラフで失敗しました。"
        f"違反エッジ: {sorted(_extract_invalid_edges(result))}"
    )


def test_pyproject_removes_issue_867_store_exemption_and_tracking_comment() -> None:
    """TC-03 (AC-02 / INV-C1): pyproject.toml から #867 免除行と追跡コメントが削除されている。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    contract_config = _find_medication_history_contract(contracts)
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)

    remaining_store_exemptions = [
        str(entry) for entry in raw_ignores if _is_store_domain_non_identifier_exemption(str(entry))
    ]
    raw_block = _extract_medication_history_contract_raw_block(pyproject_text)
    remaining_867_comments = [
        line.strip()
        for line in raw_block.splitlines()
        if re.search(r"#867(?![0-9A-Za-z_])", line) is not None
    ]

    assert remaining_store_exemptions == [], (
        "backend/pyproject.toml の medication_history 契約に "
        f"store Domain 非ID免除が残っています: {remaining_store_exemptions}"
    )
    assert remaining_867_comments == [], (
        "backend/pyproject.toml の medication_history 契約に #867 追跡コメントが残っています: "
        f"{remaining_867_comments}"
    )


def test_actual_pyproject_contract_rejects_reintroduced_issue_867_import(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """TC-04 (AC-01/02 / INV-T1): 現行 pyproject.toml 契約が #867 違反再導入を拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(
        session_options,
        _find_medication_history_contract(contracts),
    )
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        "現行 backend/pyproject.toml の medication_history 契約が "
        f"{_TARGET_EXEMPTION_EXPR} を違反として拒否しません（免除が残存しています）。"
    )
    assert (_TARGET_IMPORTER, _TARGET_IMPORTED) in _extract_invalid_edges(result)


def test_checker_script_detects_stale_exemption_if_issue_867_exemption_is_left_behind(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """TC-05 (AC-02 / INV-T1): import 解消後に #867 免除を残すと検査器が stale 検出する。"""
    checker = _load_application_import_checker()
    actual_pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    pyproject_with_867 = _ensure_issue_867_exemption_in_pyproject(actual_pyproject_text)

    stale_violations = checker.check_application_import_contracts(
        pyproject_with_867,
        _APPLICATION_DIR,
        copy.deepcopy(app_import_graph),
    )
    actual_violations = checker.check_application_import_contracts(
        actual_pyproject_text,
        _APPLICATION_DIR,
        copy.deepcopy(app_import_graph),
    )

    matching_stale = [
        violation
        for violation in stale_violations
        if "stale" in violation and _TARGET_IMPORTER in violation and _TARGET_IMPORTED in violation
    ]
    assert matching_stale, (
        "#867 の免除を残した状態で検査スクリプトを実行しても stale exemption が検出されませんでした"
        f"（実グラフに禁止 import が残存しています）。検出結果: {stale_violations}"
    )
    assert actual_violations == [], (
        f"実 pyproject.toml と実グラフの契約検査で違反が発生しました: {actual_violations}"
    )


def test_japan_time_is_promoted_to_domain_foundation_and_reexported_by_store() -> None:
    """TC-06 (AC-01 / AC-03): JAPAN_TIME が foundation へ昇格し store から互換再公開される。"""
    foundation_japan_time: object = getattr(foundation_vo, "JAPAN_TIME", None)
    store_japan_time: object = getattr(store_vo, "JAPAN_TIME", None)

    assert isinstance(foundation_japan_time, timezone), (
        "app.domain.foundation.value_objects.JAPAN_TIME が timezone 定数として定義されていません。"
    )
    assert foundation_japan_time.utcoffset(None) == timedelta(hours=9)
    assert foundation_japan_time.tzname(None) == "JST"
    assert store_japan_time is foundation_japan_time, (
        "app.domain.store.value_objects.JAPAN_TIME は既存互換のため "
        "app.domain.foundation.value_objects.JAPAN_TIME と同一オブジェクトを"
        "再公開する必要があります。"
    )

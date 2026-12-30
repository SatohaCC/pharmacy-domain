"""Issue #874: staff → store（Domain 非 ID）import 是正の境界検証テスト。"""

from __future__ import annotations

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

import app.domain.foundation.value_objects as foundation_value_objects
import app.domain.store.value_objects as store_value_objects
from app.application.staff.schedule_service import StaffScheduleRepository
from app.infrastructure.persistence.staff_schedule_repository import (
    SqlAlchemyStaffScheduleRepository,
)

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"

_STAFF_CONTRACT_NAME = (
    "Application staff context may only import identifiers and public contracts from other contexts"
)
_TARGET_IMPORTED = "app.domain.store.value_objects"
_TARGET_IMPORTERS = (
    "app.application.staff.appointment_service",
    "app.application.staff.attendance_service",
    "app.application.staff.family_pharmacist_service",
    "app.application.staff.leave_service",
    "app.application.staff.professional_development_service",
    "app.application.staff.schedule_service",
    "app.application.staff.service",
    "app.application.staff.statutory_post_service",
)
_TARGET_PAIRS: frozenset[tuple[str, str]] = frozenset(
    (importer, _TARGET_IMPORTED) for importer in _TARGET_IMPORTERS
)
_TARGET_EXEMPTION_EXPRS: frozenset[str] = frozenset(
    f"{importer} -> {_TARGET_IMPORTED}" for importer in _TARGET_IMPORTERS
)
# stale exemption 反証で残置する代表 1 件（schedule_service）。
_TARGET_IMPORTER = "app.application.staff.schedule_service"
_TARGET_EXEMPTION_EXPR = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"

# Issue #874 着手時点で staff 契約に存在する他グループ（#870/#871/#875/#876 等）の個別免除。
# 他グループの是正で減ることは許容し、新規免除の追加のみを検出する。
_PREEXISTING_OTHER_STAFF_EXEMPTIONS: frozenset[tuple[str, str]] = frozenset(
    {
        # auth の Application 非契約（#870）
        ("app.application.staff.ports", "app.application.auth.ports"),
        ("app.application.staff.regulatory_notice_service", "app.application.auth.ports"),
        ("app.application.staff.service", "app.application.auth.ports"),
        # auth の Domain 非 ID（#871）
        ("app.application.staff.appointment_service", "app.domain.auth.value_objects"),
        ("app.application.staff.family_pharmacist_service", "app.domain.auth.value_objects"),
        ("app.application.staff.ports", "app.domain.auth.repositories"),
        ("app.application.staff.professional_development_service", "app.domain.auth.value_objects"),
        ("app.application.staff.regulatory_notice_service", "app.domain.auth.value_objects"),
        ("app.application.staff.schedule_service", "app.domain.auth.value_objects"),
        ("app.application.staff.service", "app.domain.auth.entities"),
        ("app.application.staff.service", "app.domain.auth.exceptions"),
        ("app.application.staff.service", "app.domain.auth.primitives"),
        ("app.application.staff.service", "app.domain.auth.value_objects"),
        ("app.application.staff.statutory_post_service", "app.domain.auth.entities"),
        # store の Application 非契約（#873）
        ("app.application.staff.schedule_service", "app.application.store.mappers"),
        ("app.application.staff.schedule_service", "app.application.store.operation_mappers"),
        ("app.application.staff.schedule_service", "app.application.store.operation_ports"),
        # tenant_access の Application 非契約（#875）
        ("app.application.staff.appointment_service", "app.application.tenant_access.service"),
        ("app.application.staff.ports", "app.application.tenant_access.ports"),
        ("app.application.staff.schedule_service", "app.application.tenant_access.ports"),
        ("app.application.staff.service", "app.application.tenant_access.service"),
        ("app.application.staff.statutory_post_service", "app.application.tenant_access.service"),
        # tenant_access の Domain 非 ID（#876）
        ("app.application.staff.appointment_service", "app.domain.tenant_access.entities"),
        ("app.application.staff.appointment_service", "app.domain.tenant_access.value_objects"),
        ("app.application.staff.schedule_service", "app.domain.tenant_access.value_objects"),
        ("app.application.staff.service", "app.domain.tenant_access.entities"),
        ("app.application.staff.service", "app.domain.tenant_access.value_objects"),
        ("app.application.staff.statutory_post_service", "app.domain.tenant_access.value_objects"),
    }
)


class _ApplicationImportCheckerModule(Protocol):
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


def _find_staff_contract(contracts: list[dict[str, object]]) -> dict[str, object]:
    """Application staff コンテキスト契約を 1 件特定する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("name") == _STAFF_CONTRACT_NAME
        and contract.get("type") == "forbidden"
        and contract.get("source_modules") == ["app.application.staff"]
    ]
    assert len(matched) == 1, (
        f"staff コンテキスト契約が 1 件定義されている必要があります（実測: {len(matched)} 件）。"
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
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.staff)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_staff_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から staff コンテキスト契約の生テキストブロックを抽出する。"""
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    matched_blocks: list[str] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(pyproject_text)
        lines = pyproject_text[start:end].splitlines(keepends=True)
        cut = len(lines)
        for line_index, line in enumerate(lines[1:], start=1):
            stripped = line.lstrip()
            if stripped.startswith("[") and not stripped.startswith(
                "[[tool.importlinter.contracts]]"
            ):
                cut = line_index
                break
        block = "".join(lines[:cut])
        parsed = tomllib.loads(block)
        contract_list = parsed.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if contract_list and contract_list[0].get("name") == _STAFF_CONTRACT_NAME:
            matched_blocks.append(block)
    assert len(matched_blocks) == 1, (
        f"pyproject.toml から staff 契約ブロックを 1 件特定できませんでした"
        f"（実測: {len(matched_blocks)} 件）。"
    )
    return matched_blocks[0]


def _ensure_issue_874_exemption(pyproject_text: str) -> str:
    """staff 契約の ignore_imports に #874 の免除行が含まれるテキストを返す。"""
    lines = pyproject_text.splitlines(keepends=True)
    name_line = f'name = "{_STAFF_CONTRACT_NAME}"'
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
    assert ignores_index is not None, "staff 契約の ignore_imports が見つかりません。"
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None, "staff 契約の ignore_imports 終了行が見つかりません。"

    existing_block = "".join(lines[ignores_index : closing_index + 1])
    if _TARGET_EXEMPTION_EXPR in existing_block:
        return pyproject_text

    lines.insert(closing_index, f'    "{_TARGET_EXEMPTION_EXPR}", # #874\n')
    return "".join(lines)


def _load_application_import_checker() -> _ApplicationImportCheckerModule:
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
        "check_application_import_contracts_874", script_path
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


def test_staff_application_has_no_direct_import_to_store_domain_non_identifiers(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: staff から store Domain の identifiers 以外への直接 import がない。"""
    forbidden_edges: set[tuple[str, str]] = set()
    for importer in sorted(
        module
        for module in app_import_graph.modules
        if module == "app.application.staff" or module.startswith("app.application.staff.")
    ):
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported != "app.domain.store" and not imported.startswith("app.domain.store."):
                continue
            if imported == "app.domain.store.identifiers":
                continue
            forbidden_edges.add((importer, imported))

    assert forbidden_edges == set(), (
        "app.application.staff から app.domain.store の identifiers 以外への"
        f"直接 import が残っています: {sorted(forbidden_edges)}"
    )


def test_staff_importlinter_contract_passes_without_issue_874_exemptions(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: #874 免除 8 件を外した staff 契約で実グラフが import-linter を通過する。"""
    session_options, contracts = _load_importlinter_config()
    staff_config = dict(_find_staff_contract(contracts))
    raw_ignores = staff_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    staff_config["ignore_imports"] = [
        str(expr) for expr in raw_ignores if str(expr) not in _TARGET_EXEMPTION_EXPRS
    ]
    contract = _build_forbidden_contract(session_options, staff_config)

    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "#874 の免除なしで staff の import-linter 契約を通過できませんでした。"
        f"違反エッジ={sorted(_extract_invalid_edges(result))}"
    )


@pytest.mark.parametrize("target_importer", _TARGET_IMPORTERS)
def test_actual_staff_importlinter_contract_rejects_reintroduced_target_import(
    app_import_graph: grimp.ImportGraph,
    target_importer: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 実際の pyproject.toml 契約が対象 import の再混入を拒否する。"""
    session_options, contracts = _load_importlinter_config()
    contract = _build_forbidden_contract(session_options, _find_staff_contract(contracts))
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=target_importer, imported=_TARGET_IMPORTED)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        "pyproject.toml の staff 契約が対象 import の再混入を拒否していません"
        "（免除行が残っている可能性があります）。"
    )
    assert (target_importer, _TARGET_IMPORTED) in _extract_invalid_edges(result)


def test_pyproject_removes_issue_874_exemptions_and_adds_no_new_staff_exemptions() -> None:
    """AC-02 / INV-C1: pyproject.toml から #874 免除 8 件と追跡コメントが消え新規免除がない。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    staff_config = _find_staff_contract(contracts)
    raw_ignores = staff_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)

    strict_pairs: set[tuple[str, str]] = set()
    for raw_entry in raw_ignores:
        expr = str(raw_entry)
        if _is_structural_allowance(expr):
            continue
        parts = [part.strip() for part in expr.split("->")]
        assert len(parts) == 2 and parts[0] and parts[1], f"個別免除の形式が不正です: {expr!r}"
        strict_pairs.add((parts[0], parts[1]))

    remaining_target_exemptions = strict_pairs & _TARGET_PAIRS
    assert remaining_target_exemptions == set(), (
        f"pyproject.toml に #874 の免除行が残っています: {sorted(remaining_target_exemptions)}"
    )
    store_domain_exemptions = {
        pair
        for pair in strict_pairs
        if pair[1] == "app.domain.store" or pair[1].startswith("app.domain.store.")
    }
    assert store_domain_exemptions == set(), (
        f"store Domain 向けの個別免除が残っています: {sorted(store_domain_exemptions)}"
    )
    unexpected_exemptions = strict_pairs - _PREEXISTING_OTHER_STAFF_EXEMPTIONS
    assert unexpected_exemptions == set(), (
        f"staff 契約に既存追跡グループ外の新規免除が追加されています: "
        f"{sorted(unexpected_exemptions)}"
    )

    staff_block = _extract_staff_contract_raw_block(pyproject_text)
    assert re.search(r"#874(?![0-9A-Za-z_])", staff_block) is None, (
        "pyproject.toml の staff 契約ブロックに #874 の追跡コメントが残っています。"
    )


def test_checker_script_detects_reintroduced_issue_874_exemption_as_stale(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 現行設定は通過し、#874 免除を残置すると stale exemption で失敗する。"""
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    application_dir = _BACKEND_ROOT / "app" / "application"

    actual_violations = checker.check_application_import_contracts(
        pyproject_text,
        application_dir,
        app_import_graph,
    )
    assert actual_violations == [], f"現行設定の契約検査に違反があります: {actual_violations}"

    pyproject_with_874 = _ensure_issue_874_exemption(pyproject_text)
    stale_violations = checker.check_application_import_contracts(
        pyproject_with_874,
        application_dir,
        app_import_graph,
    )

    assert any(
        "stale" in violation and _TARGET_IMPORTER in violation and _TARGET_IMPORTED in violation
        for violation in stale_violations
    ), (
        "#874 の免除を残置しても stale exemption として検出されませんでした"
        f"（実グラフに対象 import が残っています）: {stale_violations}"
    )


def test_japan_time_is_the_shared_foundation_object() -> None:
    """AC-03: 8 サービスが参照する JAPAN_TIME は foundation の同一オブジェクトである。"""
    assert foundation_value_objects.JAPAN_TIME is store_value_objects.JAPAN_TIME
    assert foundation_value_objects.JAPAN_TIME.utcoffset(None) is not None
    offset = foundation_value_objects.JAPAN_TIME.utcoffset(None)
    assert offset is not None and offset.total_seconds() == 9 * 60 * 60


def test_staff_schedule_port_is_implemented_by_infrastructure() -> None:
    """AC-01 / AC-03: 営業時間の取得・追記は staff Port と Infrastructure 実装で担う。"""
    assert "get_effective" in StaffScheduleRepository.__dict__
    assert "add" in StaffScheduleRepository.__dict__
    assert "get_effective" in SqlAlchemyStaffScheduleRepository.__dict__
    assert "add" in SqlAlchemyStaffScheduleRepository.__dict__

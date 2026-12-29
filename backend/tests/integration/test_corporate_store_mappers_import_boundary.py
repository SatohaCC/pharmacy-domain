"""Issue #860: corporate → store.mappers（Application 非契約）import 是正の検証テスト。"""

from __future__ import annotations

import copy
import importlib.util
import re
import sys
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import cast

import grimp
import importlinter.configuration
import pytest
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

import app.application.store.mappers as store_mappers
from app.application.corporate.reimbursement_master_service import _next_recorded_at
from app.application.foundation.error_mappers import from_domain_error
from app.domain.foundation.exceptions import DomainNotFoundError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_CORPORATE_CONTRACT_NAME = (
    "Application corporate context may only import identifiers and public contracts "
    "from other contexts"
)
_TARGET_IMPORTER = "app.application.corporate.reimbursement_master_service"
_TARGET_IMPORTED = "app.application.store.mappers"
_TARGET_EXEMPTION_EXPR = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"

# Issue #860 着手時点で corporate 契約に存在する他グループ（#858/#859）の個別免除。
# 他グループの是正で減ることは許容し、新規免除の追加のみを検出する。
_PREEXISTING_OTHER_CORPORATE_EXEMPTIONS: frozenset[str] = frozenset(
    {
        "app.application.corporate.reimbursement_master_service -> app.application.auth.ports",
        "app.application.corporate.reimbursement_master_ports -> app.domain.auth.repositories",
        "app.application.corporate.reimbursement_master_service -> app.domain.auth.value_objects",
    }
)


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter が受け取る文字列表現へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_corporate_contract_config() -> tuple[dict[str, object], dict[str, object]]:
    """backend/pyproject.toml からセッション設定と corporate 契約定義を読み込む。"""
    raw_document: object = tomllib.loads(_PYPROJECT_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw_document, dict)
    tool_section = raw_document.get("tool")
    assert isinstance(tool_section, dict)
    importlinter_section = tool_section.get("importlinter")
    assert isinstance(importlinter_section, dict)
    raw_contracts = importlinter_section.get("contracts")
    assert isinstance(raw_contracts, list)

    session_options: dict[str, object] = {
        str(key): _normalize_option_value(value)
        for key, value in importlinter_section.items()
        if key != "contracts"
    }
    if "root_packages" not in session_options:
        root_package = session_options.pop("root_package", None)
        assert isinstance(root_package, str)
        session_options["root_packages"] = [root_package]

    matched = [
        {str(key): value for key, value in item.items()}
        for item in raw_contracts
        if isinstance(item, dict) and item.get("name") == _CORPORATE_CONTRACT_NAME
    ]
    assert len(matched) == 1, f"corporate 契約が 1 件見つかりません: {len(matched)} 件"
    return session_options, matched[0]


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
    raw_invalid_chains = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_invalid_chains, list)

    edges: set[tuple[str, str]] = set()
    for chain_group in raw_invalid_chains:
        if not isinstance(chain_group, dict):
            continue
        chains = chain_group.get("chains", [])
        if not isinstance(chains, list):
            continue
        for chain in chains:
            if not isinstance(chain, list):
                continue
            for link in chain:
                if not isinstance(link, dict):
                    continue
                importer = link.get("importer")
                imported = link.get("imported")
                if isinstance(importer, str) and isinstance(imported, str):
                    edges.add((importer, imported))
    return edges


def _is_structural_allowance(expr: str) -> bool:
    """identifiers / contracts の公開境界を示す構造許可式か判定する。"""
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.[a-z_]+)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_corporate_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から corporate 契約の生テキストブロックを抽出する。"""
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
        if f'name = "{_CORPORATE_CONTRACT_NAME}"' in chunk:
            return chunk
    raise AssertionError("pyproject.toml から corporate 契約ブロックを抽出できませんでした。")


def _load_checker_function() -> Callable[[str, Path, grimp.ImportGraph], list[str]]:
    """scripts/backend/check-application-import-contracts.py の検査関数を動的ロードする。"""
    script_path = _REPO_ROOT / "scripts" / "backend" / "check-application-import-contracts.py"
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_860", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    checker_fn = getattr(module, "check_application_import_contracts", None)
    assert callable(checker_fn)
    return cast(Callable[[str, Path, grimp.ImportGraph], list[str]], checker_fn)


def _with_retained_corporate_exemption(pyproject_text: str) -> str:
    """corporate 契約の ignore_imports に対象免除行を残した pyproject テキストを返す。"""
    lines = pyproject_text.splitlines(keepends=True)
    contract_name_line = f'name = "{_CORPORATE_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == contract_name_line),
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
    already_present = any(
        _TARGET_EXEMPTION_EXPR in lines[index]
        for index in range(ignores_index + 1, closing_index)
    )
    if not already_present:
        lines.insert(closing_index, f'    "{_TARGET_EXEMPTION_EXPR}", # #860 陳腐化検証用\n')
    return "".join(lines)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_corporate_application_has_no_direct_store_non_contract_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: corporate から store 非契約モジュールへの直接 import が 0 件。"""
    assert (
        app_import_graph.direct_import_exists(
            importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED
        )
        is False
    ), f"Issue #860 対象の直接 import が残存しています: {_TARGET_EXEMPTION_EXPR}"

    cross_store_non_contract_imports: list[tuple[str, str]] = []
    corporate_modules = sorted(
        module
        for module in app_import_graph.modules
        if module.startswith("app.application.corporate")
    )
    for importer in corporate_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported == "app.application.store" or (
                imported.startswith("app.application.store.")
                and imported != "app.application.store.contracts"
                and not imported.startswith("app.application.store.contracts.")
            ):
                cross_store_non_contract_imports.append((importer, imported))

    assert cross_store_non_contract_imports == [], (
        "app.application.corporate 配下に app.application.store 非契約への直接 import が"
        f"残っています: {cross_store_non_contract_imports}"
    )


def test_pyproject_removes_issue_860_exemption_without_adding_new_exemptions() -> None:
    """AC-02 / INV-C1: #860 の免除行が削除され、新規免除のすり替え追加もない。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contract_config = _load_corporate_contract_config()
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignore_strings = [str(item) for item in raw_ignores]
    strict_exemptions = {expr for expr in ignore_strings if not _is_structural_allowance(expr)}

    assert _TARGET_EXEMPTION_EXPR not in strict_exemptions, (
        f"pyproject.toml に Issue #860 の免除行が残存しています: {_TARGET_EXEMPTION_EXPR}"
    )

    store_application_exemptions = sorted(
        expr
        for expr in strict_exemptions
        if "-> app.application.store" in expr
        and not expr.endswith("-> app.application.store.contracts")
    )
    assert store_application_exemptions == [], (
        f"corporate 契約に store Application 非契約への免除が残存しています: "
        f"{store_application_exemptions}"
    )

    unexpected_new_exemptions = sorted(strict_exemptions - _PREEXISTING_OTHER_CORPORATE_EXEMPTIONS)
    assert unexpected_new_exemptions == [], (
        f"corporate 契約に新しい直接 import 免除が追加されています: "
        f"{unexpected_new_exemptions}"
    )

    raw_block = _extract_corporate_contract_raw_block(pyproject_text)
    assert not re.search(r"#860(?![0-9A-Za-z_])", raw_block), (
        "pyproject.toml の corporate 契約ブロックに #860 の追跡コメントが残存しています。"
    )


def test_corporate_importlinter_contract_passes_without_store_mappers_exemption(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: store 非契約免除なしで corporate の import-linter 契約を通過する。"""
    session_options, contract_config = _load_corporate_contract_config()
    stripped_config = dict(contract_config)
    raw_ignores = stripped_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    stripped_config["ignore_imports"] = [
        str(item)
        for item in raw_ignores
        if _is_structural_allowance(str(item)) or "-> app.application.store" not in str(item)
    ]

    contract = _build_forbidden_contract(session_options, stripped_config)
    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "store Application 非契約免除を除いた corporate 契約が現行グラフで違反しました: "
        f"{sorted(_extract_invalid_edges(result))}"
    )


def test_falsification_reintroducing_issue_860_import_fails_corporate_contract(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / AC-02 / INV-T1: 対象 import を再導入すると実契約が違反として失敗する。"""
    session_options, contract_config = _load_corporate_contract_config()
    contract = _build_forbidden_contract(session_options, contract_config)
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        f"{_TARGET_EXEMPTION_EXPR} の再導入が現行 corporate 契約で拒否されませんでした"
        "（pyproject.toml に免除が残っている可能性があります）。"
    )
    assert (_TARGET_IMPORTER, _TARGET_IMPORTED) in _extract_invalid_edges(result)


def test_falsification_retaining_issue_860_exemption_is_detected_as_stale_by_checker_script(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-02 / INV-T1: 対象免除を pyproject.toml に残すと検査スクリプトが stale 検出する。"""
    checker = _load_checker_function()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    mutated_text = _with_retained_corporate_exemption(pyproject_text)
    application_dir = _BACKEND_ROOT / "app" / "application"

    violations = checker(mutated_text, application_dir, copy.deepcopy(app_import_graph))

    assert any(
        "stale" in violation and _TARGET_IMPORTER in violation and _TARGET_IMPORTED in violation
        for violation in violations
    ), (
        f"{_TARGET_EXEMPTION_EXPR} の免除残存が stale exemption として検出されませんでした"
        f"（直接 import が残存している可能性があります）: {violations}"
    )


def test_next_recorded_at_matches_store_mapper_behavior() -> None:
    """AC-03: corporate 内ヘルパーが store.mappers.next_recorded_at と同じ記録日時を返す。"""
    previous = AwareDatetime(datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC))
    # 時計が直前記録と同時刻・過去の場合は直前記録 + 1 マイクロ秒（単調増加を維持）。
    assert _next_recorded_at(previous, previous).value == previous.value + timedelta(microseconds=1)
    earlier = AwareDatetime(datetime(2026, 1, 1, 11, 59, 59, tzinfo=UTC))
    assert _next_recorded_at(earlier, previous).value == previous.value + timedelta(microseconds=1)
    # 時計が進んでいる場合は UTC へ正規化した時計時刻をそのまま返す。
    later_jst = AwareDatetime(datetime(2026, 1, 1, 21, 0, 1, tzinfo=timezone(timedelta(hours=9))))
    assert _next_recorded_at(later_jst, previous).value == datetime(2026, 1, 1, 12, 0, 1, tzinfo=UTC)
    for clock_time in (previous, earlier, later_jst):
        assert _next_recorded_at(clock_time, previous).value == store_mappers.next_recorded_at(
            clock_time, previous
        ).value


def test_from_domain_error_matches_store_to_application_error() -> None:
    """AC-03: store.mappers.to_application_error と from_domain_error の変換結果が一致する。"""
    domain_errors = (
        DomainValidationError("入力が不正です。", details={"field": "store_ids"}),
        DomainNotFoundError("対象が見つかりません。"),
    )
    for domain_error in domain_errors:
        via_store = store_mappers.to_application_error(domain_error)
        via_foundation = from_domain_error(domain_error)

        assert via_foundation.__class__ is via_store.__class__
        assert via_foundation.message == via_store.message == domain_error.message
        assert via_foundation.code == via_store.code == domain_error.code
        assert dict(via_foundation.details) == dict(via_store.details)

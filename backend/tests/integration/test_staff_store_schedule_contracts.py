"""Issue #873: staff → store Application 非契約 import 是正の契約・反証・振る舞い保全テスト。"""

from __future__ import annotations

import copy
import importlib.util
import re
import sys
import tomllib
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import grimp
import importlinter.configuration
import pytest
from fastapi.testclient import TestClient
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

from app.application.store.contracts import (
    RegisterStoreInput,
    StoreContactData,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail, UserLoginId
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import corporations_table, create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.sqlite_template import prepare_head_sqlite_db

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_APPLICATION_DIR = _BACKEND_ROOT / "app" / "application"

_STAFF_CONTRACT_NAME = (
    "Application staff context may only import identifiers and public contracts from other contexts"
)
_STAFF_SCHEDULE_MODULE = "app.application.staff.schedule_service"
_TARGET_STORE_INTERNAL_MODULES = (
    "app.application.store.mappers",
    "app.application.store.operation_mappers",
    "app.application.store.operation_ports",
)
_TARGET_PAIRS = tuple((_STAFF_SCHEDULE_MODULE, target) for target in _TARGET_STORE_INTERNAL_MODULES)

_PASSWORD = "TenantExample123!"
_CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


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

    contracts = [{str(key): value for key, value in item.items()} for item in raw_contracts]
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


def _find_staff_contract_config(contracts: list[dict[str, object]]) -> dict[str, object]:
    """staff コンテキストの import-linter 契約定義を 1 件取得する。"""
    matched = [
        contract
        for contract in contracts
        if contract.get("type") == "forbidden"
        and contract.get("source_modules") == ["app.application.staff"]
    ]
    assert len(matched) == 1, f"staff コンテキスト契約が 1 件ではありません: {len(matched)} 件"
    return matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    """TOML 契約定義から ForbiddenContract 実体を生成する。"""
    name = contract_config.get("name")
    assert isinstance(name, str)
    contract_options = {
        key: _normalize_option_value(value)
        for key, value in contract_config.items()
        if key not in {"name", "type", "id"}
    }
    return ForbiddenContract(
        name=name,
        session_options=dict(session_options),
        contract_options=contract_options,
    )


def _extract_invalid_edges(result: ContractCheck) -> set[tuple[str, str]]:
    """ContractCheck.metadata['invalid_chains'] から違反エッジ (importer, imported) を抽出する。"""
    raw_chains: object = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_chains, list)
    edges: set[tuple[str, str]] = set()
    for group in raw_chains:
        if not isinstance(group, dict):
            continue
        chains: object = group.get("chains", [])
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


def _load_application_import_checker() -> Any:  # noqa: ANN401 - 動的ロードする検査スクリプトに静的型がないため。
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
        "check_application_import_contracts_873", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _extract_staff_contract_block(pyproject_text: str) -> str:
    """pyproject.toml から staff 契約の生テキストブロックを抽出する。"""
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
        if contract_list and contract_list[0].get("source_modules") == ["app.application.staff"]:
            return chunk
    raise AssertionError("pyproject.toml から staff 契約ブロックを抽出できませんでした。")


def _ensure_staff_exemption_in_pyproject(pyproject_text: str, importer: str, imported: str) -> str:
    """staff 契約の ignore_imports に指定免除がなければ 1 件注入して返す。"""
    entry = f"{importer} -> {imported}"
    block = _extract_staff_contract_block(pyproject_text)
    parsed = tomllib.loads(block)
    ignores = parsed["tool"]["importlinter"]["contracts"][0].get("ignore_imports", [])
    if entry in ignores:
        return pyproject_text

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
    lines.insert(closing_index, f'    "{entry}", # #873 残置検証用\n')
    return "".join(lines)


def _is_store_non_contract_module(module_name: str) -> bool:
    """app.application.store 配下で公開契約（contracts / contracts.**）以外かを判定する。"""
    if module_name == "app.application.store":
        return True
    if not module_name.startswith("app.application.store."):
        return False
    parts = module_name.split(".")
    return not (len(parts) >= 4 and parts[3] == "contracts")


def _seed_tenant_admin(database_target: str) -> None:
    """法人 corp-a と法人管理者 admin-corp-a を初期投入する。"""
    engine = create_app_engine(database_target)
    stamp = AwareDatetime(datetime(2025, 1, 1, 0, 0, tzinfo=UTC))
    try:
        with engine.begin() as connection:
            connection.execute(
                corporations_table.insert().values(
                    id="corp-a",
                    corporation_key="CORPA1",
                    category="individual",
                    name="テスト法人A",
                    representative_name="管理者",
                    address="",
                    status="active",
                    usage_status="active",
                    created_at=stamp.value.isoformat(),
                    updated_at=stamp.value.isoformat(),
                )
            )
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            user = User.create_tenant_user(
                actor_id=None,
                user_id=UserId("admin-corp-a"),
                tenant_id=TenantId("corp-a"),
                login_id=UserLoginId("admin"),
                email=UserEmail("admin@example.com"),
                display_name=UserDisplayName("管理者"),
                password_hash=ScryptPasswordHasher().hash(PlainPassword(_PASSWORD)),
                now=stamp,
            )
            uow.users.add(user)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-corp-a"),
                    user=user,
                    role=RoleName.TENANT_ADMIN,
                    scope=user.affiliation,
                    valid_from=stamp,
                    valid_to=None,
                    granted_at=stamp,
                    granted_by=None,
                )
            )
            uow.commit()
    finally:
        engine.dispose()


def _login_corp_a_admin(client: TestClient) -> None:
    """corp-a 法人管理者としてログインする。"""
    response = client.post(
        "/api/auth/login",
        json={
            "scope_type": "tenant",
            "tenant_id": "corp-a",
            "login_id": "admin",
            "password": _PASSWORD,
        },
    )
    assert response.status_code == 200, response.text


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """実アプリの grimp import グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


@pytest.fixture
def schedule_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """マイグレーション済み SQLite DB と法人管理者を用意する。"""
    path = tmp_path / "staff_schedule.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    prepare_head_sqlite_db(path)
    _seed_tenant_admin(str(path))
    return path


@pytest.mark.parametrize("forbidden_module", _TARGET_STORE_INTERNAL_MODULES)
def test_staff_schedule_service_has_no_direct_import_of_store_internal_modules(
    app_import_graph: grimp.ImportGraph,
    forbidden_module: str,
) -> None:
    """AC-01 / INV-C1: schedule_service から store 内部モジュール 3 対への直接 import がない。"""
    exists = app_import_graph.direct_import_exists(
        importer=_STAFF_SCHEDULE_MODULE,
        imported=forbidden_module,
    )

    assert exists is False, (
        f"対象モジュール対の直接 import が残存しています: "
        f"{_STAFF_SCHEDULE_MODULE} -> {forbidden_module}"
    )


def test_staff_context_has_no_cross_context_application_non_contract_import_to_store(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: staff コンテキスト全体から store 非契約への直接 import が 0 件。"""
    violations: set[tuple[str, str]] = set()
    for importer in sorted(app_import_graph.modules):
        is_staff = importer == "app.application.staff" or importer.startswith(
            "app.application.staff."
        )
        if not is_staff:
            continue
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if _is_store_non_contract_module(imported):
                violations.add((importer, imported))

    assert violations == set(), (
        f"app.application.staff から app.application.store 非契約モジュールへの直接 import が "
        f"残存しています: {sorted(violations)}"
    )


def test_pyproject_removes_issue_873_exemptions_for_staff_to_store_application() -> None:
    """AC-02 / INV-C1: pyproject.toml の staff 契約から #873 および store 非契約免除が削除済み。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_importlinter_config()
    staff_contract = _find_staff_contract_config(contracts)
    raw_ignores = staff_contract.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignores = [str(item) for item in raw_ignores]

    target_entries = [f"{src} -> {dst}" for src, dst in _TARGET_PAIRS]
    remaining_targets = [entry for entry in target_entries if entry in ignores]

    store_non_contract_exemptions = [
        entry
        for entry in ignores
        if " -> " in entry and _is_store_non_contract_module(entry.split(" -> ", 1)[1].strip())
    ]

    staff_block = _extract_staff_contract_block(pyproject_text)
    has_issue_873_comment = bool(re.search(r"#873(?![0-9A-Za-z_])", staff_block))

    assert remaining_targets == [], (
        f"pyproject.toml の staff 契約に Issue #873 の免除が残っています: {remaining_targets}"
    )
    assert store_non_contract_exemptions == [], (
        f"pyproject.toml の staff 契約に store 非契約の免除が残っています: "
        f"{store_non_contract_exemptions}"
    )
    assert has_issue_873_comment is False, (
        "pyproject.toml の staff 契約ブロックに #873 の追跡コメントが残っています。"
    )


@pytest.mark.parametrize("forbidden_module", _TARGET_STORE_INTERNAL_MODULES)
def test_falsification_staff_contract_rejects_reintroduced_store_internal_imports(
    app_import_graph: grimp.ImportGraph,
    forbidden_module: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 対象 3 対を再注入すると現行の staff 契約が失敗する。"""
    session_options, contracts = _load_importlinter_config()
    staff_contract = _build_forbidden_contract(
        session_options,
        _find_staff_contract_config(contracts),
    )
    graph = copy.deepcopy(app_import_graph)
    graph.add_import(importer=_STAFF_SCHEDULE_MODULE, imported=forbidden_module)

    result = staff_contract.check(graph, verbose=False)

    assert result.kept is False, (
        f"現行 pyproject.toml の staff 契約が {_STAFF_SCHEDULE_MODULE} -> {forbidden_module} を "
        f"違反として拒否しませんでした（免除が残存している可能性があります）。"
    )
    assert (_STAFF_SCHEDULE_MODULE, forbidden_module) in _extract_invalid_edges(result)


@pytest.mark.parametrize("forbidden_module", _TARGET_STORE_INTERNAL_MODULES)
def test_falsification_leftover_issue_873_exemption_fails_checker_as_stale(
    app_import_graph: grimp.ImportGraph,
    forbidden_module: str,
) -> None:
    """AC-02 / INV-T1: 対象 3 対の免除を残すと契約検査が stale exemption を検出する。"""
    checker = _load_application_import_checker()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    mutated_text = _ensure_staff_exemption_in_pyproject(
        pyproject_text,
        _STAFF_SCHEDULE_MODULE,
        forbidden_module,
    )

    violations = checker.check_application_import_contracts(
        mutated_text,
        _APPLICATION_DIR,
        copy.deepcopy(app_import_graph),
    )

    assert any(
        "stale" in violation
        and _STAFF_SCHEDULE_MODULE in violation
        and forbidden_module in violation
        for violation in violations
    ), (
        f"免除 {_STAFF_SCHEDULE_MODULE} -> {forbidden_module} が stale exemption として "
        "検出されませんでした（実グラフに該当 import が残存している可能性があります）: "
        f"{violations}"
    )


def test_staff_schedule_roundtrip_preserves_weekly_exceptions_rotations_and_as_of(
    schedule_db: Path,
) -> None:
    """AC-03: 営業時間の登録・as_of 参照・他種別運用情報との共存と store 側参照の整合を保つ。"""
    app = create_app(Settings(database_path=str(schedule_db)))
    with TestClient(app, headers=_CSRF_HEADERS) as client:
        store = app.state.store_commands.register_store(
            RegisterStoreInput("検証店舗", "corp-a", effective_from=date(2026, 1, 1))
        )
        # schedule 以外の運用情報（contact）だけがある状態では schedule GET は None を返す。
        app.state.store_operation_commands.record_operation(
            store.id,
            StoreContactData(phone="03-1111-2222"),
            valid_from=date(2026, 1, 1),
            evidence="連絡先登録",
            recorded_by="admin-corp-a",
        )
        _login_corp_a_admin(client)
        url = f"/api/tenant/stores/{store.id}/schedule"

        before = client.get(url, params={"as_of": "2026-01-10"})
        assert before.status_code == 200, before.text
        assert before.json() is None

        expected_schedule = {
            "weekly": [
                {
                    "weekday": 1,
                    "intervals": [
                        {"start": "09:00", "end": "13:00"},
                        {"start": "14:00", "end": "18:00"},
                    ],
                },
                {
                    "weekday": 6,
                    "intervals": [{"start": "09:00", "end": "12:30"}],
                },
            ],
            "exceptions": [
                {
                    "on": "2026-01-12",
                    "kind": "holiday",
                    "intervals": [],
                },
                {
                    "on": "2026-01-15",
                    "kind": "special_opening",
                    "intervals": [{"start": "10:00", "end": "15:00"}],
                },
                {
                    "on": "2026-01-20",
                    "kind": "temporary_closure",
                    "intervals": [],
                },
            ],
            "rotations": [
                {
                    "on": "2026-01-18",
                    "intervals": [{"start": "09:00", "end": "17:00"}],
                }
            ],
        }

        created = client.post(
            url,
            json={
                "valid_from": "2026-01-10",
                "evidence": "  2026年1月改訂  ",
                "data": expected_schedule,
            },
        )
        assert created.status_code == 201, created.text
        revision = created.json()
        assert revision["valid_from"] == "2026-01-10"
        assert revision["evidence"] == "2026年1月改訂"
        assert revision["recorded_by"] == "admin-corp-a"
        recorded_at = datetime.fromisoformat(revision["recorded_at"])
        assert recorded_at.tzinfo is not None

        assert client.get(url, params={"as_of": "2026-01-09"}).json() is None
        fetched = client.get(url, params={"as_of": "2026-01-10"})
        assert fetched.status_code == 200, fetched.text
        assert fetched.json() == expected_schedule

        # store コンテキスト側の公開 QueryPort からも同一の営業時間・監査情報が復元できる。
        store_view = app.state.store_operation_queries.get_operations(
            store.id, as_of=date(2026, 1, 10), recorded_as_of=None
        )
        assert store_view.schedule is not None
        assert store_view.schedule.revision.valid_from == date(2026, 1, 10)
        assert store_view.schedule.revision.evidence == "2026年1月改訂"
        assert store_view.schedule.revision.recorded_by == "admin-corp-a"
        assert len(store_view.schedule.data.weekly) == 2
        assert len(store_view.schedule.data.exceptions) == 3
        assert len(store_view.schedule.data.rotations) == 1


def test_staff_schedule_same_timestamp_saves_advance_recorded_at_monotonically(
    schedule_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-03: 同一時刻の連続保存でも recorded_at が単調増加し後発改訂が有効になる。"""
    app = create_app(Settings(database_path=str(schedule_db)))

    class FixedClock:
        def __init__(self, instant: datetime) -> None:
            self._instant = instant

        def now(self) -> datetime:
            return self._instant

    fixed_now = datetime(2026, 2, 1, 1, 0, 0, tzinfo=UTC)
    clock = FixedClock(fixed_now)

    with TestClient(app, headers=_CSRF_HEADERS) as client:
        store = app.state.store_commands.register_store(
            RegisterStoreInput("時刻境界店舗", "corp-a", effective_from=date(2026, 1, 1))
        )
        _login_corp_a_admin(client)
        monkeypatch.setattr(app.state.staff_schedule_service, "_clock", clock)
        url = f"/api/tenant/stores/{store.id}/schedule"

        first = client.post(
            url,
            json={
                "valid_from": "2026-02-01",
                "data": {
                    "weekly": [{"weekday": 1, "intervals": [{"start": "09:00", "end": "17:00"}]}]
                },
            },
        )
        assert first.status_code == 201, first.text

        second = client.post(
            url,
            json={
                "valid_from": "2026-02-01",
                "data": {
                    "weekly": [{"weekday": 1, "intervals": [{"start": "10:00", "end": "19:00"}]}]
                },
            },
        )
        assert second.status_code == 201, second.text

        first_recorded = datetime.fromisoformat(first.json()["recorded_at"])
        second_recorded = datetime.fromisoformat(second.json()["recorded_at"])
        assert second_recorded > first_recorded

        latest = client.get(url, params={"as_of": "2026-02-01"})
        assert latest.status_code == 200, latest.text
        assert latest.json()["weekly"][0]["intervals"] == [{"start": "10:00", "end": "19:00"}]


def test_staff_schedule_evidence_and_schedule_validation_preserved(
    schedule_db: Path,
) -> None:
    """AC-03: store_audit_metadata の根拠制約（500文字・改行不可）と営業時間検証を保つ。"""
    app = create_app(Settings(database_path=str(schedule_db)))
    valid_data = {"weekly": [{"weekday": 1, "intervals": [{"start": "09:00", "end": "18:00"}]}]}
    with TestClient(app, headers=_CSRF_HEADERS) as client:
        store = app.state.store_commands.register_store(
            RegisterStoreInput("入力検証店舗", "corp-a", effective_from=date(2026, 1, 1))
        )
        _login_corp_a_admin(client)
        url = f"/api/tenant/stores/{store.id}/schedule"

        # 空白のみの根拠・改行含む根拠・501文字の根拠はすべて 422 拒否される。
        for invalid_evidence in ("   ", "1行目\n2行目", "あ" * 501):
            rejected = client.post(
                url,
                json={"valid_from": "2026-01-10", "evidence": invalid_evidence, "data": valid_data},
            )
            assert rejected.status_code == 422, (
                f"不正な evidence ({len(invalid_evidence)} 文字) が拒否されませんでした: "
                f"{rejected.status_code} {rejected.text}"
            )

        assert client.get(url, params={"as_of": "2026-01-10"}).json() is None

        # 500文字ちょうどの根拠は受理される。
        max_evidence = "あ" * 500
        accepted = client.post(
            url,
            json={"valid_from": "2026-01-10", "evidence": max_evidence, "data": valid_data},
        )
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["evidence"] == max_evidence

        # 開始 >= 終了の不正な時間帯は 422 拒否され、既存の有効スケジュールは変化しない。
        invalid_schedule = {
            "weekly": [{"weekday": 1, "intervals": [{"start": "18:00", "end": "09:00"}]}]
        }
        rejected_schedule = client.post(
            url,
            json={"valid_from": "2026-01-10", "data": invalid_schedule},
        )
        assert rejected_schedule.status_code == 422, rejected_schedule.text
        current = client.get(url, params={"as_of": "2026-01-10"})
        assert current.status_code == 200, current.text
        assert current.json()["weekly"] == valid_data["weekly"]

"""Issue #974: 処方マトリクスの SQL 窓が単一文で必要な添字だけを返す回帰テスト。

実リポジトリを実 DB（SQLite）で実行し、初期・中間・最古・巨大 offset の各窓で
1 文だけが実行され、DB からの取得行数とリポジトリが返す受付が各窓の期待値に一致することを固定する。
PostgreSQL 方言へのコンパイルでは、int32 上限を超える offset が INTEGER ではなく
BIGINT としてバインドされることも固定する（INTEGER だと実行時に溢れる）。
"""

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from sqlalchemy import ClauseElement, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Connection

from app.application.medication_history.ports import PRESCRIPTION_MATRIX_OFFSET_CAP
from app.domain.auth.identifiers import TenantId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CarePatientId
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.database import (
    auth_users_table,
    care_events_table,
    care_patient_profiles_table,
    corporations_table,
    create_app_engine,
    metadata,
    stores_table,
)
from app.infrastructure.persistence.medication_history_repository import (
    SqlAlchemyMedicationHistoryRepository,
)

_TENANT = TenantId("tenant-window")
_PATIENT = CarePatientId("patient-window")
_STORE = StoreId("store-window")
_ACTUAL_UNTIL = AwareDatetime(datetime(2026, 2, 1, 9, 0, tzinfo=UTC))
_TOTAL = 10


def _canonical_utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _seed_events(connection: Connection) -> None:
    """時系列順10件（添字0が最新）の確定済み受付を投入する。"""
    stamp = "2026-01-01T09:00:00+00:00"
    connection.execute(
        corporations_table.insert().values(
            id=_TENANT.value,
            corporation_key="KEY00W",
            category="corporation",
            name="窓テスト法人",
            address="",
            status="active",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    connection.execute(
        stores_table.insert().values(
            id=_STORE.value,
            corporation_id=_TENANT.value,
            name="窓テスト薬局",
            business_status="open",
            system_input_status="enabled",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    connection.execute(
        auth_users_table.insert().values(
            id="user-window",
            login_id="window-user",
            display_name="窓テストユーザー",
            affiliation_type="tenant",
            tenant_id=_TENANT.value,
            status="active",
            password_hash="x",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    connection.execute(
        care_patient_profiles_table.insert().values(
            tenant_id=_TENANT.value,
            patient_id=_PATIENT.value,
            allergies=[],
            adverse_reactions=[],
        )
    )
    for chron_index in range(_TOTAL):
        occurred = datetime(2026, 1, 1, 9, 0, tzinfo=UTC) + timedelta(days=chron_index)
        connection.execute(
            care_events_table.insert().values(
                id=f"ev-window-{chron_index:02d}",
                public_ref=f"cev-window-{chron_index:02d}",
                tenant_id=_TENANT.value,
                patient_id=_PATIENT.value,
                store_id=_STORE.value,
                event_type_id="prescription",
                event_type_name="処方箋受付",
                occurred_at=occurred.isoformat(),
                created_at=occurred.isoformat(),
                created_by="user-window",
                checklist=[],
                nsips_change_policy="reopen",
                version=3,
                draft_entries={"SOAP": "確定済み記載"},
                author_id="user-window",
                confirmed_by="user-window",
                confirmed_at=(occurred + timedelta(minutes=10)).isoformat(),
                is_scheduled_only=False,
                reopen_pending=False,
                dispensed_medications=[],
                reference_at_utc=_canonical_utc(occurred),
                created_at_utc=_canonical_utc(occurred),
            )
        )


def test_prescription_matrix_window_returns_only_window_rows_in_one_statement(
    tmp_path: Path,
) -> None:
    engine = create_app_engine(str(tmp_path / "matrix-window.db"))
    statements: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _count_statement(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        statements.append(statement)

    try:
        metadata.create_all(engine)
        with engine.begin() as connection:
            _seed_events(connection)
            repository = SqlAlchemyMedicationHistoryRepository(connection)
            dbapi_connection = connection.connection.driver_connection
            assert isinstance(dbapi_connection, sqlite3.Connection)
            fetched_row_count = 0

            def _count_fetched_row(
                _cursor: sqlite3.Cursor, row: tuple[object, ...]
            ) -> tuple[object, ...]:
                nonlocal fetched_row_count
                fetched_row_count += 1
                return row

            dbapi_connection.row_factory = _count_fetched_row

            cases: list[tuple[int, list[int]]] = [
                # 初期窓: 最新2件＋表示先3件（添字1〜3）。
                (0, [0, 1, 2, 3]),
                # 中間窓: 最新2件＋遡行先3件（添字4〜6）。
                (3, [0, 1, 4, 5, 6]),
                # 最古窓: 最新2件＋残り2件（添字8・9まで）。
                (7, [0, 1, 8, 9]),
                # 巨大 offset: 上限で丸められ最古窓と同じ添字になる。
                (10**12, [0, 1, 8, 9]),
            ]
            for requested_offset, expected_indices in cases:
                statements.clear()
                fetched_row_count = 0
                indexed_events, total_count = repository.list_prescription_matrix_window(
                    _TENANT,
                    _PATIENT,
                    (_STORE,),
                    actual_until=_ACTUAL_UNTIL,
                    requested_offset=requested_offset,
                )

                # 検証: 単一 SQL スナップショットで、窓外の行は返らない。
                assert len(statements) == 1, f"offset={requested_offset}: statements={statements}"
                assert "row_number" in statements[0].lower()
                assert total_count == _TOTAL
                assert [index for index, _event in indexed_events] == expected_indices
                assert [event.id.value for _index, event in indexed_events] == [
                    f"ev-window-{_TOTAL - 1 - index:02d}" for index in expected_indices
                ]
                assert fetched_row_count == len(expected_indices), (
                    f"offset={requested_offset}: DB取得行数={fetched_row_count}, "
                    f"期待行数={len(expected_indices)}"
                )
    finally:
        engine.dispose()


class _CapturedResult:
    """生成された文だけを捕捉するための最小の結果スタブ。"""

    def mappings(self) -> _CapturedResult:
        return self

    def all(self) -> list[object]:
        return []


class _CapturingConnection:
    """実行せず、リポジトリが組み立てた文を保持する接続スタブ。"""

    statement: ClauseElement | None = None

    def execute(self, statement: ClauseElement) -> _CapturedResult:
        self.statement = statement
        return _CapturedResult()


def test_prescription_matrix_window_binds_large_offsets_as_bigint_for_postgresql() -> None:
    # Arrange: int32 上限ちょうどを超える値と、共有上限（bigint 上限）で生成する。
    connection = _CapturingConnection()
    repository = SqlAlchemyMedicationHistoryRepository(cast(Connection, connection))

    for requested_offset in (2_147_483_648, PRESCRIPTION_MATRIX_OFFSET_CAP):
        # Arrange: 実行せずに文だけを捕捉する。
        repository.list_prescription_matrix_window(
            _TENANT,
            _PATIENT,
            (_STORE,),
            actual_until=_ACTUAL_UNTIL,
            requested_offset=requested_offset,
        )
        assert connection.statement is not None

        # Act: PostgreSQL 方言でコンパイルし、プレースホルダへの型注釈を調べる。
        compiled = connection.statement.compile(dialect=postgresql.dialect())
        casts = {
            name: cast_type for name, cast_type in re.findall(r"%\((\w+)\)s::(\w+)", str(compiled))
        }
        large_offset_casts = [
            casts[name]
            for name, value in compiled.params.items()
            if isinstance(value, int) and value >= 2_147_483_648
        ]

        # Assert: 巨大 offset を運ぶバインドが少なくとも 1 つあり、すべて BIGINT である。
        # INTEGER のままだと PostgreSQL が integer out of range で実行に失敗する。
        assert large_offset_casts, f"offset={requested_offset}: {compiled.params}"
        assert all(cast_type == "BIGINT" for cast_type in large_offset_casts), (
            f"offset={requested_offset}: casts={large_offset_casts}, sql={compiled}"
        )

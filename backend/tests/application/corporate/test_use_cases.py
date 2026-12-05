from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from types import TracebackType

import pytest

from app.application.corporate.commands import CorporationCommandService
from app.application.corporate.contracts import (
    ChangeCorporationStatusInput,
    ChangeCorporationUsageStatusInput,
    CorporationItem,
    CorporationListResult,
    ListCorporationsQuery,
    RegisterCorporationInput,
    UpdateCorporationInput,
)
from app.application.corporate.mappers import to_corporation_item
from app.application.corporate.queries import CorporationQueryService
from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.foundation.errors import (
    ApplicationBadRequestError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.domain.corporate.entities import Corporation
from app.domain.corporate.exceptions import DuplicateCorporateNumberError
from app.domain.corporate.history import (
    CorporationHistory,
    project_current_corporation,
    snapshot_for_revision,
)
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import CorporateNumber, CorporationKey
from app.domain.corporate.value_objects import (
    CorporationChangeKind,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
)


class _FixedClock:
    def __init__(self, fixed_now: datetime) -> None:
        self._now = fixed_now

    def now(self) -> datetime:
        return self._now


class _SequentialIdGenerator:
    def __init__(self, prefix: str = "corp") -> None:
        self._prefix = prefix
        self._count = 0

    def new_id(self) -> str:
        self._count += 1
        return f"{self._prefix}-{self._count}"


class _FakeCorporationRepository:
    def __init__(self, committed: dict[str, CorporationHistory]) -> None:
        self._committed = committed
        self._working: dict[str, CorporationHistory] = dict(committed)

    def add(self, corporation: Corporation, revision: CorporationRevision) -> CorporationSnapshot:
        self._working[corporation.id.value] = CorporationHistory(corporation, (revision,))
        return snapshot_for_revision(corporation, revision)

    def get(self, corporation_id: CorporationId) -> Corporation | None:
        history = self._working.get(corporation_id.value)
        return history.corporation if history is not None else None

    def get_at(self, corporation: Corporation, as_of: date) -> CorporationSnapshot | None:
        return self._working[corporation.id.value].snapshot_at(as_of)

    def exists_by_corporate_number(
        self, corporate_number: CorporateNumber, *, exclude_id: CorporationId | None = None
    ) -> bool:
        return any(
            history.corporation.id != exclude_id
            and history.corporation.corporate_number == corporate_number
            for history in self._working.values()
        )

    def exists_by_corporation_key(
        self, corporation_key: CorporationKey, *, exclude_id: CorporationId | None = None
    ) -> bool:
        return any(
            history.corporation.id != exclude_id
            and history.corporation.corporation_key == corporation_key
            for history in self._working.values()
        )

    def save(
        self,
        corporation: Corporation,
        *,
        as_of_today: date,
        revision: CorporationRevision | None = None,
    ) -> CorporationSnapshot:
        records = self._working[corporation.id.value].revisions
        if revision is not None:
            corporation = corporation.after_recording(revision)
            records = (*records, revision)
        snapshot = project_current_corporation(corporation, records, as_of_today)
        if snapshot.corporate_number is not None and self.exists_by_corporate_number(
            snapshot.corporate_number, exclude_id=corporation.id
        ):
            raise DuplicateCorporateNumberError()
        saved = replace(
            corporation,
            name=snapshot.name,
            representative_name=snapshot.representative_name,
            address=snapshot.address,
            corporate_number=snapshot.corporate_number,
        )
        self._working[corporation.id.value] = CorporationHistory(saved, records)
        return snapshot

    def flush_to_committed(self) -> None:
        self._committed.clear()
        self._committed.update(self._working)


class _FakeCorporationUnitOfWork:
    def __init__(
        self,
        committed: dict[str, CorporationHistory],
        events: list[str],
    ) -> None:
        self._events = events
        self._is_committed = False
        self._corporations = _FakeCorporationRepository(committed)
        self.last_audit = AuditMetadata()

    @property
    def corporations(self) -> _FakeCorporationRepository:
        return self._corporations

    def __enter__(self) -> _FakeCorporationUnitOfWork:
        self._events.append("enter")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if not self._is_committed:
            self._events.append("rollback")
        self._events.append("exit")

    def commit(self) -> None:
        self._corporations.flush_to_committed()
        self._is_committed = True
        self._events.append("commit")

    def rollback(self) -> None:
        self._events.append("rollback")

    def set_audit(self, audit: AuditMetadata) -> None:
        self.last_audit = audit


class _FakeCorporationQueryPort:
    def __init__(self, committed: dict[str, CorporationHistory], fixed_now: datetime) -> None:
        self._committed = committed
        self._today = fixed_now.astimezone(timezone(timedelta(hours=9))).date()

    def get_corporation_history(
        self, corporation_id: CorporationId
    ) -> AuditedAggregate[CorporationHistory] | None:
        corp = self._committed.get(corporation_id.value)
        return AuditedAggregate(aggregate=corp) if corp is not None else None

    def get_corporation(self, corporation_id: str) -> CorporationItem | None:
        corp = self._committed.get(corporation_id)
        if corp is None:
            return None
        return to_corporation_item(
            project_current_corporation(corp.corporation, corp.revisions, self._today)
        )

    def list_corporations(self, query: ListCorporationsQuery) -> CorporationListResult:
        del query
        items = [
            to_corporation_item(
                project_current_corporation(corp.corporation, corp.revisions, self._today)
            )
            for corp in self._committed.values()
        ]
        return CorporationListResult(items=tuple(items), total=len(items))


def test_corporation_use_cases_register_duplicate_check_and_status_transition() -> None:
    store: dict[str, CorporationHistory] = {}
    events: list[str] = []
    fixed_now = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)

    commands = CorporationCommandService(
        uow_factory=lambda: _FakeCorporationUnitOfWork(store, events),
        clock=_FixedClock(fixed_now),
        id_generator=_SequentialIdGenerator(),
    )
    queries = CorporationQueryService(query_gateway=_FakeCorporationQueryPort(store, fixed_now))

    created = commands.register_corporation(
        RegisterCorporationInput(
            category="corporation",
            name="  株式会社テスト薬局  ",
            representative_name="  山田 太郎  ",
            corporate_number="1234567890123",
            address="  東京都千代田区1-1  ",
        )
    )
    assert created.id == "corp-1"
    assert created.name == "株式会社テスト薬局"
    assert created.representative_name == "山田 太郎"
    assert created.corporate_number == "1234567890123"
    assert created.status == "active"
    assert events == ["enter", "commit", "exit"]

    # 同じ 13 桁法人番号の重複登録は Conflict となりロールバックされる。
    events.clear()
    with pytest.raises(ApplicationConflictError) as dup_exc:
        commands.register_corporation(
            RegisterCorporationInput(
                category="corporation",
                name="別法人",
                representative_name="代表者B",
                corporate_number="1234567890123",
            )
        )
    assert dup_exc.value.code == "DUPLICATE_CORPORATE_NUMBER"
    assert events == ["enter", "rollback", "exit"]

    # 個人区分は法人番号を持たず複数登録できる。
    events.clear()
    ind = commands.register_corporation(
        RegisterCorporationInput(
            category="individual", name="山田薬局", representative_name="山田太郎"
        )
    )
    assert ind.category == "individual"
    assert ind.corporate_number is None

    # 個人区分への法人番号付与は失敗する。
    with pytest.raises(ApplicationValidationError):
        commands.update_corporation(
            ind.id,
            UpdateCorporationInput(
                corporate_number="9999999999999",
                provided_fields=frozenset({"corporate_number"}),
            ),
        )

    # 法人区分で自法人の同じ法人番号を維持した更新は成功する。
    same_number = commands.update_corporation(
        created.id,
        UpdateCorporationInput(
            corporate_number="1234567890123",
            address="",
            provided_fields=frozenset({"corporate_number", "address"}),
        ),
    )
    assert same_number.corporate_number == "1234567890123"
    assert same_number.address == ""

    # address=null は INVALID_UPDATE となる。
    with pytest.raises(ApplicationBadRequestError) as null_addr_exc:
        commands.update_corporation(
            created.id,
            UpdateCorporationInput(address=None, provided_fields=frozenset({"address"})),
        )
    assert null_addr_exc.value.code == "INVALID_UPDATE"

    # 法人番号の null 指定により番号未設定へクリアできる。
    cleared = commands.update_corporation(
        created.id,
        UpdateCorporationInput(
            corporate_number=None,
            provided_fields=frozenset({"corporate_number"}),
        ),
    )
    assert cleared.corporate_number is None

    # 別法人が使用中の法人番号への更新は Conflict となる。
    other = commands.register_corporation(
        RegisterCorporationInput(
            category="corporation",
            name="別法人テスト",
            representative_name="代表者C",
            corporate_number="9876543210987",
        )
    )
    with pytest.raises(ApplicationConflictError) as dup_update_exc:
        commands.update_corporation(
            created.id,
            UpdateCorporationInput(
                corporate_number=other.corporate_number,
                provided_fields=frozenset({"corporate_number"}),
            ),
        )
    assert dup_update_exc.value.code == "DUPLICATE_CORPORATE_NUMBER"

    # Query サービスで取得・一覧参照できる。
    fetched = queries.get_corporation(created.id)
    assert fetched.id == created.id
    assert queries.list_corporations(ListCorporationsQuery()).total == 3

    # 存在しない法人の取得は NotFound。
    with pytest.raises(ApplicationNotFoundError):
        queries.get_corporation("missing")

    # 存続状態変更と、消滅後のプロファイル変更・再遷移拒否。
    dissolved = commands.change_status(created.id, ChangeCorporationStatusInput(status="dissolved"))
    assert dissolved.status == "dissolved"
    with pytest.raises(ApplicationBadRequestError) as dissolved_update_exc:
        commands.update_corporation(
            created.id,
            UpdateCorporationInput(name="解散後変更", provided_fields=frozenset({"name"})),
        )
    assert dissolved_update_exc.value.code == "INVALID_UPDATE"
    with pytest.raises(ApplicationBadRequestError):
        commands.change_status(created.id, ChangeCorporationStatusInput(status="active"))


@pytest.mark.parametrize(
    ("target_status", "expected_kind"),
    [
        ("dissolved", CorporationChangeKind.DISSOLUTION),
        ("merged_out", CorporationChangeKind.MERGER),
    ],
)
def test_change_status_persists_domain_transition_and_matching_history(
    target_status: str,
    expected_kind: CorporationChangeKind,
) -> None:
    store: dict[str, CorporationHistory] = {}
    events: list[str] = []
    fixed_now = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)

    commands = CorporationCommandService(
        uow_factory=lambda: _FakeCorporationUnitOfWork(store, events),
        clock=_FixedClock(fixed_now),
        id_generator=_SequentialIdGenerator(),
    )
    created = commands.register_corporation(
        RegisterCorporationInput(
            category="corporation",
            name="株式会社テスト薬局",
            representative_name="山田 太郎",
            usage_status="active",
        )
    )
    surviving = (
        commands.register_corporation(
            RegisterCorporationInput(
                category="corporation",
                name="株式会社存続薬局",
                representative_name="佐藤 花子",
            )
        )
        if target_status == "merged_out"
        else None
    )

    updated = commands.change_status(
        created.id,
        ChangeCorporationStatusInput(
            status=target_status,
            evidence="登記簿を確認" if surviving is not None else None,
            surviving_corporation_id=surviving.id if surviving is not None else None,
        ),
    )

    history = store[created.id]
    saved_corp = history.corporation
    latest_revision = history.revisions[-1]
    assert updated.status == target_status
    assert updated.usage_status == "suspended"
    assert saved_corp.status == CorporationStatus(target_status)
    assert saved_corp.usage_status == CorporationUsageStatus.SUSPENDED
    assert latest_revision.kind == expected_kind
    assert latest_revision.status == saved_corp.status
    assert latest_revision.usage_status == saved_corp.usage_status
    assert latest_revision.recorded_at == saved_corp.updated_at

    with pytest.raises(ApplicationBadRequestError):
        commands.change_usage_status(
            created.id,
            ChangeCorporationUsageStatusInput(usage_status="active"),
        )

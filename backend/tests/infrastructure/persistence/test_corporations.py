"""法人コンテキストの永続化（Repository / QueryPort）テスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.application.corporate.contracts import ListCorporationsQuery
from app.domain.corporate import (
    CorporateAddress,
    CorporateNumber,
    Corporation,
    CorporationCategory,
    CorporationChangeKind,
    CorporationId,
    CorporationName,
    CorporationNotFoundError,
    CorporationStatus,
    CorporationUsageStatus,
    DuplicateCorporateNumberError,
    InvalidCorporationTransitionError,
)
from app.domain.foundation import (
    AwareDatetime,
    DomainConflictError,
    DomainValidationError,
    EffectiveDateRange,
)
from app.infrastructure.persistence import (
    SqlAlchemyCorporationQueryPort,
    SqlAlchemyCorporationUnitOfWorkFactory,
    create_app_engine,
    metadata,
)
from app.infrastructure.persistence.corporation_repository import (
    load_corporation_projection_records,
)


def test_sqlalchemy_corporation_persistence_and_unicode_search(tmp_path: Path) -> None:
    db_path = tmp_path / "persist" / "corporations.db"
    t1 = AwareDatetime(datetime(2026, 11, 21, 9, 0, tzinfo=UTC))
    t2 = AwareDatetime(datetime(2026, 11, 21, 9, 5, tzinfo=UTC))
    today = date(2026, 11, 21)

    engine = create_app_engine(str(db_path))
    metadata.create_all(engine)
    uow_factory = SqlAlchemyCorporationUnitOfWorkFactory(engine)

    try:
        with uow_factory() as uow:
            c1 = Corporation.register(
                id=CorporationId("c-1"),
                category=CorporationCategory.CORPORATION,
                name=CorporationName("株式会社Über薬局"),
                corporate_number=CorporateNumber("1234567890123"),
                address=CorporateAddress("東京都千代田区"),
                recorded_at=t1,
            )
            c2 = Corporation.register(
                id=CorporationId("c-2"),
                category=CorporationCategory.INDIVIDUAL,
                name=CorporationName("佐藤薬局"),
                corporate_number=None,
                address=CorporateAddress("大阪府大阪市"),
                recorded_at=t2,
            )
            uow.corporations.add(c1, c1.registration(EffectiveDateRange(today)))
            uow.corporations.add(c2, c2.registration(EffectiveDateRange(today)))
            uow.commit()
    finally:
        engine.dispose()

    reopened_engine = create_app_engine(str(db_path))
    query_port = SqlAlchemyCorporationQueryPort(reopened_engine)
    try:
        all_items = query_port.list_corporations(ListCorporationsQuery()).items
        assert [item.id for item in all_items] == ["c-2", "c-1"]

        assert [
            item.id
            for item in query_port.list_corporations(
                ListCorporationsQuery(category="individual")
            ).items
        ] == ["c-2"]
        assert [
            item.id
            for item in query_port.list_corporations(ListCorporationsQuery(query="über")).items
        ] == ["c-1"]
        assert [
            item.id
            for item in query_port.list_corporations(
                ListCorporationsQuery(query="1234567890123")
            ).items
        ] == ["c-1"]
    finally:
        reopened_engine.dispose()


def test_sqlalchemy_repository_translates_constraints_and_rolls_back(tmp_path: Path) -> None:
    db_path = tmp_path / "constraints.db"
    now = AwareDatetime(datetime(2026, 11, 21, 9, 0, tzinfo=UTC))
    today = date(2026, 11, 21)

    engine = create_app_engine(str(db_path))
    metadata.create_all(engine)
    uow_factory = SqlAlchemyCorporationUnitOfWorkFactory(engine)

    try:
        with uow_factory() as uow:
            c1 = Corporation.register(
                id=CorporationId("c-1"),
                category=CorporationCategory.CORPORATION,
                name=CorporationName("法人1"),
                corporate_number=CorporateNumber("1111111111111"),
                address=CorporateAddress(""),
                recorded_at=now,
            )
            uow.corporations.add(c1, c1.registration(EffectiveDateRange(today)))
            uow.commit()

        # 同一 UoW 内で別の法人追加後に法人番号一意制約が発火すると、全体がロールバックされる。
        with pytest.raises(DuplicateCorporateNumberError), uow_factory() as uow:
            temp = Corporation.register(
                id=CorporationId("c-temp"),
                category=CorporationCategory.INDIVIDUAL,
                name=CorporationName("ロールバック対象"),
                corporate_number=None,
                address=CorporateAddress(""),
                recorded_at=now,
            )
            dup = Corporation.register(
                id=CorporationId("c-2"),
                category=CorporationCategory.CORPORATION,
                name=CorporationName("重複法人"),
                corporate_number=CorporateNumber("1111111111111"),
                address=CorporateAddress(""),
                recorded_at=now,
            )
            uow.corporations.add(temp, temp.registration(EffectiveDateRange(today)))
            uow.corporations.add(dup, dup.registration(EffectiveDateRange(today)))

        with uow_factory() as uow:
            assert uow.corporations.get(CorporationId("c-temp")) is None

        # 主キー重複は DomainConflictError に変換される。
        with pytest.raises(DomainConflictError), uow_factory() as uow:
            dup_id = Corporation.register(
                id=CorporationId("c-1"),
                category=CorporationCategory.INDIVIDUAL,
                name=CorporationName("ID重複"),
                corporate_number=None,
                address=CorporateAddress(""),
                recorded_at=now,
            )
            uow.corporations.add(dup_id, dup_id.registration(EffectiveDateRange(today)))

        # 存在しない ID に対する save は CorporationNotFoundError を送出する。
        with pytest.raises(CorporationNotFoundError), uow_factory() as uow:
            missing = Corporation.register(
                id=CorporationId("missing-id"),
                category=CorporationCategory.INDIVIDUAL,
                name=CorporationName("未登録"),
                corporate_number=None,
                address=CorporateAddress(""),
                recorded_at=now,
            )
            uow.corporations.save(missing, as_of_today=today)
        with pytest.raises(CorporationNotFoundError), uow_factory() as uow:
            revision = replace(
                missing.registration(EffectiveDateRange(today)),
                kind=CorporationChangeKind.PROFILE,
            )
            uow.corporations.save(missing, as_of_today=today, revision=revision)
    finally:
        engine.dispose()


def test_sqlalchemy_repository_reads_current_fields_and_history_separately(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "aggregate_history.db"
    t0 = AwareDatetime(datetime(2026, 11, 21, 9, 0, tzinfo=UTC))
    t1 = AwareDatetime(t0.value + timedelta(minutes=1))
    t2 = AwareDatetime(t0.value + timedelta(minutes=2))
    d0 = date(2026, 11, 21)

    engine = create_app_engine(str(db_path))
    metadata.create_all(engine)
    uow_factory = SqlAlchemyCorporationUnitOfWorkFactory(engine)

    try:
        with uow_factory() as uow:
            corp = Corporation.register(
                id=CorporationId("legacy-corp"),
                category=CorporationCategory.CORPORATION,
                name=CorporationName("既存法人"),
                corporate_number=None,
                address=CorporateAddress(""),
                recorded_at=t0,
            )
            registration = corp.registration(EffectiveDateRange(d0))
            with pytest.raises(DomainValidationError, match="先頭"):
                uow.corporations.add(
                    corp, replace(registration, kind=CorporationChangeKind.PROFILE)
                )
            uow.corporations.add(corp, registration)
            uow.commit()

        with uow_factory() as uow:
            loaded = uow.corporations.get(CorporationId("legacy-corp"))
            assert loaded is not None
            assert loaded.representative_name is None

            renamed = loaded.update_profile(
                baseline=uow.corporations.get_at(loaded, d0),
                effective_date=d0,
                recorded_at=t1,
                name=CorporationName("改称後法人"),
            )
            uow.corporations.save(loaded, as_of_today=d0, revision=renamed)
            current = uow.corporations.get(loaded.id)
            assert current is not None
            dissolved = current.change_status(
                CorporationStatus.DISSOLVED,
                effective_date=d0,
                recorded_at=t2,
                baseline=uow.corporations.get_at(current, d0),
            )
            saved = uow.corporations.save(current, as_of_today=d0, revision=dissolved)
            retried = uow.corporations.save(current, as_of_today=d0, revision=dissolved)
            assert retried == saved
            for stale in (
                renamed,
                replace(renamed, recorded_at=AwareDatetime(t2.value + timedelta(seconds=1))),
            ):
                with pytest.raises(DomainConflictError, match="履歴の整合性"):
                    uow.corporations.save(loaded, as_of_today=d0, revision=stale)
            uow.commit()

        t3 = AwareDatetime(t2.value + timedelta(seconds=1))
        with uow_factory() as uow:
            stale_usage = loaded.change_usage_status(CorporationUsageStatus.ACTIVE, updated_at=t3)
            with pytest.raises(DomainConflictError):
                uow.corporations.save(stale_usage, as_of_today=d0)
            uow.commit()

        with uow_factory() as uow:
            restored = uow.corporations.get(CorporationId("legacy-corp"))
            assert restored is not None
            assert restored.status == CorporationStatus.DISSOLVED
            assert restored.name == CorporationName("改称後法人")
            invalid_transition = replace(
                dissolved,
                status=CorporationStatus.MERGED_OUT,
                kind=CorporationChangeKind.MERGER,
                recorded_at=t3,
            )
            with pytest.raises(InvalidCorporationTransitionError):
                uow.corporations.save(restored, as_of_today=d0, revision=invalid_transition)
            uow.commit()

        history = SqlAlchemyCorporationQueryPort(engine).get_corporation_history(
            CorporationId("legacy-corp")
        )
        assert history is not None
        assert [rev.kind for rev in history.aggregate.revisions] == [
            CorporationChangeKind.REGISTRATION,
            CorporationChangeKind.PROFILE,
            CorporationChangeKind.DISSOLUTION,
        ]
    finally:
        engine.dispose()


def test_projection_reads_only_revisions_needed_for_the_visible_interval() -> None:
    start = date(2025, 1, 1)
    timestamp = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
    corporation = Corporation.register(
        id=CorporationId("corp-period"),
        category=CorporationCategory.CORPORATION,
        name=CorporationName("初期法人名"),
        address=CorporateAddress(""),
        recorded_at=timestamp,
    )
    engine = create_app_engine(":memory:")
    try:
        metadata.create_all(engine)
        uow_factory = SqlAlchemyCorporationUnitOfWorkFactory(engine)
        with uow_factory() as uow:
            uow.corporations.add(corporation, corporation.registration(EffectiveDateRange(start)))
            for month in range(2, 10):
                current = uow.corporations.get(corporation.id)
                assert current is not None
                begin = date(2025, month, 1)
                correction = current.correct_history(
                    baseline=uow.corporations.get_at(current, begin),
                    recorded_at=AwareDatetime(timestamp.value + timedelta(minutes=month)),
                    name=CorporationName(f"{month}月の法人名"),
                    valid_from=begin,
                    valid_to=date(2025, month, 10),
                    update_valid_to=True,
                )
                uow.corporations.save(current, as_of_today=start, revision=correction)
            uow.commit()

        day = date(2025, 5, 15)
        with engine.connect() as connection:
            candidates = load_corporation_projection_records(
                connection, [corporation.id.value], day
            )[corporation.id.value]
        with uow_factory() as uow:
            snapshot = uow.corporations.get_at(corporation, day)
            full_history = uow.corporations.get_with_audit(corporation.id)
        assert full_history is not None
        assert len(full_history.aggregate.revisions) == 9
        assert len(candidates) <= 5
        assert snapshot == full_history.aggregate.snapshot_at(day)
        assert snapshot is not None
        assert snapshot.name == corporation.name
        assert snapshot.period == EffectiveDateRange(date(2025, 5, 10), date(2025, 6, 1))
    finally:
        engine.dispose()

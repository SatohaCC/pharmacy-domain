"""法人コンテキストのドメイン単体テスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import pytest

from app.domain.corporate import (
    CorporateAddress,
    CorporateNumber,
    Corporation,
    CorporationCategory,
    CorporationChangeKind,
    CorporationEvidence,
    CorporationId,
    CorporationName,
    CorporationNotFoundError,
    CorporationRevision,
    CorporationStatus,
    CorporationUsageStatus,
    DuplicateCorporateNumberError,
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
    RepresentativeName,
)
from app.domain.foundation import (
    AwareDatetime,
    DomainConflictError,
    DomainNotFoundError,
    DomainValidationError,
    EffectiveDateRange,
)

_DEFAULT_CORPORATE_NUMBER = CorporateNumber("1234567890123")
_DEFAULT_DATE = date(2026, 11, 21)


def _make_corporation(
    *,
    category: CorporationCategory = CorporationCategory.CORPORATION,
    corporate_number: CorporateNumber | None = _DEFAULT_CORPORATE_NUMBER,
    created_at: datetime | None = None,
    usage_status: CorporationUsageStatus = CorporationUsageStatus.NOT_STARTED,
) -> Corporation:
    base_dt = created_at or datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    return Corporation.register(
        id=CorporationId("corp-1"),
        category=category,
        name=CorporationName("株式会社さくら薬局"),
        corporate_number=corporate_number,
        address=CorporateAddress("東京都新宿区"),
        period=EffectiveDateRange(_DEFAULT_DATE),
        recorded_at=AwareDatetime(base_dt),
        usage_status=usage_status,
    )


def test_corporation_id_validates_pattern_and_length() -> None:
    assert CorporationId.parse("  corp-1_A  ") == CorporationId("corp-1_A")
    assert CorporationId("a" * 128).value == "a" * 128

    with pytest.raises(DomainValidationError, match="空文字"):
        CorporationId("   ")
    with pytest.raises(DomainValidationError, match="使用できない文字"):
        CorporationId("corp/1")
    with pytest.raises(DomainValidationError, match="128 文字以内"):
        CorporationId("a" * 129)


def test_corporation_name_validates_invariants() -> None:
    assert CorporationName.parse("  株式会社テスト薬局  ") == CorporationName("株式会社テスト薬局")
    assert CorporationName("あ" * 200).value == "あ" * 200

    with pytest.raises(DomainValidationError, match="空文字") as empty_exc:
        CorporationName.parse("   ")
    assert empty_exc.value.details == {"field": "name"}

    with pytest.raises(DomainValidationError, match="空文字") as spaced_exc:
        CorporationName("  株式会社テスト薬局  ")
    assert spaced_exc.value.details == {"field": "name"}

    with pytest.raises(DomainValidationError, match="文字列") as type_exc:
        CorporationName.parse(cast(Any, 123))
    assert type_exc.value.details == {"field": "name"}

    with pytest.raises(DomainValidationError, match="制御文字"):
        CorporationName("株式会社\nテスト薬局")
    with pytest.raises(DomainValidationError, match="制御文字"):
        CorporationName("株式会社\x00テスト薬局")
    with pytest.raises(DomainValidationError, match="200 文字以内"):
        CorporationName("あ" * 201)


def test_representative_name_validates_invariants() -> None:
    assert RepresentativeName.parse("  山田 太郎  ") == RepresentativeName("山田 太郎")
    assert RepresentativeName("あ" * 200).value == "あ" * 200

    with pytest.raises(DomainValidationError, match="代表者名") as empty_exc:
        RepresentativeName("")
    assert empty_exc.value.details == {"field": "representative_name"}

    with pytest.raises(DomainValidationError, match="代表者名") as parsed_empty_exc:
        RepresentativeName.parse("   ")
    assert parsed_empty_exc.value.details == {"field": "representative_name"}

    with pytest.raises(DomainValidationError, match="文字列") as type_exc:
        RepresentativeName.parse(cast(Any, 123))
    assert type_exc.value.details == {"field": "representative_name"}

    with pytest.raises(DomainValidationError, match="前後"):
        RepresentativeName("  山田太郎  ")
    with pytest.raises(DomainValidationError, match="制御文字"):
        RepresentativeName("山田\n太郎")
    with pytest.raises(DomainValidationError, match="200 文字以内"):
        RepresentativeName("あ" * 201)

    corp = _make_corporation()
    assert corp.latest_revision.representative_name is None
    later = AwareDatetime(corp.created_at.value + timedelta(minutes=1))
    updated = corp.update_profile(
        effective_date=_DEFAULT_DATE,
        representative_name=RepresentativeName("佐藤 花子"),
        recorded_at=later,
    )
    assert updated.latest_revision.representative_name == RepresentativeName("佐藤 花子")
    dissolved = updated.change_status(
        CorporationStatus.DISSOLVED,
        effective_date=_DEFAULT_DATE,
        recorded_at=AwareDatetime(later.value + timedelta(minutes=1)),
    )
    assert dissolved.latest_revision.representative_name == RepresentativeName("佐藤 花子")


def test_corporate_number_validates_13_ascii_digits() -> None:
    assert CorporateNumber.parse(" 1234567890123 ") == CorporateNumber("1234567890123")

    for invalid in (
        "",
        "123456789012",
        "12345678901234",
        "123456789012a",
        "１２３４５６７８９０１２３",
    ):
        with pytest.raises(DomainValidationError) as exc:
            CorporateNumber.parse(invalid)
        assert exc.value.details == {"field": "corporate_number"}

    with pytest.raises(DomainValidationError, match="文字列") as type_exc:
        CorporateNumber.parse(cast(Any, 1234567890123))
    assert type_exc.value.details == {"field": "corporate_number"}


def test_corporation_evidence_validates_invariants() -> None:
    assert CorporationEvidence.parse("  契約書を確認\n別紙参照  ") == CorporationEvidence(
        "契約書を確認\n別紙参照"
    )
    assert CorporationEvidence("あ" * 1000).value == "あ" * 1000

    with pytest.raises(DomainValidationError, match="空文字") as empty_exc:
        CorporationEvidence.parse("   ")
    assert empty_exc.value.details == {"field": "evidence"}

    with pytest.raises(DomainValidationError, match="文字列") as type_exc:
        CorporationEvidence.parse(cast(Any, 123))
    assert type_exc.value.details == {"field": "evidence"}

    with pytest.raises(DomainValidationError, match="制御文字") as ctrl_exc:
        CorporationEvidence("契約書\x00確認")
    assert ctrl_exc.value.details == {"field": "evidence"}

    with pytest.raises(DomainValidationError, match="1000 文字以内") as len_exc:
        CorporationEvidence("あ" * 1001)
    assert len_exc.value.details == {"field": "evidence"}


def test_corporate_address_validates_invariants() -> None:
    assert CorporateAddress("") == CorporateAddress("")
    assert CorporateAddress.parse("   ") == CorporateAddress("")
    assert CorporateAddress.parse("  東京都渋谷区  ") == CorporateAddress("東京都渋谷区")
    assert CorporateAddress("あ" * 500).value == "あ" * 500

    with pytest.raises(DomainValidationError, match="前後に空白"):
        CorporateAddress("   ")
    with pytest.raises(DomainValidationError, match="前後に空白"):
        CorporateAddress("  東京都渋谷区  ")
    with pytest.raises(DomainValidationError, match="制御文字"):
        CorporateAddress("東京都\r\n渋谷区")
    with pytest.raises(DomainValidationError, match="500 文字以内"):
        CorporateAddress("あ" * 501)


def test_corporation_post_init_enforces_aggregate_invariants() -> None:
    base_dt = datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    t0 = AwareDatetime(base_dt)
    t1 = AwareDatetime(base_dt + timedelta(seconds=1))
    t2 = AwareDatetime(base_dt + timedelta(seconds=2))
    base_rev = CorporationRevision(
        name=CorporationName("株式会社さくら薬局"),
        corporate_number=None,
        address=CorporateAddress("東京都新宿区"),
        status=CorporationStatus.ACTIVE,
        usage_status=CorporationUsageStatus.NOT_STARTED,
        period=EffectiveDateRange(_DEFAULT_DATE),
        recorded_at=t0,
        kind=CorporationChangeKind.REGISTRATION,
    )

    # 個人区分は法人番号なし、法人区分は番号未確認（None）も許容する。
    individual = _make_corporation(
        category=CorporationCategory.INDIVIDUAL,
        corporate_number=None,
    )
    assert individual.latest_revision.corporate_number is None

    unverified_corp = _make_corporation(
        category=CorporationCategory.CORPORATION,
        corporate_number=None,
    )
    assert unverified_corp.latest_revision.corporate_number is None

    # 個人区分は 13 桁法人番号を持てない。
    with pytest.raises(DomainValidationError, match="個人区分"):
        _make_corporation(
            category=CorporationCategory.INDIVIDUAL,
            corporate_number=CorporateNumber("1234567890123"),
        )

    # 履歴が空の場合はエラー。
    with pytest.raises(DomainValidationError, match="少なくとも1件"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.NOT_STARTED,
            updated_at=t0,
            revisions=(),
        )

    # 先頭が登録または移行以外の場合はエラー。
    with pytest.raises(DomainValidationError, match="先頭は登録または移行"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.NOT_STARTED,
            updated_at=t0,
            revisions=(replace(base_rev, kind=CorporationChangeKind.PROFILE),),
        )

    # 2件目以降に登録または移行が含まれる場合はエラー。
    with pytest.raises(DomainValidationError, match="先頭以外の位置"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.NOT_STARTED,
            updated_at=t1,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=CorporationName("再登録"),
                    corporate_number=None,
                    address=CorporateAddress("東京都"),
                    status=CorporationStatus.ACTIVE,
                    usage_status=CorporationUsageStatus.NOT_STARTED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t1,
                    kind=CorporationChangeKind.REGISTRATION,
                ),
            ),
        )

    # 更新日時が作成日時より前の場合はエラー。
    with pytest.raises(DomainValidationError, match="作成日時以降"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t1,
            usage_status=CorporationUsageStatus.NOT_STARTED,
            updated_at=t0,
            revisions=(replace(base_rev, recorded_at=t1),),
        )

    # 記録日時が単調増加でない場合はエラー。
    with pytest.raises(DomainValidationError, match="直前の記録より後"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.NOT_STARTED,
            updated_at=t0,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=CorporationName("同時刻"),
                    corporate_number=None,
                    address=CorporateAddress("東京都"),
                    status=CorporationStatus.ACTIVE,
                    usage_status=CorporationUsageStatus.NOT_STARTED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t0,
                    kind=CorporationChangeKind.PROFILE,
                ),
            ),
        )

    # 複数の終端状態遷移はエラー。
    with pytest.raises(InvalidCorporationTransitionError, match="存続状態は変更できません"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.SUSPENDED,
            updated_at=t2,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=base_rev.name,
                    corporate_number=None,
                    address=base_rev.address,
                    status=CorporationStatus.DISSOLVED,
                    usage_status=CorporationUsageStatus.SUSPENDED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t1,
                    kind=CorporationChangeKind.DISSOLUTION,
                ),
                CorporationRevision(
                    name=base_rev.name,
                    corporate_number=None,
                    address=base_rev.address,
                    status=CorporationStatus.MERGED_OUT,
                    usage_status=CorporationUsageStatus.SUSPENDED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t2,
                    kind=CorporationChangeKind.MERGER,
                ),
            ),
        )

    # 終端状態で利用中（ACTIVE）はエラー。
    with pytest.raises(InvalidCorporationTransitionError, match="開始・再開できません"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.ACTIVE,
            updated_at=t1,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=base_rev.name,
                    corporate_number=None,
                    address=base_rev.address,
                    status=CorporationStatus.DISSOLVED,
                    usage_status=CorporationUsageStatus.SUSPENDED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t1,
                    kind=CorporationChangeKind.DISSOLUTION,
                ),
            ),
        )

    # 自己合併はエラー。
    with pytest.raises(DomainValidationError, match="同じ法人を合併先"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.SUSPENDED,
            updated_at=t1,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=base_rev.name,
                    corporate_number=None,
                    address=base_rev.address,
                    status=CorporationStatus.MERGED_OUT,
                    usage_status=CorporationUsageStatus.SUSPENDED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t1,
                    kind=CorporationChangeKind.MERGER,
                    evidence=CorporationEvidence("合併契約"),
                    surviving_corporation_id=CorporationId("corp-1"),
                ),
            ),
        )

    # 根拠なしの合併先指定はエラー。
    with pytest.raises(DomainValidationError, match="根拠が必要"):
        Corporation(
            id=CorporationId("corp-1"),
            category=CorporationCategory.CORPORATION,
            created_at=t0,
            usage_status=CorporationUsageStatus.SUSPENDED,
            updated_at=t1,
            revisions=(
                base_rev,
                CorporationRevision(
                    name=base_rev.name,
                    corporate_number=None,
                    address=base_rev.address,
                    status=CorporationStatus.MERGED_OUT,
                    usage_status=CorporationUsageStatus.SUSPENDED,
                    period=EffectiveDateRange(_DEFAULT_DATE),
                    recorded_at=t1,
                    kind=CorporationChangeKind.MERGER,
                    evidence=None,
                    surviving_corporation_id=CorporationId("corp-2"),
                ),
            ),
        )


def test_corporation_update_profile_validates_all_branches() -> None:
    base_dt = datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    corp = _make_corporation(created_at=base_dt)

    with pytest.raises(EmptyCorporationUpdateError):
        corp.update_profile(
            effective_date=_DEFAULT_DATE,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )

    # 法人番号の設定と解除の同時指定は禁止する。
    with pytest.raises(InvalidCorporationUpdateError, match="同時に指定できません"):
        corp.update_profile(
            effective_date=_DEFAULT_DATE,
            corporate_number=CorporateNumber("9999999999999"),
            clear_corporate_number=True,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )

    # 同一・過去タイムスタンプの更新は禁止し、元インスタンスは不変のまま維持する。
    with pytest.raises(DomainValidationError, match="より後の日時"):
        corp.update_profile(
            effective_date=_DEFAULT_DATE,
            name=CorporationName("同時刻不可"),
            recorded_at=AwareDatetime(base_dt),
        )

    renamed = corp.update_profile(
        effective_date=_DEFAULT_DATE,
        name=CorporationName("株式会社さくら薬局ホールディングス"),
        recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
    )
    assert renamed.latest_revision.name.value == "株式会社さくら薬局ホールディングス"
    assert corp.latest_revision.name.value == "株式会社さくら薬局"

    # 所在地・法人番号の単体更新と法人番号の解除。
    relocated = renamed.update_profile(
        effective_date=_DEFAULT_DATE,
        address=CorporateAddress("大阪府大阪市"),
        recorded_at=AwareDatetime(base_dt + timedelta(minutes=2)),
    )
    assert relocated.latest_revision.address.value == "大阪府大阪市"

    cleared = relocated.update_profile(
        effective_date=_DEFAULT_DATE,
        clear_corporate_number=True,
        recorded_at=AwareDatetime(base_dt + timedelta(minutes=3)),
    )
    assert cleared.latest_revision.corporate_number is None

    reassigned = cleared.update_profile(
        effective_date=_DEFAULT_DATE,
        corporate_number=CorporateNumber("9876543210123"),
        recorded_at=AwareDatetime(base_dt + timedelta(minutes=4)),
    )
    assert reassigned.latest_revision.corporate_number == CorporateNumber("9876543210123")

    # 過去の更新日時への逆行を禁止する。
    with pytest.raises(DomainValidationError, match="より後の日時"):
        reassigned.update_profile(
            effective_date=_DEFAULT_DATE,
            address=CorporateAddress("逆行アドレス"),
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )

    # 個人区分は法人番号の設定も解除も不可。
    individual = _make_corporation(
        category=CorporationCategory.INDIVIDUAL,
        corporate_number=None,
        created_at=base_dt,
    )
    with pytest.raises(DomainValidationError, match="個人区分"):
        individual.update_profile(
            effective_date=_DEFAULT_DATE,
            corporate_number=CorporateNumber("1234567890123"),
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )
    with pytest.raises(InvalidCorporationUpdateError, match="解除できません"):
        individual.update_profile(
            effective_date=_DEFAULT_DATE,
            clear_corporate_number=True,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )


def test_corporation_change_status_and_terminal_locks() -> None:
    base_dt = datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    corp = _make_corporation(created_at=base_dt)

    # 同一状態への遷移は禁止する。
    with pytest.raises(InvalidCorporationTransitionError, match="現在と同じ") as same_exc:
        corp.change_status(
            CorporationStatus.ACTIVE,
            effective_date=_DEFAULT_DATE,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=1)),
        )
    assert same_exc.value.details == {
        "current_status": "active",
        "target_status": "active",
    }

    # 過去の更新日時への逆行を禁止する。
    with pytest.raises(DomainValidationError, match="より後の日時"):
        corp.change_status(
            CorporationStatus.DISSOLVED,
            effective_date=_DEFAULT_DATE,
            recorded_at=AwareDatetime(base_dt - timedelta(minutes=1)),
        )

    for terminal_status in (CorporationStatus.DISSOLVED, CorporationStatus.MERGED_OUT):
        terminated = corp.change_status(
            terminal_status,
            effective_date=_DEFAULT_DATE,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=10)),
        )
        assert terminated.status == terminal_status

        # 解散・合併消滅後は基本情報の変更と再遷移を禁止する。
        with pytest.raises(
            InvalidCorporationUpdateError, match="基本情報は変更できません"
        ) as upd_exc:
            terminated.update_profile(
                effective_date=_DEFAULT_DATE,
                name=CorporationName("変更不可"),
                recorded_at=AwareDatetime(base_dt + timedelta(minutes=12)),
            )
        assert upd_exc.value.details == {"current_status": terminal_status.value}

        with pytest.raises(
            InvalidCorporationTransitionError, match="存続状態は変更できません"
        ) as tr_exc:
            terminated.change_status(
                CorporationStatus.ACTIVE,
                effective_date=_DEFAULT_DATE,
                recorded_at=AwareDatetime(base_dt + timedelta(minutes=15)),
            )
        assert tr_exc.value.details == {
            "current_status": terminal_status.value,
            "target_status": "active",
        }


def test_corporate_domain_exceptions_expose_expected_codes_and_details() -> None:
    not_found = CorporationNotFoundError()
    assert isinstance(not_found, DomainNotFoundError)
    assert not_found.code == "CORPORATION_NOT_FOUND"
    assert not_found.details == {"resource": "corporation"}

    duplicate = DuplicateCorporateNumberError()
    assert isinstance(duplicate, DomainConflictError)
    assert duplicate.code == "DUPLICATE_CORPORATE_NUMBER"
    assert duplicate.details == {"field": "corporate_number"}

    empty_update = EmptyCorporationUpdateError()
    assert isinstance(empty_update, DomainValidationError)
    assert empty_update.code == "EMPTY_UPDATE"

    invalid_update = InvalidCorporationUpdateError(details={"field": "corporate_number"})
    assert isinstance(invalid_update, DomainValidationError)
    assert invalid_update.code == "INVALID_UPDATE"
    assert invalid_update.details == {"field": "corporate_number"}

    invalid_transition = InvalidCorporationTransitionError(
        "遷移不可。",
        details={"current_status": "dissolved", "target_status": "active"},
    )
    assert isinstance(invalid_transition, DomainValidationError)
    assert invalid_transition.code == "INVALID_CORPORATION_TRANSITION"
    assert invalid_transition.details == {
        "current_status": "dissolved",
        "target_status": "active",
    }


def test_corporation_status_requires_explicit_rule_and_preserves_strenum_compatibility() -> None:
    assert CorporationStatus.ACTIVE == "active"
    assert CorporationStatus("dissolved") is CorporationStatus.DISSOLVED
    assert CorporationStatus.ACTIVE.is_terminal is False
    assert CorporationStatus.ACTIVE.suspends_usage is False
    assert CorporationStatus.ACTIVE.allows_profile_update is True
    assert CorporationStatus.ACTIVE.allows_usage_activation is True

    for terminal in (CorporationStatus.DISSOLVED, CorporationStatus.MERGED_OUT):
        assert terminal.is_terminal is True
        assert terminal.suspends_usage is True
        assert terminal.allows_profile_update is False
        assert terminal.allows_usage_activation is False

    new_member = cast(Any, CorporationStatus)._new_member_
    with pytest.raises(TypeError, match="CorporationStatusRule"):
        new_member(CorporationStatus, "broken")

    with pytest.raises(TypeError, match="CorporationStatusRule"):
        new_member(CorporationStatus, "broken", "not_a_rule")


def test_corporation_status_transition_suspends_usage_and_blocks_profile_update() -> None:
    base_dt = datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    active_corp = _make_corporation(created_at=base_dt).change_usage_status(
        CorporationUsageStatus.ACTIVE,
        updated_at=AwareDatetime(base_dt + timedelta(minutes=1)),
    )
    active_corp.ensure_profile_updatable()

    for terminal_status in (CorporationStatus.DISSOLVED, CorporationStatus.MERGED_OUT):
        terminated = active_corp.change_status(
            terminal_status,
            effective_date=_DEFAULT_DATE,
            recorded_at=AwareDatetime(base_dt + timedelta(minutes=2)),
        )
        assert terminated.usage_status == CorporationUsageStatus.SUSPENDED

        with pytest.raises(InvalidCorporationUpdateError) as exc:
            terminated.ensure_profile_updatable()
        assert exc.value.details == {"current_status": terminal_status.value}

        with pytest.raises(InvalidCorporationTransitionError):
            terminated.change_usage_status(
                CorporationUsageStatus.ACTIVE,
                updated_at=AwareDatetime(base_dt + timedelta(minutes=3)),
            )

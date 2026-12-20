"""保守代行セッション（AssumeRole）ドメインモデルの単体テスト。"""

from datetime import UTC, datetime, timedelta
from typing import TypedDict, Unpack, cast

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import DelegatedSupportSession
from app.domain.tenant_access.exceptions import InvalidPermissionTargetError
from app.domain.tenant_access.identifiers import DelegatedSupportSessionId
from app.domain.tenant_access.value_objects import (
    DelegatedSupportOperation,
    DelegatedSupportStatus,
)


def _at(hours: int) -> AwareDatetime:
    return AwareDatetime(datetime(2026, 12, 1, 9, 0, tzinfo=UTC) + timedelta(hours=hours))


def _at_plus(hours: int, seconds: int) -> AwareDatetime:
    return AwareDatetime(_at(hours).value + timedelta(seconds=seconds))


def _session(
    *,
    reason: str = "障害調査のため表示確認を代行する",
    allowed_operations: tuple[DelegatedSupportOperation, ...] = (
        DelegatedSupportOperation.READ,
        DelegatedSupportOperation.SEARCH,
    ),
    valid_from: AwareDatetime | None = None,
    valid_to: AwareDatetime | None = None,
    store_id: StoreId | None = None,
) -> DelegatedSupportSession:
    return DelegatedSupportSession.request(
        session_id=DelegatedSupportSessionId("dss-1"),
        tenant_id=TenantId("corp-a"),
        vendor_user_id=UserId("vendor-1"),
        requested_by=UserId("admin-1"),
        reason=reason,
        allowed_operations=allowed_operations,
        valid_from=valid_from if valid_from is not None else _at(0),
        valid_to=valid_to if valid_to is not None else _at(4),
        requested_at=_at(0),
        store_id=store_id,
    )


def test_request_normalizes_reason_and_operations() -> None:
    session = _session(
        reason="  障害調査のため表示確認を代行する  ",
        allowed_operations=(
            DelegatedSupportOperation.SEARCH,
            DelegatedSupportOperation.READ,
            DelegatedSupportOperation.READ,
        ),
    )
    assert session.status == DelegatedSupportStatus.REQUESTED
    assert session.reason == "障害調査のため表示確認を代行する"
    assert session.allowed_operations == (
        DelegatedSupportOperation.SEARCH,
        DelegatedSupportOperation.READ,
    )


def test_request_rejects_empty_reason_long_period_and_empty_operations() -> None:
    with pytest.raises(InvalidPermissionTargetError):
        _session(reason="   ")
    with pytest.raises(InvalidPermissionTargetError):
        _session(valid_to=_at(25))
    with pytest.raises(InvalidPermissionTargetError):
        _session(allowed_operations=())


def test_approve_start_end_revoke_lifecycle() -> None:
    session = _session()
    session.approve(approver_id=UserId("admin-1"), at=_at(0))
    assert session.status == DelegatedSupportStatus.APPROVED
    session.start(at=_at(1))
    # start() / end() で status が遷移するが、assert の絞り込みが残るため型だけを広げる。
    assert cast(DelegatedSupportStatus, session.status) == DelegatedSupportStatus.ACTIVE
    session.end(actor_id=UserId("admin-1"), at=_at(2))
    assert cast(DelegatedSupportStatus, session.status) == DelegatedSupportStatus.ENDED
    assert session.ended_by == UserId("admin-1")
    with pytest.raises(InvalidPermissionTargetError):
        session.revoke(actor_id=UserId("admin-1"), at=_at(2))


def test_start_outside_valid_window_and_wrong_state_are_rejected() -> None:
    session = _session()
    with pytest.raises(InvalidPermissionTargetError):
        session.start(at=_at(1))
    session.approve(approver_id=UserId("admin-1"), at=_at(0))
    with pytest.raises(InvalidPermissionTargetError):
        session.start(at=_at(5))


def test_authorize_use_enforces_scope_period_and_operations() -> None:
    session = _session(store_id=StoreId("store-1"))
    session.approve(approver_id=UserId("admin-1"), at=_at(0))
    session.start(at=_at(1))
    session.authorize_use(
        vendor_user_id=UserId("vendor-1"),
        tenant_id=TenantId("corp-a"),
        operation=DelegatedSupportOperation.READ,
        store_id=StoreId("store-1"),
        now=_at(2),
    )
    with pytest.raises(InvalidPermissionTargetError):
        session.authorize_use(
            vendor_user_id=UserId("vendor-9"),
            tenant_id=TenantId("corp-a"),
            operation=DelegatedSupportOperation.READ,
            store_id=StoreId("store-1"),
            now=_at(2),
        )
    with pytest.raises(InvalidPermissionTargetError):
        session.authorize_use(
            vendor_user_id=UserId("vendor-1"),
            tenant_id=TenantId("corp-b"),
            operation=DelegatedSupportOperation.READ,
            store_id=StoreId("store-1"),
            now=_at(2),
        )
    with pytest.raises(InvalidPermissionTargetError):
        session.authorize_use(
            vendor_user_id=UserId("vendor-1"),
            tenant_id=TenantId("corp-a"),
            operation=DelegatedSupportOperation.MAINTENANCE,
            store_id=StoreId("store-1"),
            now=_at(2),
        )
    with pytest.raises(InvalidPermissionTargetError):
        session.authorize_use(
            vendor_user_id=UserId("vendor-1"),
            tenant_id=TenantId("corp-a"),
            operation=DelegatedSupportOperation.READ,
            store_id=StoreId("store-9"),
            now=_at(2),
        )
    with pytest.raises(InvalidPermissionTargetError):
        session.authorize_use(
            vendor_user_id=UserId("vendor-1"),
            tenant_id=TenantId("corp-a"),
            operation=DelegatedSupportOperation.READ,
            store_id=StoreId("store-1"),
            now=_at(5),
        )


def _session_in_state(status: DelegatedSupportStatus) -> DelegatedSupportSession:
    session = _session()
    if status == DelegatedSupportStatus.REQUESTED:
        return session
    if status == DelegatedSupportStatus.REVOKED:
        session.revoke(actor_id=UserId("admin-1"), at=_at(0))
        return session
    session.approve(approver_id=UserId("admin-1"), at=_at(0))
    if status == DelegatedSupportStatus.APPROVED:
        return session
    session.start(at=_at(1))
    if status == DelegatedSupportStatus.ACTIVE:
        return session
    session.end(actor_id=UserId("admin-1"), at=_at(2))
    return session


@pytest.mark.parametrize(
    ("reason", "accepted"),
    [
        ("", False),
        ("   ", False),
        ("x", True),
        ("a" * 500, True),
        ("a" * 501, False),
        ("  " + "a" * 500 + "  ", True),
        ("障害\n調査", False),
    ],
)
def test_reason_length_boundaries(reason: str, accepted: bool) -> None:
    if accepted:
        assert _session(reason=reason).reason == reason.strip()
    else:
        with pytest.raises(InvalidPermissionTargetError) as excinfo:
            _session(reason=reason)
        assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_REASON"


@pytest.mark.parametrize(
    ("valid_from", "valid_to", "accepted"),
    [
        (_at(0), _at(24), True),
        (_at(0), _at_plus(24, 1), False),
        (_at(4), _at(4), False),
        (_at(5), _at(4), False),
    ],
)
def test_valid_period_boundaries(
    valid_from: AwareDatetime, valid_to: AwareDatetime, accepted: bool
) -> None:
    if accepted:
        _session(valid_from=valid_from, valid_to=valid_to)
    else:
        with pytest.raises(InvalidPermissionTargetError) as excinfo:
            _session(valid_from=valid_from, valid_to=valid_to)
        assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_PERIOD"


def test_empty_operations_rejected_with_operation_code() -> None:
    with pytest.raises(InvalidPermissionTargetError) as excinfo:
        _session(allowed_operations=())
    assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_OPERATION"


_INVALID_TRANSITIONS = [
    (DelegatedSupportStatus.REQUESTED, "start"),
    (DelegatedSupportStatus.REQUESTED, "end"),
    (DelegatedSupportStatus.APPROVED, "approve"),
    (DelegatedSupportStatus.APPROVED, "end"),
    (DelegatedSupportStatus.ACTIVE, "approve"),
    (DelegatedSupportStatus.ACTIVE, "start"),
    (DelegatedSupportStatus.ENDED, "approve"),
    (DelegatedSupportStatus.ENDED, "start"),
    (DelegatedSupportStatus.ENDED, "end"),
    (DelegatedSupportStatus.ENDED, "revoke"),
    (DelegatedSupportStatus.REVOKED, "approve"),
    (DelegatedSupportStatus.REVOKED, "start"),
    (DelegatedSupportStatus.REVOKED, "end"),
    (DelegatedSupportStatus.REVOKED, "revoke"),
]


@pytest.mark.parametrize(("status", "action"), _INVALID_TRANSITIONS)
def test_invalid_transitions_rejected_with_state_code(
    status: DelegatedSupportStatus, action: str
) -> None:
    session = _session_in_state(status)
    with pytest.raises(InvalidPermissionTargetError) as excinfo:
        if action == "approve":
            session.approve(approver_id=UserId("admin-1"), at=_at(1))
        elif action == "start":
            session.start(at=_at(1))
        elif action == "end":
            session.end(actor_id=UserId("admin-1"), at=_at(1))
        else:
            session.revoke(actor_id=UserId("admin-1"), at=_at(1))
    assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_STATE"
    assert session.status == status


@pytest.mark.parametrize(
    "status",
    [
        DelegatedSupportStatus.REQUESTED,
        DelegatedSupportStatus.APPROVED,
        DelegatedSupportStatus.ACTIVE,
    ],
)
def test_revoke_allowed_states_set_actor(status: DelegatedSupportStatus) -> None:
    session = _session_in_state(status)
    session.revoke(actor_id=UserId("admin-9"), at=_at(2))
    assert session.status == DelegatedSupportStatus.REVOKED
    assert session.revoked_by == UserId("admin-9")
    assert session.revoked_at == _at(2)


@pytest.mark.parametrize(
    ("at", "accepted"),
    [(_at(0), True), (_at(4), True), (_at(-1), False), (_at(5), False)],
)
def test_start_window_boundaries(at: AwareDatetime, accepted: bool) -> None:
    session = _session_in_state(DelegatedSupportStatus.APPROVED)
    if accepted:
        session.start(at=at)
        assert session.status == DelegatedSupportStatus.ACTIVE
        assert session.started_at == at
    else:
        with pytest.raises(InvalidPermissionTargetError) as excinfo:
            session.start(at=at)
        assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_STATE"
        assert session.status == DelegatedSupportStatus.APPROVED


class _AuthorizeParams(TypedDict):
    vendor_user_id: UserId
    tenant_id: TenantId
    operation: DelegatedSupportOperation
    store_id: StoreId | None
    now: AwareDatetime


class _AuthorizeOverrides(TypedDict, total=False):
    vendor_user_id: UserId
    tenant_id: TenantId
    operation: DelegatedSupportOperation
    store_id: StoreId | None
    now: AwareDatetime


def _authorize(session: DelegatedSupportSession, **overrides: Unpack[_AuthorizeOverrides]) -> None:
    params: _AuthorizeParams = {
        "vendor_user_id": UserId("vendor-1"),
        "tenant_id": TenantId("corp-a"),
        "operation": DelegatedSupportOperation.READ,
        "store_id": StoreId("store-1"),
        "now": _at(2),
    }
    params.update(overrides)
    session.authorize_use(**params)


def test_authorize_use_rejection_codes() -> None:
    cases: list[tuple[_AuthorizeOverrides, str]] = [
        ({"vendor_user_id": UserId("vendor-9")}, "INVALID_DELEGATED_SUPPORT_SCOPE"),
        ({"tenant_id": TenantId("corp-b")}, "INVALID_DELEGATED_SUPPORT_SCOPE"),
        ({"store_id": StoreId("store-9")}, "INVALID_DELEGATED_SUPPORT_SCOPE"),
        ({"store_id": None}, "INVALID_DELEGATED_SUPPORT_SCOPE"),
        ({"operation": DelegatedSupportOperation.MAINTENANCE}, "INVALID_DELEGATED_SUPPORT_SCOPE"),
        ({"now": _at(5)}, "INVALID_DELEGATED_SUPPORT_STATE"),
        ({"now": _at(-1)}, "INVALID_DELEGATED_SUPPORT_STATE"),
    ]
    for overrides, code in cases:
        scoped = _session(store_id=StoreId("store-1"))
        scoped.approve(approver_id=UserId("admin-1"), at=_at(0))
        scoped.start(at=_at(1))
        with pytest.raises(InvalidPermissionTargetError) as excinfo:
            _authorize(scoped, **overrides)
        assert excinfo.value.code == code, overrides
        assert scoped.status == DelegatedSupportStatus.ACTIVE


def test_authorize_use_before_start_and_after_end_rejected_with_state_code() -> None:
    for status in (
        DelegatedSupportStatus.REQUESTED,
        DelegatedSupportStatus.APPROVED,
        DelegatedSupportStatus.ENDED,
        DelegatedSupportStatus.REVOKED,
    ):
        session = _session_in_state(status)
        with pytest.raises(InvalidPermissionTargetError) as excinfo:
            _authorize(session, store_id=None)
        assert excinfo.value.code == "INVALID_DELEGATED_SUPPORT_STATE", status


def test_expiry_and_usability_boundaries() -> None:
    session = _session_in_state(DelegatedSupportStatus.ACTIVE)
    assert not session.is_expired_at(_at(4))
    assert session.is_expired_at(_at_plus(4, 1))
    assert session.is_usable_at(_at(4), operation=DelegatedSupportOperation.READ)
    assert not session.is_usable_at(_at(1), operation=DelegatedSupportOperation.MAINTENANCE)
    assert not _session_in_state(DelegatedSupportStatus.APPROVED).is_usable_at(_at(1))

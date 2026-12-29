"""法定・責任者ポストおよび管理薬剤師警告メッセージのドメイン単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import StatutoryPostAssignment
from app.domain.staff.identifiers import StaffId
from app.domain.staff.services import format_managing_pharmacist_warnings
from app.domain.staff.value_objects import (
    StatutoryPostScope,
    StatutoryPostType,
)
from app.domain.store.identifiers import StoreId

_NOW = AwareDatetime(datetime(2026, 12, 5, 12, 0, tzinfo=UTC))


def test_statutory_post_assignment_invariants_and_end() -> None:
    """StatutoryPostAssignment のスコープ整合・期間不変条件と end() 遷移を検証する。"""
    assignment = StatutoryPostAssignment(
        id="post-1",
        tenant_id=TenantId("corp-1"),
        post_type=StatutoryPostType.SECURITY_OFFICER,
        scope_type=StatutoryPostScope.CORPORATION,
        store_id=None,
        staff_id=StaffId("staff-1"),
        user_id=UserId("user-1"),
        valid_from=date(2026, 12, 1),
        valid_to=None,
        appointed_by=UserId("admin-1"),
        appointed_at=_NOW,
    )
    assert assignment.is_active()

    ended = assignment.end(actor_id=UserId("admin-1"), at=_NOW, end_date=date(2026, 12, 5))
    assert not ended.is_active()
    assert ended.valid_to == date(2026, 12, 5)
    assert ended.ended_by == UserId("admin-1")

    with pytest.raises(DomainValidationError):
        StatutoryPostAssignment(
            id="post-2",
            tenant_id=TenantId("corp-1"),
            post_type=StatutoryPostType.SECURITY_OFFICER,
            scope_type=StatutoryPostScope.STORE,
            store_id=StoreId("store-1"),
            staff_id=StaffId("staff-1"),
            user_id=UserId("user-1"),
            valid_from=date(2026, 12, 1),
            valid_to=None,
            appointed_by=UserId("admin-1"),
            appointed_at=_NOW,
        )

    with pytest.raises(DomainValidationError):
        StatutoryPostAssignment(
            id="post-3",
            tenant_id=TenantId("corp-1"),
            post_type=StatutoryPostType.SECURITY_OFFICER,
            scope_type=StatutoryPostScope.CORPORATION,
            store_id=None,
            staff_id=StaffId("staff-1"),
            user_id=UserId("user-1"),
            valid_from=date(2026, 12, 5),
            valid_to=date(2026, 12, 1),
            appointed_by=UserId("admin-1"),
            appointed_at=_NOW,
        )


def test_format_managing_pharmacist_warnings() -> None:
    """管理薬剤師要件不足コードが日本語警告メッセージへ変換されることを検証する。"""
    messages = format_managing_pharmacist_warnings(
        ("pharmacy_experience", "weekly_hours", "continuous_tenure")
    )
    assert len(messages) == 3
    assert "5年以上" in messages[0]
    assert "32時間" in messages[1]
    assert "1年以上" in messages[2]

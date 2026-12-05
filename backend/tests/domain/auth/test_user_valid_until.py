"""User.valid_until（日付単位のアカウント利用終了日）のドメイン単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.auth.entities import User
from app.domain.auth.exceptions import InvalidCredentialsError
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.primitives import PasswordHash, UserDisplayName, UserLoginId
from app.domain.foundation.primitives import AwareDatetime


def _make_tenant_user(valid_until: date | None = None) -> User:
    created_at = AwareDatetime(datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC))
    return User.create_tenant_user(
        actor_id=None,
        user_id=UserId("user-1"),
        tenant_id=TenantId("corp-a"),
        login_id=UserLoginId("staff-001"),
        display_name=UserDisplayName("佐藤 花子"),
        password_hash=PasswordHash("scrypt$dummy"),
        now=created_at,
        valid_until=valid_until,
    )


def test_user_without_valid_until_is_never_expired() -> None:
    # Arrange
    user = _make_tenant_user(valid_until=None)
    far_future = AwareDatetime(datetime(2099, 12, 31, 14, 59, 59, tzinfo=UTC))

    # Act & Assert
    assert user.is_expired_at(far_future) is False
    assert user.is_active_at(far_future) is True
    user.ensure_can_authenticate(far_future)


def test_user_valid_until_jst_boundary_same_day_succeeds_next_day_fails() -> None:
    # Arrange: 利用終了日は JST 2026-06-10
    user = _make_tenant_user(valid_until=date(2026, 6, 10))
    # JST 2026-06-10 23:59:59 = UTC 2026-06-10 14:59:59
    same_day_last_sec = AwareDatetime(datetime(2026, 6, 10, 14, 59, 59, tzinfo=UTC))
    # JST 2026-06-11 00:00:00 = UTC 2026-06-10 15:00:00
    next_day_first_sec = AwareDatetime(datetime(2026, 6, 10, 15, 0, 0, tzinfo=UTC))

    # Act & Assert: 当日末までは有効
    assert user.is_expired_at(same_day_last_sec) is False
    assert user.is_active_at(same_day_last_sec) is True
    user.ensure_can_authenticate(same_day_last_sec)

    # Act & Assert: JST 翌日 00:00:00 から期限切れ
    assert user.is_expired_at(next_day_first_sec) is True
    assert user.is_active_at(next_day_first_sec) is False
    with pytest.raises(InvalidCredentialsError):
        user.ensure_can_authenticate(next_day_first_sec)


def test_user_set_valid_until_updates_and_clears_expiry() -> None:
    # Arrange
    user = _make_tenant_user(valid_until=None)
    updated_at = AwareDatetime(datetime(2026, 6, 5, 1, 0, 0, tzinfo=UTC))

    # Act: 設定
    user.set_valid_until(date(2026, 6, 30), updated_at)

    # Assert
    assert user.valid_until == date(2026, 6, 30)
    assert user.updated_at == updated_at

    # Act: 解除（無期限）
    cleared_at = AwareDatetime(datetime(2026, 6, 6, 1, 0, 0, tzinfo=UTC))
    user.set_valid_until(None, cleared_at)

    # Assert
    assert user.valid_until is None
    assert user.updated_at == cleared_at

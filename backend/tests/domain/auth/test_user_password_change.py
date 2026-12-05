"""User.change_password / reset_password（初回PW変更強制フラグ）のドメイン単体テスト。"""

from datetime import UTC, datetime

from app.domain.auth.entities import User
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.primitives import PasswordHash, UserDisplayName, UserEmail, UserLoginId
from app.domain.foundation.primitives import AwareDatetime


def test_vendor_user_starts_with_must_change_password_and_clears_on_change() -> None:
    # Arrange
    created_at = AwareDatetime(datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC))
    user = User.create_vendor_user(
        actor_id=UserId("vendor-admin"),
        user_id=UserId("vendor-1"),
        email=UserEmail("member@example.com"),
        display_name=UserDisplayName("ベンダー社員"),
        password_hash=PasswordHash("scrypt$initial"),
        now=created_at,
    )
    assert user.must_change_password is True

    # Act
    changed_at = AwareDatetime(datetime(2026, 6, 1, 1, 0, 0, tzinfo=UTC))
    user.change_password(PasswordHash("scrypt$new"), changed_at)

    # Assert
    assert user.must_change_password is False
    assert user.token_version == 1
    assert user.password_hash == PasswordHash("scrypt$new")
    assert user.updated_at == changed_at


def test_tenant_user_reset_password_sets_must_change_password() -> None:
    # Arrange
    created_at = AwareDatetime(datetime(2026, 6, 1, 0, 0, 0, tzinfo=UTC))
    user = User.create_tenant_user(
        actor_id=UserId("admin-1"),
        user_id=UserId("user-1"),
        tenant_id=TenantId("corp-a"),
        login_id=UserLoginId("staff-001"),
        display_name=UserDisplayName("佐藤 花子"),
        password_hash=PasswordHash("scrypt$initial"),
        now=created_at,
        must_change_password=False,
    )
    assert user.must_change_password is False

    # Act
    reset_at = AwareDatetime(datetime(2026, 6, 2, 0, 0, 0, tzinfo=UTC))
    user.reset_password(PasswordHash("scrypt$reset"), reset_at)

    # Assert
    assert user.must_change_password is True
    assert user.token_version == 1
    assert user.password_hash == PasswordHash("scrypt$reset")
    assert user.updated_at == reset_at

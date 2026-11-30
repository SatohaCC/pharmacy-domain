"""スタッフの基本情報と利用状態のテスト。"""

import pytest

from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart


def test_profile_can_remove_contact_while_preserving_staff_and_account() -> None:
    staff = Staff(
        id=StaffId("staff-1"),
        corporation_id=CorporationId("corp-1"),
        user_id=UserId("user-1"),
        family_name=StaffNamePart("山田"),
        given_name=StaffNamePart("花子"),
        contact=StaffContact("contact@example.com"),
    )

    updated = staff.change_profile(StaffNamePart("佐藤"), staff.given_name, None)
    inactive = updated.deactivate()

    assert (updated.id, updated.corporation_id, updated.user_id) == (
        staff.id,
        staff.corporation_id,
        staff.user_id,
    )
    assert updated.family_name.value == "佐藤"
    assert updated.given_name.value == "花子"
    assert updated.contact is None
    assert updated.active and not inactive.active
    assert "山田" not in repr(staff)
    assert "contact@example.com" not in repr(staff)


@pytest.mark.parametrize("value", [" ", "山田\x00太郎"])
def test_name_part_rejects_blank_and_control_characters(value: str) -> None:
    with pytest.raises(DomainValidationError):
        StaffNamePart.parse(value)

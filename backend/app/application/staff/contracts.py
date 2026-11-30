"""スタッフ管理の公開契約。"""

from dataclasses import dataclass, field
from typing import Literal, Protocol

type StaffRole = Literal["tenant_admin", "pharmacist", "clerk"]


@dataclass(frozen=True, slots=True)
class StaffProfileInput:
    """編集できるスタッフ基本情報。"""

    family_name: str
    given_name: str
    contact: str | None = field(repr=False)


@dataclass(frozen=True, slots=True)
class RegisterStaffInput:
    """スタッフとログインアカウントの登録入力。"""

    profile: StaffProfileInput
    email: str = field(repr=False)
    password: str = field(repr=False)
    role: StaffRole


@dataclass(frozen=True, slots=True)
class StaffView:
    """スタッフ管理画面に公開する情報。"""

    id: str
    user_id: str
    family_name: str
    given_name: str
    contact: str | None
    active: bool


class StaffPort(Protocol):
    """法人管理者向けスタッフ操作。"""

    def bootstrap_admin(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView: ...

    def list_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]: ...
    def register(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView: ...
    def update(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffProfileInput
    ) -> StaffView: ...
    def deactivate(self, actor_id: str, tenant_id: str, staff_id: str) -> StaffView: ...

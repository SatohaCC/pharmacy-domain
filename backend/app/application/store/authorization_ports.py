"""薬局認定・公費指定の認可判定に必要な外部参照の最小ポート。

auth / tenant_access コンテキストへの直接 import を避け、store
コンテキスト側で実際に使う契約だけを構造的 Protocol として定義する。
既存 Infrastructure 実装がそのまま構造的に適合するため、配線は無変更である。
"""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


class StoreTenantRole(StrEnum):
    """薬局認定・公費指定の認可判定に必要な法人ロールの最小語彙。

    auth コンテキストの RoleName と同じ文字列値を指す。共有認可語彙として
    foundation へ昇格させる候補だが、並行する他コンテキスト是正との競合を
    避けるため、本 Issue では store 側の最小型として定義する。
    """

    TENANT_ADMIN = "tenant_admin"
    TENANT_VIEWER = "tenant_viewer"


class StoreAuthScope(Protocol):
    """認可判定に必要な所属スコープの最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


def is_vendor_scope(scope: StoreAuthScope) -> bool:
    """所属スコープがベンダー全体スコープと一致するかを返す。"""
    return scope.scope_type == "vendor" and scope.tenant_id is None


def is_tenant_scope(scope: StoreAuthScope, tenant_id: TenantId) -> bool:
    """所属スコープが指定法人テナントのスコープと一致するかを返す。"""
    return scope.scope_type == "tenant" and scope.tenant_id == tenant_id


class StoreAuthUser(Protocol):
    """認可判定に必要な利用者の最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> StoreAuthScope: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class StoreRoleAssignment(Protocol):
    """認可判定に必要なロール付与の最小契約。"""

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> StoreAuthScope: ...


class StoreAdminGrant(Protocol):
    """店舗管理者権限の有無判定に必要な付与の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...


class StoreAuthUserRepository(Protocol):
    """書込経路の認可判定に必要な利用者参照の最小契約。"""

    def get_by_id(self, user_id: UserId) -> StoreAuthUser | None: ...


class StoreRoleAssignmentRepository(Protocol):
    """書込経路の認可判定に必要なロール付与参照の最小契約。"""

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[StoreRoleAssignment]: ...


class StoreTenantAccessRepository(Protocol):
    """書込経路の認可判定に実際に使う店舗管理者参照だけの最小契約。"""

    def get_active_store_admin(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> StoreAdminGrant | None: ...


class StoreAuthorizationReadGateway(Protocol):
    """参照系の認可検証に必要な読取ゲートウェイの最小契約。

    書込用トランザクション（排他ロック）を取得せず、アカウントの有効性・
    ロール・店舗管理権限を検証する。書込操作の認可には使わない。
    """

    def get_user(self, user_id: str) -> StoreAuthUser | None: ...

    def list_active_roles_for_user(
        self, user_id: str, now: datetime
    ) -> Sequence[StoreRoleAssignment]: ...

    def get_active_store_admin(
        self, tenant_id: str, user_id: str, store_id: str
    ) -> StoreAdminGrant | None: ...

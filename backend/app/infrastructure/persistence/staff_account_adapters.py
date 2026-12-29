"""staff コンテキスト Port を auth / tenant_access 実装へ適合させるアダプタ。

staff 側の最小契約（文字列値・記録値）を受け取り、auth / tenant_access の
Entity・Primitive・不変条件をそのまま適用して永続化する（#908）。
"""

from collections.abc import Mapping
from datetime import date
from typing import cast

from app.application.foundation.ports import IdGenerator
from app.application.staff.ports import (
    StaffAuthUser,
    StaffPermissionAuditLogEntry,
    StaffRole,
)
from app.application.tenant_access.contracts import PermissionTargetScopeLiteral
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import (
    PasswordHash,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
)
from app.domain.tenant_access.identifiers import (
    JobTitleId,
    OperationPermissionId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    INITIAL_JOB_TITLE_TEMPLATES,
    AuditAction,
    PermissionTargetScope,
    SystemJobTitleKey,
    TenantOperation,
)
from app.infrastructure.persistence.auth_role_assignment_repository import (
    SqlAlchemyRoleAssignmentRepository,
)
from app.infrastructure.persistence.auth_user_repository import SqlAlchemyAuthUserRepository
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)


class AuthAccountInputValidator:
    """アカウント発行入力を auth Primitive で検証・正規化する。"""

    def validate_login_id(self, raw: str) -> str:
        """ログイン用ユーザーIDを検証し正規化済み文字列を返す。"""
        return UserLoginId.parse(raw).value

    def validate_email(self, raw: str) -> str:
        """メールアドレスを検証し正規化済み文字列を返す。"""
        return UserEmail.parse(raw).value

    def validate_display_name(self, raw: str) -> str:
        """表示名を検証し文字列を返す。"""
        return UserDisplayName(raw).value


class StaffAuthUserRepositoryAdapter(SqlAlchemyAuthUserRepository):
    """staff 向け認証アカウント境界。"""

    def find_by_login_id_in_tenant(self, login_id: str, tenant_id: TenantId) -> User | None:
        """指定法人テナント内でログイン用ユーザーIDが一致するユーザーを取得する。"""
        return self.get_by_login_id_in_tenant(UserLoginId.parse(login_id), tenant_id)

    def create_tenant_user(
        self,
        *,
        actor_id: UserId,
        user_id: UserId,
        tenant_id: TenantId,
        login_id: str,
        email: str | None,
        display_name: str,
        password_hash: str,
        now: AwareDatetime,
        valid_until: date | None,
    ) -> User:
        """法人ユーザーを作成して同一トランザクションへ追加する。"""
        user = User.create_tenant_user(
            actor_id=actor_id,
            user_id=user_id,
            tenant_id=tenant_id,
            login_id=UserLoginId.parse(login_id),
            email=UserEmail.parse(email) if email is not None else None,
            display_name=UserDisplayName(display_name),
            password_hash=PasswordHash(password_hash),
            now=now,
            valid_until=valid_until,
            must_change_password=True,
        )
        self.add(user)
        return user

    def save_user(self, user: StaffAuthUser) -> None:
        """既存ユーザーの変更を保存する。"""
        self.save(cast(User, user))

    def rename_user(self, user: StaffAuthUser, display_name: str, at: AwareDatetime) -> None:
        """表示名と更新日時を変更する。"""
        target = cast(User, user)
        target.display_name = UserDisplayName(display_name)
        target.updated_at = at

    def set_user_valid_until(
        self, user: StaffAuthUser, valid_until: date | None, at: AwareDatetime
    ) -> None:
        """アカウントの利用終了日を設定または解除する。"""
        cast(User, user).set_valid_until(valid_until, at)

    def disable_user(self, user: StaffAuthUser, at: AwareDatetime) -> None:
        """アカウントを無効化し、既存のアクセストークンを即時失効させる。"""
        cast(User, user).disable(at)

    def reset_user_password(
        self, user: StaffAuthUser, password_hash: str, at: AwareDatetime
    ) -> None:
        """管理者によるパスワード再設定を反映する。"""
        cast(User, user).reset_password(PasswordHash(password_hash), at)


class StaffRoleAssignmentRepositoryAdapter(SqlAlchemyRoleAssignmentRepository):
    """staff 向けロール付与境界。"""

    def list_active_user_ids_for_tenant_role(
        self, role: StaffRole, tenant_id: TenantId, now: AwareDatetime
    ) -> tuple[UserId, ...]:
        """指定法人スコープ・ロールの有効なロール付与を持つユーザーID一覧を返す。"""
        return self.list_active_user_ids_for_role(
            RoleName(role.value), AuthScope.tenant(tenant_id), now
        )

    def grant_role(
        self,
        *,
        assignment_id: RoleAssignmentId,
        user: StaffAuthUser,
        role: StaffRole,
        granted_by: UserId,
        now: AwareDatetime,
    ) -> None:
        """対象利用者の所属スコープへロールを付与して追加する。"""
        target = cast(User, user)
        assignment = RoleAssignment.grant_to_user(
            assignment_id=assignment_id,
            user=target,
            role=RoleName(role.value),
            scope=target.affiliation,
            valid_from=now,
            valid_to=None,
            granted_at=now,
            granted_by=granted_by,
        )
        self.add(assignment)


class StaffTenantAccessRepositoryAdapter(SqlAlchemyTenantAccessRepository):
    """staff 向け法人アクセス管理境界。"""

    def ensure_default_job_titles(
        self, tenant_id: TenantId, ids: IdGenerator, now: AwareDatetime
    ) -> None:
        """法人に初期職種が未登録であれば冪等に登録する。"""
        existing = self.list_job_titles(tenant_id)
        by_sys_key = {item.system_key for item in existing if item.system_key is not None}
        for raw_key, raw_name, ops in INITIAL_JOB_TITLE_TEMPLATES:
            if raw_key in by_sys_key:
                continue
            sys_key = cast(SystemJobTitleKey, raw_key)
            name = JobTitleName(raw_name)
            if self.get_job_title_by_name(tenant_id, name) is not None:
                continue
            self.add_job_title(
                JobTitle(
                    id=JobTitleId(ids.new_id()),
                    tenant_id=tenant_id,
                    name=name,
                    system_key=sys_key,
                    default_operations=ops,
                    created_at=now,
                    updated_at=now,
                )
            )

    def add_store_admin_grant(
        self,
        *,
        grant_id: StoreAdminGrantId,
        tenant_id: TenantId,
        user_id: UserId,
        store_id: StoreId,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> None:
        """店舗管理者権限の付与を追加する。"""
        self.add_store_admin(
            StoreAdminGrant(
                id=grant_id,
                tenant_id=tenant_id,
                user_id=user_id,
                store_id=store_id,
                granted_by=granted_by,
                granted_at=granted_at,
            )
        )

    def get_active_operation_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> OperationPermission | None:
        """操作種別文字列で有効な直接操作権限を返す。"""
        return self.get_active_permission(tenant_id, user_id, TenantOperation(operation), store_id)

    def add_operation_permission(
        self,
        *,
        permission_id: OperationPermissionId,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        target_scope: PermissionTargetScopeLiteral,
        store_id: StoreId | None,
        conditions: Mapping[str, bool | str],
        valid_from: date | None,
        valid_to: date | None,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> OperationPermission:
        """直接操作権限を作成して追加し、適用条件確定後の権限を返す。"""
        permission = OperationPermission(
            id=permission_id,
            tenant_id=tenant_id,
            user_id=user_id,
            operation=TenantOperation(operation),
            target_scope=PermissionTargetScope(target_scope),
            store_id=store_id,
            conditions=dict(conditions),
            valid_from=valid_from,
            valid_to=valid_to,
            granted_by=granted_by,
            granted_at=granted_at,
        )
        self.add_permission(permission)
        return permission

    def add_permission_audit_log(self, entry: StaffPermissionAuditLogEntry) -> None:
        """権限監査ログの記録値を PermissionAuditLog へ変換して追記する。"""
        self.add_audit_log(
            PermissionAuditLog(
                id=entry.id,
                tenant_id=entry.tenant_id,
                actor_user_id=entry.actor_user_id,
                target_user_id=entry.target_user_id,
                action=AuditAction(entry.action),
                permission=entry.permission,
                target_scope=PermissionTargetScope(entry.target_scope),
                store_id=entry.store_id,
                conditions=dict(entry.conditions),
                reason=entry.reason,
                occurred_at=entry.occurred_at,
            )
        )

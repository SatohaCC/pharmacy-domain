"""法人アクセス管理（職種・店舗管理者・直接操作権限・監査記録）の SQLAlchemy 実装。"""

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from typing import cast

from sqlalchemy import Connection, RowMapping, and_, delete, desc, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insert_postgresql
from sqlalchemy.dialects.sqlite import insert as insert_sqlite
from sqlalchemy.exc import IntegrityError

from app.application.tenant_access.ports import (
    TenantStoreRecord,
    UnconfirmedProxyDraftRecord,
)
from app.domain.auth.entities import User
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    AuditLog,
    AuditReviewRecord,
    DelegatedSupportSession,
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
    is_off_hours_jst,
)
from app.domain.tenant_access.exceptions import (
    DuplicateDelegatedSupportSessionError,
    DuplicateJobTitleNameError,
)
from app.domain.tenant_access.identifiers import (
    AuditLogId,
    AuditReviewRecordId,
    DelegatedSupportSessionId,
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    AuditAction,
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    DelegatedSupportOperation,
    DelegatedSupportStatus,
    PermissionTargetScope,
    StoreBusinessState,
    StoreSystemInputState,
    SystemJobTitleKey,
    TenantOperation,
)
from app.infrastructure.persistence.auth_user_repository import row_to_auth_user
from app.infrastructure.persistence.database import (
    auth_users_table,
    care_events_table,
    care_patient_profiles_table,
    delegated_support_sessions_table,
    stores_table,
    tenant_account_job_titles_table,
    tenant_audit_logs_table,
    tenant_audit_review_records_table,
    tenant_job_titles_table,
    tenant_last_store_visits_table,
    tenant_operation_permissions_table,
    tenant_permission_audit_logs_table,
    tenant_statutory_posts_table,
    tenant_store_admins_table,
    tenant_store_view_options_table,
    vendor_default_job_titles_table,
)
from app.infrastructure.persistence.store_brand_query import (
    load_effective_brand_names_by_store_id,
)


def _iso_utc(dt: AwareDatetime) -> str:
    return dt.value.astimezone(UTC).isoformat(timespec="microseconds")


def _parse_conditions(raw: object) -> dict[str, bool | str]:
    if not isinstance(raw, Mapping):
        return {}
    result: dict[str, bool | str] = {}
    for key, val in raw.items():
        if isinstance(key, str) and isinstance(val, bool | str):
            result[key] = val
    return result


def _row_to_job_title(row: RowMapping) -> JobTitle:
    raw_ops = row["default_operations"]
    ops = tuple(TenantOperation(str(item)) for item in raw_ops) if isinstance(raw_ops, list) else ()
    sys_key_raw = row["system_key"]
    sys_key = cast(SystemJobTitleKey, str(sys_key_raw)) if sys_key_raw is not None else None
    return JobTitle(
        id=JobTitleId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        name=JobTitleName(str(row["name"])),
        system_key=sys_key,
        default_operations=ops,
        created_at=AwareDatetime.parse(str(row["created_at"])),
        updated_at=AwareDatetime.parse(str(row["updated_at"])),
    )


def _row_to_store_admin(row: RowMapping) -> StoreAdminGrant:
    revoked_by_raw = row["revoked_by"]
    revoked_at_raw = row["revoked_at"]
    return StoreAdminGrant(
        id=StoreAdminGrantId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        user_id=UserId(str(row["user_id"])),
        store_id=StoreId(str(row["store_id"])),
        granted_by=UserId(str(row["granted_by"])),
        granted_at=AwareDatetime.parse(str(row["granted_at"])),
        revoked_by=UserId(str(revoked_by_raw)) if revoked_by_raw is not None else None,
        revoked_at=AwareDatetime.parse(str(revoked_at_raw)) if revoked_at_raw is not None else None,
    )


def _parse_optional_date(raw: object) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw))


def _delegated_support_session_values(session: DelegatedSupportSession) -> dict[str, object]:
    """保守代行セッションの永続化値を組み立てる。"""
    return {
        "id": session.id.value,
        "tenant_id": session.tenant_id.value,
        "vendor_user_id": session.vendor_user_id.value,
        "requested_by": session.requested_by.value,
        "reason": session.reason,
        "allowed_operations": [operation.value for operation in session.allowed_operations],
        "store_id": session.store_id.value if session.store_id else None,
        "status": session.status.value,
        "valid_from": _iso_utc(session.valid_from),
        "valid_to": _iso_utc(session.valid_to),
        "requested_at": _iso_utc(session.requested_at),
        "approved_by": session.approved_by.value if session.approved_by else None,
        "approved_at": _iso_utc(session.approved_at) if session.approved_at else None,
        "started_at": _iso_utc(session.started_at) if session.started_at else None,
        "ended_at": _iso_utc(session.ended_at) if session.ended_at else None,
        "ended_by": session.ended_by.value if session.ended_by else None,
        "revoked_at": _iso_utc(session.revoked_at) if session.revoked_at else None,
        "revoked_by": session.revoked_by.value if session.revoked_by else None,
    }


def _row_to_delegated_support_session(row: RowMapping) -> DelegatedSupportSession:
    """保守代行セッションの DB 行をドメインエンティティへ復元する。"""
    store_raw = row["store_id"]
    approved_by_raw = row["approved_by"]
    approved_at_raw = row["approved_at"]
    started_at_raw = row["started_at"]
    ended_at_raw = row["ended_at"]
    ended_by_raw = row["ended_by"]
    revoked_at_raw = row["revoked_at"]
    revoked_by_raw = row["revoked_by"]
    raw_ops = row["allowed_operations"]
    operations = (
        tuple(DelegatedSupportOperation(str(item)) for item in raw_ops)
        if isinstance(raw_ops, list)
        else ()
    )
    return DelegatedSupportSession(
        id=DelegatedSupportSessionId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        vendor_user_id=UserId(str(row["vendor_user_id"])),
        requested_by=UserId(str(row["requested_by"])),
        reason=str(row["reason"]),
        allowed_operations=operations,
        valid_from=AwareDatetime.parse(str(row["valid_from"])),
        valid_to=AwareDatetime.parse(str(row["valid_to"])),
        status=DelegatedSupportStatus(str(row["status"])),
        requested_at=AwareDatetime.parse(str(row["requested_at"])),
        store_id=StoreId(str(store_raw)) if store_raw is not None else None,
        approved_by=UserId(str(approved_by_raw)) if approved_by_raw is not None else None,
        approved_at=AwareDatetime.parse(str(approved_at_raw))
        if approved_at_raw is not None
        else None,
        started_at=AwareDatetime.parse(str(started_at_raw)) if started_at_raw is not None else None,
        ended_at=AwareDatetime.parse(str(ended_at_raw)) if ended_at_raw is not None else None,
        ended_by=UserId(str(ended_by_raw)) if ended_by_raw is not None else None,
        revoked_at=AwareDatetime.parse(str(revoked_at_raw)) if revoked_at_raw is not None else None,
        revoked_by=UserId(str(revoked_by_raw)) if revoked_by_raw is not None else None,
    )


def _row_to_permission(row: RowMapping) -> OperationPermission:
    store_raw = row["store_id"]
    revoked_by_raw = row["revoked_by"]
    revoked_at_raw = row["revoked_at"]
    return OperationPermission(
        id=OperationPermissionId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        user_id=UserId(str(row["user_id"])),
        operation=TenantOperation(str(row["operation"])),
        target_scope=PermissionTargetScope(str(row["target_scope"])),
        store_id=StoreId(str(store_raw)) if store_raw is not None else None,
        conditions=_parse_conditions(row["conditions"]),
        valid_from=_parse_optional_date(row["valid_from"]),
        valid_to=_parse_optional_date(row["valid_to"]),
        granted_by=UserId(str(row["granted_by"])),
        granted_at=AwareDatetime.parse(str(row["granted_at"])),
        revoked_by=UserId(str(revoked_by_raw)) if revoked_by_raw is not None else None,
        revoked_at=AwareDatetime.parse(str(revoked_at_raw)) if revoked_at_raw is not None else None,
    )


def _row_to_audit_log(row: RowMapping) -> PermissionAuditLog:
    store_raw = row["store_id"]
    reason_raw = row["reason"]
    return PermissionAuditLog(
        id=PermissionAuditLogId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        actor_user_id=UserId(str(row["actor_user_id"])),
        target_user_id=UserId(str(row["target_user_id"])),
        action=AuditAction(str(row["action"])),
        permission=str(row["permission"]),
        target_scope=PermissionTargetScope(str(row["target_scope"])),
        store_id=StoreId(str(store_raw)) if store_raw is not None else None,
        conditions=_parse_conditions(row["conditions"]),
        reason=str(reason_raw) if reason_raw is not None else None,
        occurred_at=AwareDatetime.parse(str(row["occurred_at"])),
    )


_JAPAN_TIME = timezone(timedelta(hours=9))


def _row_to_store_record(row: RowMapping, *, brand_name: str | None = None) -> TenantStoreRecord:
    updated_by_raw = row["option_updated_by"]
    updated_at_raw = row["option_updated_at"]
    return TenantStoreRecord(
        store_id=StoreId(str(row["id"])),
        tenant_id=TenantId(str(row["corporation_id"])),
        name=str(row["name"]),
        business_status=StoreBusinessState(str(row["business_status"])),
        system_input_status=StoreSystemInputState(str(row["system_input_status"])),
        closed_store_view_enabled=bool(row["closed_store_view_enabled"] or False),
        option_updated_by=UserId(str(updated_by_raw)) if updated_by_raw is not None else None,
        option_updated_at=(
            AwareDatetime.parse(str(updated_at_raw)) if updated_at_raw is not None else None
        ),
        brand_name=brand_name,
    )


class SqlAlchemyTenantAccessRepository:
    """SQLAlchemy Core による法人アクセス管理リポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def list_tenant_users(self, tenant_id: TenantId) -> tuple[User, ...]:
        """指定法人テナントの全認証ユーザー一覧を返す。"""
        stmt = (
            select(auth_users_table)
            .where(
                auth_users_table.c.affiliation_type == "tenant",
                auth_users_table.c.tenant_id == tenant_id.value,
            )
            .order_by(auth_users_table.c.created_at.asc(), auth_users_table.c.id.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(row_to_auth_user(row) for row in rows)

    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]:
        """現在その法人に所属する店舗の ID→店舗名マップを返す。"""
        stmt = select(stores_table.c.id, stores_table.c.name).where(
            stores_table.c.corporation_id == tenant_id.value
        )
        rows = self._connection.execute(stmt).mappings().all()
        return {str(row["id"]): str(row["name"]) for row in rows}

    def list_tenant_stores(self, tenant_id: TenantId) -> tuple[TenantStoreRecord, ...]:
        """現在その法人に所属する店舗の営業状態・閲覧オプション一覧を返す。"""
        stmt = (
            select(
                stores_table.c.id,
                stores_table.c.corporation_id,
                stores_table.c.name,
                stores_table.c.business_status,
                stores_table.c.system_input_status,
                tenant_store_view_options_table.c.closed_store_view_enabled,
                tenant_store_view_options_table.c.updated_by.label("option_updated_by"),
                tenant_store_view_options_table.c.updated_at.label("option_updated_at"),
            )
            .select_from(
                stores_table.outerjoin(
                    tenant_store_view_options_table,
                    stores_table.c.id == tenant_store_view_options_table.c.store_id,
                )
            )
            .where(stores_table.c.corporation_id == tenant_id.value)
            .order_by(stores_table.c.created_at.asc(), stores_table.c.id.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        today = datetime.now(_JAPAN_TIME).date()
        brands = load_effective_brand_names_by_store_id(
            self._connection, [str(row["id"]) for row in rows], as_of=today
        )
        return tuple(
            _row_to_store_record(row, brand_name=brands.get(str(row["id"]))) for row in rows
        )

    def get_store_access_record(self, store_id: StoreId) -> TenantStoreRecord | None:
        """店舗の営業状態・閲覧オプションレコードを取得する。"""
        stmt = (
            select(
                stores_table.c.id,
                stores_table.c.corporation_id,
                stores_table.c.name,
                stores_table.c.business_status,
                stores_table.c.system_input_status,
                tenant_store_view_options_table.c.closed_store_view_enabled,
                tenant_store_view_options_table.c.updated_by.label("option_updated_by"),
                tenant_store_view_options_table.c.updated_at.label("option_updated_at"),
            )
            .select_from(
                stores_table.outerjoin(
                    tenant_store_view_options_table,
                    stores_table.c.id == tenant_store_view_options_table.c.store_id,
                )
            )
            .where(stores_table.c.id == store_id.value)
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        today = datetime.now(_JAPAN_TIME).date()
        brands = load_effective_brand_names_by_store_id(
            self._connection, [store_id.value], as_of=today
        )
        return _row_to_store_record(row, brand_name=brands.get(store_id.value))

    def get_last_store_visit(self, tenant_id: TenantId, user_id: UserId) -> str | None:
        table = tenant_last_store_visits_table
        return self._connection.execute(
            select(table.c.store_id).where(
                table.c.tenant_id == tenant_id.value, table.c.user_id == user_id.value
            )
        ).scalar_one_or_none()

    def save_last_store_visit(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> None:
        table = tenant_last_store_visits_table
        insert_for_dialect = (
            insert_postgresql if self._connection.dialect.name == "postgresql" else insert_sqlite
        )
        statement = insert_for_dialect(table).values(
            tenant_id=tenant_id.value, user_id=user_id.value, store_id=store_id.value
        )
        self._connection.execute(
            statement.on_conflict_do_update(
                index_elements=[table.c.tenant_id, table.c.user_id],
                set_={"store_id": statement.excluded.store_id},
            )
        )

    def upsert_closed_view_option(
        self,
        store_id: StoreId,
        *,
        enabled: bool,
        updated_by: UserId,
        updated_at: AwareDatetime,
    ) -> None:
        """閉店・休止店舗閲覧オプションを登録または更新する。"""
        existing = self._connection.execute(
            select(tenant_store_view_options_table.c.store_id).where(
                tenant_store_view_options_table.c.store_id == store_id.value
            )
        ).scalar_one_or_none()
        if existing is None:
            self._connection.execute(
                insert(tenant_store_view_options_table).values(
                    store_id=store_id.value,
                    closed_store_view_enabled=enabled,
                    updated_by=updated_by.value,
                    updated_at=_iso_utc(updated_at),
                )
            )
        else:
            self._connection.execute(
                update(tenant_store_view_options_table)
                .where(tenant_store_view_options_table.c.store_id == store_id.value)
                .values(
                    closed_store_view_enabled=enabled,
                    updated_by=updated_by.value,
                    updated_at=_iso_utc(updated_at),
                )
            )

    def store_belongs_to_tenant(self, tenant_id: TenantId, store_id: StoreId) -> bool:
        """対象店舗が指定法人に所属するかどうかを返す。"""
        stmt = (
            select(stores_table.c.id)
            .where(
                stores_table.c.id == store_id.value,
                stores_table.c.corporation_id == tenant_id.value,
            )
            .limit(1)
        )
        return self._connection.execute(stmt).scalar_one_or_none() is not None

    def list_job_titles(self, tenant_id: TenantId) -> tuple[JobTitle, ...]:
        """指定法人の職種マスタ一覧を返す。"""
        stmt = (
            select(tenant_job_titles_table)
            .where(tenant_job_titles_table.c.tenant_id == tenant_id.value)
            .order_by(
                tenant_job_titles_table.c.created_at.asc(),
                tenant_job_titles_table.c.id.asc(),
            )
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_job_title(row) for row in rows)

    def get_job_title(self, tenant_id: TenantId, job_title_id: JobTitleId) -> JobTitle | None:
        """法人境界付きで職種を取得する。"""
        stmt = select(tenant_job_titles_table).where(
            tenant_job_titles_table.c.tenant_id == tenant_id.value,
            tenant_job_titles_table.c.id == job_title_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _row_to_job_title(row) if row is not None else None

    def get_job_title_by_name(self, tenant_id: TenantId, name: JobTitleName) -> JobTitle | None:
        """同一法人内で職種名が一致するレコードを取得する。"""
        stmt = select(tenant_job_titles_table).where(
            tenant_job_titles_table.c.tenant_id == tenant_id.value,
            tenant_job_titles_table.c.name == name.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _row_to_job_title(row) if row is not None else None

    def add_job_title(self, job_title: JobTitle) -> None:
        """新しい職種を INSERT する（重複時は DuplicateJobTitleNameError）。"""
        stmt = insert(tenant_job_titles_table).values(
            id=job_title.id.value,
            tenant_id=job_title.tenant_id.value,
            name=job_title.name.value,
            system_key=job_title.system_key,
            default_operations=[op.value for op in job_title.default_operations],
            created_at=_iso_utc(job_title.created_at),
            updated_at=_iso_utc(job_title.updated_at),
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            raise DuplicateJobTitleNameError(
                "同じ名前の職種はすでに登録されています。",
                code="DUPLICATE_JOB_TITLE_NAME",
                details={"field": "name"},
            ) from exc

    def save_job_title(self, job_title: JobTitle) -> None:
        """職種名と既定権限テンプレートを更新する。"""
        stmt = (
            update(tenant_job_titles_table)
            .where(
                tenant_job_titles_table.c.id == job_title.id.value,
                tenant_job_titles_table.c.tenant_id == job_title.tenant_id.value,
            )
            .values(
                name=job_title.name.value,
                default_operations=[op.value for op in job_title.default_operations],
                updated_at=_iso_utc(job_title.updated_at),
            )
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            raise DuplicateJobTitleNameError(
                "同じ名前の職種はすでに登録されています。",
                code="DUPLICATE_JOB_TITLE_NAME",
                details={"field": "name"},
            ) from exc

    def list_vendor_default_job_titles(self) -> tuple[dict[str, object], ...]:
        """ベンダー管理のデフォルト職種一覧を返す。"""
        stmt = select(vendor_default_job_titles_table).order_by(
            vendor_default_job_titles_table.c.created_at.asc(),
            vendor_default_job_titles_table.c.id.asc(),
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(dict(row) for row in rows)

    def get_vendor_default_job_title(self, default_job_title_id: str) -> dict[str, object] | None:
        """指定IDのベンダーデフォルト職種を返す。"""
        stmt = select(vendor_default_job_titles_table).where(
            vendor_default_job_titles_table.c.id == default_job_title_id
        )
        row = self._connection.execute(stmt).mappings().first()
        return dict(row) if row is not None else None

    def insert_vendor_default_job_title(
        self,
        *,
        default_job_title_id: str,
        name: str,
        system_key: str | None,
        default_operations: list[str],
        now: AwareDatetime,
    ) -> None:
        """ベンダーデフォルト職種を INSERT する。"""
        stmt = insert(vendor_default_job_titles_table).values(
            id=default_job_title_id,
            name=name,
            system_key=system_key,
            default_operations=default_operations,
            created_at=_iso_utc(now),
            updated_at=_iso_utc(now),
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            raise DuplicateJobTitleNameError(
                "同じ名前のデフォルト職種はすでに登録されています。",
                code="DUPLICATE_JOB_TITLE_NAME",
                details={"field": "name"},
            ) from exc

    def update_vendor_default_job_title(
        self,
        *,
        default_job_title_id: str,
        name: str,
        default_operations: list[str],
        now: AwareDatetime,
    ) -> None:
        """ベンダーデフォルト職種を更新する。"""
        stmt = (
            update(vendor_default_job_titles_table)
            .where(vendor_default_job_titles_table.c.id == default_job_title_id)
            .values(
                name=name,
                default_operations=default_operations,
                updated_at=_iso_utc(now),
            )
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            raise DuplicateJobTitleNameError(
                "同じ名前のデフォルト職種はすでに登録されています。",
                code="DUPLICATE_JOB_TITLE_NAME",
                details={"field": "name"},
            ) from exc

    def delete_vendor_default_job_title(self, default_job_title_id: str) -> None:
        """ベンダーデフォルト職種を削除する。"""
        stmt = delete(vendor_default_job_titles_table).where(
            vendor_default_job_titles_table.c.id == default_job_title_id
        )
        self._connection.execute(stmt)

    def get_account_job_title(self, tenant_id: TenantId, user_id: UserId) -> JobTitle | None:
        """指定アカウントに設定された職種を返す。"""
        stmt = (
            select(tenant_job_titles_table)
            .join(
                tenant_account_job_titles_table,
                and_(
                    tenant_account_job_titles_table.c.job_title_id == tenant_job_titles_table.c.id,
                    tenant_account_job_titles_table.c.tenant_id
                    == tenant_job_titles_table.c.tenant_id,
                ),
            )
            .where(
                tenant_account_job_titles_table.c.tenant_id == tenant_id.value,
                tenant_account_job_titles_table.c.user_id == user_id.value,
            )
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _row_to_job_title(row) if row is not None else None

    def list_account_job_titles(self, tenant_id: TenantId) -> dict[str, JobTitle]:
        """法人内のアカウント→職種マップを返す。"""
        stmt = (
            select(
                tenant_account_job_titles_table.c.user_id.label("account_user_id"),
                tenant_job_titles_table,
            )
            .join(
                tenant_job_titles_table,
                and_(
                    tenant_account_job_titles_table.c.job_title_id == tenant_job_titles_table.c.id,
                    tenant_account_job_titles_table.c.tenant_id
                    == tenant_job_titles_table.c.tenant_id,
                ),
            )
            .where(tenant_account_job_titles_table.c.tenant_id == tenant_id.value)
        )
        rows = self._connection.execute(stmt).mappings().all()
        return {str(row["account_user_id"]): _row_to_job_title(row) for row in rows}

    def list_user_ids_by_job_title(
        self, tenant_id: TenantId, job_title_id: JobTitleId
    ) -> tuple[UserId, ...]:
        """指定職種に紐づく有効アカウントの user_id 一覧を返す。"""
        stmt = (
            select(tenant_account_job_titles_table.c.user_id)
            .join(
                auth_users_table,
                and_(
                    auth_users_table.c.id == tenant_account_job_titles_table.c.user_id,
                    auth_users_table.c.tenant_id == tenant_account_job_titles_table.c.tenant_id,
                ),
            )
            .where(
                tenant_account_job_titles_table.c.tenant_id == tenant_id.value,
                tenant_account_job_titles_table.c.job_title_id == job_title_id.value,
                auth_users_table.c.status == "active",
            )
            .order_by(tenant_account_job_titles_table.c.user_id.asc())
        )
        rows = self._connection.execute(stmt).scalars().all()
        return tuple(UserId(str(uid)) for uid in rows)

    def set_account_job_title(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        job_title_id: JobTitleId | None,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None:
        """アカウントの職種割当を設定または解除する（直接操作権限は変更しない）。"""
        self._connection.execute(
            delete(tenant_account_job_titles_table).where(
                tenant_account_job_titles_table.c.user_id == user_id.value,
                tenant_account_job_titles_table.c.tenant_id == tenant_id.value,
            )
        )
        if job_title_id is not None:
            self._connection.execute(
                insert(tenant_account_job_titles_table).values(
                    user_id=user_id.value,
                    tenant_id=tenant_id.value,
                    job_title_id=job_title_id.value,
                    assigned_by=actor_id.value,
                    assigned_at=_iso_utc(at),
                )
            )

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[StoreAdminGrant, ...]:
        """指定ユーザーの有効な店舗管理者権限一覧を返す。"""
        stmt = (
            select(tenant_store_admins_table)
            .where(
                tenant_store_admins_table.c.tenant_id == tenant_id.value,
                tenant_store_admins_table.c.user_id == user_id.value,
                tenant_store_admins_table.c.revoked_at.is_(None),
            )
            .order_by(tenant_store_admins_table.c.granted_at.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_store_admin(row) for row in rows)

    def list_active_store_admins_for_tenant(
        self, tenant_id: TenantId
    ) -> tuple[StoreAdminGrant, ...]:
        """法人内の全有効な店舗管理者権限一覧を返す。"""
        stmt = (
            select(tenant_store_admins_table)
            .where(
                tenant_store_admins_table.c.tenant_id == tenant_id.value,
                tenant_store_admins_table.c.revoked_at.is_(None),
            )
            .order_by(tenant_store_admins_table.c.granted_at.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_store_admin(row) for row in rows)

    def get_active_store_admin(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> StoreAdminGrant | None:
        """指定ユーザー・店舗の有効な店舗管理者権限を返す。"""
        stmt = select(tenant_store_admins_table).where(
            tenant_store_admins_table.c.tenant_id == tenant_id.value,
            tenant_store_admins_table.c.user_id == user_id.value,
            tenant_store_admins_table.c.store_id == store_id.value,
            tenant_store_admins_table.c.revoked_at.is_(None),
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _row_to_store_admin(row) if row is not None else None

    def add_store_admin(self, grant: StoreAdminGrant) -> None:
        """店舗管理者権限を INSERT する。"""
        self._connection.execute(
            insert(tenant_store_admins_table).values(
                id=grant.id.value,
                tenant_id=grant.tenant_id.value,
                user_id=grant.user_id.value,
                store_id=grant.store_id.value,
                granted_by=grant.granted_by.value,
                granted_at=_iso_utc(grant.granted_at),
                revoked_by=grant.revoked_by.value if grant.revoked_by else None,
                revoked_at=_iso_utc(grant.revoked_at) if grant.revoked_at else None,
            )
        )

    def save_store_admin(self, grant: StoreAdminGrant) -> None:
        """店舗管理者権限の取消状態を保存する。"""
        self._connection.execute(
            update(tenant_store_admins_table)
            .where(
                tenant_store_admins_table.c.id == grant.id.value,
                tenant_store_admins_table.c.tenant_id == grant.tenant_id.value,
            )
            .values(
                revoked_by=grant.revoked_by.value if grant.revoked_by else None,
                revoked_at=_iso_utc(grant.revoked_at) if grant.revoked_at else None,
            )
        )

    def revoke_all_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> tuple[StoreAdminGrant, ...]:
        """利用停止時などに指定ユーザーの有効な店舗管理者権限をすべて取り消す。"""
        active = self.list_active_store_admins_for_user(tenant_id, user_id)
        if not active:
            return ()
        revoked = tuple(item.revoke(actor_id=actor_id, at=at) for item in active)
        self._connection.execute(
            update(tenant_store_admins_table)
            .where(
                tenant_store_admins_table.c.tenant_id == tenant_id.value,
                tenant_store_admins_table.c.user_id == user_id.value,
                tenant_store_admins_table.c.revoked_at.is_(None),
            )
            .values(revoked_by=actor_id.value, revoked_at=_iso_utc(at))
        )
        return revoked

    def list_active_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[OperationPermission, ...]:
        """指定ユーザーの有効な直接操作権限一覧を返す。"""
        stmt = (
            select(tenant_operation_permissions_table)
            .where(
                tenant_operation_permissions_table.c.tenant_id == tenant_id.value,
                tenant_operation_permissions_table.c.user_id == user_id.value,
                tenant_operation_permissions_table.c.revoked_at.is_(None),
            )
            .order_by(tenant_operation_permissions_table.c.granted_at.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_permission(row) for row in rows)

    def list_active_permissions_for_tenant(
        self, tenant_id: TenantId
    ) -> tuple[OperationPermission, ...]:
        """法人内の全有効な直接操作権限一覧を返す。"""
        stmt = (
            select(tenant_operation_permissions_table)
            .where(
                tenant_operation_permissions_table.c.tenant_id == tenant_id.value,
                tenant_operation_permissions_table.c.revoked_at.is_(None),
            )
            .order_by(tenant_operation_permissions_table.c.granted_at.asc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_permission(row) for row in rows)

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: TenantOperation,
        store_id: StoreId | None,
    ) -> OperationPermission | None:
        """指定ユーザー・操作・対象店舗の有効な直接操作権限を返す。"""
        store_filter = (
            tenant_operation_permissions_table.c.store_id == store_id.value
            if store_id is not None
            else tenant_operation_permissions_table.c.store_id.is_(None)
        )
        stmt = select(tenant_operation_permissions_table).where(
            tenant_operation_permissions_table.c.tenant_id == tenant_id.value,
            tenant_operation_permissions_table.c.user_id == user_id.value,
            tenant_operation_permissions_table.c.operation == operation.value,
            store_filter,
            tenant_operation_permissions_table.c.revoked_at.is_(None),
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _row_to_permission(row) if row is not None else None

    def add_permission(self, permission: OperationPermission) -> None:
        """直接操作権限を INSERT する。"""
        self._connection.execute(
            insert(tenant_operation_permissions_table).values(
                id=permission.id.value,
                tenant_id=permission.tenant_id.value,
                user_id=permission.user_id.value,
                operation=permission.operation.value,
                target_scope=permission.target_scope.value,
                store_id=permission.store_id.value if permission.store_id else None,
                conditions=dict(permission.conditions),
                valid_from=permission.valid_from,
                valid_to=permission.valid_to,
                granted_by=permission.granted_by.value,
                granted_at=_iso_utc(permission.granted_at),
                revoked_by=permission.revoked_by.value if permission.revoked_by else None,
                revoked_at=_iso_utc(permission.revoked_at) if permission.revoked_at else None,
            )
        )

    def save_permission(self, permission: OperationPermission) -> None:
        """直接操作権限の取消状態を保存する。"""
        self._connection.execute(
            update(tenant_operation_permissions_table)
            .where(
                tenant_operation_permissions_table.c.id == permission.id.value,
                tenant_operation_permissions_table.c.tenant_id == permission.tenant_id.value,
            )
            .values(
                revoked_by=permission.revoked_by.value if permission.revoked_by else None,
                revoked_at=_iso_utc(permission.revoked_at) if permission.revoked_at else None,
            )
        )

    def revoke_all_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> tuple[OperationPermission, ...]:
        """利用停止時などに指定ユーザーの有効な直接操作権限をすべて取り消す。"""
        active = self.list_active_permissions_for_user(tenant_id, user_id)
        if not active:
            return ()
        revoked = tuple(item.revoke(actor_id=actor_id, at=at) for item in active)
        self._connection.execute(
            update(tenant_operation_permissions_table)
            .where(
                tenant_operation_permissions_table.c.tenant_id == tenant_id.value,
                tenant_operation_permissions_table.c.user_id == user_id.value,
                tenant_operation_permissions_table.c.revoked_at.is_(None),
            )
            .values(revoked_by=actor_id.value, revoked_at=_iso_utc(at))
        )
        return revoked

    def add_audit_log(self, log: PermissionAuditLog) -> None:
        """権限変更の Append-only 監査記録を INSERT し、包括的監査ログへも同時記録する。"""
        self._connection.execute(
            insert(tenant_permission_audit_logs_table).values(
                id=log.id.value,
                tenant_id=log.tenant_id.value,
                actor_user_id=log.actor_user_id.value,
                target_user_id=log.target_user_id.value,
                action=log.action.value,
                permission=log.permission,
                target_scope=log.target_scope.value,
                store_id=log.store_id.value if log.store_id else None,
                conditions=dict(log.conditions),
                reason=log.reason,
                occurred_at=_iso_utc(log.occurred_at),
            )
        )
        anomaly_flags: tuple[AuditAnomalyType, ...] = (
            (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(log.occurred_at) else ()
        )
        summary: dict[str, object] = {
            "target_user_id": log.target_user_id.value,
            "action": log.action.value,
            "permission": log.permission,
            "target_scope": log.target_scope.value,
        }
        if log.reason:
            summary["reason"] = log.reason
        self.add_comprehensive_audit_log(
            AuditLog(
                id=AuditLogId(f"perm-{log.id.value}"),
                tenant_id=log.tenant_id,
                actor_user_id=log.actor_user_id,
                operation_type=AuditOperationType.PERMISSION_CHANGE,
                resource_type="permission",
                resource_id=log.target_user_id.value,
                store_id=log.store_id,
                outcome=AuditOutcome.SUCCESS,
                before_summary=summary if log.action == AuditAction.REVOKE else None,
                after_summary=summary if log.action == AuditAction.GRANT else None,
                anomaly_flags=anomaly_flags,
                occurred_at=log.occurred_at,
            )
        )

    def list_audit_logs(
        self,
        tenant_id: TenantId,
        *,
        target_user_id: UserId | None = None,
        store_id: StoreId | None = None,
        allowed_store_ids: Sequence[StoreId] | None = None,
        limit: int = 100,
    ) -> tuple[PermissionAuditLog, ...]:
        """指定範囲の監査記録を新しい順で照会する。"""
        if allowed_store_ids is not None and not allowed_store_ids:
            return ()
        stmt = select(tenant_permission_audit_logs_table).where(
            tenant_permission_audit_logs_table.c.tenant_id == tenant_id.value
        )
        if target_user_id is not None:
            stmt = stmt.where(
                tenant_permission_audit_logs_table.c.target_user_id == target_user_id.value
            )
        if store_id is not None:
            stmt = stmt.where(tenant_permission_audit_logs_table.c.store_id == store_id.value)
        if allowed_store_ids is not None:
            stmt = stmt.where(
                tenant_permission_audit_logs_table.c.store_id.in_(
                    [sid.value for sid in allowed_store_ids]
                )
            )
        stmt = stmt.order_by(
            desc(tenant_permission_audit_logs_table.c.occurred_at),
            desc(tenant_permission_audit_logs_table.c.id),
        ).limit(limit)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_audit_log(row) for row in rows)

    def add_comprehensive_audit_log(self, log: AuditLog) -> None:
        """包括的監査ログを Append-only テーブルへ INSERT する。"""
        self._connection.execute(
            insert(tenant_audit_logs_table).values(
                id=log.id.value,
                tenant_id=log.tenant_id.value,
                actor_user_id=log.actor_user_id.value,
                on_behalf_of_user_id=log.on_behalf_of_user_id.value
                if log.on_behalf_of_user_id
                else None,
                operation_type=log.operation_type.value,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                store_id=log.store_id.value if log.store_id else None,
                patient_id=log.patient_id,
                outcome=log.outcome.value,
                before_summary=dict(log.before_summary) if log.before_summary is not None else None,
                after_summary=dict(log.after_summary) if log.after_summary is not None else None,
                anomaly_flags=[flag.value for flag in log.anomaly_flags],
                occurred_at=_iso_utc(log.occurred_at),
            )
        )

    def list_comprehensive_audit_logs(
        self,
        tenant_id: TenantId,
        *,
        operation_type: AuditOperationType | None = None,
        actor_user_id: UserId | None = None,
        store_id: StoreId | None = None,
        proxy_only: bool = False,
        only_anomalies: bool = False,
        limit: int = 100,
    ) -> tuple[AuditLog, ...]:
        """自法人の包括的監査ログを新しい順で照会する。"""
        stmt = select(tenant_audit_logs_table).where(
            tenant_audit_logs_table.c.tenant_id == tenant_id.value
        )
        if operation_type is not None:
            stmt = stmt.where(tenant_audit_logs_table.c.operation_type == operation_type.value)
        if actor_user_id is not None:
            stmt = stmt.where(tenant_audit_logs_table.c.actor_user_id == actor_user_id.value)
        if store_id is not None:
            stmt = stmt.where(tenant_audit_logs_table.c.store_id == store_id.value)
        if proxy_only:
            stmt = stmt.where(tenant_audit_logs_table.c.on_behalf_of_user_id.is_not(None))
        if only_anomalies:
            stmt = stmt.where(func.json_array_length(tenant_audit_logs_table.c.anomaly_flags) > 0)
        stmt = stmt.order_by(
            desc(tenant_audit_logs_table.c.occurred_at),
            desc(tenant_audit_logs_table.c.id),
        ).limit(limit)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            AuditLog(
                id=AuditLogId(str(row["id"])),
                tenant_id=TenantId(str(row["tenant_id"])),
                actor_user_id=UserId(str(row["actor_user_id"])),
                on_behalf_of_user_id=UserId(str(row["on_behalf_of_user_id"]))
                if row["on_behalf_of_user_id"] is not None
                else None,
                operation_type=AuditOperationType(str(row["operation_type"])),
                resource_type=str(row["resource_type"]),
                resource_id=str(row["resource_id"]) if row["resource_id"] is not None else None,
                store_id=StoreId(str(row["store_id"])) if row["store_id"] is not None else None,
                patient_id=str(row["patient_id"]) if row["patient_id"] is not None else None,
                outcome=AuditOutcome(str(row["outcome"])),
                before_summary=cast(Mapping[str, object] | None, row["before_summary"]),
                after_summary=cast(Mapping[str, object] | None, row["after_summary"]),
                anomaly_flags=tuple(
                    AuditAnomalyType(str(flag)) for flag in cast(list[object], row["anomaly_flags"])
                ),
                occurred_at=AwareDatetime(datetime.fromisoformat(str(row["occurred_at"]))),
            )
            for row in rows
        )

    def list_unconfirmed_proxy_drafts(
        self, tenant_id: TenantId
    ) -> tuple[UnconfirmedProxyDraftRecord, ...]:
        """未確定のまま残っている代行入力薬歴下書きを取得する。"""
        stmt = (
            select(
                care_events_table.c.id,
                care_events_table.c.store_id,
                care_events_table.c.patient_id,
                care_events_table.c.author_id,
                care_events_table.c.draft_on_behalf_of_user_id,
                care_events_table.c.occurred_at,
                care_events_table.c.created_at,
            )
            .where(
                care_events_table.c.tenant_id == tenant_id.value,
                care_events_table.c.confirmed_at.is_(None),
                care_events_table.c.draft_on_behalf_of_user_id.is_not(None),
                care_events_table.c.author_id.is_not(None),
            )
            .order_by(desc(care_events_table.c.created_at), desc(care_events_table.c.id))
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            UnconfirmedProxyDraftRecord(
                event_id=str(row["id"]),
                store_id=StoreId(str(row["store_id"])),
                patient_id=str(row["patient_id"]),
                author_user_id=UserId(str(row["author_id"])),
                on_behalf_of_user_id=UserId(str(row["draft_on_behalf_of_user_id"])),
                occurred_at=AwareDatetime(datetime.fromisoformat(str(row["occurred_at"]))),
                created_at=AwareDatetime(datetime.fromisoformat(str(row["created_at"]))),
            )
            for row in rows
        )

    def get_patient_public_refs_by_ids(
        self, tenant_id: TenantId, patient_ids: Sequence[str]
    ) -> dict[str, str]:
        """内部患者IDから公開参照キーへの対応表を読み取る（大量閲覧検知の二重計上防止用）。"""
        unique_ids = tuple(dict.fromkeys(patient_id for patient_id in patient_ids if patient_id))
        if not unique_ids:
            return {}
        stmt = select(
            care_patient_profiles_table.c.patient_id,
            care_patient_profiles_table.c.public_ref,
        ).where(
            care_patient_profiles_table.c.tenant_id == tenant_id.value,
            care_patient_profiles_table.c.patient_id.in_(unique_ids),
            care_patient_profiles_table.c.public_ref.is_not(None),
        )
        rows = self._connection.execute(stmt).mappings().all()
        return {str(row["patient_id"]): str(row["public_ref"]) for row in rows if row["public_ref"]}

    def add_audit_review_record(self, record: AuditReviewRecord) -> None:
        """不審アクセス定期レビュー記録を INSERT する。"""
        self._connection.execute(
            insert(tenant_audit_review_records_table).values(
                id=record.id.value,
                tenant_id=record.tenant_id.value,
                reviewer_user_id=record.reviewer_user_id.value,
                period_from=record.period_from.isoformat(),
                period_to=record.period_to.isoformat(),
                summary_note=record.summary_note,
                reviewed_at=_iso_utc(record.reviewed_at),
            )
        )

    def list_audit_review_records(
        self, tenant_id: TenantId, *, limit: int = 50
    ) -> tuple[AuditReviewRecord, ...]:
        """自法人の不審アクセス定期レビュー記録を新しい順で返す。"""
        stmt = (
            select(tenant_audit_review_records_table)
            .where(tenant_audit_review_records_table.c.tenant_id == tenant_id.value)
            .order_by(
                desc(tenant_audit_review_records_table.c.reviewed_at),
                desc(tenant_audit_review_records_table.c.id),
            )
            .limit(limit)
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            AuditReviewRecord(
                id=AuditReviewRecordId(str(row["id"])),
                tenant_id=TenantId(str(row["tenant_id"])),
                reviewer_user_id=UserId(str(row["reviewer_user_id"])),
                period_from=date.fromisoformat(str(row["period_from"])),
                period_to=date.fromisoformat(str(row["period_to"])),
                summary_note=str(row["summary_note"]),
                reviewed_at=AwareDatetime(datetime.fromisoformat(str(row["reviewed_at"]))),
            )
            for row in rows
        )

    def is_active_security_officer(
        self, tenant_id: TenantId, user_id: UserId, at: AwareDatetime
    ) -> bool:
        """指定ユーザーが指定時点で有効な情報セキュリティ責任者であるかを返す。"""
        today_jst = at.value.astimezone(timezone(timedelta(hours=9))).date()
        stmt = select(tenant_statutory_posts_table.c.id).where(
            tenant_statutory_posts_table.c.tenant_id == tenant_id.value,
            tenant_statutory_posts_table.c.post_type == "security_officer",
            tenant_statutory_posts_table.c.user_id == user_id.value,
            tenant_statutory_posts_table.c.ended_at.is_(None),
            tenant_statutory_posts_table.c.valid_from <= today_jst,
            (
                tenant_statutory_posts_table.c.valid_to.is_(None)
                | (tenant_statutory_posts_table.c.valid_to >= today_jst)
            ),
        )
        return self._connection.execute(stmt).first() is not None

    def add_delegated_support_session(self, session: DelegatedSupportSession) -> None:
        """保守代行セッションの発行要求を INSERT する。"""
        try:
            self._connection.execute(
                insert(delegated_support_sessions_table).values(
                    **_delegated_support_session_values(session)
                )
            )
        except IntegrityError as exc:
            err_text = str(exc.orig) if exc.orig is not None else str(exc)
            # 一意制約違反のみを重複とみなし、外部キー違反等はそのまま送出する。
            if (
                "uq_delegated_support_sessions_vendor_open" in err_text
                or "UNIQUE constraint failed: delegated_support_sessions" in err_text
            ):
                raise DuplicateDelegatedSupportSessionError(
                    "この保守代行者には未完了の保守代行セッションが既にあります。"
                ) from exc
            raise

    def get_delegated_support_session(
        self, tenant_id: TenantId, session_id: DelegatedSupportSessionId
    ) -> DelegatedSupportSession | None:
        """対象法人の保守代行セッションを ID で取得する（他法人は取得不可）。"""
        stmt = select(delegated_support_sessions_table).where(
            delegated_support_sessions_table.c.id == session_id.value,
            delegated_support_sessions_table.c.tenant_id == tenant_id.value,
        )
        row = self._connection.execute(stmt).mappings().first()
        return _row_to_delegated_support_session(row) if row is not None else None

    def save_delegated_support_session(self, session: DelegatedSupportSession) -> None:
        """保守代行セッションの状態遷移結果を UPDATE する。"""
        values = _delegated_support_session_values(session)
        values.pop("id")
        values.pop("tenant_id")
        self._connection.execute(
            update(delegated_support_sessions_table)
            .where(
                delegated_support_sessions_table.c.id == session.id.value,
                delegated_support_sessions_table.c.tenant_id == session.tenant_id.value,
            )
            .values(**values)
        )

    def list_delegated_support_sessions(
        self,
        tenant_id: TenantId,
        *,
        status: DelegatedSupportStatus | None = None,
        vendor_user_id: UserId | None = None,
        limit: int = 100,
    ) -> tuple[DelegatedSupportSession, ...]:
        """対象法人の保守代行セッションを新しい順で返す。"""
        stmt = select(delegated_support_sessions_table).where(
            delegated_support_sessions_table.c.tenant_id == tenant_id.value
        )
        if status is not None:
            stmt = stmt.where(delegated_support_sessions_table.c.status == status.value)
        if vendor_user_id is not None:
            stmt = stmt.where(
                delegated_support_sessions_table.c.vendor_user_id == vendor_user_id.value
            )
        stmt = stmt.order_by(
            desc(delegated_support_sessions_table.c.requested_at),
            desc(delegated_support_sessions_table.c.id),
        ).limit(limit)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_delegated_support_session(row) for row in rows)

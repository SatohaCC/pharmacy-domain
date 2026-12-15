"""薬剤師異動届出ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC

from app.application.auth.ports import AuthorizationReadGateway
from app.application.facility_compliance.ports import FacilityStoreLookupPort
from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    DraftPharmacistNoticeInput,
    ListPharmacistNoticesQuery,
    PharmacistNoticeItem,
    ReturnPharmacistNoticeInput,
    SubmitPharmacistNoticeInput,
)
from app.application.staff.ports import (
    PharmacistNoticeQueryGateway,
    PharmacistNoticeReadAuditWriter,
    PharmacistNoticeUnitOfWork,
    PharmacistNoticeUnitOfWorkFactory,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation import AwareDatetime, DomainError, DomainValidationError
from app.domain.staff.identifiers import PharmacistRegulatoryNoticeId, StaffId
from app.domain.staff.regulatory_notices import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
    PharmacistRegulatoryNotice,
)
from app.domain.store.identifiers import StoreId


def _to_notice_item(notice: PharmacistRegulatoryNotice) -> PharmacistNoticeItem:
    """薬剤師異動届出を公開表現へ変換する。受理済みは提出控えがある場合のみである。"""
    return PharmacistNoticeItem(
        id=notice.id.value,
        staff_id=notice.staff_id.value,
        store_id=notice.store_id.value,
        movement_kind=notice.movement_kind.value,  # type: ignore[arg-type]
        recipient_kind=notice.recipient_kind.value,  # type: ignore[arg-type]
        recipient=notice.recipient,
        effective_date=notice.effective_date,
        submission_deadline=notice.submission_deadline,
        status=notice.status.value,  # type: ignore[arg-type]
        submission_copy_refs=tuple(notice.submission_copy_refs),
        submitted_at=(
            notice.submitted_at.value.astimezone(UTC) if notice.submitted_at is not None else None
        ),
        accepted_at=(
            notice.accepted_at.value.astimezone(UTC) if notice.accepted_at is not None else None
        ),
        returned_at=(
            notice.returned_at.value.astimezone(UTC) if notice.returned_at is not None else None
        ),
        return_reason=notice.return_reason,
        history=tuple(notice.history),
        is_accepted=notice.is_accepted(),
    )


def _parse_movement_kind(raw: str) -> PharmacistMovementKind:
    try:
        return PharmacistMovementKind(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "異動種別が不正です。", details={"field": "movement_kind"}
        ) from exc


def _parse_recipient_kind(raw: str) -> PharmacistNoticeRecipientKind:
    try:
        return PharmacistNoticeRecipientKind(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "届出先種別が不正です。", details={"field": "recipient_kind"}
        ) from exc


def _parse_status(raw: str) -> PharmacistNoticeStatus:
    try:
        return PharmacistNoticeStatus(raw)
    except ValueError as exc:
        raise DomainValidationError("届出状態が不正です。", details={"field": "status"}) from exc


class PharmacistNoticeService:
    """薬剤師の入退職・異動に伴う届出の登録・提出・受理・差戻しを管理する。"""

    def __init__(
        self,
        *,
        uow_factory: PharmacistNoticeUnitOfWorkFactory,
        queries: PharmacistNoticeQueryGateway,
        store_queries: FacilityStoreLookupPort,
        read_gateway: AuthorizationReadGateway,
        read_audit_writer: PharmacistNoticeReadAuditWriter,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._read_gateway = read_gateway
        self._read_audit_writer = read_audit_writer
        self._queries = queries
        self._store_queries = store_queries
        self._clock = clock
        self._ids = id_generator

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        scope_type: str,
        tenant_id: str | None,
        target_store_id: StoreId | None,
        *,
        allow_write: bool = True,
    ) -> Iterator[tuple[PharmacistNoticeUnitOfWork, AwareDatetime, AuditMetadata]]:
        """法人管理者・担当店舗の店舗管理者・閲覧者・ベンダーとして認可し作業単位を返す。"""
        try:
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if scope_type == "vendor":
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "ベンダーは薬剤師異動届出を参照のみ利用できます。"
                        )
                    vendor_actor = uow.users.get_by_id(UserId.parse(actor_id))
                    vendor_scope = AuthScope.vendor()
                    if (
                        vendor_actor is None
                        or not vendor_actor.is_active_at(now)
                        or vendor_actor.affiliation != vendor_scope
                    ):
                        raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                    vendor_roles = {
                        role.role
                        for role in uow.role_assignments.list_active_for_user(vendor_actor.id, now)
                        if role.scope == vendor_scope
                    }
                    if not vendor_roles & {RoleName.VENDOR_ADMIN, RoleName.VENDOR_MEMBER}:
                        raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                    yield uow, now, AuditMetadata(recorded_by=vendor_actor.id.value)
                    return
                if scope_type != "tenant" or tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                parsed_tenant = TenantId.parse(tenant_id)
                scope = AuthScope.tenant(parsed_tenant)
                tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
                if (
                    tenant_actor is None
                    or not tenant_actor.is_active_at(now)
                    or tenant_actor.affiliation != scope
                ):
                    raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
                roles = {
                    role.role
                    for role in uow.role_assignments.list_active_for_user(tenant_actor.id, now)
                    if role.scope == scope
                }
                if RoleName.TENANT_ADMIN in roles:
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if RoleName.TENANT_VIEWER in roles:
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "閲覧専用アカウントは薬剤師異動届出の更新操作を実行できません。"
                        )
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if (
                    target_store_id is not None
                    and uow.tenant_access.get_active_store_admin(
                        parsed_tenant, tenant_actor.id, target_store_id
                    )
                    is not None
                ):
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if (
                    target_store_id is None
                    and not allow_write
                    and uow.tenant_access.list_active_store_admins_for_user(
                        parsed_tenant, tenant_actor.id
                    )
                ):
                    # 店舗未指定の一覧参照のみ許可する（結果は担当店舗に絞る）。
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                raise ApplicationAuthorizationError("薬剤師異動届出を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _verify_read(
        self,
        actor_id: str,
        scope_type: str,
        tenant_id: str | None,
        target_store_id: StoreId | None,
    ) -> None:
        """参照権限を読取専用接続で検証する。書込ロックは取得しない。"""
        try:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            actor_id_value = UserId.parse(actor_id).value
            if scope_type == "vendor":
                vendor_scope = AuthScope.vendor()
                vendor_actor = self._read_gateway.get_user(actor_id_value)
                if (
                    vendor_actor is None
                    or not vendor_actor.is_active_at(now)
                    or vendor_actor.affiliation != vendor_scope
                ):
                    raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                vendor_roles = {
                    role.role
                    for role in self._read_gateway.list_active_roles_for_user(
                        actor_id_value, now.value
                    )
                    if role.scope == vendor_scope
                }
                if not vendor_roles & {RoleName.VENDOR_ADMIN, RoleName.VENDOR_MEMBER}:
                    raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                return
            if scope_type != "tenant" or tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            parsed_tenant = TenantId.parse(tenant_id)
            scope = AuthScope.tenant(parsed_tenant)
            tenant_actor = self._read_gateway.get_user(actor_id_value)
            if (
                tenant_actor is None
                or not tenant_actor.is_active_at(now)
                or tenant_actor.affiliation != scope
            ):
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            roles = {
                role.role
                for role in self._read_gateway.list_active_roles_for_user(actor_id_value, now.value)
                if role.scope == scope
            }
            if RoleName.TENANT_ADMIN in roles or RoleName.TENANT_VIEWER in roles:
                return
            if target_store_id is not None and (
                self._read_gateway.get_active_store_admin(
                    tenant_id, actor_id_value, target_store_id.value
                )
                is not None
            ):
                return
            if target_store_id is None and self._read_gateway.list_active_store_admins_for_user(
                tenant_id, actor_id_value
            ):
                # 店舗未指定の一覧参照のみ許可する（結果は担当店舗に絞る）。
                return
            raise ApplicationAuthorizationError("薬剤師異動届出を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_tenant_store(self, store_id: StoreId, tenant_id: str) -> None:
        """対象店舗が所属法人の店舗であることを検証する。他法人は404で遮断する。"""
        store = self._store_queries.get_store(store_id.value)
        if store is None or store.corporation_id != tenant_id:
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")

    def _require_tenant(self, scope_type: str, tenant_id: str | None) -> str:
        """操作には所属法人を必須とする。"""
        if scope_type != "tenant" or tenant_id is None:
            raise ApplicationAuthorizationError("所属法人が必要です。")
        return tenant_id

    def _audit(
        self,
        uow: PharmacistNoticeUnitOfWork,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object] | None,
        now: AwareDatetime,
    ) -> None:
        """包括監査ログへ追記する。"""
        uow.add_audit_log(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=resource_type,
            resource_id=resource_id,
            store_id=store_id,
            after_summary=after_summary,
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    def _require_tenant_staff(
        self, uow: PharmacistNoticeUnitOfWork, tenant_id: str, staff_id: StaffId
    ) -> None:
        """対象スタッフが所属法人のスタッフであることを検証する。他法人は404で遮断する。"""
        staff = uow.staff.get(CorporationId(tenant_id), staff_id)
        if staff is None:
            raise ApplicationNotFoundError("対象のスタッフが見つかりません。")

    def draft_notice(
        self,
        data: DraftPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem:
        """薬剤師異動届出の下書きを作成する。一つの異動に複数提出先を登録できる。"""
        try:
            tenant = self._require_tenant(scope_type, tenant_id)
            store_id = StoreId.parse(data.store_id)
            staff_id = StaffId.parse(data.staff_id)
            self._require_tenant_store(store_id, tenant)
            movement_kind = _parse_movement_kind(data.movement_kind)
            recipient_kind = _parse_recipient_kind(data.recipient_kind)
            with self._authorized(actor_user_id, scope_type, tenant, store_id) as (
                uow,
                now,
                _audit,
            ):
                self._require_tenant_staff(uow, tenant, staff_id)
                existing = uow.notices.list_notices(
                    store_id=store_id,
                    staff_id=staff_id,
                    movement_kind=movement_kind,
                    recipient_kind=recipient_kind,
                )
                if any(
                    item.effective_date == data.effective_date and item.recipient == data.recipient
                    for item in existing
                ):
                    raise ApplicationConflictError(
                        "同一異動・提出先の届出がすでに登録されています。",
                        code="PHARMACIST_NOTICE_CONFLICT",
                    )
                notice = PharmacistRegulatoryNotice.draft(
                    id=PharmacistRegulatoryNoticeId(self._ids.new_id()),
                    staff_id=staff_id,
                    store_id=store_id,
                    movement_kind=movement_kind,
                    recipient_kind=recipient_kind,
                    recipient=data.recipient,
                    effective_date=data.effective_date,
                    submission_deadline=data.submission_deadline,
                    created_at=now,
                    submission_copy_refs=tuple(data.submission_copy_refs),
                )
                assert _audit.recorded_by is not None  # noqa: S101 - 認可時に記録者を設定済み
                uow.notices.append_notice(notice, recorded_at=now, recorded_by=_audit.recorded_by)
                self._audit(
                    uow,
                    tenant_id=tenant,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="pharmacist_regulatory_notice",
                    resource_id=notice.id.value,
                    store_id=store_id.value,
                    after_summary={
                        "movement_kind": movement_kind.value,
                        "recipient_kind": recipient_kind.value,
                        "status": "preparing",
                    },
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notice_item(notice)

    def _notice_store(self, notice_id: str, scope_type: str, tenant_id: str | None) -> str:
        """届出の対象店舗IDを解決し、他法人への漏えいを404で遮断する。"""
        try:
            parsed = PharmacistRegulatoryNoticeId.parse(notice_id)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        notice = self._queries.get_notice(parsed)
        if notice is None:
            raise ApplicationNotFoundError("対象の届出が見つかりません。")
        if scope_type == "tenant":
            if tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            store = self._store_queries.get_store(notice.store_id.value)
            if store is None or store.corporation_id != tenant_id:
                raise ApplicationNotFoundError("対象の届出が見つかりません。")
        return notice.store_id.value

    def _transition_notice(
        self,
        notice_id: str,
        store_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
        operation: str,
        submission_copy_refs: tuple[str, ...] | None = None,
        return_reason: str | None = None,
    ) -> PharmacistNoticeItem:
        """届出の状態遷移を実行し、改訂として追記する。"""
        try:
            tenant = self._require_tenant(scope_type, tenant_id)
            target_store = StoreId.parse(store_id)
            self._require_tenant_store(target_store, tenant)
            with self._authorized(actor_user_id, scope_type, tenant, target_store) as (
                uow,
                now,
                _audit,
            ):
                parsed = PharmacistRegulatoryNoticeId.parse(notice_id)
                current = uow.notices.get_notice(parsed)
                if current is None or current.store_id != target_store:
                    raise ApplicationNotFoundError("対象の届出が見つかりません。")
                self._require_tenant_staff(uow, tenant, current.staff_id)
                if operation == "submit":
                    updated = current.submit(
                        submitted_at=now,
                        submission_copy_refs=submission_copy_refs,
                    )
                    audit_operation = "update"
                elif operation == "accept":
                    updated = current.accept(accepted_at=now)
                    audit_operation = "confirm"
                elif operation == "return":
                    assert return_reason is not None  # noqa: S101 - 差戻し時のみ参照する
                    updated = current.return_for_correction(
                        returned_at=now, return_reason=return_reason
                    )
                    audit_operation = "update"
                else:  # pragma: no cover - 内部呼び出しのみ
                    raise ApplicationAuthorizationError("不明な届出操作です。")
                assert _audit.recorded_by is not None  # noqa: S101 - 認可時に記録者を設定済み
                uow.notices.append_notice(updated, recorded_at=now, recorded_by=_audit.recorded_by)
                self._audit(
                    uow,
                    tenant_id=tenant,
                    actor_user_id=actor_user_id,
                    operation=audit_operation,
                    resource_type="pharmacist_regulatory_notice",
                    resource_id=updated.id.value,
                    store_id=target_store.value,
                    after_summary={"status": updated.status.value, "operation": operation},
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notice_item(updated)

    def submit_notice(
        self,
        notice_id: str,
        data: SubmitPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem:
        """届出を提出し、提出控えを固定する。"""
        store_id = self._notice_store(notice_id, scope_type, tenant_id)
        return self._transition_notice(
            notice_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="submit",
            submission_copy_refs=data.submission_copy_refs,
        )

    def accept_notice(
        self,
        notice_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem:
        """提出済みの届出を提出先の受理済みとして確定する。"""
        store_id = self._notice_store(notice_id, scope_type, tenant_id)
        return self._transition_notice(
            notice_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="accept",
        )

    def return_notice(
        self,
        notice_id: str,
        data: ReturnPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem:
        """提出済みの届出を差戻し、差戻し理由を記録する。"""
        store_id = self._notice_store(notice_id, scope_type, tenant_id)
        return self._transition_notice(
            notice_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="return",
            return_reason=data.return_reason,
        )

    def _tenant_store_ids(self, items: tuple[StoreId, ...], tenant_id: str) -> set[str]:
        """一覧結果から自法人店舗のみを残す。"""
        allowed: set[str] = set()
        for store_id in set(items):
            store = self._store_queries.get_store(store_id.value)
            if store is not None and store.corporation_id == tenant_id:
                allowed.add(store_id.value)
        return allowed

    def _allowed_read_store_ids(
        self,
        items: tuple[StoreId, ...],
        *,
        tenant_id: str,
        actor_user_id: str | None,
    ) -> set[str]:
        """参照者の権限（法人管理者 vs 店舗管理者）に応じて参照可能な店舗 ID を絞る。"""
        tenant_stores = self._tenant_store_ids(items, tenant_id)
        if actor_user_id is None or not tenant_stores:
            return tenant_stores
        try:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            parsed_tenant = TenantId.parse(tenant_id)
            scope = AuthScope.tenant(parsed_tenant)
            actor_id_value = UserId.parse(actor_user_id).value
            actor = self._read_gateway.get_user(actor_id_value)
            if actor is None or not actor.is_active_at(now) or actor.affiliation != scope:
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            roles = {
                role.role
                for role in self._read_gateway.list_active_roles_for_user(actor_id_value, now.value)
                if role.scope == scope
            }
            if RoleName.TENANT_ADMIN in roles or RoleName.TENANT_VIEWER in roles:
                return tenant_stores
            return {
                sid
                for sid in tenant_stores
                if self._read_gateway.get_active_store_admin(tenant_id, actor_id_value, sid)
                is not None
            }
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_notices(
        self,
        query: ListPharmacistNoticesQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[PharmacistNoticeItem, ...]:
        """薬剤師異動届出の履歴を参照する。"""
        try:
            store_id = StoreId.parse(query.store_id) if query.store_id is not None else None
            staff_id = StaffId.parse(query.staff_id) if query.staff_id is not None else None
            movement_kind = (
                _parse_movement_kind(query.movement_kind)
                if query.movement_kind is not None
                else None
            )
            recipient_kind = (
                _parse_recipient_kind(query.recipient_kind)
                if query.recipient_kind is not None
                else None
            )
            status = _parse_status(query.status) if query.status is not None else None
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if store_id is not None:
                    self._require_tenant_store(store_id, tenant_id)
                if actor_user_id is not None:
                    # 店舗指定の有無にかかわらず、取得前に必ず権限と有効性を検証する。
                    self._verify_read(actor_user_id, scope_type, tenant_id, store_id)
            elif scope_type == "vendor" and actor_user_id is not None:
                self._verify_read(actor_user_id, scope_type, None, None)
            items = self._queries.list_notices(
                store_id=store_id,
                staff_id=staff_id,
                movement_kind=movement_kind,
                recipient_kind=recipient_kind,
                status=status,
            )
            if scope_type == "tenant" and store_id is None:
                assert tenant_id is not None  # noqa: S101 - 直上で検証済み
                allowed = self._allowed_read_store_ids(
                    tuple(item.store_id for item in items),
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                )
                items = tuple(item for item in items if item.store_id.value in allowed)
            if scope_type == "tenant" and actor_user_id is not None:
                assert tenant_id is not None  # noqa: S101 - 直上で検証済み
                self._read_audit_writer.append_read_audit(
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    operation="read",
                    resource_id=None,
                    store_id=store_id.value if store_id is not None else None,
                    after_summary={"count": len(items)},
                    occurred_at=AwareDatetime(self._clock.now().astimezone(UTC)),
                    audit_id=self._ids.new_id(),
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return tuple(_to_notice_item(item) for item in items)

    def get_notice(
        self,
        notice_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> PharmacistNoticeItem:
        """薬剤師異動届出1件の最新改訂を参照する。"""
        try:
            parsed = PharmacistRegulatoryNoticeId.parse(notice_id)
            notice = self._queries.get_notice(parsed)
            if notice is None:
                raise ApplicationNotFoundError("対象の届出が見つかりません。")
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(notice.store_id, tenant_id)
                if actor_user_id is not None:
                    self._verify_read(actor_user_id, scope_type, tenant_id, notice.store_id)
                    self._read_audit_writer.append_read_audit(
                        tenant_id=tenant_id,
                        actor_user_id=actor_user_id,
                        operation="read",
                        resource_id=notice.id.value,
                        store_id=notice.store_id.value,
                        after_summary={"status": notice.status.value},
                        occurred_at=AwareDatetime(self._clock.now().astimezone(UTC)),
                        audit_id=self._ids.new_id(),
                    )
            elif scope_type == "vendor" and actor_user_id is not None:
                self._verify_read(actor_user_id, scope_type, None, None)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notice_item(notice)

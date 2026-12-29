"""公費負担医療・労災・介護指定の登録・更新・基準日照会ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import cast

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.authorization_ports import (
    StoreAuthorizationReadGateway,
    StoreTenantRole,
    is_tenant_scope,
    is_vendor_scope,
)
from app.application.store.contracts import (
    PublicProgramDesignationItem,
    PublicProgramKindValue,
    RegisterPublicProgramDesignationInput,
    UpdatePublicProgramDesignationInput,
)
from app.application.store.mappers import (
    next_recorded_at,
    parse_recorded_cutoff,
    store_audit_metadata,
    to_application_error,
)
from app.application.store.ports import StoreLookupPort
from app.application.store.public_program_designation_ports import (
    AuditedPublicProgramDesignation,
    PublicProgramDesignationQueryGateway,
    PublicProgramDesignationUnitOfWork,
    PublicProgramDesignationUnitOfWorkFactory,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PublicProgramDesignation
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    PublicProgramDesignationNotFoundError,
)
from app.domain.store.identifiers import PublicProgramDesignationId, StoreId
from app.domain.store.primitives import (
    PublicProgramAuthority,
    PublicProgramDesignationNumber,
)
from app.domain.store.services import validate_public_program_no_overlap
from app.domain.store.value_objects import PublicProgramKind

_RESOURCE_TYPE = "public_program_designation"


def to_public_program_designation_item(
    audited: AuditedPublicProgramDesignation,
) -> PublicProgramDesignationItem:
    """公費指定の状態と監査情報を公開契約に変換する。"""
    item, audit = audited
    return PublicProgramDesignationItem(
        id=item.id.value,
        store_id=item.store_id.value,
        corporation_id=item.corporation_id.value,
        kind=cast(PublicProgramKindValue, item.kind.value),
        number=item.number.value,
        authority=item.authority.value,
        valid_from=item.period.valid_from,
        valid_to=item.period.valid_to,
        confirmed=item.confirmed,
        predecessor_id=item.predecessor_id.value if item.predecessor_id else None,
        recorded_at=item.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


class PublicProgramDesignationService:
    """店舗別・制度別の公費指定を追記管理し、基準日ごとに有効な指定を返す。"""

    def __init__(
        self,
        *,
        uow_factory: PublicProgramDesignationUnitOfWorkFactory,
        queries: PublicProgramDesignationQueryGateway,
        store_queries: StoreLookupPort,
        read_gateway: StoreAuthorizationReadGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._read_gateway = read_gateway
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
    ) -> Iterator[tuple[PublicProgramDesignationUnitOfWork, AwareDatetime]]:
        """ベンダー・法人管理者・店舗管理者・閲覧者として認可し作業単位を返す。"""
        try:
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if scope_type == "vendor":
                    vendor_actor = uow.users.get_by_id(UserId.parse(actor_id))
                    if (
                        vendor_actor is None
                        or not vendor_actor.is_active_at(now)
                        or not is_vendor_scope(vendor_actor.affiliation)
                    ):
                        raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                    yield uow, now
                    return
                if scope_type != "tenant" or tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                parsed_tenant = TenantId.parse(tenant_id)
                tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
                if (
                    tenant_actor is None
                    or not tenant_actor.is_active_at(now)
                    or not is_tenant_scope(tenant_actor.affiliation, parsed_tenant)
                ):
                    raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
                roles = {
                    role.role
                    for role in uow.role_assignments.list_active_for_user(tenant_actor.id, now)
                    if is_tenant_scope(role.scope, parsed_tenant)
                }
                if StoreTenantRole.TENANT_ADMIN in roles:
                    yield uow, now
                    return
                if StoreTenantRole.TENANT_VIEWER in roles:
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "閲覧専用アカウントは公費指定の更新操作を実行できません。"
                        )
                    yield uow, now
                    return
                if (
                    target_store_id is not None
                    and uow.tenant_access.get_active_store_admin(
                        parsed_tenant, tenant_actor.id, target_store_id
                    )
                    is not None
                ):
                    yield uow, now
                    return
                raise ApplicationAuthorizationError("公費指定を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _verify_read(
        self,
        actor_id: str,
        scope_type: str,
        tenant_id: str | None,
        target_store_id: StoreId,
    ) -> None:
        """参照権限を読取専用接続で検証する。書込ロックは取得しない。"""
        try:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            actor_id_value = UserId.parse(actor_id).value
            if scope_type == "vendor":
                vendor_actor = self._read_gateway.get_user(actor_id_value)
                if (
                    vendor_actor is None
                    or not vendor_actor.is_active_at(now)
                    or not is_vendor_scope(vendor_actor.affiliation)
                ):
                    raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                return
            if scope_type != "tenant" or tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            parsed_tenant = TenantId.parse(tenant_id)
            tenant_actor = self._read_gateway.get_user(actor_id_value)
            if (
                tenant_actor is None
                or not tenant_actor.is_active_at(now)
                or not is_tenant_scope(tenant_actor.affiliation, parsed_tenant)
            ):
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            roles = {
                role.role
                for role in self._read_gateway.list_active_roles_for_user(actor_id_value, now.value)
                if is_tenant_scope(role.scope, parsed_tenant)
            }
            if StoreTenantRole.TENANT_ADMIN in roles or StoreTenantRole.TENANT_VIEWER in roles:
                return
            if (
                self._read_gateway.get_active_store_admin(
                    tenant_id, actor_id_value, target_store_id.value
                )
                is not None
            ):
                return
            raise ApplicationAuthorizationError("公費指定を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_tenant_store(self, store_id: StoreId, tenant_id: str) -> None:
        """対象店舗が所属法人の店舗であることを検証する。他法人は404で遮断する。"""
        store = self._store_queries.get_store(store_id.value)
        if store is None or store.corporation_id != tenant_id:
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")

    def _audit(
        self,
        uow: PublicProgramDesignationUnitOfWork,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        designation: PublicProgramDesignation,
        now: AwareDatetime,
    ) -> None:
        """包括監査ログへ追記する。"""
        uow.add_audit_log(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=_RESOURCE_TYPE,
            resource_id=designation.id.value,
            store_id=designation.store_id.value,
            after_summary={
                "kind": designation.kind.value,
                "number": designation.number.value,
                "valid_from": designation.period.valid_from.isoformat(),
                "valid_to": (
                    designation.period.valid_to.isoformat() if designation.period.valid_to else None
                ),
                "confirmed": designation.confirmed,
            },
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    def _recorded_at(
        self,
        existing: tuple[AuditedPublicProgramDesignation, ...],
        floor: AwareDatetime,
    ) -> AwareDatetime:
        previous = max(
            (floor, *(item.recorded_at for item, _ in existing)),
            key=lambda timestamp: timestamp.value.astimezone(UTC),
        )
        return next_recorded_at(AwareDatetime(self._clock.now()), previous)

    def register_public_program_designation(
        self,
        store_id: str,
        data: RegisterPublicProgramDesignationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem:
        """制度別の指定を登録し、更新元が指定された場合は旧指定を閉じる。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._authorized(actor_user_id, scope_type, tenant_id, target) as (uow, now):
                store = uow.stores.get(target)
                if store is None:
                    raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                existing = uow.designations.list_for_store(target)
                items = {item.id.value: item for item, _ in existing}
                predecessor_id = (
                    PublicProgramDesignationId.parse(data.predecessor_id)
                    if data.predecessor_id
                    else None
                )
                new = PublicProgramDesignation(
                    id=PublicProgramDesignationId(self._ids.new_id()),
                    store_id=target,
                    corporation_id=store.corporation_id,
                    kind=PublicProgramKind(data.kind),
                    number=PublicProgramDesignationNumber.parse(data.number),
                    authority=PublicProgramAuthority.parse(data.authority),
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    confirmed=data.confirmed,
                    recorded_at=self._recorded_at(existing, store.created_at),
                    predecessor_id=predecessor_id,
                )
                old = None
                closed = None
                if predecessor_id is not None:
                    old = items.get(predecessor_id.value)
                    if old is None:
                        raise PublicProgramDesignationNotFoundError(predecessor_id.value)
                    if any(item.predecessor_id == predecessor_id for item in items.values()):
                        raise DomainConflictError("指定された指定には後継指定が登録済みです。")
                    closed = old.supersede_with(new)
                    items[old.id.value] = closed
                validate_public_program_no_overlap(new, items.values())
                if closed is not None and closed != old:
                    uow.designations.append(closed, audit)
                uow.designations.append(new, audit)
                self._audit(
                    uow,
                    tenant_id=store.corporation_id.value,
                    actor_user_id=actor_user_id,
                    operation="create",
                    designation=new,
                    now=now,
                )
                uow.commit()
            return to_public_program_designation_item((new, audit))
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def update_public_program_designation(
        self,
        store_id: str,
        designation_id: str,
        data: UpdatePublicProgramDesignationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem:
        """既存指定の指定番号・根拠・適用期間・確認状態を改訂として追記する。"""
        try:
            target = StoreId.parse(store_id)
            parsed_id = PublicProgramDesignationId.parse(designation_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._authorized(actor_user_id, scope_type, tenant_id, target) as (uow, now):
                store = uow.stores.get(target)
                if store is None:
                    raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                existing = uow.designations.list_for_store(target)
                items = {item.id.value: item for item, _ in existing}
                current = items.get(parsed_id.value)
                if current is None:
                    raise PublicProgramDesignationNotFoundError(designation_id)
                updated = replace(
                    current,
                    number=PublicProgramDesignationNumber.parse(data.number),
                    authority=PublicProgramAuthority.parse(data.authority),
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    confirmed=data.confirmed,
                    recorded_at=self._recorded_at(existing, store.created_at),
                )
                others = tuple(item for key, item in items.items() if key != parsed_id.value)
                validate_public_program_no_overlap(updated, others)
                uow.designations.append(updated, audit)
                self._audit(
                    uow,
                    tenant_id=store.corporation_id.value,
                    actor_user_id=actor_user_id,
                    operation="update",
                    designation=updated,
                    now=now,
                )
                uow.commit()
            return to_public_program_designation_item((updated, audit))
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def list_public_program_designations(
        self,
        store_id: str,
        *,
        as_of: date | None,
        kind: PublicProgramKindValue | None,
        recorded_as_of: datetime | None,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[PublicProgramDesignationItem, ...]:
        """基準日を指定すると制度別に有効な確認済み指定だけを返す。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            self._verify_read(actor_user_id, scope_type, tenant_id, target)
            items = self._queries.list_for_store(target, recorded_as_of=cutoff)
            if items is None:
                raise ApplicationNotFoundError("対象の店舗が見つかりません。")
            kind_filter = PublicProgramKind(kind) if kind is not None else None
            return tuple(
                to_public_program_designation_item(audited)
                for audited in items
                if (kind_filter is None or audited[0].kind is kind_filter)
                and (as_of is None or audited[0].is_effective_on(as_of))
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def get_public_program_designation(
        self,
        store_id: str,
        designation_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem:
        """店舗配下の指定1件の最新改訂を参照する。他法人の指定は404で遮断する。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            self._verify_read(actor_user_id, scope_type, tenant_id, target)
            parsed = PublicProgramDesignationId.parse(designation_id)
            found = self._queries.get_designation(parsed)
            if found is None or found[0].store_id != target:
                raise PublicProgramDesignationNotFoundError(designation_id)
            return to_public_program_designation_item(found)
        except DomainError as exc:
            raise to_application_error(exc) from exc

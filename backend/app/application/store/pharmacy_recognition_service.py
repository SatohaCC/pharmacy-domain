"""薬局認定の登録・更新申請・認定確認・基準日照会ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import cast

from app.application.foundation.audit import normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.authorization_ports import (
    StoreAuthorizationReadGateway,
    StoreTenantRole,
    is_tenant_scope,
    is_vendor_scope,
)
from app.application.store.contracts import (
    ConfirmPharmacyRecognitionInput,
    PharmacyRecognitionItem,
    PharmacyRecognitionKindValue,
    PharmacyRecognitionStatusValue,
    RegisterPharmacyRecognitionInput,
    UpdatePharmacyRecognitionInput,
)
from app.application.store.mappers import (
    next_recorded_at,
    parse_recorded_cutoff,
    store_audit_metadata,
    to_application_error,
)
from app.application.store.pharmacy_recognition_ports import (
    AuditedPharmacyRecognition,
    PharmacyRecognitionQueryGateway,
    PharmacyRecognitionUnitOfWork,
    PharmacyRecognitionUnitOfWorkFactory,
)
from app.application.store.ports import StoreLookupPort
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyRecognition
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    PharmacyRecognitionNotFoundError,
)
from app.domain.store.identifiers import PharmacyRecognitionId, StoreId
from app.domain.store.primitives import PharmacyRecognitionAuthority
from app.domain.store.services import (
    validate_pharmacy_recognition_no_overlap,
    validate_pharmacy_recognition_status_transition,
)
from app.domain.store.value_objects import (
    PharmacyRecognitionKind,
    PharmacyRecognitionStatus,
)

_RESOURCE_TYPE = "pharmacy_recognition"


def to_pharmacy_recognition_item(
    audited: AuditedPharmacyRecognition,
) -> PharmacyRecognitionItem:
    """薬局認定の状態と監査情報を公開契約に変換する。"""
    item, audit = audited
    return PharmacyRecognitionItem(
        id=item.id.value,
        store_id=item.store_id.value,
        corporation_id=item.corporation_id.value,
        kind=cast(PharmacyRecognitionKindValue, item.kind.value),
        authority=item.authority.value,
        valid_from=item.period.valid_from,
        valid_to=item.period.valid_to,
        status=cast(PharmacyRecognitionStatusValue, item.status.value),
        predecessor_id=item.predecessor_id.value if item.predecessor_id else None,
        recorded_at=item.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


class PharmacyRecognitionService:
    """店舗別・認定区分別の薬局認定を追記管理する。

    更新申請中（application_pending）は認定として有効に扱わず、旧認定を閉じない。
    認定確認済み（confirmed）への確定時に後継として旧認定の認定期間を閉じる。
    """

    def __init__(
        self,
        *,
        uow_factory: PharmacyRecognitionUnitOfWorkFactory,
        queries: PharmacyRecognitionQueryGateway,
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
    ) -> Iterator[tuple[PharmacyRecognitionUnitOfWork, AwareDatetime]]:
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
                            "閲覧専用アカウントは薬局認定の更新操作を実行できません。"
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
                raise ApplicationAuthorizationError("薬局認定を操作する権限がありません。")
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
            raise ApplicationAuthorizationError("薬局認定を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_tenant_store(self, store_id: StoreId, tenant_id: str) -> None:
        """対象店舗が所属法人の店舗であることを検証する。他法人は404で遮断する。"""
        store = self._store_queries.get_store(store_id.value)
        if store is None or store.corporation_id != tenant_id:
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")

    def _audit(
        self,
        uow: PharmacyRecognitionUnitOfWork,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        recognition: PharmacyRecognition,
        now: AwareDatetime,
        evidence: str | None = None,
        closed_predecessor_id: str | None = None,
    ) -> None:
        """包括監査ログへ追記する。根拠の有無と旧認定の終了先を含める。"""
        uow.add_audit_log(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=_RESOURCE_TYPE,
            resource_id=recognition.id.value,
            store_id=recognition.store_id.value,
            after_summary={
                "kind": recognition.kind.value,
                "authority": recognition.authority.value,
                "status": recognition.status.value,
                "valid_from": recognition.period.valid_from.isoformat(),
                "valid_to": (
                    recognition.period.valid_to.isoformat() if recognition.period.valid_to else None
                ),
                "predecessor_id": (
                    recognition.predecessor_id.value if recognition.predecessor_id else None
                ),
                "evidence": evidence,
                "closed_predecessor_id": closed_predecessor_id,
            },
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    @staticmethod
    def _effective_evidence(
        data_evidence: str | None,
        *,
        previous_evidence: str | None,
        require_for_confirmed: bool,
    ) -> str | None:
        """認定確認済みの記録に根拠メモを必須とし、未指定時は直前の根拠を引き継ぐ。"""
        effective = (
            normalize_evidence(data_evidence, max_length=500, allow_multiline=False)
            if data_evidence is not None
            else previous_evidence
        )
        if require_for_confirmed and effective is None:
            raise ApplicationValidationError(
                "根拠を指定してください。",
                details={"field": "evidence"},
            )
        return effective

    def _recorded_at(
        self,
        existing: tuple[AuditedPharmacyRecognition, ...],
        floor: AwareDatetime,
    ) -> AwareDatetime:
        previous = max(
            (floor, *(item.recorded_at for item, _ in existing)),
            key=lambda timestamp: timestamp.value.astimezone(UTC),
        )
        return next_recorded_at(AwareDatetime(self._clock.now()), previous)

    @staticmethod
    def _close_predecessor(
        items: dict[str, PharmacyRecognition],
        successor: PharmacyRecognition,
    ) -> tuple[PharmacyRecognition | None, PharmacyRecognition | None]:
        """確認済み後継で旧認定の認定期間を閉じる。申請中後継では旧認定を閉じない。"""
        if (
            successor.predecessor_id is None
            or successor.status is not PharmacyRecognitionStatus.CONFIRMED
        ):
            return None, None
        old = items.get(successor.predecessor_id.value)
        if old is None:
            raise PharmacyRecognitionNotFoundError(successor.predecessor_id.value)
        closed = old.supersede_with(successor)
        if closed != old:
            items[old.id.value] = closed
            return old, closed
        return old, None

    def register_pharmacy_recognition(
        self,
        store_id: str,
        data: RegisterPharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem:
        """認定区分別の薬局認定を登録する。申請中では旧認定を閉じず有効に扱わない。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            effective_evidence = self._effective_evidence(
                data.evidence,
                previous_evidence=None,
                require_for_confirmed=data.status == "confirmed",
            )
            audit = store_audit_metadata(effective_evidence, data.recorded_by)
            with self._authorized(actor_user_id, scope_type, tenant_id, target) as (uow, now):
                store = uow.stores.get(target)
                if store is None:
                    raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                existing = uow.recognitions.list_for_store(target)
                items = {item.id.value: item for item, _ in existing}
                predecessor_id = (
                    PharmacyRecognitionId.parse(data.predecessor_id)
                    if data.predecessor_id
                    else None
                )
                if predecessor_id is not None:
                    predecessor = items.get(predecessor_id.value)
                    if predecessor is None:
                        raise PharmacyRecognitionNotFoundError(predecessor_id.value)
                    if predecessor.kind.value != data.kind:
                        raise InvalidStoreUpdateError(
                            "更新元認定と異なる認定種別は指定できません。",
                            details={"field": "kind"},
                        )
                    if predecessor.status is not PharmacyRecognitionStatus.CONFIRMED:
                        raise InvalidStoreUpdateError(
                            "更新元には認定確認済みの薬局認定を指定してください。",
                            details={"field": "predecessor_id"},
                        )
                    if data.valid_from <= predecessor.period.valid_from:
                        raise InvalidStoreUpdateError(
                            "更新申請の開始日は更新元認定の開始日より後にしてください。",
                            details={"field": "valid_from"},
                        )
                    if any(
                        item.predecessor_id == predecessor_id
                        and item.status is not PharmacyRecognitionStatus.REVOKED
                        for item in items.values()
                    ):
                        raise DomainConflictError("指定された薬局認定には後継認定が登録済みです。")
                new = PharmacyRecognition(
                    id=PharmacyRecognitionId(self._ids.new_id()),
                    store_id=target,
                    corporation_id=store.corporation_id,
                    kind=PharmacyRecognitionKind(data.kind),
                    authority=PharmacyRecognitionAuthority.parse(data.authority),
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    status=PharmacyRecognitionStatus(data.status),
                    recorded_at=self._recorded_at(existing, store.created_at),
                    predecessor_id=predecessor_id,
                )
                _, closed = self._close_predecessor(items, new)
                validate_pharmacy_recognition_no_overlap(new, items.values())
                if closed is not None:
                    uow.recognitions.append(closed, audit)
                uow.recognitions.append(new, audit)
                self._audit(
                    uow,
                    tenant_id=store.corporation_id.value,
                    actor_user_id=actor_user_id,
                    operation="create",
                    recognition=new,
                    now=now,
                    evidence=audit.evidence,
                    closed_predecessor_id=closed.id.value if closed is not None else None,
                )
                uow.commit()
            return to_pharmacy_recognition_item((new, audit))
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def update_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        data: UpdatePharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem:
        """既存認定の認定機関・根拠・認定期間・状態を改訂として追記する。"""
        try:
            target = StoreId.parse(store_id)
            parsed_id = PharmacyRecognitionId.parse(recognition_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            with self._authorized(actor_user_id, scope_type, tenant_id, target) as (uow, now):
                store = uow.stores.get(target)
                if store is None:
                    raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                existing = uow.recognitions.list_for_store(target)
                items = {item.id.value: item for item, _ in existing}
                audits = {item.id.value: audit for item, audit in existing}
                current = items.get(parsed_id.value)
                if current is None:
                    raise PharmacyRecognitionNotFoundError(recognition_id)
                new_status = PharmacyRecognitionStatus(data.status)
                validate_pharmacy_recognition_status_transition(current.status, new_status)
                if current.predecessor_id is not None:
                    predecessor = items.get(current.predecessor_id.value)
                    if predecessor is None:
                        raise PharmacyRecognitionNotFoundError(current.predecessor_id.value)
                    if data.valid_from <= predecessor.period.valid_from:
                        raise InvalidStoreUpdateError(
                            "更新申請の開始日は更新元認定の開始日より後にしてください。",
                            details={"field": "valid_from"},
                        )
                if (
                    current.predecessor_id is not None
                    and current.status is PharmacyRecognitionStatus.CONFIRMED
                    and data.valid_from != current.period.valid_from
                ):
                    raise DomainConflictError(
                        "認定確認済みの後継認定の開始日は変更できません。",
                        details={"field": "valid_from"},
                    )
                period_changed = data.valid_from != current.period.valid_from or (
                    data.valid_to != current.period.valid_to
                )
                has_confirmed_successor = any(
                    item.predecessor_id == current.id
                    and item.status is PharmacyRecognitionStatus.CONFIRMED
                    for item in items.values()
                )
                if period_changed and has_confirmed_successor:
                    raise DomainConflictError(
                        "認定確認済みの後継がある認定の認定期間は変更できません。",
                        details={"field": "valid_to"},
                    )
                effective_evidence = self._effective_evidence(
                    data.evidence,
                    previous_evidence=audits[parsed_id.value].evidence,
                    require_for_confirmed=new_status is PharmacyRecognitionStatus.CONFIRMED,
                )
                audit = store_audit_metadata(effective_evidence, data.recorded_by)
                updated = replace(
                    current,
                    authority=PharmacyRecognitionAuthority.parse(data.authority),
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    status=new_status,
                    recorded_at=self._recorded_at(existing, store.created_at),
                )
                items[parsed_id.value] = updated
                _, closed = self._close_predecessor(items, updated)
                validate_pharmacy_recognition_no_overlap(updated, items.values())
                if closed is not None:
                    uow.recognitions.append(closed, audit)
                uow.recognitions.append(updated, audit)
                self._audit(
                    uow,
                    tenant_id=store.corporation_id.value,
                    actor_user_id=actor_user_id,
                    operation="update",
                    recognition=updated,
                    now=now,
                    evidence=audit.evidence,
                    closed_predecessor_id=closed.id.value if closed is not None else None,
                )
                uow.commit()
            return to_pharmacy_recognition_item((updated, audit))
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def confirm_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        data: ConfirmPharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem:
        """更新申請中の薬局認定を認定確認済みへ確定し、旧認定の認定期間を閉じる。"""
        try:
            target = StoreId.parse(store_id)
            parsed_id = PharmacyRecognitionId.parse(recognition_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            with self._authorized(actor_user_id, scope_type, tenant_id, target) as (uow, now):
                store = uow.stores.get(target)
                if store is None:
                    raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                existing = uow.recognitions.list_for_store(target)
                items = {item.id.value: item for item, _ in existing}
                audits = {item.id.value: audit for item, audit in existing}
                current = items.get(parsed_id.value)
                if current is None:
                    raise PharmacyRecognitionNotFoundError(recognition_id)
                if current.status is not PharmacyRecognitionStatus.APPLICATION_PENDING:
                    raise DomainConflictError("申請中の薬局認定のみ確認できます。")
                valid_from = data.valid_from or current.period.valid_from
                if uow.stores.get_at(target, valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                effective_evidence = self._effective_evidence(
                    data.evidence,
                    previous_evidence=audits[parsed_id.value].evidence,
                    require_for_confirmed=True,
                )
                audit = store_audit_metadata(effective_evidence, data.recorded_by)
                confirmed = replace(
                    current,
                    authority=(
                        PharmacyRecognitionAuthority.parse(data.authority)
                        if data.authority is not None
                        else current.authority
                    ),
                    period=EffectiveDateRange(
                        valid_from,
                        data.valid_to if data.update_valid_to else current.period.valid_to,
                    ),
                    status=PharmacyRecognitionStatus.CONFIRMED,
                    recorded_at=self._recorded_at(existing, store.created_at),
                )
                items[parsed_id.value] = confirmed
                _, closed = self._close_predecessor(items, confirmed)
                validate_pharmacy_recognition_no_overlap(confirmed, items.values())
                if closed is not None:
                    uow.recognitions.append(closed, audit)
                uow.recognitions.append(confirmed, audit)
                self._audit(
                    uow,
                    tenant_id=store.corporation_id.value,
                    actor_user_id=actor_user_id,
                    operation="confirm",
                    recognition=confirmed,
                    now=now,
                    evidence=audit.evidence,
                    closed_predecessor_id=closed.id.value if closed is not None else None,
                )
                uow.commit()
            return to_pharmacy_recognition_item((confirmed, audit))
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def list_pharmacy_recognitions(
        self,
        store_id: str,
        *,
        as_of: date | None,
        kind: PharmacyRecognitionKindValue | None,
        status: PharmacyRecognitionStatusValue | None,
        recorded_as_of: datetime | None,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[PharmacyRecognitionItem, ...]:
        """基準日を指定すると認定確認済みで認定期間内の有効な認定だけを返す。"""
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
            kind_filter = PharmacyRecognitionKind(kind) if kind is not None else None
            status_filter = PharmacyRecognitionStatus(status) if status is not None else None
            return tuple(
                to_pharmacy_recognition_item(audited)
                for audited in items
                if (kind_filter is None or audited[0].kind is kind_filter)
                and (status_filter is None or audited[0].status is status_filter)
                and (as_of is None or audited[0].is_effective_at(as_of))
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def get_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem:
        """店舗配下の薬局認定1件の最新改訂を参照する。他法人の認定は404で遮断する。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(target, tenant_id)
            self._verify_read(actor_user_id, scope_type, tenant_id, target)
            parsed = PharmacyRecognitionId.parse(recognition_id)
            found = self._queries.get_recognition(parsed)
            if found is None or found[0].store_id != target:
                raise PharmacyRecognitionNotFoundError(recognition_id)
            return to_pharmacy_recognition_item(found)
        except DomainError as exc:
            raise to_application_error(exc) from exc

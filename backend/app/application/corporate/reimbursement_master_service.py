"""算定用マスタ配信登録・店舗別適用結果記録・一覧/詳細照会ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, timedelta
from typing import cast

from app.application.corporate.contracts import (
    ListReimbursementMasterRolloutsQuery,
    MarkStoreMasterApplicationAppliedInput,
    MarkStoreMasterApplicationFailedInput,
    RegisterReimbursementMasterRolloutInput,
    ReimbursementMasterKindLiteral,
    ReimbursementMasterRolloutItem,
    RetryStoreMasterApplicationInput,
    StoreMasterApplicationItem,
    StoreMasterApplicationStatusLiteral,
)
from app.application.corporate.reimbursement_master_ports import (
    AuditedRollout,
    AuditedStoreApplication,
    ReimbursementMasterAuthorizationReadGateway,
    ReimbursementMasterQueryGateway,
    ReimbursementMasterUnitOfWork,
    ReimbursementMasterUnitOfWorkFactory,
)
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import (
    ReimbursementMasterRollout,
    StoreMasterApplication,
)
from app.domain.corporate.exceptions import (
    ReimbursementMasterRolloutNotFoundError,
    StoreMasterApplicationNotFoundError,
)
from app.domain.corporate.identifiers import (
    CorporationId,
    ReimbursementMasterRolloutId,
    StoreMasterApplicationId,
)
from app.domain.corporate.primitives import (
    MasterFailureReason,
    MasterRegion,
    MasterVersion,
)
from app.domain.corporate.services import validate_rollout_not_duplicated
from app.domain.corporate.value_objects import ReimbursementMasterKind
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_RESOURCE_ROLLOUT = "reimbursement_master_rollout"
_RESOURCE_APPLICATION = "store_master_application"


def _next_recorded_at(clock_time: AwareDatetime, previous: AwareDatetime) -> AwareDatetime:
    """直前の記録日時より必ず後になる記録日時（UTC）を返す。"""
    prev_utc = previous.value.astimezone(UTC)
    actual_utc = clock_time.value.astimezone(UTC)
    return AwareDatetime(
        actual_utc if actual_utc > prev_utc else prev_utc + timedelta(microseconds=1)
    )


def to_application_item(
    audited: AuditedStoreApplication,
) -> StoreMasterApplicationItem:
    """店舗別適用記録と監査情報を公開契約へ変換する。"""
    item, recorded_by = audited
    return StoreMasterApplicationItem(
        id=item.id.value,
        rollout_id=item.rollout_id.value,
        store_id=item.store_id.value,
        corporation_id=item.corporation_id.value,
        status=cast(StoreMasterApplicationStatusLiteral, item.status.value),
        failure_reason=item.failure_reason.value if item.failure_reason else None,
        applied_at=item.applied_at.value.astimezone(UTC) if item.applied_at else None,
        recorded_at=item.recorded_at.value.astimezone(UTC),
        recorded_by=recorded_by,
    )


def to_rollout_item(
    audited: AuditedRollout,
    applications: tuple[AuditedStoreApplication, ...],
) -> ReimbursementMasterRolloutItem:
    """配信版と店舗別適用記録を公開契約へ変換する。各店舗の適用版・適用日・状態を確認できる。"""
    rollout, recorded_by, evidence = audited
    return ReimbursementMasterRolloutItem(
        id=rollout.id.value,
        kind=cast(ReimbursementMasterKindLiteral, rollout.kind.value),
        version=rollout.version.value,
        region=rollout.region.value,
        effective_date=rollout.effective_date,
        source_reference=rollout.source_reference,
        recorded_at=rollout.recorded_at.value.astimezone(UTC),
        recorded_by=recorded_by,
        evidence=evidence,
        store_applications=tuple(to_application_item(item) for item in applications),
    )


class ReimbursementMasterRolloutService:
    """ベンダースタッフだけが算定用マスタを配信し店舗別適用を確認する。

    配信操作・適用結果の記録・照会はすべてベンダースタッフに限る。
    それ以外の主体は認可エラーで拒否し、保存は行わない。
    """

    def __init__(
        self,
        *,
        uow_factory: ReimbursementMasterUnitOfWorkFactory,
        queries: ReimbursementMasterQueryGateway,
        read_gateway: ReimbursementMasterAuthorizationReadGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._queries = queries
        self._read_gateway = read_gateway
        self._clock = clock
        self._ids = id_generator

    @contextmanager
    def _vendor_authorized(
        self, actor_id: str, scope_type: str
    ) -> Iterator[tuple[ReimbursementMasterUnitOfWork, AwareDatetime]]:
        """有効なベンダースタッフとして認可し作業単位を返す。"""
        try:
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if scope_type != "vendor":
                    raise ApplicationAuthorizationError(
                        "算定用マスタの配信操作はベンダースタッフのみ実行できます。"
                    )
                actor = uow.users.get_by_id(UserId.parse(actor_id))
                if (
                    actor is None
                    or not actor.is_active_at(now)
                    or actor.affiliation.scope_type != "vendor"
                    or actor.affiliation.tenant_id is not None
                ):
                    raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
                yield uow, now
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _verify_vendor_read(self, actor_id: str, scope_type: str) -> None:
        """参照用に有効なベンダースタッフかを読取専用接続で検証する。"""
        try:
            if scope_type != "vendor":
                raise ApplicationAuthorizationError(
                    "算定用マスタの配信操作はベンダースタッフのみ実行できます。"
                )
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            actor = self._read_gateway.get_user(UserId.parse(actor_id).value)
            if (
                actor is None
                or not actor.is_active_at(now)
                or actor.affiliation.scope_type != "vendor"
                or actor.affiliation.tenant_id is not None
            ):
                raise ApplicationAuthorizationError("有効なベンダーアカウントが必要です。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _audit_rollout(
        self,
        uow: ReimbursementMasterUnitOfWork,
        *,
        actor_user_id: str,
        operation: str,
        rollout: ReimbursementMasterRollout,
        corporation_id: str,
        store_id: str,
        evidence: str | None,
        now: AwareDatetime,
    ) -> None:
        """包括監査ログへ配信登録を追記する。根拠と配信元資料を要約に含める。"""
        uow.add_audit_log(
            tenant_id=corporation_id,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=_RESOURCE_ROLLOUT,
            resource_id=rollout.id.value,
            store_id=store_id,
            after_summary={
                "kind": rollout.kind.value,
                "version": rollout.version.value,
                "region": rollout.region.value,
                "effective_date": rollout.effective_date.isoformat(),
                "source_reference": rollout.source_reference,
                "evidence": evidence,
            },
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    def _audit_application(
        self,
        uow: ReimbursementMasterUnitOfWork,
        *,
        actor_user_id: str,
        operation: str,
        application: StoreMasterApplication,
        now: AwareDatetime,
        evidence: str | None = None,
    ) -> None:
        """包括監査ログへ店舗別適用結果を追記する。"""
        uow.add_audit_log(
            tenant_id=application.corporation_id.value,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=_RESOURCE_APPLICATION,
            resource_id=application.id.value,
            store_id=application.store_id.value,
            after_summary={
                "rollout_id": application.rollout_id.value,
                "status": application.status.value,
                "failure_reason": (
                    application.failure_reason.value if application.failure_reason else None
                ),
                "applied_at": (
                    application.applied_at.value.astimezone(UTC).isoformat()
                    if application.applied_at
                    else None
                ),
                "evidence": evidence,
            },
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    def register_rollout(
        self,
        data: RegisterReimbursementMasterRolloutInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ReimbursementMasterRolloutItem:
        """配信版を登録し、対象店舗ごとに適用予定の記録を作る。"""
        try:
            # 重複する店舗指定は1件に寄せる。
            store_ids: list[StoreId] = []
            seen: set[str] = set()
            for raw in data.store_ids:
                parsed = StoreId.parse(raw)
                if parsed.value not in seen:
                    seen.add(parsed.value)
                    store_ids.append(parsed)
            if not store_ids:
                raise DomainValidationError(
                    "配信対象の店舗を 1 つ以上指定してください。",
                    details={"field": "store_ids"},
                )
            rollout = ReimbursementMasterRollout(
                id=ReimbursementMasterRolloutId(self._ids.new_id()),
                kind=ReimbursementMasterKind(data.kind),
                version=MasterVersion.parse(data.version),
                region=MasterRegion.parse(data.region),
                effective_date=data.effective_date,
                recorded_at=AwareDatetime(self._clock.now().astimezone(UTC)),
                source_reference=data.source_reference,
            )
            applications: list[StoreMasterApplication] = []
            with self._vendor_authorized(actor_user_id, scope_type) as (uow, now):
                validate_rollout_not_duplicated(rollout, uow.rollouts.list_all())
                resolved: list[tuple[StoreId, str]] = []
                for store_id in store_ids:
                    corporation_id = uow.get_store_corporation_id(store_id)
                    if corporation_id is None:
                        raise ApplicationNotFoundError("対象の店舗が見つかりません。")
                    resolved.append((store_id, corporation_id.value))
                uow.rollouts.add(rollout, recorded_by=actor_user_id, evidence=data.evidence)
                for store_id, corporation_id_str in resolved:
                    application = StoreMasterApplication.create_pending(
                        id=StoreMasterApplicationId(self._ids.new_id()),
                        rollout_id=rollout.id,
                        store_id=store_id,
                        corporation_id=CorporationId(corporation_id_str),
                        recorded_at=rollout.recorded_at,
                    )
                    applications.append(application)
                    uow.applications.append(application, recorded_by=actor_user_id)
                    self._audit_rollout(
                        uow,
                        actor_user_id=actor_user_id,
                        operation="create",
                        rollout=rollout,
                        corporation_id=corporation_id_str,
                        store_id=store_id.value,
                        evidence=data.evidence,
                        now=now,
                    )
                uow.commit()
            return to_rollout_item(
                (rollout, actor_user_id, data.evidence),
                tuple((item, actor_user_id) for item in applications),
            )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _load_application_for_update(
        self,
        uow: ReimbursementMasterUnitOfWork,
        rollout_id: str,
        application_id: str,
    ) -> StoreMasterApplication:
        """配信版配下の店舗別適用記録を取得する。別配信版の記録は見つからないものとして扱う。"""
        parsed_rollout = ReimbursementMasterRolloutId.parse(rollout_id)
        parsed_application = StoreMasterApplicationId.parse(application_id)
        if uow.rollouts.get(parsed_rollout) is None:
            raise ReimbursementMasterRolloutNotFoundError(rollout_id)
        current = uow.applications.get(parsed_application)
        if current is None or current.rollout_id != parsed_rollout:
            raise StoreMasterApplicationNotFoundError(application_id)
        return current

    def mark_applied(
        self,
        rollout_id: str,
        application_id: str,
        data: MarkStoreMasterApplicationAppliedInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem:
        """適用予定の店舗別適用記録を適用済みへ進める。"""
        try:
            with self._vendor_authorized(actor_user_id, scope_type) as (uow, now):
                current = self._load_application_for_update(uow, rollout_id, application_id)
                recorded_at = _next_recorded_at(now, current.recorded_at)
                applied_at = (
                    AwareDatetime(data.applied_at.astimezone(UTC))
                    if data.applied_at is not None
                    else recorded_at
                )
                updated = current.mark_applied(applied_at=applied_at, recorded_at=recorded_at)
                uow.applications.append(updated, recorded_by=actor_user_id)
                self._audit_application(
                    uow,
                    actor_user_id=actor_user_id,
                    operation="update",
                    application=updated,
                    now=now,
                    evidence=data.evidence,
                )
                uow.commit()
            return to_application_item((updated, actor_user_id))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def mark_failed(
        self,
        rollout_id: str,
        application_id: str,
        data: MarkStoreMasterApplicationFailedInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem:
        """適用予定の店舗別適用記録を配信失敗（理由付き）へ進める。"""
        try:
            with self._vendor_authorized(actor_user_id, scope_type) as (uow, now):
                current = self._load_application_for_update(uow, rollout_id, application_id)
                recorded_at = _next_recorded_at(now, current.recorded_at)
                updated = current.mark_failed(
                    failure_reason=MasterFailureReason.parse(data.failure_reason),
                    recorded_at=recorded_at,
                )
                uow.applications.append(updated, recorded_by=actor_user_id)
                self._audit_application(
                    uow,
                    actor_user_id=actor_user_id,
                    operation="update",
                    application=updated,
                    now=now,
                    evidence=data.evidence,
                )
                uow.commit()
            return to_application_item((updated, actor_user_id))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def retry_application(
        self,
        rollout_id: str,
        application_id: str,
        data: RetryStoreMasterApplicationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem:
        """配信失敗の店舗だけを再配信として適用予定へ戻す。"""
        try:
            with self._vendor_authorized(actor_user_id, scope_type) as (uow, now):
                current = self._load_application_for_update(uow, rollout_id, application_id)
                recorded_at = _next_recorded_at(now, current.recorded_at)
                updated = current.retry(recorded_at=recorded_at)
                uow.applications.append(updated, recorded_by=actor_user_id)
                self._audit_application(
                    uow,
                    actor_user_id=actor_user_id,
                    operation="update",
                    application=updated,
                    now=now,
                    evidence=data.evidence,
                )
                uow.commit()
            return to_application_item((updated, actor_user_id))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_rollout(
        self,
        rollout_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ReimbursementMasterRolloutItem:
        """配信版1件と店舗別適用記録を参照する。"""
        try:
            self._verify_vendor_read(actor_user_id, scope_type)
            parsed = ReimbursementMasterRolloutId.parse(rollout_id)
            found = self._queries.get_rollout(parsed)
            if found is None:
                raise ReimbursementMasterRolloutNotFoundError(rollout_id)
            applications = self._queries.list_applications_for_rollout(parsed)
            return to_rollout_item(found, applications)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_rollouts(
        self,
        query: ListReimbursementMasterRolloutsQuery,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[ReimbursementMasterRolloutItem, ...]:
        """種別・地域・店舗で絞り込んだ配信版一覧を参照する。"""
        try:
            self._verify_vendor_read(actor_user_id, scope_type)
            kind_filter = ReimbursementMasterKind(query.kind) if query.kind is not None else None
            audited_rollouts = self._queries.list_rollouts_filtered(
                kind=kind_filter, region=query.region
            )
            applications_by_rollout: dict[str, list[AuditedStoreApplication]] = {}
            if audited_rollouts:
                for item in self._queries.list_applications_for_rollouts(
                    tuple(audited[0].id for audited in audited_rollouts)
                ):
                    applications_by_rollout.setdefault(item[0].rollout_id.value, []).append(item)
            items: list[ReimbursementMasterRolloutItem] = []
            for audited in audited_rollouts:
                applications = tuple(applications_by_rollout.get(audited[0].id.value, ()))
                if query.store_id is not None and not any(
                    item[0].store_id.value == query.store_id for item in applications
                ):
                    continue
                items.append(to_rollout_item(audited, applications))
            return tuple(items)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

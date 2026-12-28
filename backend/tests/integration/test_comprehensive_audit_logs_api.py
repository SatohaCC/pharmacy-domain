"""#470 包括的監査ログ（Append-only）・不審アクセス検知・代行入力記録の統合テスト。"""

from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.tenant_access.entities import AuditLog
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import (
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
)
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_patient_profiles_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.infrastructure.persistence.tenant_access_repository import SqlAlchemyTenantAccessRepository
from app.main import create_app
from tests.integration.test_medication_history_api import (
    _HEADERS,
    _OCCURRED,
    _PATIENT,
    _grant,
    _login,
    _staff,
    _store,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_ACCESS = "/api/tenant/access"
_CARE = "/api/tenant/medication-history"


def _seed_patients(database: str) -> None:
    engine = create_app_engine(database)
    try:
        with engine.begin() as conn:
            conn.execute(
                care_patient_profiles_table.insert(),
                [
                    {
                        "tenant_id": "corp-a",
                        "patient_id": _PATIENT,
                        "allergies": [],
                        "adverse_reactions": [],
                    },
                    {
                        "tenant_id": "corp-b",
                        "patient_id": _PATIENT,
                        "allergies": [],
                        "adverse_reactions": [],
                    },
                ],
            )
    finally:
        engine.dispose()


def test_ac01_comprehensive_audit_logs_and_proxy_draft_recording(store_access_db: Path) -> None:
    """AC-01: 包括監査ログの自動記録と代行入力記録・平文本文非漏洩を検証する。"""
    database = str(store_access_db)
    _seed_patients(database)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        clerk = stack.enter_context(TestClient(app, headers=_HEADERS))
        tenant_b = stack.enter_context(TestClient(app, headers=_HEADERS))

        _login(admin, "corp-a")
        _login(tenant_b, "corp-b")
        store_a = _store(app, "監査テスト店舗", "corp-a")

        clerk_uid, _ = _staff(admin, "clerk01")
        pharm_uid, _ = _staff(admin, "pharm01")
        foreign_uid, _ = _staff(tenant_b, "foreign01")

        assert _grant(admin, clerk_uid, "medication_history_read", store_a).status_code == 200
        assert _grant(admin, clerk_uid, "medication_history_write", store_a).status_code == 200
        _login(clerk, "corp-a", "clerk01")

        # 患者薬歴閲覧（READ）
        read_res = clerk.post(
            f"{_CARE}/stores/{store_a}/patient-history",
            json={"patient_id": _PATIENT},
        )
        assert read_res.status_code == 200, read_res.text

        # イベント作成（CREATE）
        ev_res = clerk.post(
            f"{_CARE}/stores/{store_a}/events",
            json={
                "patient_id": _PATIENT,
                "event_type_id": "prescription",
                "occurred_at": _OCCURRED,
            },
        )
        assert ev_res.status_code == 201, ev_res.text
        event_id = ev_res.json()["id"]
        version = ev_res.json()["version"]

        # 代行対象に他法人ユーザーや本人自身を指定すると拒否される。
        bad_foreign = clerk.put(
            f"{_CARE}/stores/{store_a}/events/{event_id}/draft",
            json={
                "version": version,
                "entries": {"所見": "機密本文テスト"},
                "on_behalf_of_user_id": foreign_uid,
            },
        )
        assert bad_foreign.status_code == 422

        bad_self = clerk.put(
            f"{_CARE}/stores/{store_a}/events/{event_id}/draft",
            json={
                "version": version,
                "entries": {"所見": "機密本文テスト"},
                "on_behalf_of_user_id": clerk_uid,
            },
        )
        assert bad_self.status_code == 422

        # 同一法人の薬剤師を被代行者として代行入力下書きを保存する。
        secret_note = "患者の機密メモXYZ987"
        draft_res = clerk.put(
            f"{_CARE}/stores/{store_a}/events/{event_id}/draft",
            json={
                "version": version,
                "entries": {"所見": secret_note},
                "on_behalf_of_user_id": pharm_uid,
            },
        )
        assert draft_res.status_code == 200, draft_res.text

        # 薬歴閲覧レスポンスに被代行者 ID が返る。
        after_read = clerk.post(
            f"{_CARE}/stores/{store_a}/patient-history",
            json={"patient_id": _PATIENT},
        )
        assert after_read.status_code == 200
        assert after_read.json()["events"][0]["draft_on_behalf_of_user_id"] == pharm_uid

        # 包括的監査ログを照会する。
        logs_res = admin.get(f"{_ACCESS}/comprehensive-audit-logs?limit=100")
        assert logs_res.status_code == 200, logs_res.text
        logs = logs_res.json()
        op_types = {item["operation_type"] for item in logs}
        assert {"login", "permission_change", "read", "create", "update"}.issubset(op_types)

        # 平文の薬歴本文が監査ログへ漏洩していないこと。
        assert secret_note not in logs_res.text

        # proxy_only=true で代行入力ログのみ絞り込めること。
        proxy_res = admin.get(f"{_ACCESS}/comprehensive-audit-logs?proxy_only=true")
        assert proxy_res.status_code == 200
        proxy_logs = proxy_res.json()
        assert len(proxy_logs) == 1
        assert proxy_logs[0]["actor_user_id"] == clerk_uid
        assert proxy_logs[0]["on_behalf_of_user_id"] == pharm_uid
        assert proxy_logs[0]["after_summary"]["is_proxy"] is True

        # 不審アクセス検知ビューに未承認放置の代行入力（unconfirmed_proxy_draft）が抽出されること。
        report_res = admin.get(f"{_ACCESS}/suspicious-access")
        assert report_res.status_code == 200, report_res.text
        report = report_res.json()
        assert report["summary"]["unconfirmed_proxy_draft_count"] == 1
        assert any(
            item["anomaly_type"] == "unconfirmed_proxy_draft"
            and item["actor_user_id"] == clerk_uid
            and item["on_behalf_of_user_id"] == pharm_uid
            for item in report["items"]
        )

        # 保険薬剤師による確定で CONFIRM ログが記録され、未確定代行入力が解消される。
        pharm_client = stack.enter_context(TestClient(app, headers=_HEADERS))
        pharm_staff_list = admin.get("/api/tenant/staff").json()
        pharm_staff_id = next(s["id"] for s in pharm_staff_list if s["user_id"] == pharm_uid)
        qual_res = admin.post(
            f"/api/tenant/staff/{pharm_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "INS-99901",
                "experience_years": "3",
                "valid_from": "2020-01-01",
                "valid_to": None,
            },
        )
        assert qual_res.status_code == 201, qual_res.text
        assert _grant(admin, pharm_uid, "medication_history_confirm", store_a).status_code == 200
        _login(pharm_client, "corp-a", "pharm01")
        confirm_res = pharm_client.post(
            f"{_CARE}/stores/{store_a}/events/{event_id}/confirm",
            json={"version": draft_res.json()["version"], "acknowledge_missing": True},
        )
        assert confirm_res.status_code == 200, confirm_res.text

        # ログアウト操作も包括監査ログへ記録される。
        assert pharm_client.post("/api/auth/logout").status_code == 204

        after_logs = admin.get(f"{_ACCESS}/comprehensive-audit-logs?limit=100").json()
        after_ops = {item["operation_type"] for item in after_logs}
        assert {"confirm", "logout"}.issubset(after_ops)

        after_report = admin.get(f"{_ACCESS}/suspicious-access").json()
        assert after_report["summary"]["unconfirmed_proxy_draft_count"] == 0


def test_ac02_tenant_audit_logs_db_level_append_only_protection(store_access_db: Path) -> None:
    """AC-02: tenant_audit_logs に対する UPDATE / DELETE がランタイムガードで拒否される。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))
    with TestClient(app, headers=_HEADERS) as admin:
        _login(admin, "corp-a")

    engine = create_app_engine(database)
    try:
        with engine.connect() as conn:
            before_count = conn.execute(
                sa.select(sa.func.count()).select_from(tenant_audit_logs_table)
            ).scalar_one()
            assert before_count >= 1
            first_id = conn.execute(sa.select(tenant_audit_logs_table.c.id).limit(1)).scalar_one()

        # UPDATE はランタイムガード（DB トリガーより手前）で拒否される。
        with (
            pytest.raises(RuntimeError, match="追記専用テーブル 'tenant_audit_logs'"),
            engine.begin() as conn,
        ):
            conn.execute(
                sa.update(tenant_audit_logs_table)
                .where(tenant_audit_logs_table.c.id == first_id)
                .values(outcome="failure")
            )

        # DELETE もランタイムガードで拒否される。
        with (
            pytest.raises(RuntimeError, match="追記専用テーブル 'tenant_audit_logs'"),
            engine.begin() as conn,
        ):
            conn.execute(
                sa.delete(tenant_audit_logs_table).where(tenant_audit_logs_table.c.id == first_id)
            )

        with engine.connect() as conn:
            after_count = conn.execute(
                sa.select(sa.func.count()).select_from(tenant_audit_logs_table)
            ).scalar_one()
            assert after_count == before_count
    finally:
        engine.dispose()


def test_ac03_suspicious_access_detection_reviews_and_authorization_boundaries(
    store_access_db: Path,
) -> None:
    """AC-03: 営業時間外・無効アカウント・レビュー記録と認可境界・テナント分離を検証する。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        viewer = stack.enter_context(TestClient(app, headers=_HEADERS))
        store_user = stack.enter_context(TestClient(app, headers=_HEADERS))
        tenant_b = stack.enter_context(TestClient(app, headers=_HEADERS))

        _login(admin, "corp-a")
        _login(tenant_b, "corp-b")

        viewer_uid, _ = _staff(admin, "viewer01")
        user_uid, _ = _staff(admin, "user01")
        store_admin_uid, _ = _staff(admin, "sadmin01")
        _officer_uid, officer_staff_id = _staff(admin, "officer01")
        _retired_uid, retired_staff_id = _staff(admin, "retired01")

        store_a = _store(app, "認可検証店舗", "corp-a")

        # 法人一般者・店舗管理者を設定する。
        assert (
            admin.put(
                f"{_ACCESS}/accounts/{viewer_uid}/corporation-role",
                json={"role": "corporation_viewer"},
            ).status_code
            == 200
        )
        assert (
            admin.put(
                f"{_ACCESS}/accounts/{store_admin_uid}/store-admins/{store_a}",
            ).status_code
            == 200
        )

        # 有効時ログイン後に無効化し、再ログイン試行で自動検知されることを確認する。
        retired_client = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(retired_client, "corp-a", "retired01")
        deact_res = admin.post(f"/api/tenant/staff/{retired_staff_id}/deactivate")
        assert deact_res.status_code == 200, deact_res.text
        failed_login = retired_client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": "corp-a",
                "login_id": "retired01",
                "password": "TenantExample123!Changed1",
            },
        )
        assert failed_login.status_code in (401, 403)

        # 深夜帯アクセス、大量患者閲覧（20名＋2時間後1名）、連続拒否（3件＋2時間後1件）を記録する。
        engine = create_app_engine(database)
        try:
            with engine.begin() as conn:
                repo = SqlAlchemyTenantAccessRepository(conn)
                repo.add_comprehensive_audit_log(
                    AuditLog(
                        id=AuditLogId("audit-offhours-1"),
                        tenant_id=TenantId("corp-a"),
                        actor_user_id=UserId(user_uid),
                        operation_type=AuditOperationType.READ,
                        resource_type="patient_history",
                        resource_id="pat-night-1",
                        patient_id="pat-night-1",
                        outcome=AuditOutcome.SUCCESS,
                        anomaly_flags=(AuditAnomalyType.OFF_HOURS_ACCESS,),
                        occurred_at=AwareDatetime(datetime(2026, 6, 1, 17, 30, tzinfo=UTC)),
                    )
                )
                base_bulk = datetime(2026, 6, 2, 1, 0, tzinfo=UTC)
                for idx in range(20):
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-bulk-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(user_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_history",
                            resource_id=f"pat-{idx}",
                            patient_id=f"pat-{idx}",
                            outcome=AuditOutcome.SUCCESS,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx)),
                        )
                    )
                # 2 時間後に 1 件通常閲覧が起きてもスライディングウィンドウ検知が消えないこと。
                repo.add_comprehensive_audit_log(
                    AuditLog(
                        id=AuditLogId("audit-bulk-later"),
                        tenant_id=TenantId("corp-a"),
                        actor_user_id=UserId(user_uid),
                        operation_type=AuditOperationType.READ,
                        resource_type="patient_history",
                        resource_id="pat-later",
                        patient_id="pat-later",
                        outcome=AuditOutcome.SUCCESS,
                        occurred_at=AwareDatetime(base_bulk + timedelta(hours=3)),
                    )
                )
                for idx in range(3):
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-denied-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(user_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_history",
                            outcome=AuditOutcome.DENIED,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx * 5)),
                        )
                    )
                repo.add_comprehensive_audit_log(
                    AuditLog(
                        id=AuditLogId("audit-denied-later"),
                        tenant_id=TenantId("corp-a"),
                        actor_user_id=UserId(user_uid),
                        operation_type=AuditOperationType.READ,
                        resource_type="patient_history",
                        outcome=AuditOutcome.DENIED,
                        occurred_at=AwareDatetime(base_bulk + timedelta(hours=3)),
                    )
                )
        finally:
            engine.dispose()

        # 全異常種別を検知でき、退職前の通常ログインは誤検知されない（inactive は 1 件）。
        report = admin.get(f"{_ACCESS}/suspicious-access")
        assert report.status_code == 200, report.text
        report_json = report.json()
        assert report_json["can_record_review"] is True
        assert report_json["summary"]["off_hours_count"] >= 1
        assert report_json["summary"]["inactive_account_count"] == 1
        assert report_json["summary"]["bulk_patient_read_count"] == 1
        assert report_json["summary"]["repeated_denied_count"] == 1

        # only_anomalies=true が SQL 側フィルタで異常フラグ付きログのみ返すこと。
        anomaly_only = admin.get(f"{_ACCESS}/comprehensive-audit-logs?only_anomalies=true")
        assert anomaly_only.status_code == 200, anomaly_only.text
        assert len(anomaly_only.json()) >= 2
        assert all(len(item["anomaly_flags"]) > 0 for item in anomaly_only.json())

        # 情報セキュリティ責任者は就任中のみ閲覧・レビュー登録でき、退任後は 403 で拒否される。
        officer_client = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(officer_client, "corp-a", "officer01")
        assert officer_client.get(f"{_ACCESS}/suspicious-access").status_code == 403
        appoint_res = admin.put(
            "/api/tenant/statutory-posts/security_officer",
            json={"staff_id": officer_staff_id, "valid_from": "2020-01-01"},
        )
        assert appoint_res.status_code == 200, appoint_res.text
        officer_report = officer_client.get(f"{_ACCESS}/suspicious-access")
        assert officer_report.status_code == 200
        assert officer_report.json()["can_record_review"] is True
        assert (
            officer_client.post(
                f"{_ACCESS}/audit-reviews",
                json={
                    "period_from": "2026-06-01",
                    "period_to": "2026-06-30",
                    "summary_note": "情報セキュリティ責任者による定期点検完了。",
                },
            ).status_code
            == 201
        )
        assert admin.delete("/api/tenant/statutory-posts/security_officer").status_code == 204
        assert officer_client.get(f"{_ACCESS}/suspicious-access").status_code == 403

        # 店舗管理者（セキュリティ責任者でない場合）は全 3 エンドポイントが 403 で拒否される。
        store_admin_client = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(store_admin_client, "corp-a", "sadmin01")
        assert store_admin_client.get(f"{_ACCESS}/comprehensive-audit-logs").status_code == 403
        assert store_admin_client.get(f"{_ACCESS}/suspicious-access").status_code == 403
        assert (
            store_admin_client.post(
                f"{_ACCESS}/audit-reviews",
                json={
                    "period_from": "2026-06-01",
                    "period_to": "2026-06-30",
                    "summary_note": "店舗管理者の登録試行",
                },
            ).status_code
            == 403
        )

        review_res = admin.post(
            f"{_ACCESS}/audit-reviews",
            json={
                "period_from": "2026-06-01",
                "period_to": "2026-06-30",
                "summary_note": "深夜帯アクセスと退職者ログイン試行を確認済み。",
            },
        )
        assert review_res.status_code == 201, review_res.text
        assert review_res.json()["summary_note"] == "深夜帯アクセスと退職者ログイン試行を確認済み。"

        # 法人一般者は閲覧可能だが、レビュー登録は 403 で拒否される。
        _login(viewer, "corp-a", "viewer01")
        viewer_report = viewer.get(f"{_ACCESS}/suspicious-access")
        assert viewer_report.status_code == 200
        assert viewer_report.json()["can_record_review"] is False
        assert len(viewer_report.json()["reviews"]) == 2
        assert (
            viewer.post(
                f"{_ACCESS}/audit-reviews",
                json={
                    "period_from": "2026-06-01",
                    "period_to": "2026-06-30",
                    "summary_note": "閲覧専用者の登録試行",
                },
            ).status_code
            == 403
        )

        # 店舗一般者は監査ログ・不審アクセス・レビュー登録のすべてが 403 で拒否される。
        _login(store_user, "corp-a", "user01")
        assert store_user.get(f"{_ACCESS}/comprehensive-audit-logs").status_code == 403
        assert store_user.get(f"{_ACCESS}/suspicious-access").status_code == 403
        assert (
            store_user.post(
                f"{_ACCESS}/audit-reviews",
                json={
                    "period_from": "2026-06-01",
                    "period_to": "2026-06-30",
                    "summary_note": "一般ユーザーの登録試行",
                },
            ).status_code
            == 403
        )

        # 他法人（corp-b）からは corp-a のログ・検知項目・レビュー記録が見えない。
        foreign_logs = tenant_b.get(f"{_ACCESS}/comprehensive-audit-logs")
        assert foreign_logs.status_code == 200
        assert all(item["id"] != "audit-offhours-1" for item in foreign_logs.json())
        foreign_report = tenant_b.get(f"{_ACCESS}/suspicious-access")
        assert foreign_report.status_code == 200
        assert foreign_report.json()["reviews"] == []


def test_bulk_patient_read_detects_patient_detail_public_ref_keys(store_access_db: Path) -> None:
    """AC-02 / INV-E6: 患者詳細の閲覧も大量患者閲覧として検知し、同一患者の再表示は重複しない。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        bulk_uid, _ = _staff(admin, "bulkdetail1")
        repeat_uid, _ = _staff(admin, "repeatdetail1")
        mixed_uid, _ = _staff(admin, "mixeddetail1")

        engine = create_app_engine(database)
        try:
            with engine.begin() as conn:
                repo = SqlAlchemyTenantAccessRepository(conn)
                base_bulk = datetime(2026, 6, 2, 1, 0, tzinfo=UTC)
                # 患者詳細経路の監査（patient_id=None、resource_id=公開参照キー）で20名を閲覧する。
                for idx in range(20):
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-detail-bulk-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(bulk_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_detail",
                            resource_id=f"pat_{idx:012d}",
                            patient_id=None,
                            outcome=AuditOutcome.SUCCESS,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx)),
                        )
                    )
                # 同一患者の再表示を追加しても distinct 数は増えない。
                repo.add_comprehensive_audit_log(
                    AuditLog(
                        id=AuditLogId("audit-detail-bulk-repeat"),
                        tenant_id=TenantId("corp-a"),
                        actor_user_id=UserId(bulk_uid),
                        operation_type=AuditOperationType.READ,
                        resource_type="patient_detail",
                        resource_id="pat_000000000000",
                        patient_id=None,
                        outcome=AuditOutcome.SUCCESS,
                        occurred_at=AwareDatetime(base_bulk + timedelta(minutes=20)),
                    )
                )
                # 同一患者のみを20回再表示する場合は検知されない。
                for idx in range(20):
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-detail-repeat-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(repeat_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_detail",
                            resource_id="pat_ffffffffffff",
                            patient_id=None,
                            outcome=AuditOutcome.SUCCESS,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx)),
                        )
                    )
                # 10名を patient_detail（公開参照キー）と旧 patient_history（内部ID）で閲覧しても
                # 二重計上されないことを検証する。
                for idx in range(10):
                    internal_id = f"internal-patient-{idx}"
                    public_ref = f"pat_00000000aa{idx:02d}"
                    conn.execute(
                        sa.insert(care_patient_profiles_table).values(
                            tenant_id="corp-a",
                            patient_id=internal_id,
                            public_ref=public_ref,
                            allergies=[],
                            adverse_reactions=[],
                            full_name=f"混在検証 患者{idx}",
                            full_name_kana="コンザイケンショウ カンジャ",
                            birth_date=None,
                            sex="unknown",
                            has_ongoing_precaution=False,
                            concomitant_medications=[],
                            height_cm=None,
                            weight_kg=None,
                            address="",
                            phone="",
                            version=1,
                            updated_at=base_bulk.isoformat(),
                        )
                    )
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-mixed-detail-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(mixed_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_detail",
                            resource_id=public_ref,
                            patient_id=None,
                            outcome=AuditOutcome.SUCCESS,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx)),
                        )
                    )
                    repo.add_comprehensive_audit_log(
                        AuditLog(
                            id=AuditLogId(f"audit-mixed-history-{idx}"),
                            tenant_id=TenantId("corp-a"),
                            actor_user_id=UserId(mixed_uid),
                            operation_type=AuditOperationType.READ,
                            resource_type="patient_history",
                            resource_id=internal_id,
                            patient_id=internal_id,
                            outcome=AuditOutcome.SUCCESS,
                            occurred_at=AwareDatetime(base_bulk + timedelta(minutes=idx + 10)),
                        )
                    )
        finally:
            engine.dispose()

        report = admin.get(f"{_ACCESS}/suspicious-access")
        assert report.status_code == 200, report.text
        report_json = report.json()
        assert report_json["summary"]["bulk_patient_read_count"] == 1
        bulk_items = [
            item for item in report_json["items"] if item["anomaly_type"] == "bulk_patient_read"
        ]
        assert len(bulk_items) == 1
        assert bulk_items[0]["actor_user_id"] == bulk_uid
        assert "20 名" in bulk_items[0]["detail"]

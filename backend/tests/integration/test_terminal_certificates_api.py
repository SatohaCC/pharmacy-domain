"""端末クライアント証明書 API の統合テスト。"""

import io
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from app.cli.bootstrap_vendor_admin import main as cli_main
from app.domain.auth.entities import RoleAssignment, TerminalCertificate, User
from app.domain.auth.exceptions import DuplicateTerminalCertificateFingerprintError
from app.domain.auth.identifiers import (
    RoleAssignmentId,
    TenantId,
    TerminalCertificateId,
    UserId,
)
from app.domain.auth.primitives import (
    PlainPassword,
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_VENDOR_EMAIL = "admin@vendor.example.com"
_VENDOR_PASSWORD = "VendorAdmin123!"
_TENANT_PASSWORD = "TenantExample123!"
_FP_A = "a" * 64
_FP_B = "b" * 64
_FP_C = "c" * 64
_VALID_TO = "2030-01-01T00:00:00+00:00"


@pytest.fixture
def certificate_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "terminal_certificates.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    prepare_head_sqlite_db(db_path)
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{_VENDOR_PASSWORD}\n"))
    assert (
        cli_main(
            [
                "--email",
                _VENDOR_EMAIL,
                "--name",
                "システム管理者",
                "--password-stdin",
            ]
        )
        == 0
    )
    seed_staff_admins(str(db_path))
    engine = create_app_engine(str(db_path))
    try:
        stamp = AwareDatetime(datetime.now(UTC))
        viewer = User.create_tenant_user(
            actor_id=None,
            user_id=UserId("viewer-corp-a"),
            tenant_id=TenantId("corp-a"),
            login_id=UserLoginId.parse("viewer"),
            email=UserEmail.parse("viewer-a@example.com"),
            display_name=UserDisplayName.parse("閲覧者"),
            password_hash=ScryptPasswordHasher().hash(PlainPassword(_TENANT_PASSWORD)),
            now=stamp,
        )
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            uow.users.add(viewer)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-viewer-corp-a"),
                    user=viewer,
                    role=RoleName.TENANT_VIEWER,
                    scope=viewer.affiliation,
                    valid_from=stamp,
                    valid_to=None,
                    granted_at=stamp,
                    granted_by=None,
                )
            )
            uow.commit()
    finally:
        engine.dispose()
    return db_path


def _login_vendor(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": _VENDOR_EMAIL, "password": _VENDOR_PASSWORD},
    )
    assert res.status_code == 200, res.text


def _login_tenant(client: TestClient, tenant_id: str, login_id: str = "admin") -> None:
    res = client.post(
        "/api/auth/login",
        json={
            "scope_type": "tenant",
            "tenant_id": tenant_id,
            "login_id": login_id,
            "password": _TENANT_PASSWORD,
        },
    )
    assert res.status_code == 200, res.text


def _login_tenant_with_certificate(
    client: TestClient, corporation_key: str, fingerprint: str | None
) -> int:
    headers = dict(_HEADERS)
    headers["X-Client-Cert-Corporation-Key"] = corporation_key
    if fingerprint is not None:
        headers["X-Client-Cert-Fingerprint"] = fingerprint
    res = client.post(
        "/api/auth/login",
        headers=headers,
        json={
            "scope_type": "tenant",
            "corporation_key": corporation_key,
            "login_id": "admin",
            "password": _TENANT_PASSWORD,
        },
    )
    return cast(int, res.status_code)


def test_ac01_renewal_switches_usable_certificate_and_login_rejects_old(
    certificate_db: Path,
) -> None:
    """AC-01: 更新切替後は新証明書のみ利用でき、旧・失効済み証明書は拒否されること。"""
    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        issued = client.post(
            "/api/vendor/terminal-certificates",
            json={
                "tenant_id": "corp-a",
                "terminal_label": "受付端末1",
                "fingerprint": _FP_A,
                "serial": "00:11:22",
                "valid_to": _VALID_TO,
            },
        )
        assert issued.status_code == 201, issued.text
        old_id = issued.json()["id"]

        renewed = client.post(
            f"/api/vendor/terminal-certificates/{old_id}/renew",
            json={"fingerprint": _FP_B, "serial": "00:11:33", "valid_to": _VALID_TO},
        )
        assert renewed.status_code == 201, renewed.text
        assert renewed.json()["status"] == "active"
        assert renewed.json()["terminal_label"] == "受付端末1"

        old_detail = client.get(f"/api/vendor/terminal-certificates/{old_id}")
        assert old_detail.status_code == 200
        assert old_detail.json()["status"] == "revoked"
        assert old_detail.json()["replaced_by_certificate_id"] == renewed.json()["id"]

        history = client.get("/api/vendor/terminal-certificates", params={"tenant_id": "corp-a"})
        assert history.status_code == 200
        assert history.json()["total"] == 2

    cert_app = create_app(
        Settings(database_path=str(certificate_db), client_cert_auth_enabled=True)
    )
    with TestClient(cert_app, headers=_HEADERS) as cert_client:
        assert _login_tenant_with_certificate(cert_client, "CORPA1", _FP_B) == 200
        assert _login_tenant_with_certificate(cert_client, "CORPA1", _FP_A) == 401
        assert _login_tenant_with_certificate(cert_client, "CORPA1", "9" * 64) == 401
        assert _login_tenant_with_certificate(cert_client, "CORPA1", None) == 401

    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        revoked = client.post(
            f"/api/vendor/terminal-certificates/{renewed.json()['id']}/revoke",
            json={"reason": "端末紛失"},
        )
        assert revoked.status_code == 200

    with TestClient(cert_app, headers=_HEADERS) as cert_client:
        assert _login_tenant_with_certificate(cert_client, "CORPA1", _FP_B) == 401


def test_ac02_cross_tenant_and_unauthorized_operations_are_rejected(
    certificate_db: Path,
) -> None:
    """AC-02: 他法人・権限外アカウントによる発行・失効操作が拒否されること。"""
    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        issued = client.post(
            "/api/vendor/terminal-certificates",
            json={
                "tenant_id": "corp-a",
                "terminal_label": "受付端末1",
                "fingerprint": _FP_A,
                "serial": "00:11:22",
                "valid_to": _VALID_TO,
            },
        )
        assert issued.status_code == 201, issued.text
        certificate_id = issued.json()["id"]

        member = client.post(
            "/api/vendor/users",
            json={
                "email": "member@vendor.example.com",
                "display_name": "運用社員",
                "roles": ["vendor_member"],
                "password": "MemberPassword123!",
            },
        )
        assert member.status_code == 201, member.text

    with TestClient(app, headers=_HEADERS) as member_client:
        login = member_client.post(
            "/api/auth/login",
            json={"email": "member@vendor.example.com", "password": "MemberPassword123!"},
        )
        assert login.status_code == 200
        change = member_client.post(
            "/api/auth/change-password",
            json={
                "current_password": "MemberPassword123!",
                "new_password": "MemberPassword123!Changed1",
            },
        )
        assert change.status_code == 200, change.text
        listed = member_client.get(
            "/api/vendor/terminal-certificates", params={"tenant_id": "corp-a"}
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

    with TestClient(app, headers=_HEADERS) as other_tenant:
        _login_tenant(other_tenant, "corp-b")
        own_issue = other_tenant.post(
            "/api/tenant/terminal-certificates",
            json={
                "terminal_label": "自法人端末",
                "fingerprint": _FP_B,
                "serial": "00:11:33",
                "valid_to": _VALID_TO,
            },
        )
        assert own_issue.status_code == 201, own_issue.text
        forbidden_revoke = other_tenant.post(
            f"/api/tenant/terminal-certificates/{certificate_id}/revoke", json={}
        )
        assert forbidden_revoke.status_code == 403
        forbidden_get = other_tenant.get(f"/api/tenant/terminal-certificates/{certificate_id}")
        assert forbidden_get.status_code == 403

    with TestClient(app, headers=_HEADERS) as viewer_client:
        _login_tenant(viewer_client, "corp-a", login_id="viewer")
        forbidden_list = viewer_client.get("/api/tenant/terminal-certificates")
        assert forbidden_list.status_code == 403

    with TestClient(app, headers=_HEADERS) as anonymous:
        assert anonymous.get("/api/tenant/terminal-certificates").status_code == 401
        assert (
            anonymous.get(
                "/api/vendor/terminal-certificates", params={"tenant_id": "corp-a"}
            ).status_code
            == 401
        )


def test_tenant_admin_full_lifecycle_and_conflicts(certificate_db: Path) -> None:
    """法人管理者は自法人の発行・更新・失効・履歴確認ができ、重複・二重失効は拒否されること。"""
    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_tenant(client, "corp-a")
        issued = client.post(
            "/api/tenant/terminal-certificates",
            json={
                "terminal_label": "受付端末1",
                "fingerprint": _FP_A,
                "serial": "00:11:22",
                "valid_to": _VALID_TO,
                "issuer": "CN=Test CA",
            },
        )
        assert issued.status_code == 201, issued.text
        certificate_id = issued.json()["id"]
        assert issued.json()["issuer"] == "CN=Test CA"

        duplicate = client.post(
            "/api/tenant/terminal-certificates",
            json={
                "terminal_label": "受付端末2",
                "fingerprint": _FP_A,
                "serial": "00:11:99",
                "valid_to": _VALID_TO,
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "DUPLICATE_CERTIFICATE_FINGERPRINT"

        invalid_validity = client.post(
            "/api/tenant/terminal-certificates",
            json={
                "terminal_label": "受付端末3",
                "fingerprint": _FP_C,
                "serial": "00:11:44",
                "valid_from": _VALID_TO,
                "valid_to": _VALID_TO,
            },
        )
        assert invalid_validity.status_code == 422

        renewed = client.post(
            f"/api/tenant/terminal-certificates/{certificate_id}/renew",
            json={"fingerprint": _FP_B, "serial": "00:11:33", "valid_to": _VALID_TO},
        )
        assert renewed.status_code == 201, renewed.text

        revoked = client.post(
            f"/api/tenant/terminal-certificates/{renewed.json()['id']}/revoke",
            json={"reason": "漏洩の疑い"},
        )
        assert revoked.status_code == 200
        assert revoked.json()["revocation_reason"] == "漏洩の疑い"

        double_revoke = client.post(
            f"/api/tenant/terminal-certificates/{renewed.json()['id']}/revoke", json={}
        )
        assert double_revoke.status_code == 409
        assert double_revoke.json()["code"] == "TERMINAL_CERTIFICATE_REVOKED"

        history = client.get("/api/tenant/terminal-certificates")
        assert history.status_code == 200
        assert history.json()["total"] == 2
        assert {item["status"] for item in history.json()["items"]} == {"revoked"}

        import json as _audit_json

        from sqlalchemy import text as _text

        def _audit_summaries(resource_id: str) -> list[tuple[str, dict | None]]:
            engine = create_app_engine(str(certificate_db))
            try:
                with engine.connect() as connection:
                    rows = connection.execute(
                        _text(
                            "SELECT operation_type, after_summary FROM tenant_audit_logs "
                            "WHERE resource_type = 'terminal_certificate' "
                            "AND resource_id = :resource_id"
                        ),
                        {"resource_id": resource_id},
                    ).fetchall()
            finally:
                engine.dispose()
            return [
                (
                    row[0],
                    _audit_json.loads(row[1])
                    if isinstance(row[1], str)
                    else (dict(row[1]) if row[1] is not None else None),
                )
                for row in rows
            ]

        renewed_id = renewed.json()["id"]
        # 発行・更新・失効の記録は対象証明書ごとに絞って検証する（同時刻の順序依存を避ける）。
        assert _audit_summaries(certificate_id) == [("create", None)]
        renew_entries = _audit_summaries(renewed_id)
        assert [operation for operation, _ in renew_entries] == ["update", "update"]
        by_transition = {
            summary["transition"]: summary for _, summary in renew_entries if summary is not None
        }
        assert set(by_transition) == {"renew", "revoke"}
        renew_summary = by_transition["renew"]
        assert renew_summary["revoked_certificate_id"] == certificate_id
        assert renew_summary["replaced_by"] == renewed_id
        assert renew_summary["revocation_reason"] == "更新による切替"
        assert by_transition["revoke"]["revocation_reason"] == "漏洩の疑い"

        missing = client.get("/api/tenant/terminal-certificates/cert-999")
        assert missing.status_code == 404
        assert missing.json()["code"] == "TERMINAL_CERTIFICATE_NOT_FOUND"


def test_renew_rejects_suspended_tenant(certificate_db: Path) -> None:
    """利用停止中の法人への更新経由の新規発行は拒否されること（失効は可能）。"""
    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        created = client.post(
            "/api/corporations",
            json={
                "category": "individual",
                "name": "利用停止の開設者",
                "representative_name": "利用停止の開設者",
                "valid_from": "2025-01-01",
            },
        )
        assert created.status_code == 201, created.text
        tenant_id = created.json()["id"]
        activated = client.patch(
            f"/api/corporations/{tenant_id}/usage-status",
            json={"usage_status": "active"},
        )
        assert activated.status_code == 200, activated.text
        issued = client.post(
            "/api/vendor/terminal-certificates",
            json={
                "tenant_id": tenant_id,
                "terminal_label": "受付端末1",
                "fingerprint": _FP_A,
                "serial": "00:11:22",
                "valid_to": _VALID_TO,
            },
        )
        assert issued.status_code == 201, issued.text
        certificate_id = issued.json()["id"]

        suspended = client.patch(
            f"/api/corporations/{tenant_id}/usage-status",
            json={"usage_status": "suspended"},
        )
        assert suspended.status_code == 200, suspended.text

        rejected = client.post(
            f"/api/vendor/terminal-certificates/{certificate_id}/renew",
            json={"fingerprint": _FP_B, "serial": "00:11:33", "valid_to": _VALID_TO},
        )
        assert rejected.status_code == 404
        assert rejected.json()["code"] == "TENANT_NOT_FOUND"

        revoked = client.post(
            f"/api/vendor/terminal-certificates/{certificate_id}/revoke",
            json={"reason": "利用停止に伴う後片付け"},
        )
        assert revoked.status_code == 200


def test_race_duplicate_fingerprint_returns_conflict(certificate_db: Path) -> None:
    """事前照会をすり抜けた重複でも DB 一意制約で競合エラーになること。"""
    engine = create_app_engine(str(certificate_db))
    try:
        now = AwareDatetime(datetime.now(UTC))
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            uow.terminal_certificates.add(
                TerminalCertificate.issue(
                    certificate_id=TerminalCertificateId("cert-race-1"),
                    tenant_id=TenantId("corp-a"),
                    terminal_label=TerminalLabel("受付端末1"),
                    fingerprint=TerminalCertificateFingerprint(_FP_A),
                    serial=TerminalCertificateSerial("00:11:22"),
                    valid_from=now,
                    valid_to=AwareDatetime(datetime(2030, 1, 1, tzinfo=UTC)),
                    issued_at=now,
                )
            )
            uow.commit()
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            with pytest.raises(DuplicateTerminalCertificateFingerprintError) as exc:
                uow.terminal_certificates.add(
                    TerminalCertificate.issue(
                        certificate_id=TerminalCertificateId("cert-race-2"),
                        tenant_id=TenantId("corp-b"),
                        terminal_label=TerminalLabel("受付端末2"),
                        fingerprint=TerminalCertificateFingerprint(_FP_A),
                        serial=TerminalCertificateSerial("00:11:33"),
                        valid_from=now,
                        valid_to=AwareDatetime(datetime(2030, 1, 1, tzinfo=UTC)),
                        issued_at=now,
                    )
                )
            assert exc.value.code == "DUPLICATE_CERTIFICATE_FINGERPRINT"
    finally:
        engine.dispose()


def test_mixed_timezone_offsets_are_normalized_to_utc(certificate_db: Path) -> None:
    """AC-01 / TC-01: オフセット混在の有効期間でも発行でき、UTCへ正規化されて保存・並ぶこと。"""
    from sqlalchemy import text as _text

    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        # valid_from は +09:00 表記で時刻が大きく見えるが、実際は valid_to (+00:00) より前。
        issued = client.post(
            "/api/vendor/terminal-certificates",
            json={
                "tenant_id": "corp-a",
                "terminal_label": "受付端末1",
                "fingerprint": _FP_A,
                "serial": "00:11:22",
                "valid_from": "2026-01-01T10:00:00+09:00",
                "valid_to": "2026-01-01T02:00:00+00:00",
            },
        )
        assert issued.status_code == 201, issued.text
        assert issued.json()["valid_from"].startswith("2026-01-01T01:00:00"), issued.json()
        first_id = issued.json()["id"]

        second = client.post(
            "/api/vendor/terminal-certificates",
            json={
                "tenant_id": "corp-a",
                "terminal_label": "受付端末2",
                "fingerprint": _FP_B,
                "serial": "00:11:33",
                "valid_from": "2026-01-01T03:00:00+00:00",
                "valid_to": _VALID_TO,
            },
        )
        assert second.status_code == 201, second.text

        listed = client.get("/api/vendor/terminal-certificates", params={"tenant_id": "corp-a"})
        assert listed.status_code == 200, listed.text
        # 発行日時の降順で、後から発行した証明書が先に並ぶ。
        assert [item["id"] for item in listed.json()["items"]] == [
            second.json()["id"],
            first_id,
        ]

    engine = create_app_engine(str(certificate_db))
    try:
        with engine.connect() as connection:
            row = connection.execute(
                _text("SELECT valid_from, valid_to FROM terminal_certificates WHERE id = :id"),
                {"id": first_id},
            ).one()
            assert str(row[0]).startswith("2026-01-01T01:00:00"), row
            assert str(row[1]).startswith("2026-01-01T02:00:00"), row
            assert str(row[0]).endswith("+00:00"), row
            assert str(row[1]).endswith("+00:00"), row
    finally:
        engine.dispose()


def test_non_fingerprint_integrity_error_is_not_converted(certificate_db: Path) -> None:
    """AC-02 / TC-02: フィンガープリント重複以外の制約違反が409へ誤変換されないこと。"""
    from sqlalchemy.exc import IntegrityError

    engine = create_app_engine(str(certificate_db))
    try:
        now = AwareDatetime(datetime.now(UTC))
        with SqlAlchemyAuthUnitOfWork(engine) as uow, pytest.raises(IntegrityError):
            uow.terminal_certificates.add(
                TerminalCertificate.issue(
                    certificate_id=TerminalCertificateId("cert-unknown-tenant"),
                    tenant_id=TenantId("corp-unknown"),
                    terminal_label=TerminalLabel("未知法人端末"),
                    fingerprint=TerminalCertificateFingerprint(_FP_C),
                    serial=TerminalCertificateSerial("00:11:44"),
                    valid_from=now,
                    valid_to=AwareDatetime(datetime(2030, 1, 1, tzinfo=UTC)),
                    issued_at=now,
                )
            )
    finally:
        engine.dispose()


def test_vendor_list_requires_tenant_id(certificate_db: Path) -> None:
    """ベンダー一覧は対象法人IDの指定が必須であること。"""
    app = create_app(Settings(database_path=str(certificate_db)))
    with TestClient(app, headers=_HEADERS) as client:
        _login_vendor(client)
        assert client.get("/api/vendor/terminal-certificates").status_code == 422
        empty = client.get("/api/vendor/terminal-certificates", params={"tenant_id": "corp-a"})
        assert empty.status_code == 200
        assert empty.json() == {"items": [], "total": 0}

"""SQLite / PostgreSQL 互換の SQLAlchemy エンジン設定とスキーマ定義。"""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import sleep

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import Connection, Engine, RootTransaction
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.pool import QueuePool

_WAL_RETRY_COUNT = 20
_WAL_RETRY_INTERVAL_SECONDS = 0.05
CORPORATION_WRITE_LOCK_KEY = 1001
AUTH_WRITE_LOCK_KEY = 1002
STORE_WRITE_LOCK_KEY = 1003
_POSTGRES_WRITE_LOCK_TIMEOUT_MS = 5000
_POSTGRES_LOCK_CONFLICT_SQLSTATES = frozenset({"55P03", "40P01", "40001"})

# 過去の履歴・監査証跡テーブルへの上書き・削除をランタイムで禁止する対象。
APPEND_ONLY_TABLES: frozenset[str] = frozenset(
    {
        "corporate_relation_revisions",
        "corporation_history",
        "staff_relation_revisions",
        "staff_work_revisions",
        "staff_appointment_revisions",
        "staff_qualification_revisions",
        "staff_professional_development_revisions",
        "staff_leave_revisions",
        "family_pharmacist_assessment_revisions",
        "tenant_permission_audit_logs",
        "tenant_audit_logs",
        "tenant_audit_review_records",
        "store_events",
        "store_location_revisions",
        "store_brand_assignment_revisions",
        "store_operation_revisions",
        "facility_license_revisions",
        "insurance_designation_revisions",
        "group_assessments",
        "group_assessment_targets",
        "group_assessment_members",
        "group_assessment_evidences",
        "data_succession_revisions",
        "succession_store_scopes",
        "succession_idempotency",
        "succession_store_copies",
        "retention_export_revisions",
        "retention_export_scopes",
        "retention_export_idempotency",
        "retention_export_receipts",
        "facility_standard_requirement_versions",
        "facility_standard_external_summaries",
        "facility_compliance_assessments",
        "facility_standard_notification_revisions",
        "periodic_regulatory_report_revisions",
        "medical_safety_inspections",
        "pharmacist_regulatory_notice_revisions",
        "public_program_designation_revisions",
        "pharmacy_recognition_revisions",
        "reimbursement_master_rollouts",
        "store_master_application_revisions",
        "care_settings_revisions",
        "nsips_difference_confirmations",
        "care_event_links",
        "follow_up_handover_records",
        "care_lab_results",
        "care_prescription_audits",
        "care_prescription_inquiries",
        "care_remaining_medications",
    }
)
_SQL_COMMENT_OR_STRING_RE = re.compile(r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'")
_APPEND_ONLY_MUTATION_RE = re.compile(
    r"\b(?:UPDATE|DELETE\s+FROM)\s+"
    r"(?:[\"`\[]?[A-Za-z_][A-Za-z0-9_]*[\"`\]]?\.)?"
    r"[\"`\[]?([A-Za-z_][A-Za-z0-9_]*)[\"`\]]?",
    re.IGNORECASE,
)


def _strip_sql_literals_and_comments(statement: str) -> str:
    """SQL コメントと単一引用符リテラルを空白へ置換し誤検知・回避を防ぐ。"""
    return _SQL_COMMENT_OR_STRING_RE.sub(" ", statement)


metadata = MetaData()

corporations_table = Table(
    "corporations",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("corporation_key", Text, nullable=False),
    Column("category", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("representative_name", Text, nullable=False, server_default=""),
    Column("corporate_number", Text, nullable=True),
    Column("address", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("usage_status", Text, nullable=False, server_default="not_started"),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint("category IN ('corporation', 'individual')"),
    CheckConstraint("status IN ('active', 'dissolved', 'merged_out')"),
    CheckConstraint("usage_status IN ('not_started', 'active', 'suspended')"),
    CheckConstraint("NOT (category = 'individual' AND corporate_number IS NOT NULL)"),
)

Index("idx_corporations_created_at", sa.text("created_at DESC"), _table=corporations_table)
Index(
    "uq_corporations_corporation_key",
    corporations_table.c.corporation_key,
    unique=True,
)
Index(
    "uq_corporations_corporate_number",
    corporations_table.c.corporate_number,
    unique=True,
    sqlite_where=sa.text("corporate_number IS NOT NULL"),
    postgresql_where=sa.text("corporate_number IS NOT NULL"),
)

corporate_relations_table = Table(
    "corporate_relations",
    metadata,
    Column("id", Text, primary_key=True),
    Column("source_corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("target_corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("relation_type", Text, nullable=False),
    CheckConstraint("source_corporation_id <> target_corporation_id"),
    CheckConstraint("relation_type IN ('parent_child', 'affiliate', 'fc_vc')"),
    Index("idx_corporate_relations_source", "source_corporation_id"),
    Index("idx_corporate_relations_target", "target_corporation_id"),
)

corporate_relation_revisions_table = Table(
    "corporate_relation_revisions",
    metadata,
    Column("relation_id", Text, ForeignKey("corporate_relations.id"), primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("evidence", Text, nullable=False),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)

corporation_history_table = Table(
    "corporation_history",
    metadata,
    Column("sequence", Integer, primary_key=True),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("name", Text, nullable=False),
    Column("representative_name", Text, nullable=False, server_default=""),
    Column("corporate_number", Text),
    Column("address", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("usage_status", Text, nullable=False, server_default="not_started"),
    Column("recorded_at", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("evidence", Text),
    Column("surviving_corporation_id", Text, ForeignKey("corporations.id")),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint("status IN ('active', 'dissolved', 'merged_out')"),
    CheckConstraint("usage_status IN ('not_started', 'active', 'suspended')"),
    CheckConstraint(
        "surviving_corporation_id IS NULL OR surviving_corporation_id <> corporation_id"
    ),
    Index("idx_corporation_history_records", "corporation_id", "sequence"),
)

auth_users_table = Table(
    "auth_users",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("email", Text, nullable=True),
    Column("login_id", Text, nullable=True),
    Column("display_name", Text, nullable=False),
    Column("affiliation_type", Text, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=True),
    Column("status", Text, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("created_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    Column("valid_until", Date, nullable=True),
    Column("must_change_password", Boolean, nullable=False, server_default=sa.false()),
    Column("token_version", Integer, nullable=False, server_default="0"),
    CheckConstraint("affiliation_type IN ('vendor', 'tenant')"),
    CheckConstraint(
        "(affiliation_type = 'vendor' AND tenant_id IS NULL AND "
        "email IS NOT NULL AND login_id IS NULL) OR "
        "(affiliation_type = 'tenant' AND tenant_id IS NOT NULL AND login_id IS NOT NULL)"
    ),
    CheckConstraint("status IN ('active', 'disabled')"),
)

Index("idx_auth_users_created_at", sa.text("created_at DESC"), _table=auth_users_table)
Index(
    "uq_auth_users_vendor_email",
    auth_users_table.c.email,
    unique=True,
    sqlite_where=sa.text("affiliation_type = 'vendor'"),
    postgresql_where=sa.text("affiliation_type = 'vendor'"),
)
Index(
    "uq_auth_users_tenant_login_id",
    auth_users_table.c.tenant_id,
    auth_users_table.c.login_id,
    unique=True,
    sqlite_where=sa.text("affiliation_type = 'tenant'"),
    postgresql_where=sa.text("affiliation_type = 'tenant'"),
)

Index("uq_auth_users_id_tenant", auth_users_table.c.id, auth_users_table.c.tenant_id, unique=True)
Index(
    "uq_auth_users_id_affiliation",
    auth_users_table.c.id,
    auth_users_table.c.affiliation_type,
    unique=True,
)

staff_table = Table(
    "staff",
    metadata,
    Column("id", Text, primary_key=True),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("user_id", Text, nullable=False),
    Column("family_name", Text, nullable=False),
    Column("given_name", Text, nullable=False),
    Column("contact", Text, nullable=True),
    Column("active", sa.Boolean, nullable=False),
    sa.UniqueConstraint("user_id", name="uq_staff_user"),
    sa.ForeignKeyConstraint(
        ["user_id", "corporation_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_staff_user_tenant",
    ),
    Index("idx_staff_corporation", "corporation_id"),
)

staff_relation_revisions_table = Table(
    "staff_relation_revisions",
    metadata,
    Column("relation_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("category", Text, nullable=False),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=True),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("cancelled", Boolean, nullable=False, server_default=sa.false()),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index("idx_staff_relation_staff", "staff_id", "relation_id", "recorded_at"),
)

staff_work_revisions_table = Table(
    "staff_work_revisions",
    metadata,
    Column("work_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("starts_at", Text, nullable=False),
    Column("ends_at", Text, nullable=False),
    Column("breaks", sa.JSON, nullable=False),
    Column("confirmed", Boolean, nullable=False),
    Column("correction_reason", Text),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    CheckConstraint("starts_at < ends_at"),
    CheckConstraint("kind IN ('planned', 'actual')"),
    CheckConstraint("NOT confirmed OR kind = 'actual'"),
    Index("idx_staff_work_revisions", "staff_id", "work_id", "recorded_at"),
)


staff_appointment_revisions_table = Table(
    "staff_appointment_revisions",
    metadata,
    Column("appointment_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("tenure_from", Date, nullable=False),
    Column("tenure_to", Date),
    Column("weekly_hours", Text, nullable=False),
    Column("declaration", Text, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint("tenure_to IS NULL OR tenure_from < tenure_to"),
    CheckConstraint("declaration IN ('unreported', 'declared', 'confirmed')"),
    Index("idx_staff_appointment_revisions", "staff_id", "appointment_id", "recorded_at"),
)

staff_qualification_revisions_table = Table(
    "staff_qualification_revisions",
    metadata,
    Column("qualification_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("identifier", Text, nullable=False),
    Column("experience_years", Text, nullable=False),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index("idx_staff_qualification_revisions", "staff_id", "qualification_id", "recorded_at"),
)

staff_leave_revisions_table = Table(
    "staff_leave_revisions",
    metadata,
    Column("record_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("category", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("start_date", Text, nullable=False),
    Column("end_date", Text, nullable=True),
    Column("return_date", Text, nullable=True),
    Column("return_store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    CheckConstraint("category IN ('maternity', 'childcare', 'caregiving')"),
    CheckConstraint("end_date IS NULL OR start_date <= end_date"),
    CheckConstraint("return_date IS NULL OR start_date <= return_date"),
    CheckConstraint(
        "(return_date IS NULL AND return_store_id IS NULL) OR "
        "(return_date IS NOT NULL AND return_store_id IS NOT NULL)"
    ),
    Index(
        "idx_staff_leave_revisions",
        "staff_id",
        "record_id",
        "recorded_at",
    ),
)

family_pharmacist_assessment_revisions_table = Table(
    "family_pharmacist_assessment_revisions",
    metadata,
    Column("assessment_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("as_of", Date, nullable=False),
    Column("weekly_hours", Text, nullable=False),
    Column("store_tenure_start", Date, nullable=False),
    Column("experience_years", Text, nullable=False),
    Column("certified_pharmacist_verified", Boolean, nullable=False),
    Column("community_activity_verified", Boolean, nullable=False),
    Column("full_time_average_tenure_years", Text, nullable=False),
    Column("managing_pharmacist_tenure_years", Text, nullable=False),
    Column("person_missing", sa.JSON, nullable=False),
    Column("store_missing", sa.JSON, nullable=False),
    Column("unverified_evidence_ids", sa.JSON, nullable=False),
    Column("tenure_basis", Text, nullable=False),
    Column("finalized", Boolean, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Index(
        "idx_family_pharmacist_assessments",
        "staff_id",
        "assessment_id",
        "recorded_at",
    ),
)

staff_professional_development_revisions_table = Table(
    "staff_professional_development_revisions",
    metadata,
    Column("record_id", Text, primary_key=True),
    Column("recorded_at", Text, primary_key=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("category", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("organizer", Text, nullable=False),
    Column("occurred_on", Text, nullable=False),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=True),
    Column("evaluation_framework", Text, nullable=False),
    Column("evidence_reference", Text, nullable=True),
    Column("verification_status", Text, nullable=False),
    Column("verified_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("verified_at", Text, nullable=True),
    Column("verification_note", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    CheckConstraint("category IN ('certification_renewal', 'training', 'community_activity')"),
    CheckConstraint("verification_status IN ('unverified', 'verified', 'rejected')"),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint(
        "(verification_status != 'verified') OR "
        "(evidence_reference IS NOT NULL AND verified_by IS NOT NULL AND verified_at IS NOT NULL)"
    ),
    Index(
        "idx_staff_prof_dev_revisions",
        "staff_id",
        "record_id",
        "recorded_at",
    ),
)

auth_role_assignments_table = Table(
    "auth_role_assignments",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("role", Text, nullable=False),
    Column("scope_type", Text, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=True),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=True),
    Column("revoked_at", Text, nullable=True),
    Column("granted_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("granted_at", Text, nullable=False),
    CheckConstraint("scope_type IN ('vendor', 'tenant')"),
    CheckConstraint(
        "(scope_type = 'vendor' AND tenant_id IS NULL AND "
        "role IN ('vendor_admin', 'vendor_member')) "
        "OR (scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
        "role IN ('tenant_admin', 'tenant_viewer'))"
    ),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    sa.ForeignKeyConstraint(
        ["user_id", "scope_type"],
        ["auth_users.id", "auth_users.affiliation_type"],
        name="fk_auth_role_assignments_user_scope",
    ),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_auth_role_assignments_user_tenant",
    ),
    Index("idx_auth_role_assignments_user_id", "user_id"),
)


tenant_job_titles_table = Table(
    "tenant_job_titles",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("name", Text, nullable=False),
    Column("system_key", Text, nullable=True),
    Column("default_operations", sa.JSON, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint(
        "system_key IS NULL OR system_key IN "
        "('pharmacist', 'clerk', 'dietitian', 'dispensing_assistant')"
    ),
    sa.UniqueConstraint("tenant_id", "name", name="uq_tenant_job_titles_name"),
    sa.UniqueConstraint("id", "tenant_id", name="uq_tenant_job_titles_id_tenant"),
    Index("idx_tenant_job_titles_tenant", "tenant_id"),
)
Index(
    "uq_tenant_job_titles_system_key",
    tenant_job_titles_table.c.tenant_id,
    tenant_job_titles_table.c.system_key,
    unique=True,
    sqlite_where=sa.text("system_key IS NOT NULL"),
    postgresql_where=sa.text("system_key IS NOT NULL"),
)

vendor_default_job_titles_table = Table(
    "vendor_default_job_titles",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("name", Text, nullable=False),
    Column("system_key", Text, nullable=True),
    Column("default_operations", sa.JSON, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint(
        "system_key IS NULL OR system_key IN "
        "('pharmacist', 'clerk', 'dietitian', 'dispensing_assistant')"
    ),
    sa.UniqueConstraint("name", name="uq_vendor_default_job_titles_name"),
)

tenant_account_job_titles_table = Table(
    "tenant_account_job_titles",
    metadata,
    Column("user_id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("job_title_id", Text, nullable=False),
    Column("assigned_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("assigned_at", Text, nullable=False),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_tenant_account_job_titles_user",
    ),
    sa.ForeignKeyConstraint(
        ["job_title_id", "tenant_id"],
        ["tenant_job_titles.id", "tenant_job_titles.tenant_id"],
        name="fk_tenant_account_job_titles_title",
    ),
    Index("idx_tenant_account_job_titles_job_title", "job_title_id"),
)

tenant_store_admins_table = Table(
    "tenant_store_admins",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("user_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("granted_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("granted_at", Text, nullable=False),
    Column("revoked_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("revoked_at", Text, nullable=True),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_tenant_store_admins_user",
    ),
    Index("idx_tenant_store_admins_user", "user_id", "revoked_at"),
)
Index(
    "uq_tenant_store_admins_active",
    tenant_store_admins_table.c.tenant_id,
    tenant_store_admins_table.c.user_id,
    tenant_store_admins_table.c.store_id,
    unique=True,
    sqlite_where=sa.text("revoked_at IS NULL"),
    postgresql_where=sa.text("revoked_at IS NULL"),
)

tenant_operation_permissions_table = Table(
    "tenant_operation_permissions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("user_id", Text, nullable=False),
    Column("operation", Text, nullable=False),
    Column("target_scope", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("conditions", sa.JSON, nullable=False),
    Column("valid_from", Date, nullable=True),
    Column("valid_to", Date, nullable=True),
    Column("granted_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("granted_at", Text, nullable=False),
    Column("revoked_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("revoked_at", Text, nullable=True),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_tenant_operation_permissions_user",
    ),
    CheckConstraint(
        "operation IN ('medication_history_read', 'medication_history_write', "
        "'medication_history_confirm', 'store_settings_manage', 'personal_settings_manage')"
    ),
    CheckConstraint(
        "(operation = 'personal_settings_manage' AND target_scope = 'self' AND store_id IS NULL) "
        "OR (operation <> 'personal_settings_manage' AND target_scope = 'store' "
        "AND store_id IS NOT NULL)"
    ),
    CheckConstraint("valid_from IS NULL OR valid_to IS NULL OR valid_from <= valid_to"),
    Index("idx_tenant_op_perms_user", "user_id", "revoked_at"),
)
Index(
    "uq_tenant_op_perms_active_store",
    tenant_operation_permissions_table.c.tenant_id,
    tenant_operation_permissions_table.c.user_id,
    tenant_operation_permissions_table.c.operation,
    tenant_operation_permissions_table.c.store_id,
    unique=True,
    sqlite_where=sa.text("revoked_at IS NULL AND store_id IS NOT NULL"),
    postgresql_where=sa.text("revoked_at IS NULL AND store_id IS NOT NULL"),
)
Index(
    "uq_tenant_op_perms_active_self",
    tenant_operation_permissions_table.c.tenant_id,
    tenant_operation_permissions_table.c.user_id,
    tenant_operation_permissions_table.c.operation,
    unique=True,
    sqlite_where=sa.text("revoked_at IS NULL AND store_id IS NULL"),
    postgresql_where=sa.text("revoked_at IS NULL AND store_id IS NULL"),
)

tenant_permission_audit_logs_table = Table(
    "tenant_permission_audit_logs",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("actor_user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("target_user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("action", Text, nullable=False),
    Column("permission", Text, nullable=False),
    Column("target_scope", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("conditions", sa.JSON, nullable=False),
    Column("reason", Text, nullable=True),
    Column("occurred_at", Text, nullable=False),
    CheckConstraint("action IN ('grant', 'revoke')"),
    CheckConstraint("target_scope IN ('corporation', 'store', 'self')"),
    CheckConstraint(
        "permission IN ('medication_history_read', 'medication_history_write', "
        "'medication_history_confirm', 'store_settings_manage', "
        "'personal_settings_manage', 'corporation_admin', 'corporation_viewer', 'store_admin')"
    ),
)
Index(
    "idx_tenant_permission_audit_logs_tenant",
    tenant_permission_audit_logs_table.c.tenant_id,
    sa.text("occurred_at DESC"),
    tenant_permission_audit_logs_table.c.id,
)

tenant_audit_logs_table = Table(
    "tenant_audit_logs",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("actor_user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("on_behalf_of_user_id", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("operation_type", Text, nullable=False),
    Column("resource_type", Text, nullable=False),
    Column("resource_id", Text, nullable=True),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("patient_id", Text, nullable=True),
    Column("outcome", Text, nullable=False),
    Column("before_summary", sa.JSON(none_as_null=True), nullable=True),
    Column("after_summary", sa.JSON(none_as_null=True), nullable=True),
    Column("anomaly_flags", sa.JSON, nullable=False),
    Column("occurred_at", Text, nullable=False),
    CheckConstraint(
        "operation_type IN ('login', 'logout', 'read', 'search', 'create', 'update', "
        "'confirm', 'export', 'permission_change', 'maintenance')"
    ),
    CheckConstraint("outcome IN ('success', 'denied', 'failure')"),
)
Index(
    "idx_tenant_audit_logs_tenant_occurred",
    tenant_audit_logs_table.c.tenant_id,
    sa.text("occurred_at DESC"),
    tenant_audit_logs_table.c.id,
)
Index(
    "idx_tenant_audit_logs_tenant_actor",
    tenant_audit_logs_table.c.tenant_id,
    tenant_audit_logs_table.c.actor_user_id,
    sa.text("occurred_at DESC"),
)

tenant_audit_review_records_table = Table(
    "tenant_audit_review_records",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("reviewer_user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("period_from", Text, nullable=False),
    Column("period_to", Text, nullable=False),
    Column("summary_note", Text, nullable=False),
    Column("reviewed_at", Text, nullable=False),
    CheckConstraint("period_from <= period_to"),
)
Index(
    "idx_tenant_audit_review_records_tenant",
    tenant_audit_review_records_table.c.tenant_id,
    sa.text("reviewed_at DESC"),
    tenant_audit_review_records_table.c.id,
)

delegated_support_sessions_table = Table(
    "delegated_support_sessions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("vendor_user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("requested_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("reason", Text, nullable=False),
    Column("allowed_operations", sa.JSON, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("status", Text, nullable=False),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=False),
    Column("requested_at", Text, nullable=False),
    Column("approved_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("approved_at", Text, nullable=True),
    Column("started_at", Text, nullable=True),
    Column("ended_at", Text, nullable=True),
    Column("ended_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("revoked_at", Text, nullable=True),
    Column("revoked_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint("status IN ('requested', 'approved', 'active', 'ended', 'revoked')"),
    CheckConstraint("valid_from < valid_to"),
    CheckConstraint(
        "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL)"
        " OR (status != 'approved')"
    ),
    CheckConstraint("(status != 'active' OR started_at IS NOT NULL)"),
)
Index(
    "idx_delegated_support_sessions_tenant",
    delegated_support_sessions_table.c.tenant_id,
    sa.text("requested_at DESC"),
    delegated_support_sessions_table.c.id,
)
Index(
    "idx_delegated_support_sessions_vendor",
    delegated_support_sessions_table.c.vendor_user_id,
    delegated_support_sessions_table.c.status,
)
Index(
    "uq_delegated_support_sessions_vendor_open",
    delegated_support_sessions_table.c.vendor_user_id,
    unique=True,
    sqlite_where=sa.text("status IN ('requested', 'approved', 'active')"),
    postgresql_where=sa.text("status IN ('requested', 'approved', 'active')"),
)

tenant_last_store_visits_table = Table(
    "tenant_last_store_visits",
    metadata,
    Column("tenant_id", Text, primary_key=True),
    Column("user_id", Text, primary_key=True),
    Column("store_id", Text, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_tenant_last_store_visit_user",
        ondelete="CASCADE",
    ),
)


tenant_store_view_options_table = Table(
    "tenant_store_view_options",
    metadata,
    Column("store_id", Text, ForeignKey("stores.id"), primary_key=True, nullable=False),
    Column("closed_store_view_enabled", Boolean, nullable=False, server_default=sa.false()),
    Column("updated_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("updated_at", Text, nullable=False),
)

tenant_statutory_posts_table = Table(
    "tenant_statutory_posts",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("post_type", Text, nullable=False),
    Column("scope_type", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=True),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("user_id", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("appointed_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("appointed_at", Text, nullable=False),
    Column("ended_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("ended_at", Text, nullable=True),
    sa.ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["auth_users.id", "auth_users.tenant_id"],
        name="fk_tenant_statutory_posts_user",
    ),
    CheckConstraint("scope_type IN ('corporation', 'store')"),
    CheckConstraint(
        "(scope_type = 'corporation' AND store_id IS NULL) OR "
        "(scope_type = 'store' AND store_id IS NOT NULL)"
    ),
    CheckConstraint("valid_to IS NULL OR valid_from <= valid_to"),
    Index("idx_tenant_statutory_posts_tenant", "tenant_id", "post_type", "ended_at"),
)
Index(
    "uq_tenant_statutory_posts_active_corp",
    tenant_statutory_posts_table.c.tenant_id,
    tenant_statutory_posts_table.c.post_type,
    unique=True,
    sqlite_where=sa.text("ended_at IS NULL AND store_id IS NULL"),
    postgresql_where=sa.text("ended_at IS NULL AND store_id IS NULL"),
)
Index(
    "uq_tenant_statutory_posts_active_store",
    tenant_statutory_posts_table.c.tenant_id,
    tenant_statutory_posts_table.c.post_type,
    tenant_statutory_posts_table.c.store_id,
    unique=True,
    sqlite_where=sa.text("ended_at IS NULL AND store_id IS NOT NULL"),
    postgresql_where=sa.text("ended_at IS NULL AND store_id IS NOT NULL"),
)

auth_refresh_sessions_table = Table(
    "auth_refresh_sessions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("family_id", Text, nullable=False),
    Column("user_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("scope_type", Text, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=True),
    Column("token_hash", Text, nullable=False),
    Column("issued_at", Text, nullable=False),
    Column("expires_at", Text, nullable=False),
    Column("rotated_at", Text, nullable=True),
    Column("revoked_at", Text, nullable=True),
    Column("replaced_by_session_id", Text, nullable=True),
    CheckConstraint("scope_type IN ('vendor', 'tenant')"),
    CheckConstraint(
        "(scope_type = 'vendor' AND tenant_id IS NULL) OR "
        "(scope_type = 'tenant' AND tenant_id IS NOT NULL)"
    ),
    Index("idx_auth_refresh_sessions_family_id", "family_id"),
    Index("idx_auth_refresh_sessions_user_id", "user_id"),
)

terminal_certificates_table = Table(
    "terminal_certificates",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("terminal_label", Text, nullable=False),
    Column("fingerprint", Text, nullable=False),
    Column("serial", Text, nullable=False),
    Column("issuer", Text, nullable=True),
    Column("subject", Text, nullable=True),
    Column("valid_from", Text, nullable=False),
    Column("valid_to", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("issued_at", Text, nullable=False),
    Column("issued_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("revoked_at", Text, nullable=True),
    Column("revoked_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("revocation_reason", Text, nullable=True),
    Column("replaced_by_certificate_id", Text, nullable=True),
    Column("notes", Text, nullable=True),
    CheckConstraint("status IN ('active', 'revoked')"),
    CheckConstraint("valid_from < valid_to"),
    CheckConstraint(
        "(status = 'active' AND revoked_at IS NULL) OR "
        "(status = 'revoked' AND revoked_at IS NOT NULL)"
    ),
    sa.ForeignKeyConstraint(
        ["replaced_by_certificate_id"],
        ["terminal_certificates.id"],
        name="fk_terminal_certificates_replaced_by",
    ),
    Index("idx_terminal_certificates_tenant_id", "tenant_id"),
)

Index(
    "uq_terminal_certificates_fingerprint",
    terminal_certificates_table.c.fingerprint,
    unique=True,
)

stores_table = Table(
    "stores",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("name", Text, nullable=False),
    Column("business_status", Text, nullable=False),
    Column("system_input_status", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint(
        "business_status IN ('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
    ),
    CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
    Index("idx_stores_corporation_id", "corporation_id"),
)
# SQLAlchemy の Index 型定義が TextClause を受け入れないため型チェックを抑制する。
Index("idx_stores_created_at", sa.text("created_at DESC"), _table=stores_table)

store_events_table = Table(
    "store_events",
    metadata,
    Column("sequence", Integer, primary_key=True),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("effective_date", Date, nullable=False),
    Column("name", Text, nullable=True),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=True),
    Column("business_status", Text, nullable=True),
    Column("system_input_status", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_at", Text, nullable=False),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint(
        "business_status IS NULL OR business_status IN "
        "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
    ),
    CheckConstraint(
        "system_input_status IS NULL OR system_input_status IN ('enabled', 'read_only')"
    ),
    CheckConstraint(
        "kind IN ('registration', 'name_change', 'status_change', "
        "'system_input_status_change', 'corporation_change')"
    ),
    CheckConstraint(
        "(kind = 'registration' AND name IS NOT NULL AND corporation_id IS NOT NULL "
        "AND business_status IS NOT NULL AND system_input_status IS NOT NULL) "
        "OR (kind = 'name_change' AND name IS NOT NULL) "
        "OR (kind = 'status_change' AND business_status IS NOT NULL) "
        "OR (kind = 'system_input_status_change' AND system_input_status IS NOT NULL) "
        "OR (kind = 'corporation_change' AND corporation_id IS NOT NULL)"
    ),
    Index("idx_store_events_store_seq", "store_id", "sequence"),
)

store_locations_table = Table(
    "store_locations",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("address", Text, nullable=False),
    Column("section", Text, nullable=True),
    Column("latitude", Float, nullable=True),
    Column("longitude", Float, nullable=True),
    Column("has_privacy_counter", Boolean, nullable=False),
    Column("is_smoke_free_premises", Boolean, nullable=False),
    Column("is_independent_from_medical_institution", Boolean, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("recorded_at", Text, nullable=False),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint(
        "(latitude IS NULL AND longitude IS NULL) OR "
        "(latitude IS NOT NULL AND longitude IS NOT NULL)"
    ),
    CheckConstraint("latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)"),
    CheckConstraint("longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)"),
    Index("idx_store_locations_store_id", "store_id"),
)

store_location_revisions_table = Table(
    "store_location_revisions",
    metadata,
    Column("location_id", Text, ForeignKey("store_locations.id"), primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("address", Text, nullable=False),
    Column("section", Text, nullable=True),
    Column("latitude", Float, nullable=True),
    Column("longitude", Float, nullable=True),
    Column("has_privacy_counter", Boolean, nullable=False),
    Column("is_smoke_free_premises", Boolean, nullable=False),
    Column("is_independent_from_medical_institution", Boolean, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint(
        "(latitude IS NULL AND longitude IS NULL) OR "
        "(latitude IS NOT NULL AND longitude IS NOT NULL)"
    ),
    CheckConstraint("latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)"),
    CheckConstraint("longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)"),
    Index("idx_store_location_revisions_loc_rec", "location_id", "recorded_at"),
)

corporation_store_brands_table = Table(
    "corporation_store_brands",
    metadata,
    Column("id", Text, primary_key=True),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("name", Text, nullable=False),
    sa.UniqueConstraint("corporation_id", "name", name="uq_corporation_store_brand_name"),
)

store_brand_assignments_table = Table(
    "store_brand_assignments",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("brand_name", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("recorded_at", Text, nullable=False),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index("idx_store_brand_assignments_store_id", "store_id"),
)

store_brand_catalog_links_table = Table(
    "store_brand_catalog_links",
    metadata,
    Column("assignment_id", Text, ForeignKey("store_brand_assignments.id"), primary_key=True),
    Column("catalog_brand_id", Text, ForeignKey("corporation_store_brands.id"), nullable=False),
)

store_brand_assignment_revisions_table = Table(
    "store_brand_assignment_revisions",
    metadata,
    Column(
        "assignment_id",
        Text,
        ForeignKey("store_brand_assignments.id"),
        primary_key=True,
        nullable=False,
    ),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("brand_name", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index("idx_store_brand_revisions_assign_rec", "assignment_id", "recorded_at"),
)

store_operation_revisions_table = Table(
    "store_operation_revisions",
    metadata,
    Column("store_id", Text, ForeignKey("stores.id"), primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("kind", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("payload", sa.JSON, nullable=False),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("kind IN ('contact', 'schedule', 'postings')"),
    Index(
        "idx_store_operation_revisions_effective", "store_id", "kind", "valid_from", "recorded_at"
    ),
)


facility_license_revisions_table = Table(
    "facility_license_revisions",
    metadata,
    Column("license_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("holder", Text, nullable=False),
    Column("issuer", Text, nullable=False),
    Column("number", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("expires_on", Date, nullable=True),
    Column("confirmed", Boolean, nullable=False),
    Column("predecessor_id", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("kind IN ('pharmacy_opening', 'narcotics_retail', 'store_sales', 'other')"),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint("expires_on IS NULL OR valid_from <= expires_on"),
    CheckConstraint("kind <> 'narcotics_retail' OR expires_on IS NOT NULL"),
    Index("idx_facility_license_revisions_store", "store_id", "license_id", "recorded_at"),
)


group_assessments_table = Table(
    "group_assessments",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("regime_version", Text, nullable=False),
    Column("basis_date", Date, nullable=False),
    Column("status", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("confirmed_at", Text, nullable=True),
    Column("confirmed_by", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    CheckConstraint("status IN ('draft', 'confirmed')"),
    CheckConstraint(
        "(status = 'confirmed' AND confirmed_at IS NOT NULL) OR (status != 'confirmed')"
    ),
    Index("idx_group_assessments_basis", "regime_version", "basis_date"),
)

group_assessment_targets_table = Table(
    "group_assessment_targets",
    metadata,
    Column("assessment_id", Text, ForeignKey("group_assessments.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    sa.PrimaryKeyConstraint("assessment_id", "corporation_id"),
    Index("idx_group_assessment_targets_corp", "corporation_id", "assessment_id"),
)

group_assessment_members_table = Table(
    "group_assessment_members",
    metadata,
    Column("assessment_id", Text, ForeignKey("group_assessments.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    sa.PrimaryKeyConstraint("assessment_id", "corporation_id"),
    Index("idx_group_assessment_members_corp", "corporation_id", "assessment_id"),
)

group_assessment_evidences_table = Table(
    "group_assessment_evidences",
    metadata,
    Column("assessment_id", Text, ForeignKey("group_assessments.id"), nullable=False),
    Column("relation_id", Text, nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("source_corporation_id", Text, nullable=False),
    Column("target_corporation_id", Text, nullable=False),
    Column("relation_type", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    sa.PrimaryKeyConstraint("assessment_id", "relation_id", "recorded_at"),
    CheckConstraint("source_corporation_id <> target_corporation_id"),
    CheckConstraint("relation_type IN ('parent_child', 'affiliate', 'fc_vc')"),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)


data_successions_table = Table(
    "data_successions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("kind", Text, nullable=False),
    Column("source_corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("target_corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("migration_date", Date, nullable=False),
    Column("store_id_continuity", Text, nullable=False),
    Column("consent_policy", Text, nullable=False),
    Column("record_types", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("approved_by", Text, nullable=True),
    Column("approved_at", Text, nullable=True),
    Column("executed_at", Text, nullable=True),
    Column("idempotency_key", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint("source_corporation_id <> target_corporation_id"),
    CheckConstraint("kind IN ('business_transfer', 'absorption_merger', 'incorporation')"),
    CheckConstraint("store_id_continuity IN ('continue_existing', 'issue_new')"),
    CheckConstraint("consent_policy IN ('patient_consent', 'joint_use')"),
    CheckConstraint("status IN ('draft', 'approved', 'executed')"),
    CheckConstraint(
        "(status = 'draft' AND approved_by IS NULL AND approved_at IS NULL "
        "AND executed_at IS NULL) OR "
        "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
        "AND executed_at IS NULL) OR "
        "(status = 'executed' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
        "AND executed_at IS NOT NULL AND idempotency_key IS NOT NULL)"
    ),
    Index("idx_data_successions_source", "source_corporation_id", "id"),
    Index("idx_data_successions_target", "target_corporation_id", "id"),
    Index("idx_data_successions_status", "status", "id"),
)

succession_store_scopes_table = Table(
    "succession_store_scopes",
    metadata,
    Column("succession_id", Text, ForeignKey("data_successions.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    sa.PrimaryKeyConstraint("succession_id", "store_id"),
    Index("idx_succession_scopes_store", "store_id", "succession_id"),
)

succession_idempotency_table = Table(
    "succession_idempotency",
    metadata,
    Column("idempotency_key", Text, primary_key=True, nullable=False),
    Column("succession_id", Text, ForeignKey("data_successions.id"), nullable=False),
    Column("created_at", Text, nullable=False),
)

succession_store_copies_table = Table(
    "succession_store_copies",
    metadata,
    Column("succession_id", Text, ForeignKey("data_successions.id"), nullable=False),
    Column("source_store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("target_store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    sa.PrimaryKeyConstraint("succession_id", "source_store_id"),
    Index("idx_succession_copies_target", "succession_id", "target_store_id", unique=True),
)

data_succession_revisions_table = Table(
    "data_succession_revisions",
    metadata,
    Column("succession_id", Text, ForeignKey("data_successions.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("approved_by", Text, nullable=True),
    Column("approved_at", Text, nullable=True),
    Column("executed_at", Text, nullable=True),
    Column("idempotency_key", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    sa.PrimaryKeyConstraint("succession_id", "recorded_at"),
    CheckConstraint("status IN ('draft', 'approved', 'executed')"),
    Index("idx_data_succession_revisions_lookup", "succession_id", "recorded_at"),
)


retention_export_jobs_table = Table(
    "retention_export_jobs",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("retention_until", Date, nullable=False),
    Column("custodian_name", Text, nullable=False),
    Column("record_types", Text, nullable=False),
    Column("manifest_builders", sa.JSON, nullable=False),
    Column("record_counts", sa.JSON, nullable=False),
    Column("status", Text, nullable=False),
    Column("storage_contract_confirmed", Boolean, nullable=False, server_default=sa.false()),
    Column("approved_by", Text, nullable=True),
    Column("approved_at", Text, nullable=True),
    Column("exported_at", Text, nullable=True),
    Column("idempotency_key", Text, nullable=True),
    Column("handed_over_at", Text, nullable=True),
    Column("received_by", Text, nullable=True),
    Column("received_at", Text, nullable=True),
    Column("restore_verified_by", Text, nullable=True),
    Column("restore_verified_at", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    CheckConstraint(
        "status IN ('preparing', 'approved', 'exported', 'handed_over', 'received', 'restored')"
    ),
    CheckConstraint(
        "(status = 'preparing' AND approved_by IS NULL AND approved_at IS NULL "
        "AND exported_at IS NULL) OR "
        "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
        "AND exported_at IS NULL) OR "
        "(status IN ('exported', 'handed_over', 'received', 'restored') "
        "AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
        "AND exported_at IS NOT NULL AND idempotency_key IS NOT NULL)"
    ),
    Index("idx_retention_exports_corporation", "corporation_id", "id"),
    Index("idx_retention_exports_status", "status", "id"),
)

retention_export_scopes_table = Table(
    "retention_export_scopes",
    metadata,
    Column("export_id", Text, ForeignKey("retention_export_jobs.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    sa.PrimaryKeyConstraint("export_id", "store_id"),
    Index("idx_retention_export_scopes_store", "store_id", "export_id"),
)

retention_export_idempotency_table = Table(
    "retention_export_idempotency",
    metadata,
    Column("idempotency_key", Text, primary_key=True, nullable=False),
    Column("export_id", Text, ForeignKey("retention_export_jobs.id"), nullable=False),
    Column("created_at", Text, nullable=False),
)

retention_export_receipts_table = Table(
    "retention_export_receipts",
    metadata,
    Column("export_id", Text, ForeignKey("retention_export_jobs.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("event", Text, nullable=False),
    Column("actor_user_id", Text, nullable=True),
    Column("note", Text, nullable=True),
    sa.PrimaryKeyConstraint("export_id", "recorded_at"),
    CheckConstraint("event IN ('handed_over', 'received', 'restored')"),
    Index("idx_retention_export_receipts_lookup", "export_id", "recorded_at"),
)

retention_export_revisions_table = Table(
    "retention_export_revisions",
    metadata,
    Column("export_id", Text, ForeignKey("retention_export_jobs.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("approved_by", Text, nullable=True),
    Column("approved_at", Text, nullable=True),
    Column("exported_at", Text, nullable=True),
    Column("idempotency_key", Text, nullable=True),
    Column("handed_over_at", Text, nullable=True),
    Column("received_by", Text, nullable=True),
    Column("received_at", Text, nullable=True),
    Column("restore_verified_by", Text, nullable=True),
    Column("restore_verified_at", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    sa.PrimaryKeyConstraint("export_id", "recorded_at"),
    CheckConstraint(
        "status IN ('preparing', 'approved', 'exported', 'handed_over', 'received', 'restored')"
    ),
    Index("idx_retention_export_revisions_lookup", "export_id", "recorded_at"),
)


facility_standard_requirement_versions_table = Table(
    "facility_standard_requirement_versions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("regime_version", Text, nullable=False),
    Column("standard_code", Text, nullable=False),
    Column("applicable_from", Date, nullable=False),
    Column("applicable_to", Date, nullable=True),
    CheckConstraint("applicable_to IS NULL OR applicable_from <= applicable_to"),
)


facility_standard_external_summaries_table = Table(
    "facility_standard_external_summaries",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("target_period_start", Date, nullable=False),
    Column("target_period_end", Date, nullable=False),
    Column("source_note", Text, nullable=False),
    Column("confirmed_at", Text, nullable=False),
    Column("summary_values", sa.JSON, nullable=False),
    CheckConstraint("target_period_start <= target_period_end"),
    Index("idx_facility_external_summaries_store", "store_id", "id"),
)


facility_compliance_assessments_table = Table(
    "facility_compliance_assessments",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column(
        "requirement_version_id",
        Text,
        ForeignKey("facility_standard_requirement_versions.id"),
        nullable=False,
    ),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("result", Text, nullable=False),
    Column("assessed_at", Text, nullable=False),
    Column("assessed_by", Text, nullable=False),
    Column("reasons", sa.JSON, nullable=False),
    Column("evidence", sa.JSON, nullable=False),
    Column("external_summary_id", Text, nullable=True),
    Column("group_assessment_id", Text, ForeignKey("group_assessments.id"), nullable=True),
    Column("verified_evidence_ids", sa.JSON, nullable=False),
    CheckConstraint("result IN ('satisfied', 'insufficient', 'indeterminate')"),
    Index("idx_facility_compliance_assessments", "store_id", "requirement_version_id", "id"),
)


facility_standard_notification_revisions_table = Table(
    "facility_standard_notification_revisions",
    metadata,
    Column("notification_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("kind", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column(
        "requirement_version_id",
        Text,
        ForeignKey("facility_standard_requirement_versions.id"),
        nullable=False,
    ),
    Column("assessment_id", Text, nullable=True),
    Column("evidence", sa.JSON, nullable=False),
    Column("applicable_from", Date, nullable=True),
    Column("applicable_to", Date, nullable=True),
    Column("submitted_at", Text, nullable=True),
    Column("confirmed_at", Text, nullable=True),
    Column("withdrawn_at", Text, nullable=True),
    Column("history", sa.JSON, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint("kind IN ('new', 'change', 'withdrawal')"),
    CheckConstraint("status IN ('preparing', 'submitted', 'confirmed', 'correcting', 'withdrawn')"),
    CheckConstraint("applicable_to IS NULL OR applicable_from IS NOT NULL"),
    CheckConstraint("applicable_to IS NULL OR applicable_from <= applicable_to"),
    Index("idx_facility_standard_notifications", "store_id", "notification_id", "recorded_at"),
)


periodic_regulatory_report_revisions_table = Table(
    "periodic_regulatory_report_revisions",
    metadata,
    Column("report_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("kind", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("target_period_start", Date, nullable=False),
    Column("target_period_end", Date, nullable=False),
    Column("submission_deadline", Date, nullable=False),
    Column("recipient", Text, nullable=False),
    Column("submission_copy", sa.JSON, nullable=False),
    Column("submitted_at", Text, nullable=True),
    Column("accepted_at", Text, nullable=True),
    Column("returned_at", Text, nullable=True),
    Column("return_reason", Text, nullable=True),
    Column("history", sa.JSON, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint("kind IN ('g_mis', 'narcotics_annual', 'july_periodic')"),
    CheckConstraint("status IN ('preparing', 'submitted', 'accepted', 'returned')"),
    CheckConstraint("target_period_start <= target_period_end"),
    CheckConstraint("submission_deadline >= target_period_start"),
    Index("idx_periodic_regulatory_reports", "store_id", "report_id", "recorded_at"),
)


pharmacist_regulatory_notice_revisions_table = Table(
    "pharmacist_regulatory_notice_revisions",
    metadata,
    Column("notice_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("staff_id", Text, ForeignKey("staff.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("movement_kind", Text, nullable=False),
    Column("recipient_kind", Text, nullable=False),
    Column("recipient", Text, nullable=False),
    Column("effective_date", Date, nullable=False),
    Column("submission_deadline", Date, nullable=False),
    Column("status", Text, nullable=False),
    Column("submission_copy", sa.JSON, nullable=False),
    Column("submitted_at", Text, nullable=True),
    Column("accepted_at", Text, nullable=True),
    Column("returned_at", Text, nullable=True),
    Column("return_reason", Text, nullable=True),
    Column("history", sa.JSON, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint(
        "movement_kind IN ('hire', 'resignation', 'transfer', 'managing_pharmacist_change')"
    ),
    CheckConstraint(
        "recipient_kind IN ('regional_bureau', 'health_center', 'public_assistance', "
        "'independence_support', 'other')"
    ),
    CheckConstraint("status IN ('preparing', 'submitted', 'accepted', 'returned')"),
    CheckConstraint("submission_deadline >= effective_date"),
    Index(
        "idx_pharmacist_regulatory_notices",
        "store_id",
        "staff_id",
        "notice_id",
        "recorded_at",
    ),
)


public_program_designation_revisions_table = Table(
    "public_program_designation_revisions",
    metadata,
    Column("designation_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("number", Text, nullable=False),
    Column("authority", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("confirmed", Boolean, nullable=False),
    Column("predecessor_id", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint(
        "kind IN ('public_assistance', 'independence_support_mental', "
        "'independence_support_rehabilitation', 'independence_support_development', "
        "'intractable_disease', 'tuberculosis', 'workers_compensation', "
        "'long_term_care', 'other')"
    ),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index(
        "idx_public_program_designation_store_revision",
        "store_id",
        "designation_id",
        "recorded_at",
    ),
)


pharmacy_recognition_revisions_table = Table(
    "pharmacy_recognition_revisions",
    metadata,
    Column("recognition_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("authority", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("status", Text, nullable=False),
    Column("predecessor_id", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint(
        "kind IN ('regional_partnership', 'specialized_medical_partnership', "
        "'health_promotion_support', 'other')"
    ),
    CheckConstraint("status IN ('application_pending', 'confirmed', 'revoked')"),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    Index(
        "idx_pharmacy_recognition_store_revision",
        "store_id",
        "recognition_id",
        "recorded_at",
    ),
)


reimbursement_master_rollouts_table = Table(
    "reimbursement_master_rollouts",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("kind", Text, nullable=False),
    Column("version", Text, nullable=False),
    Column("region", Text, nullable=False),
    Column("effective_date", Date, nullable=False),
    Column("source_reference", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    Column("recorded_at", Text, nullable=False),
    CheckConstraint(
        "kind IN ('drug_price', 'dispensing_fee', 'local_public', 'other')",
        name="ck_reimbursement_master_rollout_kind",
    ),
    sa.UniqueConstraint(
        "kind",
        "region",
        "version",
        name="uq_reimbursement_master_rollout_kind_region_version",
    ),
    Index(
        "idx_reimbursement_master_rollout_kind_region",
        "kind",
        "region",
        "effective_date",
    ),
)


store_master_application_revisions_table = Table(
    "store_master_application_revisions",
    metadata,
    Column("application_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column(
        "rollout_id",
        Text,
        ForeignKey("reimbursement_master_rollouts.id"),
        nullable=False,
    ),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("status", Text, nullable=False),
    Column("failure_reason", Text, nullable=True),
    Column("applied_at", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=True),
    CheckConstraint(
        "status IN ('pending', 'applied', 'failed')",
        name="ck_store_master_application_status",
    ),
    CheckConstraint(
        "(status = 'failed' AND failure_reason IS NOT NULL AND applied_at IS NULL) "
        "OR (status = 'applied' AND failure_reason IS NULL AND applied_at IS NOT NULL) "
        "OR (status = 'pending' AND failure_reason IS NULL AND applied_at IS NULL)",
        name="ck_store_master_application_status_fields",
    ),
    Index(
        "idx_store_master_application_rollout_revision",
        "rollout_id",
        "application_id",
        "recorded_at",
    ),
    Index(
        "idx_store_master_application_store_revision",
        "store_id",
        "application_id",
        "recorded_at",
    ),
)


medical_safety_inspections_table = Table(
    "medical_safety_inspections",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("target_period_start", Date, nullable=False),
    Column("target_period_end", Date, nullable=False),
    Column("inspected_at", Text, nullable=False),
    Column("inspected_by", Text, nullable=False),
    Column("guideline_ref", Text, nullable=False),
    Column("procedure_refs", sa.JSON, nullable=False),
    Column("findings", sa.JSON, nullable=False),
    Column("items", sa.JSON, nullable=False),
    CheckConstraint("target_period_start <= target_period_end"),
    Index("idx_medical_safety_inspections_store", "store_id", "id"),
)


insurance_designation_revisions_table = Table(
    "insurance_designation_revisions",
    metadata,
    Column("designation_id", Text, primary_key=True, nullable=False),
    Column("recorded_at", Text, primary_key=True, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("corporation_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("prefecture", Text, nullable=False),
    Column("fee_schedule", Text, nullable=False),
    Column("institution", Text, nullable=False),
    Column("designated_on", Date, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date, nullable=True),
    Column("predecessor_id", Text, nullable=True),
    Column("certificate_at", Text, nullable=True),
    Column("activated_at", Text, nullable=True),
    Column("evidence", Text, nullable=True),
    Column("recorded_by", Text, nullable=True),
    CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    CheckConstraint("activated_at IS NULL OR certificate_at IS NOT NULL"),
    Index("idx_insurance_designation_store_revision", "store_id", "designation_id", "recorded_at"),
)


care_patient_profiles_table = Table(
    "care_patient_profiles",
    metadata,
    Column("tenant_id", Text, ForeignKey("corporations.id"), primary_key=True),
    Column("patient_id", Text, primary_key=True),
    Column("allergies", sa.JSON, nullable=False),
    Column("adverse_reactions", sa.JSON, nullable=False),
    Column("full_name", Text, nullable=False, server_default=""),
    Column("full_name_kana", Text, nullable=False, server_default=""),
    Column("birth_date", Text, nullable=True),
    Column("sex", Text, nullable=False, server_default="unknown"),
    Column("has_ongoing_precaution", Boolean, nullable=False, server_default=sa.false()),
    Column("primary_pharmacist_consent_store_id", Text, nullable=True),
    Column("primary_pharmacist_consent_from", Text, nullable=True),
    Column("primary_pharmacist_consent_to", Text, nullable=True),
    Column("specific_management_target", Boolean, nullable=False, server_default=sa.false()),
    Column("specific_management_valid_from", Text, nullable=True),
    Column("specific_management_valid_to", Text, nullable=True),
    Column("concomitant_medications", sa.JSON, nullable=False, server_default=sa.text("'[]'")),
    Column("updated_at", Text, nullable=True),
    Column("public_ref", Text, nullable=True),
    Column("height_cm", Text, nullable=True),
    Column("weight_kg", Text, nullable=True),
    Column("address", Text, nullable=False, server_default=""),
    Column("phone", Text, nullable=False, server_default=""),
    Column("version", Integer, nullable=False, server_default="1"),
    CheckConstraint("sex IN ('male', 'female', 'unknown')", name="ck_care_patient_profiles_sex"),
    CheckConstraint("version >= 1", name="ck_care_patient_profiles_version"),
)

Index(
    "uq_care_patient_profiles_public_ref",
    care_patient_profiles_table.c.public_ref,
    unique=True,
)

care_settings_revisions_table = Table(
    "care_settings_revisions",
    metadata,
    Column("sequence", Integer, primary_key=True),
    Column("version", Text, nullable=False, unique=True),
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id")),
    Column("checklists", sa.JSON, nullable=False),
    Column("nsips_change_policy", Text),
    Column("store_masters", sa.JSON),
    Column("footer_display", sa.JSON),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    CheckConstraint("nsips_change_policy IN ('reopen', 'keep_completed')"),
    Index("idx_care_settings_scope", "tenant_id", "store_id", "sequence"),
)

care_custom_event_types_table = Table(
    "care_custom_event_types",
    metadata,
    Column("tenant_id", Text, ForeignKey("corporations.id"), primary_key=True),
    Column("id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("active", Boolean, nullable=False),
    sa.UniqueConstraint("tenant_id", "name"),
)

care_personal_settings_table = Table(
    "care_personal_settings",
    metadata,
    Column("tenant_id", Text, ForeignKey("corporations.id"), primary_key=True),
    Column("user_id", Text, ForeignKey("auth_users.id"), primary_key=True),
    Column("history_order", Text, nullable=False),
    Column("footer_display", sa.JSON),
    CheckConstraint("history_order IN ('newest_first', 'oldest_first')"),
)

care_events_table = Table(
    "care_events",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("event_type_id", Text, nullable=False),
    Column("event_type_name", Text, nullable=False),
    Column("occurred_at", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("created_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("corporation_settings_version", Text, ForeignKey("care_settings_revisions.version")),
    Column("store_settings_version", Text, ForeignKey("care_settings_revisions.version")),
    Column("checklist", sa.JSON, nullable=False),
    Column("nsips_change_policy", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("draft_entries", sa.JSON(none_as_null=True)),
    Column("author_id", Text, ForeignKey("auth_users.id")),
    Column("draft_on_behalf_of_user_id", Text),
    Column("confirmed_by", Text, ForeignKey("auth_users.id")),
    Column("confirmed_at", Text),
    Column("nsips_receipt_version", Integer, nullable=True),
    Column("source_receipt_id", Text),
    Column("scheduled_at", Text, nullable=True),
    Column("is_scheduled_only", Boolean, nullable=False, server_default=sa.false()),
    Column("dispensed_medications", sa.JSON, nullable=False, server_default=sa.text("'[]'")),
    Column("clinical_profile_snapshot", sa.JSON(none_as_null=True), nullable=True),
    Column("public_ref", Text, nullable=True),
    Column("source_content_hash", Text, nullable=True),
    Column("reference_at_utc", Text, nullable=False, server_default=""),
    Column("created_at_utc", Text, nullable=False, server_default=""),
    Column(
        "reopen_pending",
        Boolean,
        nullable=False,
        server_default=sa.false(),
    ),
    Column(
        "nsips_change_visible",
        Boolean,
        nullable=False,
        server_default=sa.false(),
    ),
    sa.ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
    ),
    CheckConstraint("nsips_change_policy IN ('reopen', 'keep_completed')"),
    CheckConstraint("version >= 1"),
    CheckConstraint("nsips_receipt_version IS NULL OR nsips_receipt_version >= 1"),
    CheckConstraint("(draft_entries IS NULL) = (author_id IS NULL)"),
    CheckConstraint("(confirmed_at IS NULL) = (confirmed_by IS NULL)"),
    CheckConstraint("confirmed_at IS NULL OR draft_entries IS NOT NULL"),
    Index("idx_care_events_patient", "tenant_id", "patient_id", "store_id"),
    Index(
        "idx_care_events_store_reference_utc",
        "tenant_id",
        "store_id",
        "reference_at_utc",
        "created_at_utc",
        "id",
    ),
    Index(
        "uq_care_events_source_receipt", "tenant_id", "store_id", "source_receipt_id", unique=True
    ),
    Index("uq_care_events_public_ref", "public_ref", unique=True),
)

care_patient_external_ids_table = Table(
    "care_patient_external_ids",
    metadata,
    Column("tenant_id", Text, ForeignKey("corporations.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("ref_a", Text, nullable=False),
    Column("ref_b", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
    ),
    UniqueConstraint(
        "tenant_id",
        "store_id",
        "kind",
        "ref_a",
        "ref_b",
        name="uq_care_patient_external_ids",
    ),
    CheckConstraint("kind IN ('insurance', 'rececon')", name="ck_care_patient_external_ids_kind"),
)

Index(
    "uq_care_patient_external_ids_insurance",
    care_patient_external_ids_table.c.tenant_id,
    care_patient_external_ids_table.c.kind,
    care_patient_external_ids_table.c.ref_a,
    care_patient_external_ids_table.c.ref_b,
    unique=True,
    sqlite_where=sa.text("kind = 'insurance'"),
    postgresql_where=sa.text("kind = 'insurance'"),
)

medication_revision_records_table = Table(
    "medication_revision_records",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("event_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("author_id", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("before_entries", sa.JSON, nullable=False),
    Column("entries", sa.JSON, nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("base_event_version", Integer, nullable=False),
    Column("confirmed_by", Text, ForeignKey("auth_users.id")),
    Column("confirmed_at", Text),
    CheckConstraint("kind IN ('addendum', 'correction')"),
    CheckConstraint("base_event_version >= 1"),
    CheckConstraint("(confirmed_at IS NULL) = (confirmed_by IS NULL)"),
    Index("idx_medication_revision_event", "tenant_id", "event_id", "recorded_at"),
)

nsips_difference_confirmations_table = Table(
    "nsips_difference_confirmations",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("event_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("receipt_version", Integer, nullable=False),
    Column("confirmed_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("confirmed_at", Text, nullable=False),
    Column("base_event_version", Integer, nullable=False),
    CheckConstraint("receipt_version >= 1"),
    CheckConstraint("base_event_version >= 1"),
    Index("idx_nsips_confirmation_event", "tenant_id", "event_id", "receipt_version"),
)

nsips_import_files_table = Table(
    "nsips_import_files",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("file_name", Text, nullable=False),
    Column("file_id", Text, nullable=False),
    Column("operation", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("is_bulk", sa.Boolean, nullable=False, server_default=sa.false()),
    Column("received_at", Text, nullable=False),
    Column("received_at_utc", Text, nullable=False),
    Column("raw_payload", Text, nullable=False),
    Column("target_event_id", Text, ForeignKey("care_events.id")),
    Column("target_event_ids", sa.JSON, nullable=False, server_default=sa.text("'[]'")),
    Column("processed_at", Text),
    Column("failure_reason", Text),
    Column("failure_code", Text),
    Column("failure_details", sa.JSON),
    Column("result_receipts", sa.JSON),
    Column("retention_until", Text),
    Column("payload_format", Text),
    Column("patient_id", Text),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    UniqueConstraint(
        "tenant_id",
        "store_id",
        "file_id",
        "operation",
        "is_bulk",
        name="uq_nsips_import_files_idempotency",
    ),
    CheckConstraint(
        "payload_format IS NULL OR payload_format IN ('json', 'csv')",
        name="ck_nsips_import_files_payload_format",
    ),
    CheckConstraint(
        "operation IN ('create', 'update', 'delete')",
        name="ck_nsips_import_files_operation",
    ),
    CheckConstraint(
        "status IN ('pending', 'applied', 'failed')",
        name="ck_nsips_import_files_status",
    ),
    Index("idx_nsips_import_files_file", "tenant_id", "store_id", "file_id", "received_at_utc"),
)

care_event_links_table = Table(
    "care_event_links",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("source_event_id", Text, nullable=False),
    Column("target_event_id", Text, nullable=False),
    Column("relation_type", Text, nullable=False),
    Column("registered_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("registered_at", Text, nullable=False),
    CheckConstraint("source_event_id <> target_event_id"),
    CheckConstraint("relation_type IN ('related', 'follow_up_source')"),
    Index("idx_care_event_links_source", "tenant_id", "source_event_id"),
    Index("idx_care_event_links_target", "tenant_id", "target_event_id"),
)

follow_up_handover_records_table = Table(
    "follow_up_handover_records",
    metadata,
    Column("record_id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("source_event_id", Text, nullable=False),
    Column("source_store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("receiving_store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("receiving_event_id", Text, nullable=False),
    Column("implemented_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("implemented_at", Text, nullable=False),
    CheckConstraint("source_store_id <> receiving_store_id"),
    Index("idx_follow_up_handover_source", "tenant_id", "source_event_id"),
    Index("idx_follow_up_handover_receiving", "tenant_id", "receiving_event_id"),
)

care_lab_results_table = Table(
    "care_lab_results",
    metadata,
    Column("id", Text, primary_key=True),
    Column("series_id", Text, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("supersedes_id", Text, nullable=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("item_name", Text, nullable=False),
    Column("item_name_normalized", Text, nullable=False),
    Column("lab_item_name", Text, nullable=True),
    Column("measured_value", Text, nullable=False),
    Column("unit", Text, nullable=False),
    Column("measured_on", Date, nullable=False),
    Column("source", Text, nullable=False),
    Column("correction_reason", Text, nullable=True),
    Column("origin_created_at", Text, nullable=False),
    Column("origin_created_at_utc", Text, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("recorded_at_utc", Text, nullable=False),
    ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        name="fk_care_lab_results_patient",
    ),
    UniqueConstraint(
        "tenant_id",
        "series_id",
        "revision",
        name="uq_care_lab_results_series_revision",
    ),
    CheckConstraint("revision >= 1", name="ck_care_lab_results_revision"),
    CheckConstraint(
        "(revision = 1 AND supersedes_id IS NULL AND correction_reason IS NULL) "
        "OR (revision > 1 AND supersedes_id IS NOT NULL AND correction_reason IS NOT NULL)",
        name="ck_care_lab_results_revision_fields",
    ),
    Index(
        "idx_care_lab_results_patient_store",
        "tenant_id",
        "patient_id",
        "store_id",
        "measured_on",
    ),
    Index(
        "idx_care_lab_results_series",
        "tenant_id",
        "patient_id",
        "series_id",
        "revision",
    ),
)

care_prescription_audits_table = Table(
    "care_prescription_audits",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("event_id", Text, ForeignKey("care_events.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("audited_at", Text, nullable=False),
    Column("audited_at_utc", Text, nullable=False),
    Column("interaction_status", Text, nullable=False),
    Column("duplication_status", Text, nullable=False),
    Column("contraindication_status", Text, nullable=False),
    Column("confirmation_summary", Text, nullable=False),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("recorded_at_utc", Text, nullable=False),
    ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        name="fk_care_prescription_audits_patient",
    ),
    UniqueConstraint(
        "tenant_id",
        "event_id",
        name="uq_care_prescription_audits_event",
    ),
    CheckConstraint(
        "interaction_status IN ('no_issue', 'needs_caution', 'concern')",
        name="ck_care_prescription_audits_interaction_status",
    ),
    CheckConstraint(
        "duplication_status IN ('no_issue', 'needs_caution', 'concern')",
        name="ck_care_prescription_audits_duplication_status",
    ),
    CheckConstraint(
        "contraindication_status IN ('no_issue', 'needs_caution', 'concern')",
        name="ck_care_prescription_audits_contraindication_status",
    ),
    Index(
        "idx_care_prescription_audits_patient_store",
        "tenant_id",
        "patient_id",
        "store_id",
        "audited_at_utc",
    ),
    Index(
        "idx_care_prescription_audits_event",
        "tenant_id",
        "event_id",
    ),
)

care_prescription_inquiries_table = Table(
    "care_prescription_inquiries",
    metadata,
    Column("id", Text, primary_key=True),
    Column("audit_id", Text, ForeignKey("care_prescription_audits.id"), nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("inquired_at", Text, nullable=False),
    Column("inquired_at_utc", Text, nullable=False),
    Column("inquiry_content", Text, nullable=False),
    Column("response_content", Text, nullable=True),
    Column("prescription_changed", Boolean, nullable=False, server_default=sa.false()),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("recorded_at_utc", Text, nullable=False),
    ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        name="fk_care_prescription_inquiries_patient",
    ),
    Index(
        "idx_care_prescription_inquiries_audit",
        "tenant_id",
        "audit_id",
        "inquired_at_utc",
    ),
)

care_remaining_medications_table = Table(
    "care_remaining_medications",
    metadata,
    Column("id", Text, primary_key=True),
    Column("tenant_id", Text, nullable=False),
    Column("patient_id", Text, nullable=False),
    Column("event_id", Text, ForeignKey("care_events.id"), nullable=False),
    Column("store_id", Text, ForeignKey("stores.id"), nullable=False),
    Column("confirmed", Boolean, nullable=False),
    Column("has_remaining", Boolean, nullable=True),
    Column("remaining_quantity", Text, nullable=True),
    Column("reason", Text, nullable=True),
    Column("next_confirmation_plan", Text, nullable=True),
    Column("recorded_by", Text, ForeignKey("auth_users.id"), nullable=False),
    Column("recorded_at", Text, nullable=False),
    Column("recorded_at_utc", Text, nullable=False),
    ForeignKeyConstraint(
        ("tenant_id", "patient_id"),
        ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        name="fk_care_remaining_medications_patient",
    ),
    UniqueConstraint(
        "tenant_id",
        "event_id",
        name="uq_care_remaining_medications_event",
    ),
    Index(
        "idx_care_remaining_medications_patient_store",
        "tenant_id",
        "patient_id",
        "store_id",
        "recorded_at_utc",
    ),
    Index(
        "idx_care_remaining_medications_event",
        "tenant_id",
        "event_id",
    ),
)


def database_url(database_target: str) -> str:
    """接続先（SQLite パスまたは PostgreSQL URL）から SQLAlchemy 接続 URL を組み立てる。"""
    target = database_target.strip()
    if target.startswith("postgresql://"):
        return "postgresql+psycopg://" + target.removeprefix("postgresql://")
    if target.startswith("postgres://"):
        return "postgresql+psycopg://" + target.removeprefix("postgres://")
    if target.startswith(("postgresql+", "sqlite:")):
        return target
    if target == ":memory:":
        return "sqlite:///:memory:"
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


def _unicode_contains(haystack: str | None, needle: str | None) -> bool:
    if haystack is None or needle is None:
        return False
    return needle.casefold() in haystack.casefold()


def _enable_wal(connection: sqlite3.Connection) -> None:
    for attempt in range(_WAL_RETRY_COUNT):
        try:
            connection.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:
            if attempt == _WAL_RETRY_COUNT - 1:
                raise
            sleep(_WAL_RETRY_INTERVAL_SECONDS)
        else:
            return


def _attach_append_only_guard(engine: Engine) -> Engine:
    """追記専用テーブルに対する UPDATE / DELETE を実行直前に拒否する。"""

    @event.listens_for(engine, "before_cursor_execute")
    def _guard_append_only_tables(
        connection: Connection,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        if connection.get_execution_options().get("allow_append_only_mutation"):
            return
        sanitized = _strip_sql_literals_and_comments(statement)
        for match in _APPEND_ONLY_MUTATION_RE.finditer(sanitized):
            table_name = match.group(1).lower()
            if table_name in APPEND_ONLY_TABLES:
                raise RuntimeError(
                    f"追記専用テーブル '{table_name}' に対する UPDATE / DELETE は禁止されています。"
                )

    return engine


def create_app_engine(database_target: str) -> Engine:
    """アプリケーション用の SQLAlchemy Engine を生成する（SQLite / PostgreSQL 両対応）。"""
    url = database_url(database_target)
    if not url.startswith("sqlite:"):
        engine = create_engine(url, poolclass=QueuePool, pool_pre_ping=True, hide_parameters=True)
        return _attach_append_only_guard(engine)

    is_memory = url == "sqlite:///:memory:"
    # メモリ DB は 1 接続に属するため、同じ接続を一度に 1 操作だけに貸し出す。
    pool_options = {"pool_size": 1, "max_overflow": 0} if is_memory else {}
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False},
        poolclass=QueuePool,
        hide_parameters=True,
        **pool_options,
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: object, _connection_record: object) -> None:
        if not isinstance(dbapi_connection, sqlite3.Connection):
            return
        # Python sqlite3 の暗黙的な DDL コミットを防ぎ、トランザクション境界を明示管理する。
        dbapi_connection.isolation_level = None
        dbapi_connection.create_function("unicode_contains", 2, _unicode_contains)
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
        if not is_memory:
            _enable_wal(dbapi_connection)

    @event.listens_for(engine, "begin")
    def _on_begin(connection: Connection) -> None:
        if connection.get_execution_options().get("sqlite_write_transaction"):
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.exec_driver_sql("BEGIN")

    return _attach_append_only_guard(engine)


def begin_write_transaction(
    connection: Connection,
    *,
    lock_key: int = CORPORATION_WRITE_LOCK_KEY,
) -> RootTransaction:
    """業務状態を読み取る前に書き込みトランザクションを開始し、直列化ロックを取得する。"""
    if connection.dialect.name == "sqlite":
        return connection.execution_options(sqlite_write_transaction=True).begin()
    transaction = connection.begin()
    try:
        connection.execute(
            sa.text("SELECT set_config('lock_timeout', :timeout, true)"),
            {"timeout": f"{_POSTGRES_WRITE_LOCK_TIMEOUT_MS}ms"},
        )
        connection.execute(
            sa.text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": lock_key},
        )
    except BaseException:
        if transaction.is_active:
            transaction.rollback()
        raise
    return transaction


def is_write_lock_conflict(exc: BaseException) -> bool:
    """書き込みロック待機タイムアウト・デッドロック・直列化競合かどうかを判定する。"""
    if (
        isinstance(exc, OperationalError)
        and isinstance(exc.orig, sqlite3.OperationalError)
        and (exc.orig.sqlite_errorcode & 0xFF) == sqlite3.SQLITE_BUSY
    ):
        return True
    if isinstance(exc, DBAPIError):
        return getattr(exc.orig, "sqlstate", None) in _POSTGRES_LOCK_CONFLICT_SQLSTATES
    return False


@contextmanager
def migration_connection(engine: Engine) -> Iterator[Connection]:
    """Alembic マイグレーション実行用の接続を提供する。"""
    if engine.dialect.name != "sqlite":
        with (
            engine.connect().execution_options(allow_append_only_mutation=True) as connection,
            connection.begin(),
        ):
            yield connection
        return

    with engine.connect().execution_options(allow_append_only_mutation=True) as connection:
        raw = connection.connection.dbapi_connection
        if not isinstance(raw, sqlite3.Connection):
            with connection.begin():
                yield connection
            return
        # SQLite のテーブル再構築を安全に行うため、トランザクション外で FK チェックを無効化する。
        raw.execute("PRAGMA foreign_keys=OFF")
        try:
            with connection.begin():
                yield connection
                violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if violations:
                    raise RuntimeError(
                        f"マイグレーション後に外部キー整合性違反があります: {violations}"
                    )
        finally:
            raw.execute("PRAGMA foreign_keys=ON")

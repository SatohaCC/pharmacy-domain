import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import path from "node:path";
import process from "node:process";
import { expect, type Locator, type Page } from "@playwright/test";

export const ADMIN_EMAIL = "initial-admin@vendor.example.com";
export const ADMIN_PASSWORD = "InitialVendorAdmin123!";
const TENANT_PASSWORD = "TenantExample123!";
export const CSRF_HEADERS = { "X-Requested-With": "XMLHttpRequest" } as const;

export const desktopViewports = [
  { width: 1920, height: 1080 },
  { width: 1536, height: 864 },
] as const;

const repoRoot = path.resolve(process.cwd(), "..");
const backendDir = path.join(repoRoot, "backend");
const pythonPath =
  process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");
const e2eDatabaseUrl = process.env.E2E_DATABASE_URL?.trim();
const e2eDbPath = (() => {
  const configured = process.env.E2E_DATABASE_PATH?.trim();
  if (!configured) {
    return path.join(repoRoot, ".cache", "playwright-e2e.db");
  }
  return path.isAbsolute(configured)
    ? path.resolve(configured)
    : path.resolve(backendDir, configured);
})();

const CORP_KEY_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

function buildBackendEnv(): NodeJS.ProcessEnv {
  const nextEnv: NodeJS.ProcessEnv = { ...process.env };
  // Windows のコンソール既定（cp932 等）で Python の標準出力が文字化けするのを防ぐ。明示設定は尊重する。
  if (!nextEnv.PYTHONUTF8?.trim()) {
    nextEnv.PYTHONUTF8 = "1";
  }
  if (e2eDatabaseUrl) {
    nextEnv.DATABASE_URL = e2eDatabaseUrl;
    delete nextEnv.DATABASE_PATH;
  } else {
    nextEnv.DATABASE_PATH = e2eDbPath;
    delete nextEnv.DATABASE_URL;
  }
  return nextEnv;
}

async function boundsOf(locator: Locator) {
  await expect(locator).toBeVisible();
  const bounds = await locator.boundingBox();
  if (!bounds) throw new Error("表示された要素の位置を取得できませんでした。");
  return bounds;
}

export async function expectSideBySide(left: Locator, right: Locator) {
  await expect(left).toBeInViewport({ ratio: 1 });
  await expect(right).toBeInViewport({ ratio: 1 });
  const leftBounds = await boundsOf(left);
  const rightBounds = await boundsOf(right);
  expect(rightBounds.x).toBeGreaterThanOrEqual(leftBounds.x + leftBounds.width);
}

export async function expectStacked(top: Locator, bottom: Locator) {
  const topBounds = await boundsOf(top);
  const bottomBounds = await boundsOf(bottom);
  expect(bottomBounds.y).toBeGreaterThanOrEqual(topBounds.y + topBounds.height);
}

export function consoleFrames(page: Page, createTitle: RegExp, listTitle: RegExp) {
  return Promise.all(
    [
      page.locator("[data-vendor-console] header"),
      page.getByRole("region", { name: createTitle }),
      page.getByRole("region", { name: listTitle }),
    ].map((frame) =>
      frame.evaluate((element) => {
        const { x, y, width } = element.getBoundingClientRect();
        return { x, top: y + window.scrollY, width };
      }),
    ),
  );
}

/** 認証・法人・店舗・権限系テーブルを初期化して空の DB 状態を作る。 */
export function resetAuthAndCorporationTables(): void {
  execFileSync(
    pythonPath,
    [
      "-B",
      "-c",
      [
        "from sqlalchemy import inspect, text",
        "from app.infrastructure.config import load_settings",
        "from app.infrastructure.persistence.database import create_app_engine",
        "engine = create_app_engine(load_settings().effective_database_target)",
        "with engine.connect().execution_options(allow_append_only_mutation=True) as conn, conn.begin():",
        "    existing = set(inspect(conn).get_table_names())",
        "    access_tables = ('tenant_permission_audit_logs', 'tenant_operation_permissions',",
        "                     'tenant_store_admins', 'tenant_account_job_titles',",
        "                     'tenant_job_titles')",
        "    store_tables = ('staff_work_revisions', 'staff_appointment_revisions',",
        "                    'staff_qualification_revisions', 'staff_relation_revisions',",
        "                    'insurance_designation_revisions', 'facility_license_revisions',",
        "                    'store_operation_revisions', 'store_brand_catalog_links',",
        "                    'store_brand_assignment_revisions',",
        "                    'store_brand_assignments', 'store_location_revisions', 'store_locations',",
        "                    'store_events', 'stores', 'corporation_store_brands')",
        "    auth_tables = ('staff', 'auth_refresh_sessions', 'auth_role_assignments', 'auth_users')",
        "    corp_tables = ('corporate_relation_revisions', 'corporate_relations',",
        "                   'corporation_history', 'corporations')",
        "    for tbl in (*access_tables, *store_tables, *auth_tables, *corp_tables):",
        "        if tbl in existing:",
        "            conn.execute(text(f'DELETE FROM {tbl}'))",
        "engine.dispose()",
      ].join("\n"),
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      encoding: "utf8",
    },
  );
}

/** CLI で初期システムベンダー管理者アカウントを発行する。 */
export function runBootstrapCli(args: { email: string; name: string; password: string }): string {
  return execFileSync(
    pythonPath,
    [
      "-B",
      "-m",
      "app.cli.bootstrap_vendor_admin",
      "--email",
      args.email,
      "--name",
      args.name,
      "--password-stdin",
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      input: `${args.password}\n`,
      encoding: "utf8",
    },
  );
}

/** テスト間で衝突しない 6 文字の法人 Key（英大文字・数字）を生成する。 */
function generateCorporationKey(): string {
  const bytes = crypto.randomBytes(6);
  let key = "";
  for (const byte of bytes) {
    key += CORP_KEY_ALPHABET[byte % CORP_KEY_ALPHABET.length];
  }
  return key;
}

export interface SeededTenantAdmin {
  tenantId: string;
  corporationKey: string;
  loginId: string;
  password: string;
}

/**
 * 並列テストや再試行でも他テストと競合しない独立した法人と法人管理者アカウントをまとめて作成する。
 */
export function seedIsolatedTenantAdmins<const T extends readonly string[]>(
  prefixes: T,
): { [K in keyof T]: SeededTenantAdmin } {
  const loginId = "admin";
  const password = TENANT_PASSWORD;
  const specs: SeededTenantAdmin[] = prefixes.map((prefix) => ({
    tenantId: `${prefix}-${crypto.randomBytes(4).toString("hex")}`,
    corporationKey: generateCorporationKey(),
    loginId,
    password,
  }));

  execFileSync(
    pythonPath,
    [
      "-B",
      "-c",
      [
        "import json, sys",
        "from datetime import UTC, datetime",
        "from app.domain.auth.entities import RoleAssignment, User",
        "from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId",
        "from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail, UserLoginId",
        "from app.domain.auth.value_objects import RoleName",
        "from app.domain.foundation.primitives import AwareDatetime",
        "from app.infrastructure.config import load_settings",
        "from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork",
        "from app.infrastructure.persistence.database import corporations_table, create_app_engine",
        "from app.infrastructure.security.password_hasher import ScryptPasswordHasher",
        "specs = json.loads(sys.argv[1])",
        "engine = create_app_engine(load_settings().effective_database_target)",
        "stamp = AwareDatetime(datetime.now(UTC))",
        "hasher = ScryptPasswordHasher()",
        "password_hashes = [hasher.hash(PlainPassword(item['password'])) for item in specs]",
        "try:",
        "    with engine.begin() as conn:",
        "        for item in specs:",
        "            conn.execute(",
        "                corporations_table.insert().values(",
        "                    id=item['tenantId'],",
        "                    corporation_key=item['corporationKey'],",
        "                    category='individual',",
        "                    name=item['tenantId'],",
        "                    representative_name='管理者',",
        "                    address='',",
        "                    status='active',",
        "                    usage_status='active',",
        "                    created_at=stamp.value.isoformat(),",
        "                    updated_at=stamp.value.isoformat(),",
        "                )",
        "            )",
        "    with SqlAlchemyAuthUnitOfWork(engine) as uow:",
        "        for item, password_hash in zip(specs, password_hashes, strict=True):",
        "            tenant_id = item['tenantId']",
        "            user = User.create_tenant_user(",
        "                actor_id=None,",
        "                user_id=UserId(f'admin-{tenant_id}'),",
        "                tenant_id=TenantId(tenant_id),",
        "                login_id=UserLoginId(item['loginId']),",
        "                email=UserEmail(f'admin-{tenant_id}@example.com'),",
        "                display_name=UserDisplayName('管理者'),",
        "                password_hash=password_hash,",
        "                now=stamp,",
        "            )",
        "            uow.users.add(user)",
        "            uow.role_assignments.add(",
        "                RoleAssignment.grant_to_user(",
        "                    assignment_id=RoleAssignmentId(f'role-{tenant_id}'),",
        "                    user=user,",
        "                    role=RoleName.TENANT_ADMIN,",
        "                    scope=user.affiliation,",
        "                    valid_from=stamp,",
        "                    valid_to=None,",
        "                    granted_at=stamp,",
        "                    granted_by=None,",
        "                )",
        "            )",
        "        uow.commit()",
        "finally:",
        "    engine.dispose()",
      ].join("\n"),
      JSON.stringify(specs),
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      encoding: "utf8",
    },
  );

  // prefixes と同じ長さの specs を作るため、戻り値は入力と同長のタプルとして扱える。
  return specs as { [K in keyof T]: SeededTenantAdmin };
}

/**
 * 並列テストや再試行でも他テストと競合しない独立した法人と法人管理者アカウントを作成する。
 */
/** 薬歴イベント作成APIの前提となる患者プロフィールをテスト用法人へ登録する。 */
export function seedCarePatientProfile(
  tenantId: string,
  patientId: string,
  options?: {
    fullName?: string;
    fullNameKana?: string;
    birthDate?: string | null;
    publicRef?: string;
    sex?: "male" | "female" | "unknown";
    hasOngoingPrecaution?: boolean;
    primaryPharmacistConsentStoreId?: string | null;
    primaryPharmacistConsentFrom?: string | null;
    primaryPharmacistConsentTo?: string | null;
    specificManagementTarget?: boolean;
    specificManagementValidFrom?: string | null;
    specificManagementValidTo?: string | null;
    concomitantMedications?: Array<{
      brand_name?: string;
      generic_name?: string;
      ingredient_name?: string;
    }>;
  },
): string {
  const publicRef = options?.publicRef ?? `pat_${crypto.randomBytes(6).toString("hex")}`;
  execFileSync(
    pythonPath,
    [
      "-B",
      "-c",
      [
        "import json, sys",
        "from app.infrastructure.config import load_settings",
        "from app.infrastructure.persistence.database import care_patient_profiles_table, create_app_engine",
        "spec = json.loads(sys.argv[1])",
        "engine = create_app_engine(load_settings().effective_database_target)",
        "try:",
        "    with engine.begin() as conn:",
        "        conn.execute(care_patient_profiles_table.insert().values(",
        "            tenant_id=spec['tenantId'],",
        "            patient_id=spec['patientId'],",
        "            public_ref=spec.get('publicRef'),",
        "            allergies=['E2E検証用'],",
        "            adverse_reactions=[],",
        "            full_name=spec.get('fullName', ''),",
        "            full_name_kana=spec.get('fullNameKana', ''),",
        "            birth_date=spec.get('birthDate', None),",
        "            sex=spec.get('sex', 'unknown'),",
        "            has_ongoing_precaution=bool(spec.get('hasOngoingPrecaution', False)),",
        "            concomitant_medications=spec.get('concomitantMedications', []),",
        "            primary_pharmacist_consent_store_id=spec.get('primaryPharmacistConsentStoreId'),",
        "            primary_pharmacist_consent_from=spec.get('primaryPharmacistConsentFrom'),",
        "            primary_pharmacist_consent_to=spec.get('primaryPharmacistConsentTo'),",
        "            specific_management_target=spec.get('specificManagementTarget', False),",
        "            specific_management_valid_from=spec.get('specificManagementValidFrom'),",
        "            specific_management_valid_to=spec.get('specificManagementValidTo'),",
        "        ))",
        "finally:",
        "    engine.dispose()",
      ].join("\n"),
      JSON.stringify({ tenantId, patientId, ...options, publicRef }),
    ],
    {
      cwd: backendDir,
      env: buildBackendEnv(),
      encoding: "utf8",
    },
  );
  return publicRef;
}

export function seedIsolatedTenantAdmin(prefix: string): SeededTenantAdmin {
  return seedIsolatedTenantAdmins([prefix])[0];
}

/** 確定後の頭書き変更を再現するため、検証患者のアレルギーを更新する。 */
export function updateCarePatientAllergies(
  tenantId: string,
  patientId: string,
  allergies: string[],
): void {
  execFileSync(
    pythonPath,
    [
      "-B",
      "-c",
      [
        "import json, sys",
        "from app.infrastructure.config import load_settings",
        "from app.infrastructure.persistence.database import care_patient_profiles_table as table, create_app_engine",
        "tenant, patient, allergies = json.loads(sys.argv[1])",
        "engine = create_app_engine(load_settings().effective_database_target)",
        "try:",
        "    with engine.begin() as conn:",
        "        result = conn.execute(table.update().where(table.c.tenant_id == tenant, table.c.patient_id == patient).values(allergies=allergies))",
        "        assert result.rowcount == 1",
        "finally:",
        "    engine.dispose()",
      ].join("\n"),
      JSON.stringify([tenantId, patientId, allergies]),
    ],
    { cwd: backendDir, env: buildBackendEnv(), encoding: "utf8" },
  );
}

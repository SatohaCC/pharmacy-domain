import { readdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { pathToFileURL } from "node:url";

const DOMAIN_ROOT = "backend/app/domain";

export const ALLOWED_DOMAIN_FILES = new Set([
  "__init__.py",
  "identifiers.py",
  "exceptions.py",
  "primitives.py",
  "value_objects.py",
  "entities.py",
  "history.py",
  "repositories.py",
  "services.py",
]);

/**
 * 既存標準外 19 件の一時免除リスト（理由・追跡 Issue 必須）。
 * 新規ファイルの追加は許可せず、段階的是正（#836 / #837 / #843 / #844 / #845）でゼロにする。
 */
export const TEMPORARY_EXEMPTIONS: Readonly<Record<string, string>> = {
  "backend/app/domain/corporate/reimbursement_master.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/corporate/retention_export.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/corporate/succession.py": "#844 で標準8ファイルへ移設予定",
  "backend/app/domain/facility_compliance/periodic.py": "#843 で標準8ファイルへ移設予定",
  "backend/app/domain/facility_compliance/standards.py": "#843 で標準8ファイルへ移設予定",
  "backend/app/domain/medication_history/model.py": "#836 / #837 で公開ID移設・再配置予定",
  "backend/app/domain/medication_history/revisions.py": "#837 の方針決定後に再配置予定",
  "backend/app/domain/medication_history/text_search.py": "#837 の方針決定後に再配置予定",
  "backend/app/domain/staff/appointment_assessment.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/appointments.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/attendance.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/family_pharmacist_assessment.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/leave.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/professional_development.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/qualifications.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/regulatory_notices.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/relations.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/statutory_posts.py": "#845 で責務仕分け後に段階移設予定",
  "backend/app/domain/staff/work_fte.py": "#845 で責務仕分け後に段階移設予定",
};

export interface DomainLayoutViolation {
  file: string;
  reason: string;
}

/**
 * backend/app/domain 配下の全コンテキストを検査し、標準 8 ファイル以外の違反を返す。
 */
export function checkDomainLayout(
  repoRoot: string,
  exemptions: Readonly<Record<string, string>> = TEMPORARY_EXEMPTIONS,
): DomainLayoutViolation[] {
  const violations: DomainLayoutViolation[] = [];
  const domainDir = path.join(repoRoot, DOMAIN_ROOT);

  for (const [file, reason] of Object.entries(exemptions)) {
    if (!reason.trim()) {
      violations.push({
        file,
        reason: "一時免除リストに理由・追跡 Issue が記載されていません。",
      });
    }
  }

  for (const contextEntry of readdirSync(domainDir, { withFileTypes: true })) {
    if (!contextEntry.isDirectory() || contextEntry.name === "__pycache__") continue;
    const contextDir = path.join(domainDir, contextEntry.name);
    for (const entry of readdirSync(contextDir, { recursive: true, withFileTypes: true })) {
      if (entry.isDirectory() || !entry.name.endsWith(".py")) continue;
      const parent = path.relative(contextDir, entry.parentPath);
      if (!parent && ALLOWED_DOMAIN_FILES.has(entry.name)) continue;

      const file = [
        DOMAIN_ROOT,
        contextEntry.name,
        ...parent.split(path.sep).filter(Boolean),
        entry.name,
      ].join("/");
      if (Object.hasOwn(exemptions, file)) continue;

      violations.push({
        file,
        reason: "ドメイン層の標準ファイル構成（#833 正本）で許可されていないファイルです。",
      });
    }
  }

  return violations;
}

const isMain =
  process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href;

if (isMain) {
  const repoRoot = path.resolve(import.meta.dirname, "..");
  const violations = checkDomainLayout(repoRoot);
  for (const violation of violations) {
    console.error(`${violation.file}: ${violation.reason}`);
  }
  if (violations.length > 0) {
    process.exitCode = 1;
  }
}

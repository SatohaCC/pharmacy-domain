import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  realpathSync,
  statSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import { parse } from "yaml";

/** OKF バンドルのルート（リポジトリ相対パス）。`sources[].resource` の先頭 `/` はこの配下を起点とする。 */
export const BUNDLE_DIR = "docs/pharmacy";

/** バンドルルートの索引ファイル（リポジトリ相対パス。OKF 0.3 では小文字 `index.md`）。 */
export const ROOT_INDEX_PATH = "docs/pharmacy/index.md";

/**
 * 初回移行対象の一覧。対象文書は OKF Concept として検査し、索引に載せる。
 * 新規に移行した文書もこの一覧で管理する。
 */
export const TARGET_DOCS: readonly string[] = [
  "docs/pharmacy/workflow.md",
  "docs/pharmacy/glossary.md",
  "docs/pharmacy/01-organization/glossary.md",
  "docs/pharmacy/01-organization/organization-contracts.md",
  "docs/pharmacy/01-organization/corporate.md",
  "docs/pharmacy/01-organization/store.md",
  "docs/pharmacy/01-organization/staff.md",
  "docs/pharmacy/01-organization/vendor-auth.md",
  "docs/pharmacy/01-organization/tenant-access.md",
  "docs/pharmacy/01-organization/facility-compliance.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/change-corporation-status.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/confirm-reimbursement-group.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/execute-data-succession.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/export-records-for-retention.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/issue-first-corporation-admin.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-corporation-care-settings.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-delegated-support-session.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-job-titles.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-statutory-posts.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-terminal-certificates.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/manage-vendor-users.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/register-corporate-relation.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/register-corporation.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/register-store-brand.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/roll-out-reimbursement-master-data.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/start-corporation-usage.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/update-and-end-corporate-relation.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/update-corporation.md",
  "docs/pharmacy/01-organization/use-cases/01-corporation/view-permission-audit-logs.md",
  "docs/pharmacy/01-organization/use-cases/02-store/assess-and-file-facility-standards.md",
  "docs/pharmacy/01-organization/use-cases/02-store/cancel-store-preparation.md",
  "docs/pharmacy/01-organization/use-cases/02-store/change-store-brand.md",
  "docs/pharmacy/01-organization/use-cases/02-store/change-store-operator.md",
  "docs/pharmacy/01-organization/use-cases/02-store/change-store-system-input-status.md",
  "docs/pharmacy/01-organization/use-cases/02-store/close-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/configure-dispensing-equipment.md",
  "docs/pharmacy/01-organization/use-cases/02-store/import-legacy-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-insurance-designation.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-periodic-regulatory-reports.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-pharmacy-recognition.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-public-program-designations.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-store-care-settings.md",
  "docs/pharmacy/01-organization/use-cases/02-store/manage-store-operations.md",
  "docs/pharmacy/01-organization/use-cases/02-store/open-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/register-and-update-facility-license.md",
  "docs/pharmacy/01-organization/use-cases/02-store/register-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/relocate-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/rename-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/reopen-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/suspend-store.md",
  "docs/pharmacy/01-organization/use-cases/02-store/toggle-closed-store-view-option.md",
  "docs/pharmacy/01-organization/use-cases/02-store/verify-electronic-prescription-connection.md",
  "docs/pharmacy/01-organization/use-cases/02-store/view-closed-store.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/appoint-and-assess-managing-pharmacist.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/assess-family-pharmacist.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/assign-staff-to-store.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/authenticate-and-manage-personal-settings.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/calculate-store-fte.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/change-managing-pharmacist.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/deactivate-staff.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/manage-account-permissions.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/manage-pharmacist-signing-certificate.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-attendance.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-employment.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/manage-staff-qualifications.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/record-professional-development.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/record-staff-leave-and-return.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/register-staff.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/reset-staff-password.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/track-pharmacist-regulatory-notices.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/update-and-end-store-assignment.md",
  "docs/pharmacy/01-organization/use-cases/03-staff/update-staff-profile.md",
];

/** プロジェクト規約として固定する type の5種（親 Issue #425）。 */
export const ALLOWED_TYPES: readonly string[] = [
  "DomainModel",
  "DomainContract",
  "Workflow",
  "Glossary",
  "UseCase",
];

/** プロジェクト規約として固定する status の値（親 Issue #425）。 */
export const ALLOWED_STATUSES: readonly string[] = ["stable", "draft", "deprecated"];

/** 予約ファイル名（小文字）。Concept として扱わない。 */
const RESERVED_FILENAMES = new Set(["index.md", "log.md"]);

/** 移行対象外として明示的に除外するファイル名（小文字）。 */
const EXCLUDED_FILENAMES = new Set(["readme.md", "discussion-log.md"]);

/** Phase 1 の移行対象に含めない、`docs/pharmacy/` 直下の領域ディレクトリ。 */
const NON_MIGRATED_DIRS = new Set([
  "02-reference",
  "03-patient-coverage",
  "04-prescription-dispensing",
  "05-pharmaceutical-care",
  "06-home-care",
  "07-reimbursement-billing",
  "08-inventory-retail",
]);

/** 生成索引の見出しに使うディレクトリ名の表示名。未登録のディレクトリは実名を使う。 */
const DIR_TITLES: Record<string, string> = {
  "docs/pharmacy": "薬局ドメイン",
  "docs/pharmacy/01-organization": "組織・基盤",
  "docs/pharmacy/01-organization/use-cases": "組織・基盤のユースケース",
  "docs/pharmacy/01-organization/use-cases/01-corporation": "法人のユースケース",
  "docs/pharmacy/01-organization/use-cases/02-store": "店舗のユースケース",
  "docs/pharmacy/01-organization/use-cases/03-staff": "スタッフのユースケース",
};

const DEFAULT_ROOT_FRONTMATTER = [
  'okf_version: "0.3"',
  "title: 薬局ドメイン文書索引",
  "description: 薬局ドメインの作業別参照順と移行対象文書の索引を示す。",
].join("\n");

export interface ConceptMeta {
  type: string;
  title: string;
  description: string;
  status: string;
}

type FrontmatterParse =
  | { ok: true; raw: string; data: Record<string, unknown>; body: string }
  | { ok: false; error: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeNewlines(text: string): string {
  return text.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
}

/** 末尾改行を LF 正規化した文字列を返す。 */
export function normalizeContent(text: string): string {
  const normalized = normalizeNewlines(text);
  return normalized.endsWith("\n") ? normalized : `${normalized}\n`;
}

/**
 * Markdown 先頭の YAML フロントマターを解析する。
 * フロントマターがない場合と YAML として不正な場合はエラーを返す。
 */
export function parseFrontmatter(content: string): FrontmatterParse {
  const text = normalizeNewlines(content);
  const match = /^---\n([\s\S]*?)\n---(?:\n|$)/.exec(text);
  if (!match) {
    return { ok: false, error: "フロントマターがありません" };
  }
  const raw = match[1];
  let data: unknown;
  try {
    data = parse(raw);
  } catch (error) {
    const message = error instanceof Error ? error.message.split("\n")[0] : String(error);
    return { ok: false, error: `YAML を解析できません: ${message}` };
  }
  if (!isRecord(data)) {
    return { ok: false, error: "フロントマターは YAML マッピングである必要があります" };
  }
  return { ok: true, raw, data, body: text.slice(match[0].length) };
}

const RFC3339_DATETIME =
  /^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$/;

/** 時差付き RFC 3339 日時（日付のみ・時差なし・存在しない日付を除く）かどうかを返す。 */
export function isValidRfc3339DateTime(value: unknown): boolean {
  if (typeof value !== "string") return false;
  const match = RFC3339_DATETIME.exec(value.trim());
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6]);
  const offset = match[8];
  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59) return false;
  if (offset !== "Z" && offset !== "z") {
    const offsetHour = Number(offset.slice(1, 3));
    const offsetMinute = Number(offset.slice(4, 6));
    if (offsetHour > 23 || offsetMinute > 59) return false;
  }
  const leapYear = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const daysInMonth = [31, leapYear ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
  return day >= 1 && day <= daysInMonth;
}

const URI_SCHEME = /^[A-Za-z][A-Za-z0-9+.-]*:/;
const PATH_LIKE = /[/\\?#%]|^\.|\.[A-Za-z0-9]+$/;

type LocalRefResult = { ok: true } | { ok: false; reason: string };

function resolveLocalRef(
  anchor: string,
  directory: string,
  rawPath: string,
): LocalRefResult {
  if (!rawPath || rawPath.endsWith("/")) {
    return { ok: false, reason: "参照先はファイルではありません" };
  }
  const boundary = realpathSync(anchor);
  let current = directory;
  try {
    for (const part of rawPath.split("/")) {
      const segment = decodeURIComponent(part);
      if (!segment || /[/\\\0]/.test(segment)) {
        return { ok: false, reason: "参照パスが無効です" };
      }
      if (segment !== "." && segment !== "..") {
        const entries = readdirSync(current);
        if (!entries.includes(segment)) {
          const differentCase = entries.some((entry) => entry.toLowerCase() === segment.toLowerCase());
          return {
            ok: false,
            reason: differentCase
              ? "参照先の大小文字が実在ファイルと一致しません"
              : "参照先が実在しません",
          };
        }
      } else if (!statSync(current).isDirectory()) {
        return { ok: false, reason: "参照パスが無効です" };
      }
      current = realpathSync(path.join(current, segment));
      const relative = path.relative(boundary, current);
      if (relative === ".." || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) {
        return { ok: false, reason: "参照が範囲外を指しています" };
      }
    }
    return statSync(current).isFile()
      ? { ok: true }
      : { ok: false, reason: "参照先はファイルではありません" };
  } catch (error) {
    return {
      ok: false,
      reason: error instanceof URIError ? "参照パスが無効です" : "参照先が実在しません",
    };
  }
}

function validateRef(
  root: string,
  fromRel: string,
  value: unknown,
  label: string,
  problems: string[],
): void {
  if (typeof value !== "string" || value.trim() === "") {
    problems.push(`${fromRel}: ${label} は空でない文字列である必要があります`);
    return;
  }
  const reference = value.trim();
  const reject = (reason: string) => {
    problems.push(`${fromRel}: ${label} の参照 ${reference} は無効です（${reason}）`);
  };
  if (/^[A-Za-z]:/.test(reference)) {
    reject("ドライブ指定のパスは使用できません");
    return;
  }
  if (URI_SCHEME.test(reference)) {
    if (!URL.canParse(reference)) reject("有効な外部 URL ではありません");
    return;
  }

  const anchor = path.join(root, BUNDLE_DIR);
  const startsAtAnchor = reference.startsWith("/");
  const directory = startsAtAnchor ? anchor : path.dirname(path.join(root, fromRel));
  const unqualifiedName = !PATH_LIKE.test(reference);
  // 既存のローカル項目と同名の場合は、外部資料名よりファイルの検査を優先する。
  if (unqualifiedName && !readdirSync(directory).some((name) => name.toLowerCase() === reference.toLowerCase())) {
    return;
  }
  const rawPath = reference.split(/[?#]/, 1)[0].replace(/^\//, "");
  const result = resolveLocalRef(anchor, directory, rawPath);
  if (!result.ok) reject(result.reason);
}

/** 単一のマッピング／文字列も1件のリストとして扱う（OKF §11.2）。 */
function asList(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [value];
}

function requireNonEmptyString(
  data: Record<string, unknown>,
  key: string,
  fromRel: string,
  problems: string[],
): string | null {
  const value = data[key];
  if (typeof value !== "string" || value.trim() === "") {
    problems.push(`${fromRel}: ${key} は必須で空でない文字列である必要があります`);
    return null;
  }
  return value;
}

function validateTimestampField(
  value: unknown,
  label: string,
  fromRel: string,
  problems: string[],
): void {
  if (!isValidRfc3339DateTime(value)) {
    problems.push(
      `${fromRel}: ${label} は時差付き RFC 3339 日時である必要があります（指定値: ${String(value)}）`,
    );
  }
}

function validateConceptData(
  root: string,
  fromRel: string,
  data: Record<string, unknown>,
  problems: string[],
): void {
  const type = requireNonEmptyString(data, "type", fromRel, problems);
  if (type !== null && !ALLOWED_TYPES.includes(type)) {
    problems.push(`${fromRel}: type ${type} は固定5種のいずれかである必要があります`);
  }
  const title = requireNonEmptyString(data, "title", fromRel, problems);
  if (title !== null && title.includes("\n")) {
    problems.push(`${fromRel}: title は1行である必要があります`);
  }
  const description = requireNonEmptyString(data, "description", fromRel, problems);
  if (description !== null) {
    const trimmed = description.trim();
    const sentenceEnders = trimmed.match(/[。.]/g) ?? [];
    const endsWithSentence = trimmed.endsWith("。") || trimmed.endsWith(".");
    if (trimmed.includes("\n") || sentenceEnders.length !== 1 || !endsWithSentence) {
      problems.push(`${fromRel}: description は1文である必要があります`);
    }
  }
  const status = requireNonEmptyString(data, "status", fromRel, problems);
  if (status !== null && !ALLOWED_STATUSES.includes(status)) {
    problems.push(`${fromRel}: status ${status} は ${ALLOWED_STATUSES.join(" / ")} のいずれかである必要があります`);
  }
  if (data.resource !== undefined) {
    validateRef(root, fromRel, data.resource, "resource", problems);
  }
  if (data.sources !== undefined) {
    for (const [index, entry] of asList(data.sources).entries()) {
      if (!isRecord(entry)) {
        problems.push(`${fromRel}: sources[${index}] はマッピングである必要があります`);
        continue;
      }
      validateRef(root, fromRel, entry.resource, `sources[${index}].resource`, problems);
    }
  }
  if (data.generated !== undefined) {
    if (!isRecord(data.generated)) {
      problems.push(`${fromRel}: generated はマッピングである必要があります`);
    } else if (data.generated.at !== undefined) {
      validateTimestampField(data.generated.at, "generated.at", fromRel, problems);
    }
  }
  if (data.verified !== undefined) {
    for (const [index, entry] of asList(data.verified).entries()) {
      if (!isRecord(entry)) {
        problems.push(`${fromRel}: verified[${index}] はマッピングである必要があります`);
        continue;
      }
      if (entry.at === undefined) {
        problems.push(`${fromRel}: verified[${index}].at は必須です`);
        continue;
      }
      validateTimestampField(entry.at, `verified[${index}].at`, fromRel, problems);
    }
  }
  if (data.stale_after !== undefined) {
    validateTimestampField(data.stale_after, "stale_after", fromRel, problems);
  }
}

/** 移行対象文書のメタデータと参照を検証し、問題の一覧を返す（書き込みは行わない）。 */
export function validateTargetDocs(root: string): string[] {
  const problems: string[] = [];
  for (const rel of TARGET_DOCS) {
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) {
      problems.push(`${rel}: 移行対象文書が存在しません`);
      continue;
    }
    const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
    if (!parsed.ok) {
      problems.push(`${rel}: ${parsed.error}`);
      continue;
    }
    validateConceptData(root, rel, parsed.data, problems);
  }
  return problems;
}

function collectMarkdownFiles(dirAbs: string, relPrefix: string, out: string[]): void {
  let entries;
  try {
    entries = readdirSync(dirAbs, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    const rel = `${relPrefix}/${entry.name}`;
    if (entry.isDirectory()) {
      collectMarkdownFiles(path.join(dirAbs, entry.name), rel, out);
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith(".md")) {
      out.push(rel);
    }
  }
}

/**
 * 移行対象外ファイルのうち、type を持つフロントマターを持つ未登録文書を検出する。
 * 予約ファイル・移行対象外ファイル・未移行領域（02〜08）は対象としない。
 */
export function findUnregisteredConcepts(root: string): string[] {
  const problems: string[] = [];
  const pharmacyAbs = path.join(root, "docs", "pharmacy");
  if (!existsSync(pharmacyAbs)) return problems;
  const files: string[] = [];
  collectMarkdownFiles(pharmacyAbs, "docs/pharmacy", files);
  for (const rel of files) {
    if (TARGET_DOCS.includes(rel)) continue;
    const segments = rel.split("/");
    // docs/pharmacy/<領域>/... のうち未移行領域は除外する。
    if (segments.length > 3 && NON_MIGRATED_DIRS.has(segments[2])) continue;
    const filename = segments[segments.length - 1].toLowerCase();
    if (RESERVED_FILENAMES.has(filename) || EXCLUDED_FILENAMES.has(filename)) continue;
    const content = readFileSync(path.join(root, rel), "utf8");
    if (!normalizeNewlines(content).startsWith("---\n")) continue;
    const parsed = parseFrontmatter(content);
    if (!parsed.ok) {
      problems.push(`${rel}: ${parsed.error}`);
      continue;
    }
    if (Object.hasOwn(parsed.data, "type")) {
      problems.push(
        `${rel}: type を持つ未登録文書です。TARGET_DOCS への移行登録が必要です`,
      );
    }
  }
  return problems;
}

/** UseCase 文書に必須とする見出しのキーワード（親 Issue #425 の AC-03／Issue #428）。 */
const USECASE_REQUIRED_SECTION_KEYWORDS: readonly string[] = [
  "事前条件",
  "認可境界",
  "基本フロー",
  "例外・拒否フロー",
  "受入条件",
];

const AC_ID_PATTERN = /^AC-\d+$/;
const TC_ID_PATTERN = /^TC-\d+$/;

/**
 * `use-cases` ディレクトリ配下の Markdown 文書を再帰的に列挙する（索引・除外ファイルを除く）。
 * 未移行領域（02〜08）配下は対象としない。
 */
export function findUseCaseDocs(root: string): string[] {
  const pharmacyAbs = path.join(root, "docs", "pharmacy");
  if (!existsSync(pharmacyAbs)) return [];
  const files: string[] = [];
  collectMarkdownFiles(pharmacyAbs, "docs/pharmacy", files);
  return files
    .filter((rel) => {
      const segments = rel.split("/");
      if (!segments.includes("use-cases")) return false;
      if (segments.length > 3 && NON_MIGRATED_DIRS.has(segments[2])) return false;
      const filename = segments[segments.length - 1].toLowerCase();
      return !RESERVED_FILENAMES.has(filename) && !EXCLUDED_FILENAMES.has(filename);
    })
    .sort();
}

function parseHeading(line: string): { level: number; text: string } | null {
  const match = /^(#{1,6})\s+(.+?)\s*$/.exec(line);
  if (!match) return null;
  return { level: match[1].length, text: match[2] };
}

/** 条件に一致する見出しの直後から、同レベル以上の次の見出し直前までの行を返す。 */
function sectionLines(
  lines: readonly string[],
  predicate: (headingText: string) => boolean,
): string[] {
  const start = lines.findIndex((line) => {
    const heading = parseHeading(line);
    return heading !== null && predicate(heading.text);
  });
  if (start < 0) return [];
  const startLevel = parseHeading(lines[start])?.level ?? 1;
  const collected: string[] = [];
  for (const line of lines.slice(start + 1)) {
    const heading = parseHeading(line);
    if (heading !== null && heading.level <= startLevel) break;
    collected.push(line);
  }
  return collected;
}

/**
 * 条件に一致する見出しの直後から、次の見出し（レベルを問わない）直前までの行を返す。
 * 小見出し配下の表を拾わないために使う（例: AC–TC 対応表を受入条件の AC 表と誤認しない）。
 */
function directSectionLines(
  lines: readonly string[],
  predicate: (headingText: string) => boolean,
): string[] {
  const start = lines.findIndex((line) => {
    const heading = parseHeading(line);
    return heading !== null && predicate(heading.text);
  });
  if (start < 0) return [];
  const collected: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (parseHeading(line) !== null) break;
    collected.push(line);
  }
  return collected;
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split(/(?<!\\)\|/).map((cell) => cell.trim());
}

function isTableSeparatorRow(cells: readonly string[]): boolean {
  return cells.length > 0 && cells.every((cell) => /^:?-+:?$/.test(cell));
}

/**
 * 行群から最初に現れる表を抽出し、見出し行・区切り行・データ行を返す。
 * 区切り行が無い場合は区切り行なしとして扱い、データ行の評価は続ける。
 */
function firstTable(
  lines: readonly string[],
): { header: string[]; separatorCells: string[] | null; rows: string[][] } | null {
  const start = lines.findIndex((line) => splitTableRow(line).length > 1);
  if (start < 0) return null;
  const block: string[] = [];
  for (const line of lines.slice(start)) {
    if (line.trim() === "") break;
    block.push(line);
  }
  const parsed = block.map(splitTableRow);
  const second = parsed[1];
  const hasSeparator = second !== undefined && isTableSeparatorRow(second);
  return {
    header: parsed[0] ?? [],
    separatorCells: hasSeparator ? second : null,
    rows: hasSeparator ? parsed.slice(2) : parsed.slice(1),
  };
}

/** 固定する AC 表の見出し（名前と順序）。 */
const EXPECTED_AC_HEADER: readonly string[] = [
  "AC ID",
  "観点",
  "条件（Given / When）",
  "観測可能な結果（Then）",
  "推奨テストレベル",
];

/** コード例に含む表や見出しを文書構造として扱わない。 */
function removeFencedCodeBlocks(lines: readonly string[]): string[] {
  const kept: string[] = [];
  let fence = "";
  for (const line of lines) {
    const marker = /^ {0,3}(`{3,}|~{3,})/.exec(line);
    if (!fence) {
      if (marker) fence = marker[1];
      else kept.push(/^(?: {4}|\t)/.test(line) ? "" : line);
    } else if (
      marker?.[1].startsWith(fence) &&
      line.slice(marker[0].length).trim() === ""
    ) {
      fence = "";
      kept.push("");
    }
  }
  return kept;
}

/**
 * 登録済み UseCase 文書1件の固有検査を行う。AC ID の一意性は文書内のみで判定する。
 * 参照値そのものの実在検査は `validateConceptData` が担当する。
 */
export function validateUseCaseDocument(root: string, rel: string): string[] {
  const problems: string[] = [];
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) return problems;
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) return problems;
  if (parsed.data.type !== "UseCase") {
    problems.push(`${rel}: use-cases 配下の文書の type は UseCase である必要があります`);
    return problems;
  }
  const bodyLines = removeFencedCodeBlocks(normalizeNewlines(parsed.body).split("\n"));
  const requiresTerms =
    parsed.data.status === "stable" && /\/use-cases\/(?:01-corporation|02-store|03-staff)\//.test(rel);
  if (
    requiresTerms &&
    !directSectionLines(
      bodyLines.join("\n").replace(/<!--[\s\S]*?(?:-->|$)/g, "").split("\n"),
      (text) => text === "用語",
    ).some((line) => /^- `[^`]+`$/.test(line.trim()))
  ) {
    problems.push(`${rel}: 「用語」セクションに業務語を1件以上記載してください`);
  }
  const headingTexts = bodyLines
    .map(parseHeading)
    .filter((heading): heading is { level: number; text: string } => heading !== null)
    .map((heading) => heading.text);
  for (const keyword of USECASE_REQUIRED_SECTION_KEYWORDS) {
    if (!headingTexts.some((text) => text.includes(keyword))) {
      problems.push(`${rel}: 必須セクション「${keyword}」を含む見出しが不足しています`);
    }
  }
  const requiresCorrespondence = parsed.data.status !== "draft";
  const hasCorrespondenceHeading = headingTexts.some(
    (text) => text.includes("AC") && text.includes("TC") && text.includes("対応"),
  );
  if (requiresCorrespondence && !hasCorrespondenceHeading) {
    problems.push(`${rel}: 必須セクション「AC–TC 対応」を含む見出しが不足しています`);
  }
  const acTable = firstTable(directSectionLines(bodyLines, (text) => text.includes("受入条件")));
  const acIds: string[] = [];
  const seenAcIds = new Set<string>();
  if (acTable === null) {
    problems.push(`${rel}: 受入条件の AC 表が不足しています`);
  } else {
    if (acTable.header.length !== 5) {
      problems.push(
        `${rel}: AC 表は固定5列である必要があります（${acTable.header.length}列）`,
      );
    } else if (
      acTable.header.some((cell, index) => cell !== EXPECTED_AC_HEADER[index])
    ) {
      problems.push(
        `${rel}: AC 表の見出しは「${EXPECTED_AC_HEADER.join(" / ")}」の固定順である必要があります`,
      );
    }
    if (acTable.separatorCells === null) {
      problems.push(`${rel}: AC 表の区切り行が不足しています`);
    } else if (acTable.separatorCells.length !== 5) {
      problems.push(
        `${rel}: AC 表の区切り行は5列である必要があります（${acTable.separatorCells.length}列）`,
      );
    }
    if (acTable.rows.length === 0) {
      problems.push(`${rel}: AC 表が空です`);
    }
    for (const row of acTable.rows) {
      if (row.length !== acTable.header.length) {
        problems.push(`${rel}: AC 表の行「${row[0] ?? ""}」の列数が見出しと一致しません`);
        continue;
      }
      const acId = row[0] ?? "";
      if (row.slice(1).some((cell) => cell === "")) {
        problems.push(`${rel}: AC 表の行 ${acId} に空欄があります`);
      }
      if (!AC_ID_PATTERN.test(acId)) {
        problems.push(`${rel}: AC ID「${acId}」の形式が不正です（AC-## 形式）`);
        continue;
      }
      if (seenAcIds.has(acId)) {
        problems.push(`${rel}: AC ID ${acId} が重複しています`);
        continue;
      }
      seenAcIds.add(acId);
      acIds.push(acId);
    }
  }
  const correspondenceTable = firstTable(
    sectionLines(
      bodyLines,
      (text) => text.includes("AC") && text.includes("TC") && text.includes("対応"),
    ),
  );
  if (correspondenceTable === null) {
    if (requiresCorrespondence || hasCorrespondenceHeading) {
      problems.push(`${rel}: AC–TC 対応表が不足しています`);
    }
  } else {
    const expected = ["AC ID", "TC ID", "テストファイル・ケース名", "検証状態"];
    if (
      correspondenceTable.header.length !== expected.length ||
      correspondenceTable.header.some((cell, index) => cell !== expected[index]) ||
      correspondenceTable.separatorCells?.length !== expected.length
    ) {
      problems.push(`${rel}: AC–TC 対応表には所定の4列の見出しと区切り行が必要です`);
    }
    const correspondenceIds = new Set<string>();
    for (const row of correspondenceTable.rows) {
      if (row.length !== expected.length) {
        problems.push(`${rel}: AC–TC 対応表の行「${row[0] ?? ""}」は4列である必要があります`);
        continue;
      }
      const acId = row[0] ?? "";
      const tcId = row[1] ?? "";
      if (!AC_ID_PATTERN.test(acId)) {
        problems.push(`${rel}: AC ID「${acId}」の形式が不正です（AC-## 形式）`);
      } else {
        correspondenceIds.add(acId);
        if (acTable !== null && !acIds.includes(acId)) {
          problems.push(`${rel}: 対応表の AC ID ${acId} に対応する AC 行が不足しています`);
        }
      }
      if (!TC_ID_PATTERN.test(tcId)) {
        problems.push(`${rel}: TC ID「${tcId}」の形式が不正です（TC-## 形式）`);
      }
      if ((row[2] ?? "").trim() === "") {
        problems.push(
          `${rel}: AC–TC 対応表の行 ${acId} / ${tcId} のテストファイル・ケース名が空です`,
        );
      }
      if ((row[3] ?? "").trim() === "") {
        problems.push(`${rel}: AC–TC 対応表の行 ${acId} / ${tcId} の検証状態が空です`);
      }
    }
    for (const acId of acIds) {
      if (requiresCorrespondence && !correspondenceIds.has(acId)) {
        problems.push(`${rel}: AC ID ${acId} に対応する TC 行が不足しています`);
      }
    }
  }
  return problems;
}

/**
 * `use-cases` 配下の再帰スキャンで見つかる文書は必須登録とし、登録済み文書には
 * `validateUseCaseDocument` の固有検査を適用する。
 */
export function validateUseCaseDocs(root: string): string[] {
  const problems: string[] = [];
  const discovered = findUseCaseDocs(root);
  const registered = new Set(TARGET_DOCS);
  for (const rel of discovered) {
    if (!registered.has(rel)) {
      problems.push(`${rel}: use-cases 配下の文書は TARGET_DOCS への必須登録が必要です`);
      continue;
    }
    problems.push(...validateUseCaseDocument(root, rel));
  }
  return problems;
}

function readConceptMeta(root: string, rel: string): ConceptMeta {
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) {
    throw new Error(`${rel}: 移行対象文書が存在しません`);
  }
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) {
    throw new Error(`${rel}: ${parsed.error}`);
  }
  const { type, title, description, status } = parsed.data;
  if (
    typeof type !== "string" ||
    typeof title !== "string" ||
    typeof description !== "string" ||
    typeof status !== "string"
  ) {
    throw new Error(`${rel}: type / title / description / status は文字列である必要があります`);
  }
  return { type, title, description, status };
}

function dirTitle(dirRel: string): string {
  return DIR_TITLES[dirRel] ?? path.posix.basename(dirRel);
}

/** 対象文書のあるディレクトリとその祖先（バンドルルートまで）を順序付けして返す。 */
function indexDirs(): string[] {
  const dirs = new Set<string>();
  for (const rel of TARGET_DOCS) {
    let dir = path.posix.dirname(rel);
    for (;;) {
      dirs.add(dir);
      if (dir === BUNDLE_DIR) break;
      dir = path.posix.dirname(dir);
    }
  }
  return [...dirs].sort();
}

function transitiveDocCount(dirRel: string): number {
  const prefix = `${dirRel}/`;
  return TARGET_DOCS.filter((rel) => rel.startsWith(prefix)).length;
}

function childIndexDirs(dirRel: string, allDirs: string[]): string[] {
  return allDirs.filter((dir) => path.posix.dirname(dir) === dirRel).sort();
}

/** リンクテキストを Markdown の構造を壊さない形にエスケープする。 */
function escapeLinkText(text: string): string {
  return text
    .replaceAll("\n", " ")
    .replaceAll("\\", "\\\\")
    .replaceAll("[", "\\[")
    .replaceAll("]", "\\]");
}

/** リンク先説明を Markdown の構造を壊さない形にエスケープする。 */
function escapeDescriptionText(text: string): string {
  return text.replaceAll("\n", " ").replaceAll("\\", "\\\\");
}

function renderEntriesSection(
  dirRel: string,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
): string[] {
  const lines: string[] = [];
  const directDocs = TARGET_DOCS.filter((rel) => path.posix.dirname(rel) === dirRel).sort();
  if (directDocs.length > 0) {
    lines.push("## 文書", "");
    for (const rel of directDocs) {
      const meta = metas.get(rel);
      if (!meta) throw new Error(`${rel}: メタデータを取得できません`);
      lines.push(
        `* [${escapeLinkText(meta.title)}](${path.posix.basename(rel)}) - ${escapeDescriptionText(meta.description)}`,
      );
    }
    lines.push("");
  }
  const children = childIndexDirs(dirRel, allDirs);
  if (children.length > 0) {
    lines.push("## 子索引", "");
    for (const child of children) {
      lines.push(
        `* [${dirTitle(child)}](${path.posix.basename(child)}/index.md) - 文書 ${transitiveDocCount(child)} 件を含む索引`,
      );
    }
    lines.push("");
  }
  return lines;
}

const GENERATED_COMMENT = "<!-- generated: pnpm gen:docs-index。直接編集しないでください。 -->";

function renderSubdirectoryIndex(
  dirRel: string,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
): string {
  const lines = [
    `# ${dirTitle(dirRel)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(dirRel, metas, allDirs),
  ];
  return `${lines.join("\n").trimEnd()}\n`;
}

function renderRootIndex(
  existing: string | null,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
): string {
  const parsed = existing === null ? null : parseFrontmatter(existing);
  if (parsed && !parsed.ok) throw new Error(`${ROOT_INDEX_PATH}: ${parsed.error}`);
  const frontmatterRaw = parsed?.ok
    ? parsed.data.okf_version === undefined
      ? `okf_version: "0.3"\n${parsed.raw}`
      : parsed.raw
    : DEFAULT_ROOT_FRONTMATTER;
  const bodyLines = [
    `# ${dirTitle(BUNDLE_DIR)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(BUNDLE_DIR, metas, allDirs),
  ];
  const body = `${bodyLines.join("\n").trimEnd()}\n`;
  return `---\n${frontmatterRaw}\n---\n\n${body}`;
}

/**
 * 索引ファイル群の内容を決定論的にレンダリングする。
 * 対象文書のあるディレクトリとその祖先だけを対象とし、対象外ディレクトリの索引は生成しない。
 * 戻り値はリポジトリ相対パスをキーとするマップ（パス順）。
 */
export function renderDocsIndexes(root: string): Map<string, string> {
  const metas = new Map<string, ConceptMeta>();
  for (const rel of TARGET_DOCS) {
    metas.set(rel, readConceptMeta(root, rel));
  }
  const allDirs = indexDirs();
  const rendered = new Map<string, string>();
  for (const dirRel of allDirs) {
    if (dirRel === BUNDLE_DIR) {
      const absolute = path.join(root, ROOT_INDEX_PATH);
      const existing = existsSync(absolute) ? readFileSync(absolute, "utf8") : null;
      rendered.set(ROOT_INDEX_PATH, normalizeContent(renderRootIndex(existing, metas, allDirs)));
    } else {
      rendered.set(
        `${dirRel}/index.md`,
        normalizeContent(renderSubdirectoryIndex(dirRel, metas, allDirs)),
      );
    }
  }
  return new Map([...rendered.entries()].sort(([a], [b]) => a.localeCompare(b)));
}

/** 索引ファイル群を生成・書き込み、書き込んだリポジトリ相対パスの一覧を返す。 */
export function generateDocsIndex({ root }: { root: string }): string[] {
  const rendered = renderDocsIndexes(root);
  const written: string[] = [];
  for (const [rel, content] of rendered) {
    const absolute = path.join(root, rel);
    mkdirSync(path.dirname(absolute), { recursive: true });
    writeFileSync(absolute, content, "utf8");
    written.push(rel);
  }
  return written;
}

/** 生成索引と実ファイルの差分を検出する。ファイルは書き換えない。 */
export function findStaleIndexes(root: string): string[] {
  let expected: Map<string, string>;
  try {
    expected = renderDocsIndexes(root);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return [`索引を生成できません: ${message}`];
  }
  const problems: string[] = [];
  for (const [rel, content] of expected) {
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) {
      problems.push(`${rel}: 索引が存在しません（pnpm gen:docs-index を実行してください）`);
      continue;
    }
    const actual = normalizeContent(readFileSync(absolute, "utf8"));
    if (actual !== content) {
      problems.push(`${rel}: 索引が古いです（pnpm gen:docs-index を実行してください）`);
    }
  }
  return problems;
}

/**
 * OKF 文書検査（メタデータ・参照・未登録文書・UseCase 固有検査）を実行する。ファイルは書き換えない。
 * 索引の鮮度検査は `findStaleIndexes`（`generate-docs-index.mts --check`）が担当する。
 */
export function checkDocsOkf({ root }: { root: string }): string[] {
  return [
    ...validateTargetDocs(root),
    ...validateRootIndexFrontmatter(root),
    ...findUnregisteredConcepts(root),
    ...validateUseCaseDocs(root),
  ];
}

/** CLI の `--root <path>` / `--root=<path>` を解決する。 */
export function resolveRootArg(args: readonly string[], fallback: string): string {
  for (const [index, arg] of args.entries()) {
    if (arg === "--root" && args[index + 1]) return path.resolve(args[index + 1]);
    if (arg.startsWith("--root=")) return path.resolve(arg.slice("--root=".length));
  }
  return fallback;
}

function validateRootIndexFrontmatter(root: string): string[] {
  const absolute = path.join(root, ROOT_INDEX_PATH);
  if (!existsSync(absolute)) return [];
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) {
    return [
      `${ROOT_INDEX_PATH}: okf_version: "0.3" を持つフロントマターが必要です（${parsed.error}）`,
    ];
  }
  if (parsed.data.okf_version !== "0.3") {
    return [`${ROOT_INDEX_PATH}: okf_version は "0.3" である必要があります`];
  }
  return [];
}

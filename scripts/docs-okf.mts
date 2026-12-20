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

/** `01-organization` 配下で Phase 1 の移行対象外として明示管理する文書。 */
export const EXCLUDED_01_ORG_DOCS: ReadonlySet<string> = new Set([
  "docs/pharmacy/01-organization/organization.md",
  "docs/pharmacy/01-organization/cross-cutting-issues.md",
  "docs/pharmacy/01-organization/doc-impl-gap-review.md",
]);

/**
 * コンテキスト（領域）間の許可する `sources` 依存方向。
 * まず `01-organization` を最上流（他領域への依存なし）として固定し、
 * 02〜08 を OKF 移行する際は下流→上流のみをここへ追加する。
 */
export const ALLOWED_CONTEXT_DEPENDENCIES: Readonly<Record<string, readonly string[]>> = {
  "01-organization": [],
};

/** Phase 1 の移行対象に含めない、`docs/pharmacy/` 直下の領域ディレクトリ（02〜08）。 */
export const NON_MIGRATED_DIRS: ReadonlySet<string> = new Set([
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
  const raw = match[1] ?? "";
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
  if (offset === undefined) return false;
  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59) return false;
  if (offset !== "Z" && offset !== "z") {
    const offsetHour = Number(offset.slice(1, 3));
    const offsetMinute = Number(offset.slice(4, 6));
    if (offsetHour > 23 || offsetMinute > 59) return false;
  }
  const leapYear = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const daysInMonth = [31, leapYear ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
  return day >= 1 && day <= (daysInMonth ?? 0);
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

/** 登録済み外部資料名（scripts/reference-sources.json の name）の一覧。 */
const referenceNameCache = new Map<string, ReadonlySet<string>>();

export function registeredReferenceNames(root: string): ReadonlySet<string> {
  const cached = referenceNameCache.get(root);
  if (cached) return cached;
  // 欠落・破損を空集合に握りつぶすと、全ての reference: 参照が「未登録」に見えて
  // 原因を誤認する。読めない場合はその旨を例外で伝える（#638 レビュー）。
  let parsed: unknown;
  try {
    parsed = JSON.parse(
      readFileSync(path.join(root, "scripts", "reference-sources.json"), "utf8"),
    );
  } catch (error) {
    throw new Error(
      `scripts/reference-sources.json を読めません: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
  if (!Array.isArray(parsed)) {
    throw new Error("scripts/reference-sources.json を読めません: 配列ではありません");
  }
  const names = new Set(
    parsed.flatMap((entry) =>
      isRecord(entry) && typeof entry.name === "string" ? [entry.name] : [],
    ),
  );
  referenceNameCache.set(root, names);
  return names;
}

/**
 * 外部参照の形式判定（#630）。
 * 外部資料は http(s) URL か `reference:<登録名>` のどちらかで書き、
 * スラッシュも拡張子もない裸の名前はタイプミスと区別できないため受け付けない。
 * 戻り値は問題の理由、問題がなければ null。内部パスらしい参照も null（実在検査は別）。
 */
export function externalRefProblem(root: string, reference: string): string | null {
  const scheme = /^([A-Za-z][A-Za-z0-9+.-]*):/.exec(reference)?.[1]?.toLowerCase();
  if (scheme === "reference") {
    const name = reference.slice("reference:".length).trim();
    let registered: ReadonlySet<string>;
    try {
      registered = registeredReferenceNames(root);
    } catch (error) {
      return error instanceof Error ? error.message : String(error);
    }
    return registered.has(name)
      ? null
      : "未登録の外部参照です（reference:<登録名> で登録済みの名前を指定してください）";
  }
  if (scheme !== undefined) {
    if (scheme !== "http" && scheme !== "https") {
      return "外部参照は http(s) URL か reference:<登録名> で指定してください";
    }
    let url: URL;
    try {
      url = new URL(reference);
    } catch {
      return "有効な外部 URL ではありません";
    }
    return url.hostname ? null : "有効な外部 URL ではありません";
  }
  if (!PATH_LIKE.test(reference)) {
    return "未登録の外部参照です（裸の外部資料名は使えません。http(s) URL か reference:<登録名> で指定してください）";
  }
  return null;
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
  const anchor = path.join(root, BUNDLE_DIR);
  const startsAtAnchor = reference.startsWith("/");
  const directory = startsAtAnchor ? anchor : path.dirname(path.join(root, fromRel));
  // 同名のローカル項目がある裸の名前はファイル参照として検査し、それ以外は外部参照の形式を要求する。
  const localName =
    !PATH_LIKE.test(reference) &&
    readdirSync(directory).some((name) => name.toLowerCase() === reference.toLowerCase());
  if (!localName) {
    const problem = externalRefProblem(root, reference);
    if (problem !== null) {
      reject(problem);
      return;
    }
    if (URI_SCHEME.test(reference)) return;
  }
  const rawPath = (reference.split(/[?#]/, 1)[0] ?? "").replace(/^\//, "");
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
    if (segments.length > 3 && NON_MIGRATED_DIRS.has(segments[2] ?? "")) continue;
    const filename = segments[segments.length - 1]?.toLowerCase() ?? "";
    if (RESERVED_FILENAMES.has(filename) || EXCLUDED_FILENAMES.has(filename)) continue;
    if (rel.startsWith(DIRECTION_SCOPE_PREFIX)) {
      if (EXCLUDED_01_ORG_DOCS.has(rel)) continue;
      problems.push(
        `${rel}: 01-organization 配下の未登録文書です。TARGET_DOCS への登録または対象外リストの更新が必要です`,
      );
      continue;
    }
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
      if (!segments.includes("use-cases")) {
        // use-cases 配下でない文書は、TARGET_DOCS へ編入済みの UseCase だけを対象にする。
        if (!TARGET_DOCS.includes(rel)) return false;
        const parsed = parseFrontmatter(readFileSync(path.join(root, rel), "utf8"));
        if (!parsed.ok || parsed.data.type !== "UseCase") return false;
      }
      // 未移行領域（02〜08）は対象外。ただし TARGET_DOCS へ編入済みの文書は
      // 移行済みとして E2E 対応検査の対象に含める（注記を付けても付けなくても詰まる形を避ける）。
      if (
        segments.length > 3 &&
        NON_MIGRATED_DIRS.has(segments[2] ?? "") &&
        !TARGET_DOCS.includes(rel)
      ) {
        return false;
      }
      const filename = segments[segments.length - 1]?.toLowerCase() ?? "";
      return !RESERVED_FILENAMES.has(filename) && !EXCLUDED_FILENAMES.has(filename);
    })
    .sort();
}

function parseHeading(line: string): { level: number; text: string } | null {
  const match = /^(#{1,6})\s+(.+?)\s*$/.exec(line);
  if (!match) return null;
  return { level: match[1]?.length ?? 0, text: match[2] ?? "" };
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
  const startLevel = parseHeading(lines[start] ?? "")?.level ?? 1;
  const collected: string[] = [];
  for (const line of lines.slice(start + 1)) {
    const heading = parseHeading(line);
    if (heading !== null && heading.level <= startLevel) break;
    collected.push(line);
  }
  return collected;
}

/** コード例に含む表や見出しを文書構造として扱わない。 */
function removeFencedCodeBlocks(lines: readonly string[]): string[] {
  const kept: string[] = [];
  let fence = "";
  for (const line of lines) {
    const marker = /^ {0,3}(`{3,}|~{3,})/.exec(line);
    if (!fence) {
      if (marker) fence = marker[1] ?? "";
      else kept.push(/^(?: {4}|\t)/.test(line) ? "" : line);
    } else if (
      marker?.[1]?.startsWith(fence) &&
      line.slice(marker[0].length).trim() === ""
    ) {
      fence = "";
      kept.push("");
    }
  }
  return kept;
}

/**
 * 受入条件セクションに期待結果の実質的な記載があるかを判定する。
 * 表の見出しのみ・区切り行のみ・水平線・空の箇条書きは記載として扱わない。
 */
function hasExpectedResultLines(lines: string[]): boolean {
  let inTable = false;
  let tableDataStarted = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed === "" || parseHeading(line) !== null) continue;
    // 水平線は記載として扱わない
    if (/^[-*_]{3,}$/.test(trimmed.replace(/\s/g, ""))) {
      inTable = false;
      tableDataStarted = false;
      continue;
    }
    if (trimmed.startsWith("|")) {
      const cells = trimmed.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      if (cells.every((c) => c === "")) continue;
      // 区切り行（| --- | --- |）以降をデータ行とする
      if (cells.every((c) => /^:?-{1,}:?$/.test(c))) {
        tableDataStarted = true;
        inTable = true;
        continue;
      }
      if (inTable && tableDataStarted) return true;
      // 区切り前の行は表の見出しとして扱い、記載には数えない
      inTable = true;
      continue;
    }
    inTable = false;
    tableDataStarted = false;
    // 空の箇条書きは記載として扱わない
    if (/^[-*+](\s+\[[ xX]\])?\s*$/.test(trimmed)) continue;
    return true;
  }
  return false;
}

/**
 * 登録済み UseCase 文書1件の固有検査を行う。
 * 受入条件には期待結果の記載を必須とするが、形式（自然文・箇条書き・表）は問わない。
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
  const headingTexts = bodyLines
    .map(parseHeading)
    .filter((heading): heading is { level: number; text: string } => heading !== null)
    .map((heading) => heading.text);
  for (const keyword of USECASE_REQUIRED_SECTION_KEYWORDS) {
    if (!headingTexts.some((text) => text.includes(keyword))) {
      problems.push(`${rel}: 必須セクション「${keyword}」を含む見出しが不足しています`);
    }
  }
  const commentStrippedLines = bodyLines
    .join("\n")
    .replace(/<!--[\s\S]*?(?:-->|$)/g, "")
    .split("\n");
  const hasExpectedResults = hasExpectedResultLines(
    sectionLines(commentStrippedLines, (text) => text.includes("受入条件")),
  );
  if (!hasExpectedResults) {
    problems.push(
      `${rel}: 受入条件（期待結果）が不足しています（自然文・箇条書き・表で期待結果を記載してください）`,
    );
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

/**
 * `sources` の依存方向ルール（Issue #453 Phase 1）の適用範囲。
 * 共通用語集と `01-organization` 配下の登録文書だけを対象とし、
 * `Workflow` と 02〜08 の文書は後続フェーズに委ねる。
 */
const COMMON_GLOSSARY_REL = "docs/pharmacy/glossary.md";
const DIRECTION_SCOPE_PREFIX = "docs/pharmacy/01-organization/";

function isDirectionScoped(rel: string): boolean {
  return rel === COMMON_GLOSSARY_REL || rel.startsWith(DIRECTION_SCOPE_PREFIX);
}

/** `docs/pharmacy/<NN-context>/...` から領域ディレクトリ名を返す（共通文書は `null`）。 */
function contextNameOf(rel: string): string | null {
  const segments = rel.split("/");
  if (segments.length <= 3 || segments[0] !== "docs" || segments[1] !== "pharmacy") {
    return null;
  }
  const name = segments[2];
  return name !== undefined && /^\d{2}-/.test(name) ? name : null;
}

/** 参照元 `type` から許可する内部参照先の `type`（領域 Glossary は共通 Glossary のみに限定する）。 */
function allowedSourceTypes(fromRel: string, fromType: string): readonly string[] | null {
  if (fromRel === COMMON_GLOSSARY_REL) return [];
  switch (fromType) {
    case "Glossary":
      return ["Glossary"];
    case "DomainContract":
      return ["Glossary"];
    case "DomainModel":
      return ["Glossary", "DomainContract", "DomainModel"];
    case "UseCase":
      return ["DomainModel", "DomainContract"];
    default:
      return null;
  }
}

/**
 * 内部 `sources` 参照をリポジトリ相対の POSIX パスへ解決する。
 * 外部 URL・`reference:<登録名>`・解決できない参照は `null`（方向検査の対象外）を返す。
 * 実在検査自体は `validateConceptData` が担当する。
 */
export function resolveSourceTarget(root: string, fromRel: string, resource: string): string | null {
  const reference = resource.trim();
  if (reference === "" || /^[A-Za-z]:/.test(reference) || URI_SCHEME.test(reference)) {
    return null;
  }
  const rawPath = reference.split(/[?#]/, 1)[0] ?? "";
  const fromDirRel = path.posix.dirname(fromRel);
  // 拡張子もスラッシュもない名前は外部参照として扱う（同名ファイルがある場合を除く。形式検査は validateRef）。
  if (!PATH_LIKE.test(rawPath)) {
    const candidate = path.posix.join(fromDirRel, rawPath);
    if (!existsSync(path.join(root, candidate))) return null;
  }
  let joined: string;
  if (rawPath.startsWith("/")) {
    joined = path.posix.join(BUNDLE_DIR, rawPath.replace(/^\//, ""));
  } else {
    joined = path.posix.join(fromDirRel, rawPath);
  }
  const decoded = joined
    .split("/")
    .map((segment) => {
      try {
        return decodeURIComponent(segment);
      } catch {
        return segment;
      }
    })
    .join("/");
  const normalized = path.posix.normalize(decoded);
  if (normalized === ".." || normalized.startsWith("../") || path.posix.isAbsolute(normalized)) {
    return null;
  }
  return normalized;
}

interface DirectionDoc {
  type: string;
  status: string;
  /** 解決済み内部参照先（リポジトリ相対 POSIX パス）。重複は除く。 */
  targets: string[];
}

function readDirectionDoc(root: string, rel: string): DirectionDoc | null {
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) return null;
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) return null;
  const { type, status } = parsed.data;
  if (typeof type !== "string" || typeof status !== "string") return null;
  const targets: string[] = [];
  if (parsed.data.sources !== undefined) {
    for (const entry of asList(parsed.data.sources)) {
      if (!isRecord(entry) || typeof entry.resource !== "string") continue;
      const target = resolveSourceTarget(root, rel, entry.resource);
      if (target !== null && !targets.includes(target)) targets.push(target);
    }
  }
  return { type, status, targets };
}

/**
 * 登録済み文書の `sources` 依存グラフに、許可しない方向・循環・自己参照がないかを検査する。
 * 安定版 UseCase に DomainModel への参照が1件以上あることも求める（draft は参照の記載があれば方向検査のみ行う）。
 */
export function validateSourceDirections(root: string): string[] {
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of TARGET_DOCS) {
    if (!isDirectionScoped(rel)) continue;
    const doc = readDirectionDoc(root, rel);
    if (doc !== null) docs.set(rel, doc);
  }

  for (const [rel, doc] of docs) {
    const allowed = allowedSourceTypes(rel, doc.type);
    if (allowed === null) continue;
    let hasModelTarget = false;
    for (const target of doc.targets) {
      if (target === rel) {
        problems.push(`${rel}: sources の参照 ${target} は自己参照です`);
        continue;
      }
      const fromContext = contextNameOf(rel);
      const targetContext = contextNameOf(target);
      if (fromContext !== null && targetContext !== null && fromContext !== targetContext) {
        const allowedContexts = ALLOWED_CONTEXT_DEPENDENCIES[fromContext];
        if (allowedContexts !== undefined && !allowedContexts.includes(targetContext)) {
          problems.push(
            `${rel}: sources の参照 ${target}（領域 ${targetContext}）は領域 ${fromContext} から許可されていません`,
          );
          continue;
        }
      }
      const targetDoc = docs.get(target);
      // 登録済み文書でない参照先は型判定できないため、実在検査（validateConceptData）に委ねる。
      if (targetDoc === undefined) continue;
      if (targetDoc.type === "DomainModel") hasModelTarget = true;
      const permitted =
        allowed.includes(targetDoc.type) &&
        // 領域用語集が参照できる Glossary は共通用語集に限る。
        !(doc.type === "Glossary" && target !== COMMON_GLOSSARY_REL);
      if (!permitted) {
        problems.push(
          `${rel}: sources の参照 ${target}（${targetDoc.type}）は ${doc.type} から許可されていません`,
        );
      }
    }
    if (doc.type === "UseCase" && doc.status === "stable" && !hasModelTarget) {
      problems.push(
        `${rel}: 安定版 UseCase は DomainModel への sources 参照が1件以上必要です`,
      );
    }
  }

  // 循環検出（表記ゆれは解決済みパスで同一ノードに正規化される）。
  const state = new Map<string, "visiting" | "done">();
  const stack: string[] = [];
  const visit = (rel: string): void => {
    state.set(rel, "visiting");
    stack.push(rel);
    for (const target of docs.get(rel)?.targets ?? []) {
      if (!docs.has(target) || target === rel) continue;
      if (state.get(target) === "visiting") {
        const cycle = [...stack.slice(stack.indexOf(target)), target];
        problems.push(`${cycle.join(" → ")}: sources の参照が循環しています`);
      } else if (!state.has(target)) {
        visit(target);
      }
    }
    stack.pop();
    state.set(rel, "done");
  };
  for (const rel of docs.keys()) {
    if (!state.has(rel)) visit(rel);
  }

  return problems;
}

/** CommonMark 準拠で複数バッククォートを含むインラインコードスパンを除去する。 */
function stripInlineCodeSpans(line: string): string {
  let result = "";
  let i = 0;
  while (i < line.length) {
    if (line[i] === "`") {
      let tickCount = 0;
      while (i + tickCount < line.length && line[i + tickCount] === "`") {
        tickCount++;
      }
      const delimiter = "`".repeat(tickCount);
      let searchPos = i + tickCount;
      let closeIdx = -1;
      while (searchPos < line.length) {
        const candidate = line.indexOf(delimiter, searchPos);
        if (candidate === -1) break;
        const beforeIsTick = candidate > 0 && line[candidate - 1] === "`";
        const afterIsTick =
          candidate + tickCount < line.length && line[candidate + tickCount] === "`";
        if (!beforeIsTick && !afterIsTick) {
          closeIdx = candidate;
          break;
        }
        searchPos = candidate + 1;
      }
      if (closeIdx !== -1) {
        i = closeIdx + tickCount;
        continue;
      }
      result += delimiter;
      i += tickCount;
      continue;
    }
    result += line[i];
    i++;
  }
  return result;
}

/** Markdown 参照リンクのラベルを正規化する。 */
function normalizeRefLabel(label: string): string {
  return label.trim().replace(/\s+/g, " ").toLowerCase();
}

/** 本文リンクのパスをリポジトリ相対 POSIX パスへ解決する。リポジトリ外・ドライブ指定は null。 */
function resolveBodyLinkTarget(fromRel: string, rawPath: string): string | null {
  if (/^[A-Za-z]:/.test(rawPath)) {
    return null;
  }
  const fromDirRel = path.posix.dirname(fromRel);
  const joined = rawPath.startsWith("/")
    ? path.posix.join(BUNDLE_DIR, rawPath.replace(/^\//, ""))
    : path.posix.join(fromDirRel, rawPath);
  const decoded = joined
    .split("/")
    .map((segment) => {
      try {
        return decodeURIComponent(segment);
      } catch {
        return segment;
      }
    })
    .join("/");
  const normalized = path.posix.normalize(decoded);
  if (normalized === ".." || normalized.startsWith("../") || path.posix.isAbsolute(normalized)) {
    return null;
  }
  return normalized;
}

/**
 * `01-organization` 配下の登録文書について、本文中の内部 Markdown リンクを検査する。
 * 1. リンク先ファイルの実在（リンク切れ検出）
 * 2. UseCase 本文から DomainModel / DomainContract へのリンクが `sources` に記載されていること
 */
export function validateBodyLinks(root: string): string[] {
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of TARGET_DOCS) {
    if (!isDirectionScoped(rel)) continue;
    const doc = readDirectionDoc(root, rel);
    if (doc !== null) docs.set(rel, doc);
  }

  const refDefPattern =
    /^\s{0,3}\[([^\]]+)\]:\s*(?:<([^>\r\n]+)>|([^\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*$/;
  const inlineLinkPattern =
    /(?<!!)\[[^\]]*\]\(\s*(?:<([^>\r\n]+)>|([^)\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)/g;
  const refLinkPattern = /(?<!!)\[([^\]]*)\]\[([^\]]*)\]/g;

  for (const [rel, doc] of docs) {
    if (!rel.startsWith(DIRECTION_SCOPE_PREFIX)) continue;
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) continue;
    const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
    if (!parsed.ok) continue;
    const bodyLines = removeFencedCodeBlocks(normalizeNewlines(parsed.body).split("\n"));
    const sourceSet = new Set(doc.targets);
    const seenMissingSources = new Set<string>();
    const seenBroken = new Set<string>();

    // 先に参照リンク定義行（[ref]: target）を収集する。
    const refDefs = new Map<string, string>();
    const contentLines: string[] = [];
    for (const line of bodyLines) {
      const defMatch = refDefPattern.exec(line);
      if (defMatch !== null) {
        const label = normalizeRefLabel(defMatch[1] ?? "");
        const target = (defMatch[2] ?? defMatch[3] ?? "").trim();
        if (label !== "" && target !== "" && !refDefs.has(label)) {
          refDefs.set(label, target);
        }
        continue;
      }
      contentLines.push(line);
    }

    const rawTargets: string[] = [];
    for (const line of contentLines) {
      // インラインコード内の例示リンクは除外する（複数バッククォート対応）。
      const stripped = stripInlineCodeSpans(line);
      for (const match of stripped.matchAll(inlineLinkPattern)) {
        rawTargets.push((match[1] ?? match[2] ?? "").trim());
      }
      for (const match of stripped.matchAll(refLinkPattern)) {
        const label = normalizeRefLabel((match[2] !== "" ? match[2] : match[1]) ?? "");
        const target = refDefs.get(label);
        if (target !== undefined) {
          rawTargets.push(target);
        }
      }
    }
    // 本文から参照されていない定義行もリンク切れ検査の対象に含める。
    for (const target of refDefs.values()) {
      rawTargets.push(target);
    }

    for (const raw of rawTargets) {
      if (raw === "" || raw.startsWith("#") || URI_SCHEME.test(raw)) {
        continue;
      }
      const rawPath = raw.split(/[?#]/, 1)[0] ?? "";
      if (rawPath === "") continue;
      const resolved = resolveBodyLinkTarget(rel, rawPath);
      if (resolved === null) {
        if (!seenBroken.has(raw)) {
          seenBroken.add(raw);
          problems.push(`${rel}: 本文リンク ${raw} はリポジトリ外または解決不能なパスです`);
        }
        continue;
      }
      if (!existsSync(path.join(root, resolved))) {
        if (!seenBroken.has(resolved)) {
          seenBroken.add(resolved);
          problems.push(`${rel}: 本文リンク ${raw}（解決先 ${resolved}）が存在しません`);
        }
        continue;
      }
      if (doc.type === "UseCase") {
        const targetDoc = docs.get(resolved);
        if (
          targetDoc !== undefined &&
          (targetDoc.type === "DomainModel" || targetDoc.type === "DomainContract") &&
          !sourceSet.has(resolved) &&
          !seenMissingSources.has(resolved)
        ) {
          seenMissingSources.add(resolved);
          problems.push(
            `${rel}: 本文で参照している ${resolved}（${targetDoc.type}）が sources に記載されていません`,
          );
        }
      }
    }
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
    ...validateSourceDirections(root),
    ...validateBodyLinks(root),
  ];
}

/** CLI の `--root <path>` / `--root=<path>` を解決する。 */
export function resolveRootArg(args: readonly string[], fallback: string): string {
  for (const [index, arg] of args.entries()) {
    const next = args[index + 1];
    if (arg === "--root" && next) return path.resolve(next);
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

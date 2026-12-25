import {
  existsSync,
  lstatSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  realpathSync,
  statSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import { parse } from "yaml";

/** 既定の OKF 設定ファイルパス（リポジトリルート相対）。 */
export const DEFAULT_OKF_CONFIG_PATH = ".agents/config/okf.config.json";

const DRIVE_LETTER_RE = /^[A-Za-z]:/;

/** OKF 文書検査・索引・カタログ・進捗生成の共通設定。 */
export interface OkfConfig {
  bundleDir: string;
  rootIndexPath: string;
  commonGlossaryPath: string;
  targetDocs: readonly string[];
  allowedTypes: readonly string[];
  allowedStatuses: readonly string[];
  strictScopeDir: string | null;
  excludedDocs: ReadonlySet<string>;
  nonMigratedDirs: ReadonlySet<string>;
  allowedContextDependencies: Readonly<Record<string, readonly string[]>>;
  directionScopePrefix: string | null;
  dirTitles: Readonly<Record<string, string>>;
  defaultRootFrontmatter: {
    okfVersion: string;
    title: string;
    description: string;
  };
  referenceManifestPath: string;
  referenceDir: string;
  referenceScanDir?: string;
  e2eDir: string;
  e2eExcludedSpecs: readonly string[];
  usecaseCatalogPath: string;
  usecaseCatalogIntro: string;
  migrationTargetsPath: string;
  migrationProgressPath: string;
}

/** 汎用デフォルトの文書種別（設定で未指定の場合のみ使用）。 */
export const DEFAULT_ALLOWED_TYPES: readonly string[] = [
  "DomainModel",
  "DomainContract",
  "Workflow",
  "Glossary",
  "UseCase",
];

/** 汎用デフォルトの文書ステータス（設定で未指定の場合のみ使用）。 */
export const DEFAULT_ALLOWED_STATUSES: readonly string[] = ["stable", "draft", "deprecated"];

/** 予約ファイル名（小文字）。Concept として扱わない。 */
const RESERVED_FILENAMES = new Set(["index.md", "log.md"]);

/** 移行対象外として明示的に除外するファイル名（小文字）。 */
const EXCLUDED_FILENAMES = new Set(["readme.md", "discussion-log.md"]);

function normalizePosixPath(relPath: string): string {
  return relPath.replaceAll("\\", "/");
}

/** 設定ファイルやその中のリポジトリ相対パスを検証・正規化する。 */
export function validateOkfRelativePath(value: unknown, fieldName: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(`${fieldName} は空でない相対パス文字列で指定してください。`);
  }
  if (value.includes("\\")) {
    throw new Error(`${fieldName} にバックスラッシュは使用できません: ${value}`);
  }
  if (
    path.posix.isAbsolute(value) ||
    path.win32.isAbsolute(value) ||
    DRIVE_LETTER_RE.test(value)
  ) {
    throw new Error(`${fieldName} に絶対パスは使用できません: ${value}`);
  }
  if (value.split("/").includes("..")) {
    throw new Error(`${fieldName} がリポジトリ外を参照しています: ${value}`);
  }
  const normalized = path.posix.normalize(value).replace(/\/+$/, "");
  if (normalized === "" || normalized === "." || normalized === ".." || normalized.startsWith("../")) {
    throw new Error(`${fieldName} がリポジトリ外を参照しています: ${value}`);
  }
  return normalized;
}

function resolveInsideRoot(rootReal: string, relPath: string): string {
  const fullPath = path.resolve(rootReal, relPath);
  const relative = path.relative(rootReal, fullPath);
  if (relative === "" || relative.startsWith("..") || path.isAbsolute(relative)) {
    throw new Error(`パスがルート外を指しています: ${relPath}`);
  }
  const segments = normalizePosixPath(relative).split("/").filter(Boolean);
  let current = rootReal;
  for (const segment of segments) {
    current = path.join(current, segment);
    let stat;
    try {
      stat = lstatSync(current);
    } catch (error) {
      if (error instanceof Error && "code" in error && error.code === "ENOENT") {
        break;
      }
      throw error;
    }
    if (stat.isSymbolicLink()) {
      throw new Error(`シンボリックリンクは許可されていません: ${relPath}`);
    }
    const resolvedCurrent = realpathSync(current);
    const resolvedRel = path.relative(rootReal, resolvedCurrent);
    if (resolvedRel === "" || resolvedRel.startsWith("..") || path.isAbsolute(resolvedRel)) {
      throw new Error(`パスがルート外を指しています: ${relPath}`);
    }
  }
  return fullPath;
}

function readStringArrayField(
  record: Record<string, unknown>,
  key: string,
  required: boolean,
): string[] {
  const value = record[key];
  if (value === undefined) {
    if (required) throw new Error(`OKF 設定に必須項目 ${key} がありません。`);
    return [];
  }
  if (!Array.isArray(value) || value.some((item) => typeof item !== "string" || item.trim() === "")) {
    throw new Error(`OKF 設定の ${key} は空でない文字列配列である必要があります。`);
  }
  return value;
}

function readPathArrayField(
  record: Record<string, unknown>,
  key: string,
  required: boolean,
): string[] {
  return readStringArrayField(record, key, required).map((item, idx) =>
    validateOkfRelativePath(item, `${key}[${idx}]`),
  );
}

/** OKF 設定 JSON を読み込んで検証する。欠落・不正 JSON・不正パスは例外を投げる。 */
export function loadOkfConfig(
  root: string,
  configPath: string = DEFAULT_OKF_CONFIG_PATH,
): OkfConfig {
  const rootReal = realpathSync(path.resolve(root));
  const relConfigPath = validateOkfRelativePath(configPath, "configPath");
  const fullConfigPath = resolveInsideRoot(rootReal, relConfigPath);
  if (!existsSync(fullConfigPath)) {
    throw new Error(`OKF 設定ファイルが見つかりません: ${relConfigPath}`);
  }
  if (!lstatSync(fullConfigPath).isFile()) {
    throw new Error(`OKF 設定ファイルが通常ファイルではありません: ${relConfigPath}`);
  }
  let raw: unknown;
  try {
    raw = JSON.parse(readFileSync(fullConfigPath, "utf8")) as unknown;
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(`OKF 設定 JSON の解析に失敗しました (${relConfigPath}): ${detail}`);
  }
  if (!isRecord(raw)) {
    throw new Error(`OKF 設定 JSON はオブジェクトである必要があります: ${relConfigPath}`);
  }

  const bundleDir = validateOkfRelativePath(raw.bundleDir, "bundleDir");
  const rootIndexPath = validateOkfRelativePath(raw.rootIndexPath, "rootIndexPath");
  const commonGlossaryPath =
    raw.commonGlossaryPath === undefined
      ? path.posix.join(bundleDir, "glossary.md")
      : validateOkfRelativePath(raw.commonGlossaryPath, "commonGlossaryPath");
  const targetDocs = readPathArrayField(raw, "targetDocs", true);
  const allowedTypes =
    raw.allowedTypes === undefined
      ? [...DEFAULT_ALLOWED_TYPES]
      : readStringArrayField(raw, "allowedTypes", false);
  if (allowedTypes.length === 0) {
    throw new Error("OKF 設定の allowedTypes は 1 件以上必要です。");
  }
  const allowedStatuses =
    raw.allowedStatuses === undefined
      ? [...DEFAULT_ALLOWED_STATUSES]
      : readStringArrayField(raw, "allowedStatuses", false);
  if (allowedStatuses.length === 0) {
    throw new Error("OKF 設定の allowedStatuses は 1 件以上必要です。");
  }

  const strictScopeDir =
    raw.strictScopeDir === undefined || raw.strictScopeDir === null
      ? null
      : validateOkfRelativePath(raw.strictScopeDir, "strictScopeDir");
  const directionScopePrefixBase =
    raw.directionScopePrefix === undefined || raw.directionScopePrefix === null
      ? strictScopeDir
      : validateOkfRelativePath(raw.directionScopePrefix, "directionScopePrefix");
  const directionScopePrefix =
    directionScopePrefixBase !== null ? `${directionScopePrefixBase}/` : null;
  const excludedDocs = new Set(readPathArrayField(raw, "excludedDocs", false));
  const nonMigratedDirs = new Set(readStringArrayField(raw, "nonMigratedDirs", false));

  const allowedContextDependencies: Record<string, readonly string[]> = {};
  if (raw.allowedContextDependencies !== undefined) {
    if (!isRecord(raw.allowedContextDependencies)) {
      throw new Error("OKF 設定の allowedContextDependencies はオブジェクトである必要があります。");
    }
    for (const [key, value] of Object.entries(raw.allowedContextDependencies)) {
      if (!Array.isArray(value) || value.some((item) => typeof item !== "string")) {
        throw new Error(`allowedContextDependencies.${key} は文字列配列である必要があります。`);
      }
      allowedContextDependencies[key] = [...value];
    }
  }

  const dirTitles: Record<string, string> = {};
  if (raw.dirTitles !== undefined) {
    if (!isRecord(raw.dirTitles)) {
      throw new Error("OKF 設定の dirTitles はオブジェクトである必要があります。");
    }
    for (const [key, value] of Object.entries(raw.dirTitles)) {
      if (typeof value !== "string") {
        throw new Error(`dirTitles.${key} は文字列である必要があります。`);
      }
      dirTitles[validateOkfRelativePath(key, `dirTitles のキー (${key})`)] = value;
    }
  }

  let defaultRootFrontmatter = {
    okfVersion: "0.3",
    title: "文書索引",
    description: "移行対象文書の索引を示す。",
  };
  if (raw.defaultRootFrontmatter !== undefined) {
    if (!isRecord(raw.defaultRootFrontmatter)) {
      throw new Error("OKF 設定の defaultRootFrontmatter はオブジェクトである必要があります。");
    }
    const readNonEmptyString = (obj: Record<string, unknown>, key: string, fallback: string): string => {
      const val = obj[key];
      if (val === undefined) return fallback;
      if (typeof val !== "string" || val.trim() === "") {
        throw new Error(`OKF 設定の defaultRootFrontmatter.${key} は空でない文字列である必要があります。`);
      }
      return val;
    };
    defaultRootFrontmatter = {
      okfVersion: readNonEmptyString(raw.defaultRootFrontmatter, "okfVersion", "0.3"),
      title: readNonEmptyString(raw.defaultRootFrontmatter, "title", "文書索引"),
      description: readNonEmptyString(
        raw.defaultRootFrontmatter,
        "description",
        "移行対象文書の索引を示す。",
      ),
    };
  }

  const referenceManifestPath =
    raw.referenceManifestPath === undefined
      ? "docs/reference/manifest.yaml"
      : validateOkfRelativePath(raw.referenceManifestPath, "referenceManifestPath");
  const referenceDir =
    raw.referenceDir === undefined
      ? path.posix.dirname(referenceManifestPath)
      : validateOkfRelativePath(raw.referenceDir, "referenceDir");
  const referenceScanDir =
    raw.referenceScanDir === undefined || raw.referenceScanDir === null
      ? undefined
      : validateOkfRelativePath(raw.referenceScanDir, "referenceScanDir");
  const e2eDir =
    raw.e2eDir === undefined ? "e2e" : validateOkfRelativePath(raw.e2eDir, "e2eDir");
  const e2eExcludedSpecs = readStringArrayField(raw, "e2eExcludedSpecs", false);
  const usecaseCatalogPath =
    raw.usecaseCatalogPath === undefined
      ? "docs/usecase-catalog.md"
      : validateOkfRelativePath(raw.usecaseCatalogPath, "usecaseCatalogPath");
  let usecaseCatalogIntro = `入力源は \`${e2eDir}/\` の対応ユースケース注記です。`;
  if (raw.usecaseCatalogIntro !== undefined) {
    if (typeof raw.usecaseCatalogIntro !== "string" || raw.usecaseCatalogIntro.trim() === "") {
      throw new Error("OKF 設定の usecaseCatalogIntro は空でない文字列である必要があります。");
    }
    usecaseCatalogIntro = raw.usecaseCatalogIntro;
  }
  const migrationTargetsPath =
    raw.migrationTargetsPath === undefined
      ? ".agents/config/okf-migration-targets.json"
      : validateOkfRelativePath(raw.migrationTargetsPath, "migrationTargetsPath");
  const migrationProgressPath =
    raw.migrationProgressPath === undefined
      ? "docs/okf-migration-progress.md"
      : validateOkfRelativePath(raw.migrationProgressPath, "migrationProgressPath");

  // 設定内の全パス項目についてシンボリックリンク経由のルート外参照を拒否する。
  resolveInsideRoot(rootReal, bundleDir);
  resolveInsideRoot(rootReal, rootIndexPath);
  resolveInsideRoot(rootReal, commonGlossaryPath);
  for (const docPath of targetDocs) {
    resolveInsideRoot(rootReal, docPath);
  }
  if (strictScopeDir !== null) {
    resolveInsideRoot(rootReal, strictScopeDir);
  }
  if (directionScopePrefixBase !== null) {
    resolveInsideRoot(rootReal, directionScopePrefixBase);
  }
  for (const excludedPath of excludedDocs) {
    resolveInsideRoot(rootReal, excludedPath);
  }
  for (const dirKey of Object.keys(dirTitles)) {
    resolveInsideRoot(rootReal, dirKey);
  }
  resolveInsideRoot(rootReal, referenceManifestPath);
  resolveInsideRoot(rootReal, referenceDir);
  if (referenceScanDir !== undefined) {
    resolveInsideRoot(rootReal, referenceScanDir);
  }
  resolveInsideRoot(rootReal, e2eDir);
  resolveInsideRoot(rootReal, usecaseCatalogPath);
  resolveInsideRoot(rootReal, migrationTargetsPath);
  resolveInsideRoot(rootReal, migrationProgressPath);

  return {
    bundleDir,
    rootIndexPath,
    commonGlossaryPath,
    targetDocs,
    allowedTypes,
    allowedStatuses,
    strictScopeDir,
    excludedDocs,
    nonMigratedDirs,
    allowedContextDependencies,
    directionScopePrefix,
    dirTitles,
    defaultRootFrontmatter,
    referenceManifestPath,
    referenceDir,
    ...(referenceScanDir !== undefined ? { referenceScanDir } : {}),
    e2eDir,
    e2eExcludedSpecs,
    usecaseCatalogPath,
    usecaseCatalogIntro,
    migrationTargetsPath,
    migrationProgressPath,
  };
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function formatDefaultRootFrontmatter(config: OkfConfig): string {
  return [
    `okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)}`,
    `title: ${config.defaultRootFrontmatter.title}`,
    `description: ${config.defaultRootFrontmatter.description}`,
  ].join("\n");
}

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

function validateRef(
  root: string,
  config: OkfConfig,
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

  const anchor = path.join(root, config.bundleDir);
  const startsAtAnchor = reference.startsWith("/");
  const directory = startsAtAnchor ? anchor : path.dirname(path.join(root, fromRel));
  const unqualifiedName = !PATH_LIKE.test(reference);
  // 既存のローカル項目と同名の場合は、外部資料名よりファイルの検査を優先する。
  if (unqualifiedName && !readdirSync(directory).some((name) => name.toLowerCase() === reference.toLowerCase())) {
    return;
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
  config: OkfConfig,
  fromRel: string,
  data: Record<string, unknown>,
  problems: string[],
): void {
  const type = requireNonEmptyString(data, "type", fromRel, problems);
  if (type !== null && !config.allowedTypes.includes(type)) {
    problems.push(
      `${fromRel}: type ${type} は固定${config.allowedTypes.length}種（${config.allowedTypes.join(" / ")}）のいずれかである必要があります`,
    );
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
  if (status !== null && !config.allowedStatuses.includes(status)) {
    problems.push(`${fromRel}: status ${status} は ${config.allowedStatuses.join(" / ")} のいずれかである必要があります`);
  }
  if (data.resource !== undefined) {
    validateRef(root, config, fromRel, data.resource, "resource", problems);
  }
  if (data.sources !== undefined) {
    for (const [index, entry] of asList(data.sources).entries()) {
      if (!isRecord(entry)) {
        problems.push(`${fromRel}: sources[${index}] はマッピングである必要があります`);
        continue;
      }
      validateRef(root, config, fromRel, entry.resource, `sources[${index}].resource`, problems);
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
export function validateTargetDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  for (const rel of cfg.targetDocs) {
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
    validateConceptData(root, cfg, rel, parsed.data, problems);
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
 * 予約ファイル・移行対象外ファイル・未移行領域は対象としない。
 */
export function findUnregisteredConcepts(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const bundleAbs = path.join(root, cfg.bundleDir);
  if (!existsSync(bundleAbs)) return problems;
  const bundleSegmentsCount = cfg.bundleDir.split("/").length;
  const registered = new Set(cfg.targetDocs);
  const files: string[] = [];
  collectMarkdownFiles(bundleAbs, cfg.bundleDir, files);
  for (const rel of files) {
    if (registered.has(rel)) continue;
    const segments = rel.split("/");
    // bundleDir/<領域>/... のうち未移行領域は除外する。
    if (
      segments.length > bundleSegmentsCount + 1 &&
      cfg.nonMigratedDirs.has(segments[bundleSegmentsCount] ?? "")
    ) {
      continue;
    }
    const filename = segments[segments.length - 1]?.toLowerCase() ?? "";
    if (RESERVED_FILENAMES.has(filename) || EXCLUDED_FILENAMES.has(filename)) continue;
    if (cfg.strictScopeDir !== null && rel.startsWith(`${cfg.strictScopeDir}/`)) {
      if (cfg.excludedDocs.has(rel)) continue;
      problems.push(
        `${rel}: ${cfg.strictScopeDir} 配下の未登録文書です。okf.config.json の targetDocs への登録または excludedDocs の更新が必要です`,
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
        `${rel}: type を持つ未登録文書です。okf.config.json の targetDocs への移行登録が必要です`,
      );
    }
  }
  return problems;
}

/** UseCase 文書に必須とする見出しのキーワード。 */
const USECASE_REQUIRED_SECTION_KEYWORDS: readonly string[] = [
  "事前条件",
  "認可境界",
  "基本フロー",
  "例外・拒否フロー",
  "受入条件",
];

/**
 * `use-cases` ディレクトリ配下の Markdown 文書を再帰的に列挙する（索引・除外ファイルを除く）。
 * 未移行領域配下は対象としない。
 */
export function findUseCaseDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const bundleAbs = path.join(root, cfg.bundleDir);
  if (!existsSync(bundleAbs)) return [];
  const bundleSegmentsCount = cfg.bundleDir.split("/").length;
  const files: string[] = [];
  collectMarkdownFiles(bundleAbs, cfg.bundleDir, files);
  return files
    .filter((rel) => {
      const segments = rel.split("/");
      if (!segments.includes("use-cases")) return false;
      if (
        segments.length > bundleSegmentsCount + 1 &&
        cfg.nonMigratedDirs.has(segments[bundleSegmentsCount] ?? "")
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
export function validateUseCaseDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const discovered = findUseCaseDocs(root, cfg);
  const registered = new Set(cfg.targetDocs);
  for (const rel of discovered) {
    if (!registered.has(rel)) {
      problems.push(`${rel}: use-cases 配下の文書は okf.config.json の targetDocs への必須登録が必要です`);
      continue;
    }
    problems.push(...validateUseCaseDocument(root, rel));
  }
  return problems;
}

function isDirectionScoped(rel: string, config: OkfConfig): boolean {
  if (rel === config.commonGlossaryPath) return true;
  if (config.directionScopePrefix !== null && rel.startsWith(config.directionScopePrefix)) {
    return true;
  }
  const domainGlossaryPattern = new RegExp(
    `^${escapeRegExp(config.bundleDir)}/\\d{2}-[^/]+/glossary\\.md$`,
  );
  return domainGlossaryPattern.test(rel);
}

/** `<bundleDir>/<NN-context>/...` から領域ディレクトリ名を返す（共通文書は `null`）。 */
function contextNameOf(rel: string, config: OkfConfig): string | null {
  const bundlePrefix = `${config.bundleDir}/`;
  if (!rel.startsWith(bundlePrefix)) {
    return null;
  }
  const rest = rel.slice(bundlePrefix.length).split("/");
  if (rest.length < 2) {
    return null;
  }
  const name = rest[0];
  return name !== undefined && /^\d{2}-/.test(name) ? name : null;
}

/** 参照元 `type` から許可する内部参照先の `type`（領域 Glossary は共通 Glossary のみに限定する）。 */
function allowedSourceTypes(
  fromRel: string,
  fromType: string,
  config: OkfConfig,
): readonly string[] | null {
  if (fromRel === config.commonGlossaryPath) return [];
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
 * 外部 URL・外部資料名・解決できない参照は `null`（方向検査の対象外）を返す。
 * 実在検査自体は `validateConceptData` が担当する。
 */
export function resolveSourceTarget(
  root: string,
  fromRel: string,
  resource: string,
  config?: OkfConfig,
): string | null {
  const reference = resource.trim();
  if (reference === "" || /^[A-Za-z]:/.test(reference) || URI_SCHEME.test(reference)) {
    return null;
  }
  const rawPath = reference.split(/[?#]/, 1)[0] ?? "";
  const fromDirRel = path.posix.dirname(fromRel);
  // 拡張子もスラッシュもない名前は外部資料名として扱う（同名ファイルがある場合を除く）。
  if (!PATH_LIKE.test(rawPath)) {
    const candidate = path.posix.join(fromDirRel, rawPath);
    if (!existsSync(path.join(root, candidate))) return null;
  }
  let joined: string;
  if (rawPath.startsWith("/")) {
    const bundleDir = (config ?? loadOkfConfig(root)).bundleDir;
    joined = path.posix.join(bundleDir, rawPath.replace(/^\//, ""));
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

function readDirectionDoc(root: string, rel: string, config: OkfConfig): DirectionDoc | null {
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
      const target = resolveSourceTarget(root, rel, entry.resource, config);
      if (target !== null && !targets.includes(target)) targets.push(target);
    }
  }
  return { type, status, targets };
}

/**
 * 登録済み文書の `sources` 依存グラフに、許可しない方向・循環・自己参照がないかを検査する。
 * 安定版 UseCase に DomainModel への参照が1件以上あることも求める（draft は参照の記載があれば方向検査のみ行う）。
 */
export function validateSourceDirections(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of cfg.targetDocs) {
    if (!isDirectionScoped(rel, cfg)) continue;
    const doc = readDirectionDoc(root, rel, cfg);
    if (doc !== null) docs.set(rel, doc);
  }

  for (const [rel, doc] of docs) {
    const allowed = allowedSourceTypes(rel, doc.type, cfg);
    if (allowed === null) continue;
    let hasModelTarget = false;
    for (const target of doc.targets) {
      if (target === rel) {
        problems.push(`${rel}: sources の参照 ${target} は自己参照です`);
        continue;
      }
      const fromContext = contextNameOf(rel, cfg);
      const targetContext = contextNameOf(target, cfg);
      if (fromContext !== null && targetContext !== null && fromContext !== targetContext) {
        const allowedContexts = cfg.allowedContextDependencies[fromContext];
        if (allowedContexts !== undefined && !allowedContexts.includes(targetContext)) {
          problems.push(
            `${rel}: sources の参照 ${target}（領域 ${targetContext}）は領域 ${fromContext} から許可されていません`,
          );
          continue;
        }
      }
      const targetDoc = docs.get(target);
      // 登録済み文書でない参照先は通常実在検査に委ねるが、Glossary の場合は内部参照制限を先に適用する。
      if (targetDoc === undefined) {
        if (
          doc.type === "Glossary" &&
          (rel === cfg.commonGlossaryPath || target !== cfg.commonGlossaryPath)
        ) {
          problems.push(
            `${rel}: sources の参照 ${target} は Glossary から許可されていません`,
          );
        }
        continue;
      }
      if (targetDoc.type === "DomainModel") hasModelTarget = true;
      const permitted =
        allowed.includes(targetDoc.type) &&
        // 領域用語集が参照できる Glossary は共通用語集に限る。
        !(doc.type === "Glossary" && target !== cfg.commonGlossaryPath);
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
function resolveBodyLinkTarget(fromRel: string, rawPath: string, bundleDir: string): string | null {
  if (/^[A-Za-z]:/.test(rawPath)) {
    return null;
  }
  const fromDirRel = path.posix.dirname(fromRel);
  const joined = rawPath.startsWith("/")
    ? path.posix.join(bundleDir, rawPath.replace(/^\//, ""))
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
 * 検査対象ディレクトリ配下の登録文書について、本文中の内部 Markdown リンクを検査する。
 * 1. リンク先ファイルの実在（リンク切れ検出）
 * 2. UseCase 本文から DomainModel / DomainContract へのリンクが `sources` に記載されていること
 */
export function validateBodyLinks(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of cfg.targetDocs) {
    if (!isDirectionScoped(rel, cfg)) continue;
    const doc = readDirectionDoc(root, rel, cfg);
    if (doc !== null) docs.set(rel, doc);
  }

  const refDefPattern =
    /^\s{0,3}\[([^\]]+)\]:\s*(?:<([^>\r\n]+)>|([^\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*$/;
  const inlineLinkPattern =
    /(?<!!)\[[^\]]*\]\(\s*(?:<([^>\r\n]+)>|([^)\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)/g;
  const refLinkPattern = /(?<!!)\[([^\]]*)\]\[([^\]]*)\]/g;

  for (const [rel, doc] of docs) {
    if (cfg.directionScopePrefix === null || !rel.startsWith(cfg.directionScopePrefix)) continue;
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
      const resolved = resolveBodyLinkTarget(rel, rawPath, cfg.bundleDir);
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

function dirTitle(dirRel: string, config: OkfConfig): string {
  return config.dirTitles[dirRel] ?? path.posix.basename(dirRel);
}

/** 対象文書のあるディレクトリとその祖先（バンドルルートまで）を順序付けして返す。 */
function indexDirs(config: OkfConfig): string[] {
  const dirs = new Set<string>();
  for (const rel of config.targetDocs) {
    let dir = path.posix.dirname(rel);
    for (;;) {
      dirs.add(dir);
      if (dir === config.bundleDir || dir === "." || dir === "/") break;
      dir = path.posix.dirname(dir);
    }
  }
  return [...dirs].sort();
}

function transitiveDocCount(dirRel: string, config: OkfConfig): number {
  const prefix = `${dirRel}/`;
  return config.targetDocs.filter((rel) => rel.startsWith(prefix)).length;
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
  config: OkfConfig,
): string[] {
  const lines: string[] = [];
  const directDocs = config.targetDocs.filter((rel) => path.posix.dirname(rel) === dirRel).sort();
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
        `* [${dirTitle(child, config)}](${path.posix.basename(child)}/index.md) - 文書 ${transitiveDocCount(child, config)} 件を含む索引`,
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
  config: OkfConfig,
): string {
  const lines = [
    `# ${dirTitle(dirRel, config)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(dirRel, metas, allDirs, config),
  ];
  return `${lines.join("\n").trimEnd()}\n`;
}

function renderRootIndex(
  existing: string | null,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
  config: OkfConfig,
): string {
  const parsed = existing === null ? null : parseFrontmatter(existing);
  if (parsed && !parsed.ok) throw new Error(`${config.rootIndexPath}: ${parsed.error}`);
  const frontmatterRaw = parsed?.ok
    ? parsed.data.okf_version === undefined
      ? `okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)}\n${parsed.raw}`
      : parsed.raw
    : formatDefaultRootFrontmatter(config);
  const bodyLines = [
    `# ${dirTitle(config.bundleDir, config)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(config.bundleDir, metas, allDirs, config),
  ];
  const body = `${bodyLines.join("\n").trimEnd()}\n`;
  return `---\n${frontmatterRaw}\n---\n\n${body}`;
}

/**
 * 索引ファイル群の内容を決定論的にレンダリングする。
 * 対象文書のあるディレクトリとその祖先だけを対象とし、対象外ディレクトリの索引は生成しない。
 * 戻り値はリポジトリ相対パスをキーとするマップ（パス順）。
 */
export function renderDocsIndexes(root: string, config?: OkfConfig): Map<string, string> {
  const cfg = config ?? loadOkfConfig(root);
  const metas = new Map<string, ConceptMeta>();
  for (const rel of cfg.targetDocs) {
    metas.set(rel, readConceptMeta(root, rel));
  }
  const allDirs = indexDirs(cfg);
  const rendered = new Map<string, string>();
  for (const dirRel of allDirs) {
    if (dirRel === cfg.bundleDir) {
      const absolute = path.join(root, cfg.rootIndexPath);
      const existing = existsSync(absolute) ? readFileSync(absolute, "utf8") : null;
      rendered.set(cfg.rootIndexPath, normalizeContent(renderRootIndex(existing, metas, allDirs, cfg)));
    } else {
      rendered.set(
        `${dirRel}/index.md`,
        normalizeContent(renderSubdirectoryIndex(dirRel, metas, allDirs, cfg)),
      );
    }
  }
  return new Map([...rendered.entries()].sort(([a], [b]) => a.localeCompare(b)));
}

/** 索引ファイル群を生成・書き込み、書き込んだリポジトリ相対パスの一覧を返す。 */
export function generateDocsIndex({
  root,
  config,
  configPath,
}: {
  root: string;
  config?: OkfConfig;
  configPath?: string;
}): string[] {
  const cfg = config ?? loadOkfConfig(root, configPath);
  const rendered = renderDocsIndexes(root, cfg);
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
export function findStaleIndexes(root: string, config?: OkfConfig, configPath?: string): string[] {
  let expected: Map<string, string>;
  try {
    const cfg = config ?? loadOkfConfig(root, configPath);
    expected = renderDocsIndexes(root, cfg);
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
export function checkDocsOkf({
  root,
  config,
  configPath,
}: {
  root: string;
  config?: OkfConfig;
  configPath?: string;
}): string[] {
  let cfg: OkfConfig;
  try {
    cfg = config ?? loadOkfConfig(root, configPath);
  } catch (error) {
    return [error instanceof Error ? error.message : String(error)];
  }
  return [
    ...validateTargetDocs(root, cfg),
    ...validateRootIndexFrontmatter(root, cfg),
    ...findUnregisteredConcepts(root, cfg),
    ...validateUseCaseDocs(root, cfg),
    ...validateSourceDirections(root, cfg),
    ...validateBodyLinks(root, cfg),
  ];
}

/** CLI の `--config <path>` / `--config=<path>` を解決する。値欠落・空値時は例外を投げる。 */
export function resolveConfigArg(
  args: readonly string[],
  fallback: string = DEFAULT_OKF_CONFIG_PATH,
): string {
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === "--root") {
      i += 1;
      continue;
    }
    if (arg === "--config") {
      const next = args[i + 1];
      if (!next || next.startsWith("-")) {
        throw new Error("--config の後に設定ファイルパスを指定してください。");
      }
      return next;
    }
    if (arg !== undefined && arg.startsWith("--config=")) {
      const value = arg.slice("--config=".length);
      if (!value) {
        throw new Error("--config= の後に設定ファイルパスを指定してください。");
      }
      return value;
    }
  }
  return fallback;
}

/** CLI の `--root <path>` / `--root=<path>` を解決する。値欠落・空値時は例外を投げる。 */
export function resolveRootArg(args: readonly string[], fallback: string): string {
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === "--config") {
      i += 1;
      continue;
    }
    if (arg === "--root") {
      const next = args[i + 1];
      if (!next || next.startsWith("-")) {
        throw new Error("--root の後にルートディレクトリを指定してください。");
      }
      return path.resolve(next);
    }
    if (arg !== undefined && arg.startsWith("--root=")) {
      const value = arg.slice("--root=".length);
      if (!value) {
        throw new Error("--root= の後にルートディレクトリを指定してください。");
      }
      return path.resolve(value);
    }
  }
  return fallback;
}

/** CLI の共通引数（`--root`・`--config`・許可フラグ）を厳格に解析する。 */
export function parseOkfCliArgs(
  args: readonly string[],
  options: { fallbackRoot: string; allowedFlags?: readonly string[] },
): { root: string; configPath: string; flags: Set<string> } {
  const allowed = new Set(options.allowedFlags ?? []);
  const flags = new Set<string>();
  let root = options.fallbackRoot;
  let configPath = DEFAULT_OKF_CONFIG_PATH;
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === undefined) continue;
    if (arg === "--root") {
      const next = args[i + 1];
      if (!next || next.startsWith("-")) {
        throw new Error("--root の後にルートディレクトリを指定してください。");
      }
      root = path.resolve(next);
      i += 1;
      continue;
    }
    if (arg.startsWith("--root=")) {
      const value = arg.slice("--root=".length);
      if (!value) {
        throw new Error("--root= の後にルートディレクトリを指定してください。");
      }
      root = path.resolve(value);
      continue;
    }
    if (arg === "--config") {
      const next = args[i + 1];
      if (!next || next.startsWith("-")) {
        throw new Error("--config の後に設定ファイルパスを指定してください。");
      }
      configPath = next;
      i += 1;
      continue;
    }
    if (arg.startsWith("--config=")) {
      const value = arg.slice("--config=".length);
      if (!value) {
        throw new Error("--config= の後に設定ファイルパスを指定してください。");
      }
      configPath = value;
      continue;
    }
    if (allowed.has(arg)) {
      flags.add(arg);
      continue;
    }
    throw new Error(`未対応の引数です: ${arg}`);
  }
  return { root, configPath, flags };
}

function validateRootIndexFrontmatter(root: string, config: OkfConfig): string[] {
  const absolute = path.join(root, config.rootIndexPath);
  if (!existsSync(absolute)) return [];
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) {
    return [
      `${config.rootIndexPath}: okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)} を持つフロントマターが必要です（${parsed.error}）`,
    ];
  }
  if (parsed.data.okf_version !== config.defaultRootFrontmatter.okfVersion) {
    return [
      `${config.rootIndexPath}: okf_version は ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)} である必要があります`,
    ];
  }
  return [];
}

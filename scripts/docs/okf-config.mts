import { existsSync, lstatSync, readFileSync, realpathSync, type Stats } from "node:fs";
import path from "node:path";

/** 既定の OKF 設定ファイルパス（リポジトリルート相対）。 */
export const DEFAULT_OKF_CONFIG_PATH = ".agents/project/config/okf.config.json";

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
  if (path.posix.isAbsolute(value) || path.win32.isAbsolute(value) || DRIVE_LETTER_RE.test(value)) {
    throw new Error(`${fieldName} に絶対パスは使用できません: ${value}`);
  }
  if (value.split("/").includes("..")) {
    throw new Error(`${fieldName} がリポジトリ外を参照しています: ${value}`);
  }
  const normalized = path.posix.normalize(value).replace(/\/+$/, "");
  if (
    normalized === "" ||
    normalized === "." ||
    normalized === ".." ||
    normalized.startsWith("../")
  ) {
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
    let stat: Stats;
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
  if (
    !Array.isArray(value) ||
    value.some((item) => typeof item !== "string" || item.trim() === "")
  ) {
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
    const readNonEmptyString = (
      obj: Record<string, unknown>,
      key: string,
      fallback: string,
    ): string => {
      const val = obj[key];
      if (val === undefined) return fallback;
      if (typeof val !== "string" || val.trim() === "") {
        throw new Error(
          `OKF 設定の defaultRootFrontmatter.${key} は空でない文字列である必要があります。`,
        );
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
  const e2eDir = raw.e2eDir === undefined ? "e2e" : validateOkfRelativePath(raw.e2eDir, "e2eDir");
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
      ? ".agents/project/config/okf-migration-targets.json"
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

export function formatDefaultRootFrontmatter(config: OkfConfig): string {
  return [
    `okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)}`,
    `title: ${config.defaultRootFrontmatter.title}`,
    `description: ${config.defaultRootFrontmatter.description}`,
  ].join("\n");
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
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
    if (arg?.startsWith("--config=")) {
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
    if (arg?.startsWith("--root=")) {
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

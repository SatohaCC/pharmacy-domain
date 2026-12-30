import { existsSync, lstatSync, readFileSync, realpathSync, type Stats } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const DEFAULT_CONFIG_PATH = ".agents/project/config/dependencies.config.json";
const DRIVE_LETTER_RE = /^[A-Za-z]:/;

type PackageManifest = {
  dependencies?: Record<string, string>;
  devDependencies?: Record<string, string>;
  optionalDependencies?: Record<string, string>;
};

export interface BiomeCheckConfig {
  configPath: string;
  packageDir: string;
}

export interface DependenciesConfig {
  workspaces: string[];
  biomeChecks: BiomeCheckConfig[];
}

function normalizePosix(relPath: string): string {
  return relPath.replaceAll("\\", "/");
}

function validateRelativePath(
  value: unknown,
  fieldName: string,
  { allowDot = false }: { allowDot?: boolean } = {},
): string {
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
  if (normalized === ".") {
    if (allowDot) return ".";
    throw new Error(`${fieldName} に "." のみは指定できません。`);
  }
  if (normalized === "" || normalized === ".." || normalized.startsWith("../")) {
    throw new Error(`${fieldName} がリポジトリ外を参照しています: ${value}`);
  }
  return normalized;
}

function resolveInsideRoot(rootReal: string, relPath: string, allowDot = false): string {
  const fullPath = path.resolve(rootReal, relPath);
  const relative = path.relative(rootReal, fullPath);
  if (relative === "") {
    if (allowDot) return rootReal;
    throw new Error(`パスがルート自身を指しています: ${relPath}`);
  }
  if (relative.startsWith("..") || path.isAbsolute(relative)) {
    throw new Error(`パスがルート外を指しています: ${relPath}`);
  }
  const segments = normalizePosix(relative).split("/").filter(Boolean);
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

function readRegularJson(rootReal: string, relPath: string): unknown {
  const fullPath = resolveInsideRoot(rootReal, relPath);
  if (!existsSync(fullPath)) {
    throw new Error(`設定ファイルが見つかりません: ${relPath}`);
  }
  const stat = lstatSync(fullPath);
  if (!stat.isFile()) {
    throw new Error(`設定ファイルが通常ファイルではありません: ${relPath}`);
  }
  try {
    return JSON.parse(readFileSync(fullPath, "utf8")) as unknown;
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(`設定 JSON の解析に失敗しました (${relPath}): ${detail}`);
  }
}

/** 依存検査設定を読み込んで検証する。`configPath` 明示時は欠落をエラーにする。 */
export function loadDependenciesConfig(root: string, configPath?: string): DependenciesConfig {
  const rootReal = realpathSync(path.resolve(root));
  const explicit = configPath !== undefined;
  const relPath = validateRelativePath(configPath ?? DEFAULT_CONFIG_PATH, "configPath");
  const fullPath = resolveInsideRoot(rootReal, relPath);

  if (!existsSync(fullPath)) {
    if (explicit) {
      throw new Error(`設定ファイルが見つかりません: ${relPath}`);
    }
    return { workspaces: ["."], biomeChecks: [] };
  }

  const raw = readRegularJson(rootReal, relPath);
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error(`設定 JSON はオブジェクトである必要があります: ${relPath}`);
  }
  const record = raw as Record<string, unknown>;
  if (!Array.isArray(record.workspaces) || record.workspaces.length === 0) {
    throw new Error("workspaces は 1 件以上の文字列配列で指定してください。");
  }
  const workspaces = record.workspaces.map((item, idx) => {
    const rel = validateRelativePath(item, `workspaces[${idx}]`, { allowDot: true });
    resolveInsideRoot(rootReal, rel, true);
    return rel;
  });

  const biomeChecks: BiomeCheckConfig[] = [];
  if (record.biomeChecks !== undefined) {
    if (!Array.isArray(record.biomeChecks)) {
      throw new Error("biomeChecks は配列で指定してください。");
    }
    for (const [idx, item] of record.biomeChecks.entries()) {
      if (!item || typeof item !== "object" || Array.isArray(item)) {
        throw new Error(`biomeChecks[${idx}] はオブジェクトで指定してください。`);
      }
      const check = item as Record<string, unknown>;
      const checkConfigPath = validateRelativePath(
        check.configPath,
        `biomeChecks[${idx}].configPath`,
      );
      const packageDir = validateRelativePath(check.packageDir, `biomeChecks[${idx}].packageDir`, {
        allowDot: true,
      });
      resolveInsideRoot(rootReal, checkConfigPath);
      resolveInsideRoot(rootReal, packageDir, true);
      biomeChecks.push({ configPath: checkConfigPath, packageDir });
    }
  }
  return { workspaces, biomeChecks };
}

/** 指定ワークスペースに直接インストールされていない依存を列挙する。 */
export function findMissingDependencies(
  root: string,
  workspaces: readonly string[] = ["."],
): { manifest: string; name: string }[] {
  return workspaces.flatMap((workspace) => {
    const manifest = path.posix.join(workspace, "package.json");
    const manifestPath = path.join(root, manifest);
    if (!existsSync(manifestPath)) {
      return [];
    }
    const config: PackageManifest = JSON.parse(readFileSync(manifestPath, "utf8"));
    const names = Object.keys({ ...config.dependencies, ...config.devDependencies }).sort();
    return names
      .filter((name) => !Object.hasOwn(config.optionalDependencies ?? {}, name))
      .filter(
        (name) => !existsSync(path.join(root, workspace, "node_modules", name, "package.json")),
      )
      .map((name) => ({ manifest, name }));
  });
}

/** biome.json の $schema バージョンと実際の @biomejs/biome バージョンの不一致を返す。 */
export function findBiomeSchemaMismatch(
  root: string,
  biomeCheck: BiomeCheckConfig,
): { configPath: string; expected: string; actual: string } | null {
  const biomeConfigPath = path.join(root, biomeCheck.configPath);
  const biomePkgPath = path.join(
    root,
    biomeCheck.packageDir,
    "node_modules/@biomejs/biome/package.json",
  );
  if (!existsSync(biomeConfigPath) || !existsSync(biomePkgPath)) {
    return null;
  }
  const config = JSON.parse(readFileSync(biomeConfigPath, "utf8")) as { $schema?: string };
  const pkg = JSON.parse(readFileSync(biomePkgPath, "utf8")) as { version?: string };
  const match = config.$schema?.match(/\/schemas\/([^/]+)\/schema\.json$/);
  const actual = match?.[1];
  if (actual === undefined || !pkg.version) {
    return null;
  }
  return actual === pkg.version
    ? null
    : { configPath: biomeCheck.configPath, expected: pkg.version, actual };
}

export function main(argv: readonly string[], defaultRoot?: string): number {
  let root = defaultRoot ?? path.resolve(import.meta.dirname, "../..");
  let configPath: string | undefined;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--root") {
      const value = argv[i + 1];
      if (!value) {
        console.error("--root の後にルートディレクトリを指定してください。");
        return 1;
      }
      root = value;
      i += 1;
    } else if (arg === "--config") {
      const value = argv[i + 1];
      if (!value) {
        console.error("--config の後に設定ファイルパスを指定してください。");
        return 1;
      }
      configPath = value;
      i += 1;
    } else {
      console.error(`未知のオプションです: ${arg}`);
      return 1;
    }
  }

  let config: DependenciesConfig;
  try {
    config = loadDependenciesConfig(root, configPath);
  } catch (error) {
    console.error(`エラー: ${error instanceof Error ? error.message : String(error)}`);
    return 1;
  }

  const missing = findMissingDependencies(root, config.workspaces);
  const mismatches = config.biomeChecks
    .map((check) => findBiomeSchemaMismatch(root, check))
    .filter((item): item is NonNullable<typeof item> => item !== null);

  if (missing.length === 0 && mismatches.length === 0) {
    console.log("必要な JavaScript 依存がインストールされています。");
    return 0;
  }
  for (const { manifest, name } of missing) {
    console.error(`${manifest}: ${name} が未インストールです。`);
  }
  if (missing.length > 0) {
    console.error("リポジトリのルートで pnpm install --frozen-lockfile を実行してください。");
  }
  for (const mismatch of mismatches) {
    console.error(
      `${mismatch.configPath} の $schema (${mismatch.actual}) が @biomejs/biome (${mismatch.expected}) と一致しません。${mismatch.configPath} の $schema を更新してください。`,
    );
  }
  return 1;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}

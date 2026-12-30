import {
  existsSync,
  lstatSync,
  readdirSync,
  readFileSync,
  realpathSync,
  type Stats,
} from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const DEFAULT_CONFIG_PATH = ".agents/project/config/boundaries.config.json";
const DRIVE_LETTER_RE = /^[A-Za-z]:/;
const RAW_COLOR_PATTERN = /#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\s*\(/i;

interface BoundaryRule {
  sources: string[];
  forbidden: string[];
}

export interface BoundariesConfig {
  resolveFrom: string;
  sourceRoot: string;
  tokensFile: string;
  sharedUiDirs: string[];
  internalSubdir: string;
  rules: BoundaryRule[];
}

export interface SourceCheckOptions {
  rules?: readonly BoundaryRule[];
  sharedUiDirs?: readonly string[];
  tokensFile?: string;
  resolveFromPath?: string;
}

export interface LayoutCheckOptions {
  sharedUiDirs?: readonly string[];
  internalSubdir?: string;
}

type SourceIssue = { line: number; message: string };
type LayoutIssue = { file: string; message: string };

interface AstLocation {
  start: { line: number };
}

interface AstNode {
  type: string;
  loc?: AstLocation | null;
  value?: unknown;
  name?: string;
  source?: { value?: string };
  callee?: AstNode;
  object?: AstNode;
  property?: AstNode;
  computed?: boolean;
  imported?: AstNode;
  expressions?: unknown[];
  quasis?: Array<{ value?: { cooked?: string | null } }>;
}

interface AstPath {
  node: AstNode;
  parent: AstNode;
  parentPath: AstPath | null;
  key: string | number | null;
  listKey?: string | null;
  scope: {
    getBinding(name: string): { path: AstPath } | undefined;
  };
  isImportDeclaration(): boolean;
  isImportSpecifier(): boolean;
  isImportNamespaceSpecifier(): boolean;
  isImportDefaultSpecifier(): boolean;
  traverse(visitors: Record<string, (p: AstPath) => void>): void;
}

interface BabelCoreLike {
  parseSync(code: string, options: Record<string, unknown>): AstNode | null;
  traverse(ast: AstNode, visitors: Record<string, (p: AstPath) => void>): void;
}

const DEFAULT_RULES: readonly BoundaryRule[] = [
  {
    sources: ["shared/ui"],
    forbidden: ["app", "features", "shared/components", "shared/lib"],
  },
  {
    sources: ["shared/components"],
    forbidden: ["app", "features", "shared/lib", "shared/ui/internal"],
  },
  { sources: ["app", "features"], forbidden: ["shared/ui/internal"] },
];

const DEFAULT_SHARED_UI_DIRS: readonly string[] = ["shared/ui", "shared/components"];
const DEFAULT_TOKENS_FILE = "shared/styles/tokens.stylex.ts";
const DEFAULT_INTERNAL_SUBDIR = "internal";

const babelCache = new Map<string, BabelCoreLike>();

function loadBabelCore(resolveFromPath: string): BabelCoreLike {
  const cached = babelCache.get(resolveFromPath);
  if (cached) return cached;
  const req = createRequire(resolveFromPath);
  const loaded = req("@babel/core") as BabelCoreLike;
  babelCache.set(resolveFromPath, loaded);
  return loaded;
}

function normalizePosix(relPath: string): string {
  return relPath.replaceAll("\\", "/");
}

function validateRelativePath(value: unknown, fieldName: string): string {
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

function readStringArray(value: unknown, fieldName: string): string[] {
  if (
    !Array.isArray(value) ||
    value.some((item) => typeof item !== "string" || item.trim() === "")
  ) {
    throw new Error(`${fieldName} は空でない文字列配列で指定してください。`);
  }
  return value.map((item, idx) => validateRelativePath(item, `${fieldName}[${idx}]`));
}

/** ソース境界検査設定を読み込んで検証する。`configPath` 明示時は欠落をエラーにする。 */
export function loadBoundariesConfig(root: string, configPath?: string): BoundariesConfig {
  const rootReal = realpathSync(path.resolve(root));
  const relPath = validateRelativePath(configPath ?? DEFAULT_CONFIG_PATH, "configPath");
  const fullPath = resolveInsideRoot(rootReal, relPath);
  if (!existsSync(fullPath)) {
    throw new Error(`設定ファイルが見つかりません: ${relPath}`);
  }
  if (!lstatSync(fullPath).isFile()) {
    throw new Error(`設定ファイルが通常ファイルではありません: ${relPath}`);
  }
  let raw: unknown;
  try {
    raw = JSON.parse(readFileSync(fullPath, "utf8")) as unknown;
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(`設定 JSON の解析に失敗しました (${relPath}): ${detail}`);
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error(`設定 JSON はオブジェクトである必要があります: ${relPath}`);
  }
  const record = raw as Record<string, unknown>;
  const resolveFrom = validateRelativePath(record.resolveFrom, "resolveFrom");
  const sourceRoot = validateRelativePath(record.sourceRoot, "sourceRoot");
  const tokensFile =
    record.tokensFile === undefined
      ? DEFAULT_TOKENS_FILE
      : validateRelativePath(record.tokensFile, "tokensFile");
  const sharedUiDirs =
    record.sharedUiDirs === undefined
      ? [...DEFAULT_SHARED_UI_DIRS]
      : readStringArray(record.sharedUiDirs, "sharedUiDirs");
  const internalSubdir =
    record.internalSubdir === undefined
      ? DEFAULT_INTERNAL_SUBDIR
      : validateRelativePath(record.internalSubdir, "internalSubdir");
  if (internalSubdir.includes("/")) {
    throw new Error(`internalSubdir は単一ディレクトリ名で指定してください: ${internalSubdir}`);
  }

  if (!Array.isArray(record.rules)) {
    throw new Error("rules は配列で指定してください。");
  }
  const rules: BoundaryRule[] = record.rules.map((item, idx) => {
    if (!item || typeof item !== "object" || Array.isArray(item)) {
      throw new Error(`rules[${idx}] はオブジェクトで指定してください。`);
    }
    const rule = item as Record<string, unknown>;
    return {
      sources: readStringArray(rule.sources, `rules[${idx}].sources`),
      forbidden: readStringArray(rule.forbidden, `rules[${idx}].forbidden`),
    };
  });

  resolveInsideRoot(rootReal, resolveFrom);
  resolveInsideRoot(rootReal, sourceRoot);

  return { resolveFrom, sourceRoot, tokensFile, sharedUiDirs, internalSubdir, rules };
}

function isUnder(file: string, directory: string): boolean {
  return file === directory || file.startsWith(`${directory}/`);
}

function isRelative(specifier: string): boolean {
  return specifier.startsWith("./") || specifier.startsWith("../");
}

function isModuleReference(reference: AstPath): boolean {
  switch (reference.parent.type) {
    case "ImportDeclaration":
    case "ExportNamedDeclaration":
    case "ExportAllDeclaration":
    case "ImportExpression":
      return reference.key === "source";
    case "TSExternalModuleReference":
      return reference.key === "expression";
    case "TSImportType":
      return reference.key === "source" || reference.key === "argument";
    case "CallExpression": {
      const callee = reference.parent.callee;
      return (
        reference.listKey === "arguments" &&
        reference.key === 0 &&
        callee !== undefined &&
        (callee.type === "Import" ||
          (callee.type === "Identifier" &&
            callee.name === "require" &&
            !reference.scope.getBinding("require")))
      );
    }
    default:
      return false;
  }
}

function isStylexCreate(call: AstPath): boolean {
  const callee = call.node.callee;
  if (!callee) return false;
  const identifier = callee.type === "MemberExpression" ? callee.object : callee;
  if (identifier?.type !== "Identifier" || !identifier.name) return false;

  const imported = call.scope.getBinding(identifier.name)?.path;
  const declaration = imported?.parentPath;
  if (
    !declaration?.isImportDeclaration() ||
    declaration.node.source?.value !== "@stylexjs/stylex"
  ) {
    return false;
  }
  if (callee.type === "Identifier" && imported?.isImportSpecifier()) {
    const nameNode = imported.node.imported;
    const name =
      nameNode?.type === "Identifier"
        ? nameNode.name
        : typeof nameNode?.value === "string"
          ? nameNode.value
          : undefined;
    return name === "create";
  }
  if (
    callee.type === "MemberExpression" &&
    (imported?.isImportNamespaceSpecifier() || imported?.isImportDefaultSpecifier())
  ) {
    const prop = callee.property;
    return Boolean(
      callee.computed
        ? prop?.type === "StringLiteral" && prop.value === "create"
        : prop?.type === "Identifier" && prop.name === "create",
    );
  }
  return false;
}

/** stylex.create() 引数内の生カラーコード直書きを検出する。 */
function collectRawColorIssues(call: AstPath, tokensFile: string, issues: SourceIssue[]): void {
  call.traverse({
    StringLiteral(literal) {
      const value = typeof literal.node.value === "string" ? literal.node.value : "";
      const match = value.match(RAW_COLOR_PATTERN);
      if (match) {
        issues.push({
          line: literal.node.loc?.start.line ?? 1,
          message: `stylex.create() 内で生カラーコード（${match[0]}）を直書きせず、${tokensFile} のセマンティックトークンを使用してください。`,
        });
      }
    },
    TemplateLiteral(literal) {
      const text = literal.node.quasis?.[0]?.value?.cooked;
      if ((literal.node.expressions?.length ?? 0) !== 0 || text == null) return;
      const match = text.match(RAW_COLOR_PATTERN);
      if (match) {
        issues.push({
          line: literal.node.loc?.start.line ?? 1,
          message: `stylex.create() 内で生カラーコード（${match[0]}）を直書きせず、${tokensFile} のセマンティックトークンを使用してください。`,
        });
      }
    },
  });
}

/** 共有 UI の 1 部品 1 ディレクトリ構成規約を検査する。 */
export function checkSharedUiLayout(
  sourceRoot: string,
  files: readonly string[],
  options: LayoutCheckOptions = {},
): LayoutIssue[] {
  const sharedUiDirs = options.sharedUiDirs ?? DEFAULT_SHARED_UI_DIRS;
  const internalSubdir = options.internalSubdir ?? DEFAULT_INTERNAL_SUBDIR;
  const issues: LayoutIssue[] = [];
  const componentDirs = new Map<string, string[]>();

  for (const file of files) {
    const relative = path.relative(sourceRoot, file).split(path.sep).join("/");
    const rootKind = sharedUiDirs.find((dir) => isUnder(relative, dir)) ?? null;
    if (!rootKind) continue;

    const rest = relative.slice(`${rootKind}/`.length);
    const parts = rest.split("/");

    if (parts.length === 1) {
      const isAllowedRootTest =
        rootKind === sharedUiDirs[0] && /\.(?:test|test-utils)\.[cm]?[jt]sx?$/.test(parts[0] ?? "");
      if (!isAllowedRootTest) {
        issues.push({
          file: relative,
          message: `${rootKind} 直下にファイルを配置せず、1 部品 1 ディレクトリ配下へ配置してください。`,
        });
      }
      continue;
    }

    if (rootKind === sharedUiDirs[0] && parts[0] === internalSubdir) {
      continue;
    }

    if (parts.length > 2) {
      issues.push({
        file: relative,
        message: "共有 UI 部品ディレクトリ配下にネストしたサブディレクトリは配置できません。",
      });
      continue;
    }

    const dirKey = `${rootKind}/${parts[0]}`;
    const list = componentDirs.get(dirKey) ?? [];
    const fileName = parts[1];
    if (fileName !== undefined) list.push(fileName);
    componentDirs.set(dirKey, list);
  }

  for (const [dirKey, fileNames] of [...componentDirs.entries()].sort(([a], [b]) =>
    a.localeCompare(b),
  )) {
    const primaryTsx = fileNames.filter((name) => /^[A-Z][A-Za-z0-9]*\.tsx$/.test(name));
    if (primaryTsx.length !== 1) {
      issues.push({
        file: dirKey,
        message: `共有 UI 部品ディレクトリには単一の <Name>.tsx が必要です（検出: ${primaryTsx.join(", ") || "なし"}）。`,
      });
      continue;
    }

    const componentName = primaryTsx[0]?.slice(0, -4) ?? "";
    const required = [
      `${componentName}.tsx`,
      `${componentName}.styles.ts`,
      `${componentName}.stories.tsx`,
      `${componentName}.test.tsx`,
    ];
    const allowed = new Set([...required, `${componentName}.stories.styles.ts`]);

    for (const req of required) {
      if (!fileNames.includes(req)) {
        issues.push({
          file: dirKey,
          message: `共有 UI 部品ディレクトリに必須ファイル ${req} が不足しています。`,
        });
      }
    }
    for (const actual of fileNames) {
      if (!allowed.has(actual)) {
        issues.push({
          file: `${dirKey}/${actual}`,
          message: `共有 UI 部品ディレクトリで許可されていないファイル名です（想定: ${componentName}.*）。`,
        });
      }
    }
  }

  return issues;
}

/** ソースファイル内の依存先と StyleX の記述場所を検査する。 */
export function checkSourceFile(
  sourceRoot: string,
  file: string,
  source: string,
  options: SourceCheckOptions = {},
): SourceIssue[] {
  const rules = options.rules ?? DEFAULT_RULES;
  const sharedUiDirs = options.sharedUiDirs ?? DEFAULT_SHARED_UI_DIRS;
  const tokensFile = options.tokensFile ?? DEFAULT_TOKENS_FILE;
  const resolveFromPath = options.resolveFromPath ?? path.resolve(sourceRoot, "../package.json");
  const babel = loadBabelCore(resolveFromPath);

  const relativeFile = path.relative(sourceRoot, file).split(path.sep).join("/");
  const forbidden = rules.find(({ sources }) =>
    sources.some((directory) => isUnder(relativeFile, directory)),
  )?.forbidden;
  const isSharedUI = sharedUiDirs.some((directory) => isUnder(relativeFile, directory));
  const isTokensDefinition = relativeFile === tokensFile;
  const isProduction = !/\.(?:test|spec|stories)\.[cm]?[jt]sx?$/.test(relativeFile);
  const ast = babel.parseSync(source, {
    configFile: false,
    babelrc: false,
    sourceType: "unambiguous",
    parserOpts: { plugins: /\.[jt]sx$/.test(file) ? ["typescript", "jsx"] : ["typescript"] },
  });
  if (!ast) throw new Error(`${relativeFile} を解析できませんでした。`);

  const issues: SourceIssue[] = [];
  const checkReference = (reference: AstPath, specifier: string) => {
    if (!isModuleReference(reference)) return;
    const line = reference.node.loc?.start.line ?? 1;
    const relative = isRelative(specifier);
    const target = relative
      ? path.resolve(path.dirname(file), specifier)
      : specifier.startsWith("@/")
        ? path.join(sourceRoot, specifier.slice(2))
        : undefined;
    if (target && forbidden) {
      const targetFile = path.relative(sourceRoot, target).split(path.sep).join("/");
      if (forbidden.some((directory) => isUnder(targetFile, directory))) {
        issues.push({ line, message: `依存方向の規約により ${specifier} を参照できません。` });
      }
    }
    if (isProduction && !relative && /\.stylex(?:\.[cm]?[jt]sx?)?$/.test(specifier)) {
      issues.push({
        line,
        message: `StyleX モジュール ${specifier} は相対パスで参照してください。`,
      });
    }
  };

  babel.traverse(ast, {
    StringLiteral(reference) {
      if (typeof reference.node.value === "string") {
        checkReference(reference, reference.node.value);
      }
    },
    TemplateLiteral(reference) {
      const literal = reference.node.quasis?.[0]?.value?.cooked;
      if ((reference.node.expressions?.length ?? 0) === 0 && literal != null) {
        checkReference(reference, literal);
      }
    },
    CallExpression(call) {
      if (!isStylexCreate(call)) return;
      if (isSharedUI && isProduction && !relativeFile.endsWith(".styles.ts")) {
        issues.push({
          line: call.node.loc?.start.line ?? 1,
          message: "stylex.create() は *.styles.ts に置いてください。",
        });
      }
      if (isProduction && !isTokensDefinition) {
        collectRawColorIssues(call, tokensFile, issues);
      }
    },
  });

  return issues;
}

export function main(argv: readonly string[], defaultRoot?: string): number {
  let root = defaultRoot ?? path.resolve(import.meta.dirname, "../../../../");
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

  let config: BoundariesConfig;
  try {
    config = loadBoundariesConfig(root, configPath);
  } catch (error) {
    console.error(`エラー: ${error instanceof Error ? error.message : String(error)}`);
    return 1;
  }

  const rootReal = realpathSync(path.resolve(root));
  const sourceRoot = path.join(rootReal, config.sourceRoot);
  if (!existsSync(sourceRoot)) {
    console.error(`エラー: sourceRoot が見つかりません: ${config.sourceRoot}`);
    return 1;
  }
  if (!lstatSync(sourceRoot).isDirectory()) {
    console.error(`エラー: sourceRoot がディレクトリではありません: ${config.sourceRoot}`);
    return 1;
  }
  const resolveFromPath = path.join(rootReal, config.resolveFrom);
  if (!existsSync(resolveFromPath) || !lstatSync(resolveFromPath).isFile()) {
    console.error(`エラー: resolveFrom が通常ファイルとして存在しません: ${config.resolveFrom}`);
    return 1;
  }
  const allFiles = readdirSync(sourceRoot, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => path.join(entry.parentPath, entry.name))
    .sort();
  const tsFiles = allFiles.filter((file) => /\.[cm]?[jt]sx?$/.test(file));

  let hasIssues = false;
  try {
    for (const file of tsFiles) {
      const issues = checkSourceFile(sourceRoot, file, readFileSync(file, "utf8"), {
        rules: config.rules,
        sharedUiDirs: config.sharedUiDirs,
        tokensFile: config.tokensFile,
        resolveFromPath,
      });
      for (const issue of issues) {
        console.error(`${path.relative(rootReal, file)}:${issue.line}: ${issue.message}`);
        hasIssues = true;
      }
    }
  } catch (error) {
    console.error(`エラー: ${error instanceof Error ? error.message : String(error)}`);
    return 1;
  }

  for (const issue of checkSharedUiLayout(sourceRoot, allFiles, {
    sharedUiDirs: config.sharedUiDirs,
    internalSubdir: config.internalSubdir,
  })) {
    console.error(`${issue.file}: ${issue.message}`);
    hasIssues = true;
  }
  if (hasIssues) {
    return 1;
  }
  console.log("ソース境界・StyleX・共有 UI 構成を確認しました。");
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}

import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";
import { type NodePath, parseSync, traverse, type types } from "@babel/core";

const sharedRules = [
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

type SourceIssue = { line: number; message: string };
type LayoutIssue = { file: string; message: string };
type ModuleLiteral = types.StringLiteral | types.TemplateLiteral;

const RAW_COLOR_PATTERN = /#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\s*\(/i;

function isUnder(file: string, directory: string): boolean {
  return file === directory || file.startsWith(`${directory}/`);
}

function isRelative(specifier: string): boolean {
  return specifier.startsWith("./") || specifier.startsWith("../");
}

function isModuleReference(reference: NodePath<ModuleLiteral>): boolean {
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

function isStylexCreate(call: NodePath<types.CallExpression>): boolean {
  const { callee } = call.node;
  const identifier = callee.type === "MemberExpression" ? callee.object : callee;
  if (identifier.type !== "Identifier") return false;

  const imported = call.scope.getBinding(identifier.name)?.path;
  const declaration = imported?.parentPath;
  if (!declaration?.isImportDeclaration() || declaration.node.source.value !== "@stylexjs/stylex") {
    return false;
  }
  if (callee.type === "Identifier" && imported?.isImportSpecifier()) {
    const { imported: name } = imported.node;
    return (name.type === "Identifier" ? name.name : name.value) === "create";
  }
  if (
    callee.type === "MemberExpression" &&
    (imported?.isImportNamespaceSpecifier() || imported?.isImportDefaultSpecifier())
  ) {
    return callee.computed
      ? callee.property.type === "StringLiteral" && callee.property.value === "create"
      : callee.property.type === "Identifier" && callee.property.name === "create";
  }
  return false;
}

/** stylex.create() 引数内の生カラーコード直書きを検出する。 */
function collectRawColorIssues(call: NodePath<types.CallExpression>, issues: SourceIssue[]): void {
  call.traverse({
    StringLiteral(literal) {
      const match = literal.node.value.match(RAW_COLOR_PATTERN);
      if (match) {
        issues.push({
          line: literal.node.loc?.start.line ?? 1,
          message: `stylex.create() 内で生カラーコード（${match[0]}）を直書きせず、shared/styles/tokens.stylex.ts のセマンティックトークンを使用してください。`,
        });
      }
    },
    TemplateLiteral(literal) {
      const text = literal.node.quasis[0]?.value.cooked;
      if (literal.node.expressions.length !== 0 || text == null) return;
      const match = text.match(RAW_COLOR_PATTERN);
      if (match) {
        issues.push({
          line: literal.node.loc?.start.line ?? 1,
          message: `stylex.create() 内で生カラーコード（${match[0]}）を直書きせず、shared/styles/tokens.stylex.ts のセマンティックトークンを使用してください。`,
        });
      }
    },
  });
}

/** shared/ui と shared/components の 1 部品 1 ディレクトリ構成規約を検査する。 */
export function checkSharedUiLayout(sourceRoot: string, files: readonly string[]): LayoutIssue[] {
  const issues: LayoutIssue[] = [];
  const componentDirs = new Map<string, string[]>();

  for (const file of files) {
    const relative = path.relative(sourceRoot, file).split(path.sep).join("/");
    const rootKind = isUnder(relative, "shared/ui")
      ? "shared/ui"
      : isUnder(relative, "shared/components")
        ? "shared/components"
        : null;
    if (!rootKind) continue;

    const rest = relative.slice(`${rootKind}/`.length);
    const parts = rest.split("/");

    if (parts.length === 1) {
      const isAllowedRootTest =
        rootKind === "shared/ui" && /\.(?:test|test-utils)\.[cm]?[jt]sx?$/.test(parts[0] ?? "");
      if (!isAllowedRootTest) {
        issues.push({
          file: relative,
          message: `${rootKind} 直下にファイルを配置せず、1 部品 1 ディレクトリ配下へ配置してください。`,
        });
      }
      continue;
    }

    if (rootKind === "shared/ui" && parts[0] === "internal") {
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

    const componentName = primaryTsx[0]?.slice(0, -4) ?? ""; // 直前で primaryTsx.length === 1 を確認済み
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

/** リポジトリ内の依存先と StyleX の記述場所を検査する。 */
export function checkSourceFile(sourceRoot: string, file: string, source: string): SourceIssue[] {
  const relativeFile = path.relative(sourceRoot, file).split(path.sep).join("/");
  const forbidden = sharedRules.find(({ sources }) =>
    sources.some((directory) => isUnder(relativeFile, directory)),
  )?.forbidden;
  const isSharedUI =
    isUnder(relativeFile, "shared/ui") || isUnder(relativeFile, "shared/components");
  const isTokensDefinition = relativeFile === "shared/styles/tokens.stylex.ts";
  const isProduction = !/\.(?:test|spec|stories)\.[cm]?[jt]sx?$/.test(relativeFile);
  const ast = parseSync(source, {
    configFile: false,
    babelrc: false,
    sourceType: "unambiguous",
    parserOpts: { plugins: /\.[jt]sx$/.test(file) ? ["typescript", "jsx"] : ["typescript"] },
  });
  if (!ast) throw new Error(`${relativeFile} を解析できませんでした。`);

  const issues: SourceIssue[] = [];
  const checkReference = (reference: NodePath<ModuleLiteral>, specifier: string) => {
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

  traverse(ast, {
    StringLiteral(reference) {
      checkReference(reference, reference.node.value);
    },
    TemplateLiteral(reference) {
      const literal = reference.node.quasis[0]?.value.cooked;
      if (reference.node.expressions.length === 0 && literal != null) {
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
        collectRawColorIssues(call, issues);
      }
    },
  });

  return issues;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const sourceRoot = path.resolve(import.meta.dirname, "../src");
  const allFiles = readdirSync(sourceRoot, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => path.join(entry.parentPath, entry.name))
    .sort();
  const tsFiles = allFiles.filter((file) => /\.[cm]?[jt]sx?$/.test(file));
  for (const file of tsFiles) {
    for (const issue of checkSourceFile(sourceRoot, file, readFileSync(file, "utf8"))) {
      console.error(`${path.relative(process.cwd(), file)}:${issue.line}: ${issue.message}`);
      process.exitCode = 1;
    }
  }
  for (const issue of checkSharedUiLayout(sourceRoot, allFiles)) {
    console.error(`${issue.file}: ${issue.message}`);
    process.exitCode = 1;
  }
  if (!process.exitCode) {
    console.log("フロントエンドの依存方向・StyleX・共有 UI 構成を確認しました。");
  }
}

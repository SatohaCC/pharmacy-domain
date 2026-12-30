import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { maskCode } from "../../../../scripts/shared/mask-code.mts";
import {
  findUseCaseDocs,
  loadOkfConfig,
  type OkfConfig,
  parseFrontmatter,
  parseOkfCliArgs,
} from "./docs-okf.mts";

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildExcludedSpecRegex(excludedSpecs: readonly string[]): RegExp | null {
  if (excludedSpecs.length === 0) return null;
  const escaped = excludedSpecs.map(escapeRegExp);
  return new RegExp(`(?:^|[/\\\\])(${escaped.join("|")})$`);
}

export function isTargetSpecFile(relPosix: string, excludedSpecs: readonly string[] = []): boolean {
  if (!relPosix.endsWith(".spec.ts")) return false;
  const excludedRe = buildExcludedSpecRegex(excludedSpecs);
  return excludedRe === null || !excludedRe.test(relPosix);
}

interface SpecTestRef {
  title: string;
  refs: string[];
  valid: boolean;
  /** 宣言行（1始まり） */
  line: number;
}

interface OrphanRefs {
  refs: string[];
  line: number;
}

function lineNumberAt(text: string, index: number): number {
  let line = 1;
  for (let i = 0; i < index && i < text.length; i += 1) {
    if (text[i] === "\n") line += 1;
  }
  return line;
}

function findSkippedRangeEnd(masked: string, start: number): number {
  const arrow = masked.indexOf("=>", start);
  const openBrace = masked.indexOf("{", arrow >= 0 ? arrow : start);
  if (openBrace < 0) return masked.length;
  let depth = 0;
  for (let i = openBrace; i < masked.length; i += 1) {
    if (masked[i] === "{") depth += 1;
    if (masked[i] === "}") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return masked.length;
}

function buildRefPattern(bundleDir = "docs"): RegExp {
  const raw = path.posix
    .normalize(bundleDir.trim().replaceAll("\\", "/"))
    .replace(/^\/+|\/+$/g, "");
  const normalized = raw === "" || raw === "." ? "docs" : raw;
  const prefix = escapeRegExp(normalized);
  // バッククォート有無で後読みを分け、URL のクエリ・フラグメント・`/` 直後のバッククォート誤認を防ぐ。
  return new RegExp(
    `(?:(?<![\\w./\\\\=#-])\`(${prefix}\\/[^\\s\`]*\\.md)\`|(?<![\\w./\\\\=#\`-])(${prefix}\\/[^\\s\`]*\\.md))`,
    "g",
  );
}

function extractRefs(commentBody: string, bundleDir = "docs"): string[] {
  const lines = commentBody.split("\n");
  const markerIndex = lines.findIndex((line) => line.includes("対応ユースケース:"));
  if (markerIndex < 0) return [];
  const refPattern = buildRefPattern(bundleDir);
  const refs: string[] = [];
  for (const line of lines.slice(markerIndex)) {
    for (const match of line.matchAll(refPattern)) {
      const ref = match[1] ?? match[2];
      if (ref) refs.push(ref);
    }
  }
  return refs;
}

function normalizeRef(ref: string): string {
  return path.posix.normalize(ref.replaceAll("\\", "/"));
}

/** spec 本文から、対応注記が付いたテストとスキップ状態を静的に抽出する。 */
export function parseSpecTestRefs(
  content: string,
  bundleDir = "docs",
): {
  tests: SpecTestRef[];
  orphans: OrphanRefs[];
} {
  const text = content.replaceAll("\r\n", "\n");
  const masked = maskCode(text);

  const skippedRanges: { start: number; end: number }[] = [];
  const describePattern = /test\.describe(?:\.\w+)*\.(?:skip|fixme)\s*\(/g;
  for (const match of masked.matchAll(describePattern)) {
    skippedRanges.push({
      start: match.index,
      end: findSkippedRangeEnd(masked, match.index + match[0].length),
    });
  }

  const declarations: { index: number; title: string; modifier: string }[] = [];
  const declPattern = /\btest(?:\.(skip|fixme|only))?\s*\(/g;
  for (const match of masked.matchAll(declPattern)) {
    const rest = text.slice(match.index + match[0].length);
    const titleMatch = /^\s*(['"`])((?:\\.|(?!\1)[\s\S])*?)\1\s*,/.exec(rest);
    const interpolated =
      titleMatch?.[1] === "`" && /(?:^|[^\\])(?:\\\\)*\$\{/.test(titleMatch[2] ?? "");
    declarations.push({
      index: match.index,
      title: titleMatch && !interpolated ? (titleMatch[2] ?? "") : "",
      modifier: match[1] ?? "",
    });
  }

  const tests: SpecTestRef[] = [];
  const orphans: OrphanRefs[] = [];
  for (const match of text.matchAll(/\/\*[\s\S]*?\*\//g)) {
    const refs = extractRefs(match[0], bundleDir).map(normalizeRef);
    if (refs.length === 0) continue;
    const commentEnd = match.index + match[0].length;
    const decl = declarations.find((d) => d.index >= commentEnd);
    // 注記と宣言の間は空白と他のコメントのみを許す（「テスト直前に連続する」契約）。
    const adjacent = decl !== undefined && masked.slice(commentEnd, decl.index).trim() === "";
    if (decl === undefined || !adjacent) {
      orphans.push({ refs, line: lineNumberAt(text, match.index) });
      continue;
    }
    const inSkippedDescribe = skippedRanges.some(
      (range) => decl.index >= range.start && decl.index <= range.end,
    );
    tests.push({
      title: decl.title,
      refs,
      valid: decl.modifier === "" && !inSkippedDescribe,
      line: lineNumberAt(text, decl.index),
    });
  }
  return { tests, orphans };
}

function collectSpecFiles(
  root: string,
  relDir: string,
  excludedSpecs: readonly string[],
  out: string[],
): void {
  const absDir = path.join(root, relDir);
  if (!existsSync(absDir)) return;
  for (const entry of readdirSync(absDir, { withFileTypes: true })) {
    const rel = `${relDir}/${entry.name}`;
    if (entry.isSymbolicLink()) {
      throw new Error(`シンボリックリンクは許可されていません: ${rel}`);
    }
    if (entry.isDirectory()) {
      collectSpecFiles(root, rel, excludedSpecs, out);
    } else if (entry.isFile() && isTargetSpecFile(rel, excludedSpecs)) {
      out.push(rel);
    }
  }
}

export function listTargetSpecFiles(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const files: string[] = [];
  collectSpecFiles(root, cfg.e2eDir, cfg.e2eExcludedSpecs, files);
  return files.sort();
}

export function checkUsecaseE2eCoverage({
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
  const errors: string[] = [];

  const stableDocs = findUseCaseDocs(root, cfg).filter((rel) => {
    const content = readFileSync(path.join(root, rel), "utf8");
    const parsed = parseFrontmatter(content);
    return parsed.ok && parsed.data.type === "UseCase" && parsed.data.status === "stable";
  });

  const covered = new Set<string>();
  const invalidHints = new Map<string, string[]>();
  let specFiles: string[];
  try {
    specFiles = listTargetSpecFiles(root, cfg);
  } catch (error) {
    return [error instanceof Error ? error.message : String(error)];
  }
  for (const specRel of specFiles) {
    const { tests, orphans } = parseSpecTestRefs(
      readFileSync(path.join(root, specRel), "utf8"),
      cfg.bundleDir,
    );
    for (const orphan of orphans) {
      errors.push(
        `${specRel}:${orphan.line}: テストに結びつかない対応ユースケース注記があります: ${orphan.refs.join(", ")}`,
      );
    }
    for (const entry of tests) {
      for (const ref of entry.refs) {
        if (!existsSync(path.join(root, ref))) {
          errors.push(
            `${specRel}:${entry.line} のテスト「${entry.title}」の参照先が存在しません: ${ref}`,
          );
        } else if (entry.valid) {
          covered.add(ref);
        } else {
          const hints = invalidHints.get(ref) ?? [];
          hints.push(`${specRel}:${entry.line}「${entry.title}」`);
          invalidHints.set(ref, hints);
        }
      }
    }
  }

  for (const doc of stableDocs) {
    if (!covered.has(doc)) {
      const hints = invalidHints.get(doc);
      const suffix =
        hints !== undefined ? `（参照はありますが実行対象外です: ${hints.join(", ")}）` : "";
      errors.push(`安定版ユースケースに対応するE2Eがありません: ${doc}${suffix}`);
    }
  }
  return errors.sort();
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const fallbackRoot = path.resolve(import.meta.dirname, "../../../../");
  let root: string;
  let configPath: string;
  try {
    ({ root, configPath } = parseOkfCliArgs(args, { fallbackRoot, allowedFlags: [] }));
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }
  const problems = checkUsecaseE2eCoverage({ root, configPath });
  if (problems.length > 0) {
    for (const problem of problems) {
      console.error(problem);
    }
    console.error(`${problems.length} 件の対応不足を検出しました。`);
    process.exitCode = 1;
  } else {
    console.log("ユースケースとE2Eの対応に問題はありませんでした。");
  }
}

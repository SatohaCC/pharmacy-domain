import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { findUseCaseDocs, parseFrontmatter, resolveRootArg } from "./docs-okf.mts";
import { callbackBodyRange, extractBlockComments, hasExecutableBody, maskCode } from "./mask-code.mts";

/**
 * 安定版ユースケースと業務 E2E の対応を静的に検査する。
 *
 * 対象は CI で DB を伴って実行される Playwright プロジェクト（bootstrap と chromium）に
 * 沿い、`health` と `corporation-filters`（standalone）を除く `*.spec.ts` とする。
 * 実行対象の判定は `frontend/playwright.config.ts` に合わせること。
 */
const EXCLUDED_SPEC = /(?:^|[/\\])(health|corporation-filters)\.spec\.ts$/;
const E2E_DIR = "frontend/e2e";

export function isTargetSpecFile(relPosix: string): boolean {
  return relPosix.endsWith(".spec.ts") && !EXCLUDED_SPEC.test(relPosix);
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

function extractRefs(commentBody: string): string[] {
  const lines = commentBody.split("\n");
  const markerIndex = lines.findIndex((line) => line.includes("対応ユースケース:"));
  if (markerIndex < 0) return [];
  const refs: string[] = [];
  for (const line of lines.slice(markerIndex)) {
    for (const match of line.matchAll(/`?(docs\/[^\s`]*\.md)`?/g)) {
      if (match[1]) refs.push(match[1]);
    }
  }
  return refs;
}

function normalizeRef(ref: string): string {
  return path.posix.normalize(ref.replaceAll("\\", "/"));
}

/** spec 本文から、対応注記が付いたテストとスキップ状態を静的に抽出する。 */
export function parseSpecTestRefs(content: string): {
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

  const declarations: { index: number; title: string; modifier: string; hasBody: boolean }[] = [];
  // 正規表現の `.test(` や `foo.test(` を宣言として拾わない（#628）
  const declPattern = /(?<![\w$.])test(?:\.(skip|fixme|only|todo))?\s*\(/g;
  for (const match of masked.matchAll(declPattern)) {
    const rest = text.slice(match.index + match[0].length);
    const titleMatch = /^\s*(['"`])((?:\\.|(?!\1)[\s\S])*?)\1\s*,/.exec(rest);
    const interpolated = titleMatch?.[1] === "`" && /(?:^|[^\\])(?:\\\\)*\$\{/.test(titleMatch[2] ?? "");
    const body = callbackBodyRange(masked, match.index + match[0].length);
    const runtimeSkip = body
      ? /(?<![\w$.])test\.(?:skip|fixme)\s*\(/.test(masked.slice(body.start, body.end))
      : false;
    declarations.push({
      index: match.index,
      title: titleMatch && !interpolated ? (titleMatch[2] ?? "") : "",
      modifier: match[1] ?? "",
      hasBody: hasExecutableBody(masked, body) && !runtimeSkip,
    });
  }

  const tests: SpecTestRef[] = [];
  const orphans: OrphanRefs[] = [];
  // コメントアウトされた注記（// の中）や文字列内の注記は実在しない（#628）
  for (const comment of extractBlockComments(text)) {
    const refs = extractRefs(comment.text).map(normalizeRef);
    if (refs.length === 0) continue;
    const commentEnd = comment.end;
    const decl = declarations.find((d) => d.index >= commentEnd);
    // 注記と宣言の間は空白と他のコメントのみを許す（「テスト直前に連続する」契約）。
    const adjacent = decl !== undefined && masked.slice(commentEnd, decl.index).trim() === "";
    if (decl === undefined || !adjacent) {
      orphans.push({ refs, line: lineNumberAt(text, comment.start) });
      continue;
    }
    const inSkippedDescribe = skippedRanges.some(
      (range) => decl.index >= range.start && decl.index <= range.end,
    );
    tests.push({
      title: decl.title,
      refs,
      valid: decl.modifier === "" && !inSkippedDescribe && decl.hasBody,
      line: lineNumberAt(text, decl.index),
    });
  }
  return { tests, orphans };
}

function collectSpecFiles(root: string, relDir: string, out: string[]): void {
  const absDir = path.join(root, relDir);
  if (!existsSync(absDir)) return;
  for (const entry of readdirSync(absDir, { withFileTypes: true })) {
    const rel = `${relDir}/${entry.name}`;
    if (entry.isDirectory()) {
      collectSpecFiles(root, rel, out);
    } else if (isTargetSpecFile(rel)) {
      out.push(rel);
    }
  }
}

export function listTargetSpecFiles(root: string): string[] {
  const files: string[] = [];
  collectSpecFiles(root, E2E_DIR, files);
  return files.sort();
}

export function checkUsecaseE2eCoverage({ root }: { root: string }): string[] {
  const errors: string[] = [];

  const stableDocs = findUseCaseDocs(root).filter((rel) => {
    const content = readFileSync(path.join(root, rel), "utf8");
    const parsed = parseFrontmatter(content);
    return parsed.ok && parsed.data["type"] === "UseCase" && parsed.data["status"] === "stable";
  });

  const covered = new Set<string>();
  const invalidHints = new Map<string, string[]>();
  for (const specRel of listTargetSpecFiles(root)) {
    const { tests, orphans } = parseSpecTestRefs(
      readFileSync(path.join(root, specRel), "utf8"),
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
  const fallbackRoot = path.resolve(import.meta.dirname, "..");
  const root = resolveRootArg(process.argv.slice(2), fallbackRoot);
  const problems = checkUsecaseE2eCoverage({ root });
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

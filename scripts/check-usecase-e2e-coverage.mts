import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { findUseCaseDocs, parseFrontmatter, resolveRootArg } from "./docs-okf.mts";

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

/**
 * コメント・文字列・正規表現リテラル内を空白に置換した写しを返す（位置は元のまま）。
 * これによりコメントアウトや文字列内の `test(` を宣言として誤認しない。
 */
function maskCode(text: string): string {
  const out = [...text];
  const blank = (i: number): void => {
    if (out[i] !== "\n") out[i] = " ";
  };
  const isIdent = (ch: string): boolean => /[A-Za-z0-9_$]/.test(ch);
  let i = 0;
  let lastSignificant = "";
  let lastWord = "";
  while (i < text.length) {
    const ch = text[i];
    const next = text[i + 1] ?? "";
    if (ch === "/" && next === "/") {
      while (i < text.length && text[i] !== "\n") {
        blank(i);
        i += 1;
      }
      continue;
    }
    if (ch === "/" && next === "*") {
      blank(i);
      blank(i + 1);
      i += 2;
      while (i < text.length && !(text[i] === "*" && text[i + 1] === "/")) {
        blank(i);
        i += 1;
      }
      if (i < text.length) {
        blank(i);
        blank(i + 1);
        i += 2;
      }
      continue;
    }
    if (ch === "'" || ch === '"' || ch === "`") {
      blank(i);
      i += 1;
      while (i < text.length && text[i] !== ch) {
        if (text[i] === "\\") {
          blank(i);
          i += 1;
          if (i < text.length) {
            blank(i);
            i += 1;
          }
          continue;
        }
        blank(i);
        i += 1;
      }
      if (i < text.length) {
        blank(i);
        i += 1;
      }
      lastSignificant = ch;
      lastWord = "";
      continue;
    }
    const regexAllowed =
      "(,=:[!&|?{};+-*%<>^~".includes(lastSignificant) ||
      ["return", "typeof", "case", "delete", "void", "in", "of", "new"].includes(lastWord);
    if (ch === "/" && regexAllowed) {
      blank(i);
      i += 1;
      let inClass = false;
      while (i < text.length) {
        const c = text[i];
        if (c === "\\") {
          blank(i);
          i += 1;
          if (i < text.length) {
            blank(i);
            i += 1;
          }
          continue;
        }
        if (c === "[") inClass = true;
        if (c === "]") inClass = false;
        blank(i);
        i += 1;
        if (c === "/" && !inClass) break;
        if (c === "\n") break;
      }
      while (i < text.length && /[a-z]/.test(text[i])) {
        blank(i);
        i += 1;
      }
      lastSignificant = "/";
      lastWord = "";
      continue;
    }
    if (!/\s/.test(ch)) {
      lastSignificant = ch;
      lastWord = isIdent(ch) ? lastWord + ch : "";
    }
    i += 1;
  }
  return out.join("");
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
      refs.push(match[1]);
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

  const declarations: { index: number; title: string; modifier: string }[] = [];
  const declPattern = /\btest(?:\.(skip|fixme|only))?\s*\(/g;
  for (const match of masked.matchAll(declPattern)) {
    const rest = text.slice(match.index + match[0].length);
    const titleMatch = /^\s*(['"`])((?:\\.|(?!\1)[\s\S])*?)\1/.exec(rest);
    declarations.push({
      index: match.index,
      title: titleMatch ? titleMatch[2] : "",
      modifier: match[1] ?? "",
    });
  }

  const tests: SpecTestRef[] = [];
  const orphans: OrphanRefs[] = [];
  for (const match of text.matchAll(/\/\*[\s\S]*?\*\//g)) {
    const refs = extractRefs(match[0]).map(normalizeRef);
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

export function checkUsecaseE2eCoverage({ root }: { root: string }): string[] {
  const errors: string[] = [];

  const stableDocs = findUseCaseDocs(root).filter((rel) => {
    const content = readFileSync(path.join(root, rel), "utf8");
    const parsed = parseFrontmatter(content);
    return parsed.ok && parsed.data["type"] === "UseCase" && parsed.data["status"] === "stable";
  });

  const specFiles: string[] = [];
  collectSpecFiles(root, E2E_DIR, specFiles);
  specFiles.sort();

  const covered = new Set<string>();
  const invalidHints = new Map<string, string[]>();
  for (const specRel of specFiles) {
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

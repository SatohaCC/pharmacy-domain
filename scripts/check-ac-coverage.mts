import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

import { callbackBodyRange, hasExecutableBody, maskCode, matchingDelimiter } from "./mask-code.mts";

const acPattern = /\bAC[-_]?(\d{2,})(?![\w-])/gi;
const exemptionPattern = /^[ \t]*[-*][ \t]+AC対応の免除理由:[ \t]*([^\r\n]+)$/gm;

function numbers(source: string): string[] {
  return [...source.matchAll(acPattern)].map((match) => Number(match[1]).toString());
}

function visibleMarkdown(body: string): string {
  return body.replace(/<!--[\s\S]*?-->/g, "")
    .replace(/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}(?=\1)(?:`+|~+)[ \t]*\r?$|(?![\s\S]))/gm, "");
}

export function issueNumbers(body: string): string[] {
  const visible = visibleMarkdown(body);
  return [...new Set([...visible.matchAll(/\bcloses\s+#([1-9]\d*)\b/gi)].map((match) => match[1]!))];
}

/** 変更ファイル1件。文書のみ差分の自動免除の判定に使う（#634）。 */
export interface ChangedFileForCoverage {
  path: string;
  oldPath?: string;
  status?: string;
  before?: string;
  after?: string;
}

function normalizeRepoPath(path: string): string {
  return path.replaceAll("\\", "/").replace(/^\.\//, "");
}

function isIssueTemplatePath(path: string): boolean {
  return /^\.github\/ISSUE_TEMPLATE\/[^/]+\.yml$/.test(path);
}

type DocsCategory = "readme" | "docs" | "skill" | "issue-template";

function docsCategory(path: string): DocsCategory | undefined {
  if (path === "README.md") return "readme";
  if (path.startsWith("docs/") && path.endsWith(".md")) return "docs";
  if (/^\.agents\/skills\/(?:[^/]+\/)*SKILL\.md$/.test(path)) return "skill";
  if (isIssueTemplatePath(path)) return "issue-template";
  return undefined;
}

function hasDotSegment(path: string): boolean {
  return path.split("/").some((segment) => segment === "." || segment === "..");
}

/**
 * 案内文（description・placeholder・markdown項目のvalue）の行を取り除いた正規形を返す。
 * この検査器は依存インストール前のCIでも動くため外部パッケージを使わず、インデントで案内文の範囲だけを特定する。
 * タブやアンカーなど特定できない形は undefined を返し、自動免除の対象外にする。
 */
function normalizeIssueTemplate(source: string): string | undefined {
  const lines: string[] = [];
  let guidanceIndent: number | undefined;
  let itemType: string | undefined;
  for (const rawLine of source.split(/\r?\n/)) {
    if (rawLine.includes("\t")) return undefined;
    const trimmed = rawLine.trim();
    if (!trimmed) continue;
    const indent = rawLine.length - rawLine.trimStart().length;
    if (guidanceIndent !== undefined) {
      if (indent > guidanceIndent) continue;
      guidanceIndent = undefined;
    }
    const sequence = trimmed.startsWith("- ");
    const content = sequence ? trimmed.slice(2).trimStart() : trimmed;
    const effectiveIndent = sequence ? indent + 2 : indent;
    if (sequence) itemType = undefined;
    const keyMatch = /^([A-Za-z0-9_-]+):(?:\s+(.*))?$/.exec(content);
    if (!keyMatch) {
      if (/(^|\s)[&*][\w-]/.test(content)) return undefined;
      lines.push(`${" ".repeat(indent)}${trimmed}`);
      continue;
    }
    const [, key, rest] = keyMatch;
    if (key === "type") itemType = (rest ?? "").trim().replace(/^["']|["']$/g, "");
    if (key === "description" || key === "placeholder" || (key === "value" && itemType === "markdown")) {
      lines.push(`${" ".repeat(indent)}${sequence ? "- " : ""}${key}:`);
      guidanceIndent = effectiveIndent;
      continue;
    }
    if (/(^|\s)[&*][\w-]/.test(content)) return undefined;
    lines.push(`${" ".repeat(indent)}${trimmed}`);
  }
  return lines.join("\n");
}

/** Issueフォームの案内文だけが変わっているか（必須設定・既定ラベル・入力項目の定義は対象外）。 */
function isGuidanceOnlyChange(before: string | undefined, after: string | undefined): boolean {
  if (before === undefined || after === undefined) return false;
  const normalizedBefore = normalizeIssueTemplate(before);
  const normalizedAfter = normalizeIssueTemplate(after);
  return normalizedBefore !== undefined && normalizedBefore === normalizedAfter;
}

/**
 * 差分全体が文書のみ（README・docs・Skill手順・フォーム案内文）か判定する（#634）。
 * 差分が空の場合と、改名で許可範囲や許可区分をまたぐ場合は文書のみとしない。
 */
function isDocsOnlyDiff(changedFiles: readonly ChangedFileForCoverage[] | undefined): boolean {
  if (!changedFiles?.length) return false;
  return changedFiles.every((file) => {
    const path = normalizeRepoPath(file.path);
    if (hasDotSegment(path)) return false;
    const category = docsCategory(path);
    if (!category) return false;
    if (category === "issue-template" && !isGuidanceOnlyChange(file.before, file.after)) return false;
    const oldPath = file.oldPath ? normalizeRepoPath(file.oldPath) : undefined;
    if (oldPath && oldPath !== path) {
      if (hasDotSegment(oldPath) || docsCategory(oldPath) !== category) return false;
      if (category === "issue-template" && !isGuidanceOnlyChange(file.before, file.after)) return false;
    }
    return true;
  });
}

/** `git diff --name-status -z` の1件分（改名・コピーは旧新両パスを持つ）。 */
export interface ChangedEntry {
  status: string;
  oldPath: string;
  newPath: string;
}

/** `git diff --name-status -z` の出力断片をエントリへ変換する。 */
export function parseChangedEntries(parts: readonly string[]): ChangedEntry[] {
  const entries: ChangedEntry[] = [];
  const queue = [...parts];
  while (queue.length) {
    const status = queue.shift()!;
    const oldPath = queue.shift()!;
    const newPath = status.startsWith("R") || status.startsWith("C") ? queue.shift()! : oldPath;
    entries.push({ status, oldPath, newPath });
  }
  return entries;
}

export interface ChangedFileIo {
  before: (path: string) => string | undefined;
  after: (entry: ChangedEntry) => string | undefined;
}

/** エントリからAC検査用の変更一覧とテスト取得用マップを作る。 */
export function collectChangedFiles(
  entries: readonly ChangedEntry[],
  io: ChangedFileIo,
): { changedFiles: ChangedFileForCoverage[]; files: Map<string, string> } {
  const files = new Map<string, string>();
  const changedFiles: ChangedFileForCoverage[] = [];
  for (const entry of entries) {
    const renameOrCopy = entry.status.startsWith("R") || entry.status.startsWith("C");
    const deleted = entry.status.startsWith("D");
    const path = deleted ? entry.oldPath : entry.newPath;
    if (!deleted) files.set(entry.newPath, entry.oldPath);
    const file: ChangedFileForCoverage = {
      path,
      status: entry.status,
      ...(renameOrCopy ? { oldPath: entry.oldPath } : {}),
    };
    if (isIssueTemplatePath(normalizeRepoPath(path)) || isIssueTemplatePath(normalizeRepoPath(entry.oldPath))) {
      file.before = io.before(entry.oldPath);
      file.after = io.after(entry);
    }
    changedFiles.push(file);
  }
  return { changedFiles, files };
}

/** ローカル実行時の未追跡ファイルを未コミット差分に取り込む。 */
export function mergeUntrackedFiles(
  changedFiles: ChangedFileForCoverage[],
  files: Map<string, string>,
  untrackedPaths: readonly string[],
  readText: (path: string) => string | undefined,
): void {
  for (const file of untrackedPaths) {
    files.set(file, file);
    if (!changedFiles.some((changedFile) => changedFile.path === file)) {
      const entry: ChangedFileForCoverage = { path: file, status: "A" };
      if (isIssueTemplatePath(normalizeRepoPath(file))) entry.after = readText(file);
      changedFiles.push(entry);
    }
  }
}

interface TestMarker {
  name: string | undefined;
  labels: string[];
  issue: string | undefined;
  body: string;
}

const SKIP_MODIFIERS = new Set(["skip", "todo", "fixme", "only"]);

/** JS/TS のテスト宣言を、本体・skip・ネスト位置まで含めて判定する（#628）。 */
function jsTestMarkers(source: string): TestMarker[] {
  const masked = maskCode(source);
  interface Decl {
    kind: string;
    modifier: string;
    index: number;
    end: number;
    title: string | undefined;
    body: { start: number; end: number } | undefined;
  }
  const declarations: Decl[] = [];
  const pattern = /(?<![\w$.])(describe|test|it)(?:\.([A-Za-z]+))?\s*\(/g;
  for (const match of masked.matchAll(pattern)) {
    const kind = match[1]!;
    const modifier = match[2] ?? "";
    let cursor = match.index + match[0].length;
    if (modifier === "each") {
      // it.each([...])("title", cb) の形は each の引数を読み飛ばす
      const close = matchingDelimiter(masked, cursor - 1, "(", ")");
      if (close < 0) continue;
      const reopen = masked.indexOf("(", close);
      if (reopen < 0 || masked.slice(close + 1, reopen).trim() !== "") continue;
      cursor = reopen + 1;
    }
    const title = source.slice(cursor).match(/^\s*["'`]([^"'`]+)/)?.[1];
    declarations.push({
      kind,
      modifier,
      index: match.index,
      end: cursor,
      title,
      body: callbackBodyRange(masked, cursor),
    });
  }
  // describe 以外の関数本体（通常関数・テスト本体）の中にある宣言は収集されない
  const describeBodies = declarations
    .filter((d) => d.kind === "describe" && d.body)
    .map((d) => d.body!);
  const functionBodies: { start: number; end: number }[] = [];
  for (const match of masked.matchAll(/\bfunction\b[^{]*\{|=>\s*\{/g)) {
    const open = match.index + match[0].length - 1;
    if (describeBodies.some((range) => range.start === open)) continue;
    const close = matchingDelimiter(masked, open, "{", "}");
    if (close >= 0) functionBodies.push({ start: open, end: close });
  }
  const markers: TestMarker[] = [];
  for (const decl of declarations) {
    if (decl.kind === "describe") continue;
    if (SKIP_MODIFIERS.has(decl.modifier)) continue;
    if (!hasExecutableBody(masked, decl.body)) continue;
    const bodyText = masked.slice(decl.body!.start, decl.body!.end);
    if (/(?<![\w$.])(?:test|it)\.(?:skip|fixme)\s*\(/.test(bodyText)) continue;
    const inSkippedDescribe = declarations.some(
      (d) => d.kind === "describe" && SKIP_MODIFIERS.has(d.modifier) && d.body
        && decl.index > d.body.start && decl.index < d.body.end,
    );
    if (inSkippedDescribe) continue;
    const nested = functionBodies.some(
      (range) => decl.index > range.start && decl.index < range.end,
    );
    if (nested) continue;
    const previousLine = source.slice(0, Math.max(0, source.lastIndexOf("\n", decl.index))).split("\n").at(-1);
    const annotation = previousLine?.match(/^\s*\/\/\s+AC coverage(?: #(\d+))?:\s*(.*)$/);
    const labels = [...numbers(annotation?.[2] ?? ""), ...(annotation?.[1] ? [] : numbers(decl.title ?? ""))];
    if (labels.length) {
      markers.push({ name: decl.title, labels, issue: annotation?.[1], body: bodyText.replace(/\s+/g, " ") });
    }
  }
  return markers;
}

/** Python のテスト宣言を、本体・skip・ネスト位置まで含めて判定する（#628）。 */
function pythonTestMarkers(source: string): TestMarker[] {
  const code = maskPythonStrings(source);
  if (/^pytestmark\s*=.*\bskip\b/m.test(code)) return [];
  const lines = source.split("\n");
  const codeLines = code.split("\n");
  const markers: TestMarker[] = [];
  const stack: { indent: number; kind: "class" | "def"; skipped?: boolean }[] = [];
  let decorators: string[] = [];
  let pendingDecorator = "";
  let decoratorDepth = 0;
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i]!;
    const codeLine = codeLines[i] ?? "";
    const trimmed = codeLine.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const indent = line.length - line.trimStart().length;
    if (pendingDecorator || trimmed.startsWith("@")) {
      pendingDecorator = `${pendingDecorator} ${trimmed}`.trim();
      decoratorDepth += (trimmed.match(/\(/g)?.length ?? 0) - (trimmed.match(/\)/g)?.length ?? 0);
      if (decoratorDepth <= 0) {
        decorators.push(pendingDecorator);
        pendingDecorator = "";
        decoratorDepth = 0;
      }
      continue;
    }
    while (stack.length && indent <= stack.at(-1)!.indent) stack.pop();
    const classMatch = /^class\s+\w+/.test(trimmed);
    const defMatch = /^(?:async\s+)?def\s+(test_\w+)\s*\(/.exec(trimmed);
    const anyDef = /^(?:async\s+)?def\s+\w+\s*\(/.test(trimmed);
    if (defMatch) {
      const nestedInDef = stack.some((entry) => entry.kind === "def");
      const skipped =
        decorators.some((d) => /\b(?:skip|skipif|skipunless|xfail)\b/i.test(d)) ||
        stack.some((entry) => entry.kind === "class" && entry.skipped);
      const bodyLines: string[] = [];
      for (let j = i + 1; j < lines.length; j += 1) {
        const bodyLine = codeLines[j] ?? "";
        if (!bodyLine.trim() || bodyLine.trim().startsWith("#")) continue;
        const bodyIndent = bodyLine.length - bodyLine.trimStart().length;
        if (bodyIndent <= indent) break;
        bodyLines.push(bodyLine.trim());
      }
      const executable = bodyLines.filter((l) => !/^(?:pass|\.\.\.)\s*$/.test(l));
      const runtimeSkipped = executable.some((line) => /\b(?:pytest\.(?:skip|xfail)|self\.skipTest)\s*\(/.test(line));
      if (!nestedInDef && !skipped && !runtimeSkipped && executable.length) {
        const previousLine = lines.slice(0, i).reverse().find((l) => l.trim() !== "" && !l.trim().startsWith("@"));
        const annotation = previousLine?.match(/^\s*#\s+AC coverage(?: #(\d+))?:\s*(.*)$/);
        const name = defMatch[1]!.replaceAll("_", " ");
        const labels = [...numbers(annotation?.[2] ?? ""), ...(annotation?.[1] ? [] : numbers(name))];
        if (labels.length) {
          markers.push({ name, labels, issue: annotation?.[1], body: executable.join(" ") });
        }
      }
    }
    if (classMatch) {
      const skipped = decorators.some((d) => /\b(?:skip|skipif|skipunless|xfail)\b/i.test(d));
      stack.push({ indent, kind: "class", skipped });
    }
    else if (anyDef) stack.push({ indent, kind: "def" });
    decorators = [];
  }
  return markers;
}

/** Python の文字列リテラルを空白化し、docstring内の偽テスト宣言を除外する。 */
function maskPythonStrings(source: string): string {
  const out = source.split("");
  const blank = (index: number): void => {
    if (out[index] !== "\n") out[index] = " ";
  };
  let i = 0;
  while (i < source.length) {
    const quote = source[i];
    if (quote === "#") {
      while (i < source.length && source[i] !== "\n") i += 1;
      continue;
    }
    if (quote !== "'" && quote !== '"') {
      i += 1;
      continue;
    }
    const triple = source.slice(i, i + 3) === quote.repeat(3);
    const delimiter = triple ? quote.repeat(3) : quote;
    for (let n = 0; n < delimiter.length; n += 1) blank(i + n);
    i += delimiter.length;
    while (i < source.length) {
      if (source[i] === "\\") {
        blank(i);
        i += 1;
        if (i < source.length) {
          blank(i);
          i += 1;
        }
        continue;
      }
      if (source.slice(i, i + delimiter.length) === delimiter) {
        for (let n = 0; n < delimiter.length; n += 1) blank(i + n);
        i += delimiter.length;
        break;
      }
      blank(i);
      i += 1;
    }
  }
  return out.join("");
}

function testMarkers(source: string): TestMarker[] {
  const python = /^\s*(?:async\s+)?def\s+test_/m.test(source);
  return python ? pythonTestMarkers(source) : jsTestMarkers(source);
}

/** 振り返り欄が指す対応テストが実在し、実行対象で本体があるか（#628）。 */
export function hasValidTestDeclaration(source: string, testName: string): boolean {
  const python = /^\s*(?:async\s+)?def\s+test_/m.test(source);
  if (python) {
    return pythonTestMarkers(source).length >= 0
      && new RegExp(`^\\s*(?:async\\s+)?def\\s+${testName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*\\(`, "m").test(source)
      && pythonDeclarationValid(source, testName);
  }
  const masked = maskCode(source);
  const pattern = /(?<![\w$.])(?:test|it)(?:\.([A-Za-z]+))?\s*\(/g;
  for (const match of masked.matchAll(pattern)) {
    if (SKIP_MODIFIERS.has(match[1] ?? "")) continue;
    let cursor = match.index + match[0].length;
    if (match[1] === "each") {
      const close = matchingDelimiter(masked, cursor - 1, "(", ")");
      if (close < 0) continue;
      const reopen = masked.indexOf("(", close);
      if (reopen < 0) continue;
      cursor = reopen + 1;
    }
    const title = source.slice(cursor).match(/^\s*["'`]([^"'`]+)["'`]\s*,/)?.[1];
    if (title !== testName) continue;
    if (hasExecutableBody(masked, callbackBodyRange(masked, cursor))) return true;
  }
  return false;
}

function pythonDeclarationValid(source: string, testName: string): boolean {
  // AC ラベルなしでも判定できるよう、名前を差し替えた写しで同じ判定を通す
  const probe = source.replace(
    new RegExp(`(def\\s+)${testName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(\\s*\\()`),
    "$1test_ac01_probe$2",
  );
  return pythonTestMarkers(probe).some((marker) => marker.name === "test ac01 probe");
}

export function validateCoverage(
  issues: ReadonlyMap<string, string>,
  tests: readonly { source: string; baseline?: string }[],
  prBody: string,
  changedFiles?: readonly ChangedFileForCoverage[],
): string[] {

  const expected = new Map<string, Set<string>>();
  const errors: string[] = [];
  for (const [issue, body] of issues) {
    const ids = new Set<string>();
    for (const match of visibleMarkdown(body).matchAll(/^\s*(?:[-*]|\d+\.)\s+(?:\[[ xX]\]\s+)?(?:\*\*)?AC-(\d{2,})\b(?!-)/gm)) {
      const id = Number(match[1]).toString();
      if (ids.has(id)) errors.push(`#${issue} AC-${id.padStart(2, "0")}: Issue 内で重複`);
      ids.add(id);
    }
    if (ids.size) expected.set(issue, ids);
    for (let id = 1; id <= ids.size; id++) {
      if (!ids.has(String(id))) errors.push(`#${issue} AC-${String(id).padStart(2, "0")}: Issue 内で欠番`);
    }
  }
  const seen = new Set<string>();
  for (const { source, baseline } of tests) {
    const previous = new Set(testMarkers(baseline ?? "").map((marker) => JSON.stringify(marker)));
    for (const marker of testMarkers(source)) {
      if (previous.has(JSON.stringify(marker))) continue;
      const { labels, issue: explicitIssue } = marker;
      for (const id of labels) {
        const issue = explicitIssue ?? (expected.size === 1 ? expected.keys().next().value : undefined);
        if (!issue || !expected.get(issue)?.has(id)) {
          errors.push(`AC-${id.padStart(2, "0")}: ${issue ? `#${issue} に定義されていません` : "対応 Issue を特定できません"}`);
          continue;
        }
        seen.add(`${issue}:${id}`);
      }
    }
  }
  const waived = new Set<string>();
  for (const match of visibleMarkdown(prBody).matchAll(exemptionPattern)) {
    const reason = match[1]!.trim();
    const plainReason = reason.replace(/[。.]$/, "").replace(/^[\s`"'「『“‘]+|[\s`"'」』”’]+$/g, "");
    if (!plainReason || /^(?:TODO|TBD|具体的な理由|未記入|なし|不要|該当なし|<.*>)[。.]?$/i.test(plainReason)) continue;
    const explicitIssue = reason.match(/^#([1-9]\d*)\b/)?.[1];
    const ids = numbers(reason);
    const allScope = /全\s*AC|すべての\s*AC|全体/.test(reason);
    // 対象範囲（#Issue・AC番号・全AC）の明記が必須（#628）。範囲なし全体免除は通さない
    if (!ids.length && !explicitIssue && !allScope) {
      errors.push("AC対応の免除には対象範囲（#Issue、AC番号、または全AC）の明記が必要です");
      continue;
    }
    // 理由は範囲表記を除いて最低限の長さを要求する（文字数は補助判定）
    const reasonBody = plainReason
      .replace(/^#\d+\s*/, "")
      .replace(/\bAC[-_]?\d{2,}\b/gi, "")
      .replace(/全\s*AC|すべての\s*AC|全体/g, "")
      .replace(/[\s、。・:：,]/g, "");
    if (reasonBody.length < 4) {
      errors.push("AC対応の免除理由が具体的ではありません");
      continue;
    }
    const issue = explicitIssue ?? (expected.size === 1 ? expected.keys().next().value : undefined);
    if (!issue) {
      errors.push("複数 Issue が対象の場合は Issue ごとに免除理由が必要です");
      continue;
    }
    const issueIds = expected.get(issue);
    if (!ids.length && !issueIds) {
      errors.push(`#${issue}: 免除対象の Issue に AC がありません`);
      continue;
    }
    for (const id of ids.length ? ids : issueIds ?? []) {
      if (expected.get(issue)?.has(id)) {
        waived.add(`${issue}:${id}`);
      } else {
        errors.push(`AC-${id.padStart(2, "0")}: 免除対象の Issue または AC を特定できません`);
      }
    }
  }
  // 文書のみの差分は、対応テストや免除行がなくてもAC対応を満たす（#634）。Red凍結など他のゲートは変更しない
  const docsOnlyWaived = isDocsOnlyDiff(changedFiles);
  if (!docsOnlyWaived) {
    if (!expected.size) errors.push("AC を持つ Closes 対象 Issue または AC対応の免除理由が必要です");
    for (const [issue, ids] of expected) {
      for (const id of ids) {
        const key = `${issue}:${id}`;
        if (!seen.has(key) && !waived.has(key)) errors.push(`#${issue} AC-${id.padStart(2, "0")}: 対応テストがありません`);
      }
    }
  }
  return [...new Set(errors)];
}

function github(args: string[]): string {
  return execFileSync("gh", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

function gitPaths(args: string[]): string[] {
  return execFileSync("git", args, { encoding: "utf8" }).split("\0").filter(Boolean);
}

function check(mode: string): void {
  let body: string;
  let repository: string;
  let head: string | undefined;
  let base: string;
  if (mode === "ci" && process.env.GITHUB_EVENT_PATH) {
    const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
    const pr = event.pull_request;
    body = pr.body ?? "";
    repository = event.repository.full_name;
    base = gitPaths(["merge-base", pr.base.sha, pr.head.sha])[0]!.trim();
    head = pr.head.sha;
  } else if (mode === "local") {
    const pr = JSON.parse(github(["pr", "view", "--json", "body,baseRefName"]));
    body = pr.body ?? "";
    base = gitPaths(["merge-base", `origin/${pr.baseRefName}`, "HEAD"])[0]!.trim();
    repository = github(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]).trim();
  } else {
    throw new Error("使い方: node scripts/check-ac-coverage.mts ci|local");
  }
  const issues = new Map(issueNumbers(body).map((id) => [
    id, github(["api", `repos/${repository}/issues/${id}`, "--jq", ".body // \"\""]),
  ]));
  const readBlob = (ref: string, path: string): string | undefined => {
    const result = spawnSync("git", ["show", `${ref}:${path}`], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
    return result.status === 0 ? result.stdout : undefined;
  };
  const entries = parseChangedEntries(
    gitPaths(["diff", "--name-status", "--find-renames", "--diff-filter=AMRCDT", "-z", base, ...(head ? [head] : [])]),
  );
  const { changedFiles, files } = collectChangedFiles(entries, {
    before: (path) => readBlob(base, path),
    after: (entry) => entry.status.startsWith("D") ? undefined
      : head ? readBlob(head, entry.newPath)
      : existsSync(entry.newPath) ? readFileSync(entry.newPath, "utf8") : undefined,
  });
  if (!head) {
    mergeUntrackedFiles(
      changedFiles,
      files,
      gitPaths(["ls-files", "--others", "--exclude-standard", "-z"]),
      (path) => existsSync(path) ? readFileSync(path, "utf8") : undefined,
    );
  }
  const sources = [...files].filter(([file]) =>
    /(?:^|\/)(?:test_[^/]+\.py|[^/]+\.(?:test|spec)\.[cm]?[jt]sx?)$/.test(file) && (head || existsSync(file))
  ).map(([file, oldPath]) => {
    const before = spawnSync("git", ["show", `${base}:${oldPath}`], { encoding: "utf8" });
    const source = head
      ? execFileSync("git", ["show", `${head}:${file}`], { encoding: "utf8" })
      : readFileSync(file, "utf8");
    return { source, baseline: before.status === 0 ? before.stdout : undefined };
  });
  const errors = validateCoverage(issues, sources, body, changedFiles);
  if (errors.length) {
    console.error(errors.join("\n"));
    process.exitCode = 1;
  }
}

if (import.meta.main) {
  const mode = process.argv[2];
  try {
    check(mode ?? "");
  } catch (error) {
    console.error(`[AC対応] ${error instanceof Error ? error.message : String(error)}`);
    if (mode !== "local") process.exitCode = 1;
  }
}

import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

import { parse as parseYaml } from "yaml";

import { maskCode } from "./mask-code.mts";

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

function canonicalStringify(value: unknown): string {
  if (value === null) return "null";
  if (value instanceof Date) return `date:${value.toISOString()}`;
  if (value instanceof Map) {
    const entries = [...value.entries()]
      .map(([key, entryValue]) => `${canonicalStringify(key)}=>${canonicalStringify(entryValue)}`)
      .sort();
    return `map:{${entries.join(",")}}`;
  }
  if (value instanceof Set) {
    const items = [...value].map(canonicalStringify).sort();
    return `set:[${items.join(",")}]`;
  }
  if (Array.isArray(value)) return `[${value.map(canonicalStringify).join(",")}]`;
  switch (typeof value) {
    case "string":
      return JSON.stringify(value);
    case "number":
    case "boolean":
    case "bigint":
      return `${typeof value}:${String(value)}`;
    case "undefined":
      return "undefined:";
    case "object": {
      const entries = Object.entries(value).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
      return `{${entries.map(([key, entryValue]) => `${JSON.stringify(key)}:${canonicalStringify(entryValue)}`).join(",")}}`;
    }
    default:
      return `${typeof value}:`;
  }
}

/** Issueフォームの案内文だけが変わっているか（必須設定・既定ラベル・入力項目の定義は対象外）。 */
function isGuidanceOnlyChange(before: string | undefined, after: string | undefined): boolean {
  if (before === undefined || after === undefined) return false;
  try {
    const stripGuidance = (source: string): string => {
      const doc: unknown = parseYaml(source);
      if (typeof doc !== "object" || doc === null) throw new Error("フォーム定義がオブジェクトではありません");
      const root = doc as Record<string, unknown>;
      delete root.description;
      if (Array.isArray(root.body)) {
        for (const item of root.body) {
          if (typeof item !== "object" || item === null) continue;
          const record = item as Record<string, unknown>;
          if (typeof record.attributes !== "object" || record.attributes === null) continue;
          const attributes = record.attributes as Record<string, unknown>;
          delete attributes.description;
          delete attributes.placeholder;
          if (record.type === "markdown") delete attributes.value;
        }
      }
      return canonicalStringify(root);
    };
    return stripGuidance(before) === stripGuidance(after);
  } catch {
    return false;
  }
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

function testMarkers(source: string) {
  const markers = [];
  const python = /^\s*(?:async\s+)?def\s+test_/m.test(source);
  const code = python
    ? source.replace(/("""|''')[\s\S]*?\1/g, (value) => value.replace(/[^\r\n]/g, " "))
    : maskCode(source);
  const declarations = python
    ? /^\s*(?:async\s+)?def\s+(test_\w+)\(/gm
    : /(?:^|[^.\w$])(?:test|it)(?:\.(?:only|concurrent|each\([\s\S]*?\)(?=\s*\()))?\s*\(/gm;
  for (const declaration of code.matchAll(declarations)) {
    const start = declaration.index + declaration[0].search(python ? /\b(?:async|def)\b/ : /\b(?:test|it)\b/);
    const previousLine = source.slice(0, Math.max(0, source.lastIndexOf("\n", start))).split("\n").at(-1);
    const annotation = previousLine?.match(/^\s*(?:\/\/|#)\s+AC coverage(?: #(\d+))?:\s*(.*)$/);
    const name = python ? declaration[1]?.replaceAll("_", " ")
      : source.slice(declaration.index + declaration[0].length).match(/^\s*["'`]([^"'`]+)/)?.[1];
    const labels = [...numbers(annotation?.[2] ?? ""), ...(annotation?.[1] ? [] : numbers(name ?? ""))];
    if (labels.length) markers.push({ name, labels, issue: annotation?.[1] });
  }
  return markers;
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
  let waiveAll = false;
  for (const match of visibleMarkdown(prBody).matchAll(exemptionPattern)) {
    const reason = match[1]!.trim();
    const plainReason = reason.replace(/[。.]$/, "").replace(/^[\s`"'「『“‘]+|[\s`"'」』”’]+$/g, "");
    if (!plainReason || /^(?:TODO|TBD|具体的な理由|未記入|なし|不要|該当なし|<.*>)[。.]?$/i.test(plainReason)) continue;
    const explicitIssue = reason.match(/^#([1-9]\d*)\b/)?.[1];
    const ids = numbers(reason);
    if (!ids.length && !explicitIssue) {
      if (expected.size <= 1) {
        waiveAll = true;
      } else {
        errors.push("複数 Issue が対象の場合は Issue ごとに免除理由が必要です");
      }
      continue;
    }
    const issue = explicitIssue ?? (expected.size === 1 ? expected.keys().next().value : undefined);
    const issueIds = issue ? expected.get(issue) : undefined;
    if (!ids.length && !issueIds) {
      errors.push(`#${issue}: 免除対象の Issue に AC がありません`);
      continue;
    }
    for (const id of ids.length ? ids : issueIds ?? []) {
      if (issue && expected.get(issue)?.has(id)) {
        waived.add(`${issue}:${id}`);
      } else {
        errors.push(`AC-${id.padStart(2, "0")}: 免除対象の Issue または AC を特定できません`);
      }
    }
  }
  // 文書のみの差分は、対応テストや免除行がなくてもAC対応を満たす（#634）。Red凍結など他のゲートは変更しない
  const docsOnlyWaived = isDocsOnlyDiff(changedFiles);
  if (!waiveAll && !docsOnlyWaived) {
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

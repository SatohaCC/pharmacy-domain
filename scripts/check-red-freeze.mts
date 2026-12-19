/** Red 凍結検査。Red SHA と PR head の差分が凍結対象を侵していないか検証する。 */
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

export interface FreezeChangedFile {
  path: string;
  status: "A" | "M" | "D" | "R";
}

export interface ApprovalComment {
  body: string;
  author: string;
}

export interface RedApproval {
  issue: number;
  branch: string;
  redSha: string;
  approver: string;
  commentAuthor: string;
}

/**
 * 凍結対象のテスト関連パス。ランナーごとに列挙する。
 * - pytest: backend/tests 配下と収集設定
 * - Vitest: frontend の単体テストと設定・セットアップ
 * - Playwright E2E: frontend/e2e 配下と設定
 * - Storybook: frontend/storybook-tests 配下と設定
 * - スクリプト: scripts 配下のテストと設定
 */
export const FROZEN_PATHS: readonly string[] = [
  "backend/tests/** (test_*.py・*_test.py・conftest.py・ヘルパー・__init__.py を含む)",
  "backend/pyproject.toml (pytest の収集・実行設定)",
  "frontend/src/**/*.test.{ts,tsx} (Vitest のテスト本体)",
  "frontend/src/**/*.test-utils.* (Vitest の共有テストヘルパー。新設も再記録)",
  "frontend/vitest.config.mts (Vitest の収集・実行設定)",
  "frontend/vitest.setup.ts (Vitest の共通セットアップ)",
  "frontend/e2e/** (*.spec.ts と共有ヘルパーを含む)",
  "frontend/playwright.config.ts (E2E の実行設定)",
  "frontend/storybook-tests/** (*.spec.ts と contrast.ts を含む)",
  "frontend/playwright.storybook.config.ts (Storybook テストの実行設定)",
  "frontend/.storybook/** (Storybook の設定)",
  "scripts/*.test.mts (スクリプトのテスト本体)",
  "scripts/*.mts (テストと共有する検査実装。本体・CI 配線の変更時は再記録)",
  "scripts/tsconfig.json (スクリプトテストの実行設定)",
  ".github/workflows/ci.yml (検査配線。変更時は再記録)",
  "**/__snapshots__/** (スナップショット)",
];
// 対象外: frontend/package.json・pnpm-lock.yaml 等の依存定義は試行範囲外とし #606 で扱う。

const FROZEN_PREFIXES = [
  "backend/tests/",
  "frontend/e2e/",
  "frontend/storybook-tests/",
  "frontend/.storybook/",
];

const FROZEN_EXACT = new Set([
  "backend/pyproject.toml",
  "frontend/vitest.config.mts",
  "frontend/vitest.setup.ts",
  "frontend/playwright.config.ts",
  "frontend/playwright.storybook.config.ts",
  "scripts/tsconfig.json",
]);

const SNAPSHOT_SEGMENT = "__snapshots__/";

function normalizePath(file: string): string {
  return file.replaceAll("\\", "/").replace(/^\.\//, "");
}

function isFrontendUnitTest(file: string): boolean {
  if (!file.startsWith("frontend/src/")) return false;
  return file.endsWith(".test.ts") || file.endsWith(".test.tsx");
}

function isBackendTestFile(file: string): boolean {
  if (!file.startsWith("backend/tests/")) return false;
  const base = file.slice("backend/tests/".length);
  const name = base.split("/").at(-1) ?? "";
  if (!name.endsWith(".py")) return false;
  const stem = name.slice(0, -".py".length);
  return stem.startsWith("test_") || stem.endsWith("_test");
}

function isFrontendTestHelper(file: string): boolean {
  if (!file.startsWith("frontend/src/")) return false;
  return file.includes(".test-utils.");
}

function isE2eSpec(file: string): boolean {
  return file.startsWith("frontend/e2e/") && file.endsWith(".spec.ts");
}

function isStorybookSpec(file: string): boolean {
  return (
    file.startsWith("frontend/storybook-tests/") && file.endsWith(".spec.ts")
  );
}

function isScriptsTest(file: string): boolean {
  return file.startsWith("scripts/") && file.endsWith(".test.mts");
}

/** 凍結対象パスかを判定する。 */
export function isFrozenPath(file: string): boolean {
  const rel = normalizePath(file);
  if (FROZEN_EXACT.has(rel)) return true;
  if (rel.includes(SNAPSHOT_SEGMENT)) return true;
  if (isFrontendUnitTest(rel)) return true;
  if (isFrontendTestHelper(rel)) return true;
  if (isBackendTestFile(rel)) return true;
  if (isE2eSpec(rel)) return true;
  if (isStorybookSpec(rel)) return true;
  if (isScriptsTest(rel)) return true;
  if (rel === ".github/workflows/ci.yml") return true;
  for (const prefix of FROZEN_PREFIXES) {
    if (rel.startsWith(prefix)) return true;
  }
  if (rel.startsWith("scripts/") && rel.endsWith(".mts")) return true;
  return false;
}

/** 許可する独立した新規テストファイルかを判定する。 */
export function isAllowedNewTestFile(file: string): boolean {
  const rel = normalizePath(file);
  return (
    isBackendTestFile(rel) ||
    isFrontendUnitTest(rel) ||
    isE2eSpec(rel) ||
    isStorybookSpec(rel) ||
    isScriptsTest(rel)
  );
}

/** Red SHA と head 間の差分が凍結違反かを検証する。 */
export function validateFreezeDiff(
  changed: readonly FreezeChangedFile[],
  redSha: string,
): { ok: boolean; errors: string[] } {
  const errors: string[] = [];
  if (!redSha.trim()) {
    errors.push("Red SHA が指定されていません");
    return { ok: false, errors };
  }
  for (const file of changed) {
    const rel = normalizePath(file.path);
    if (!isFrozenPath(rel)) continue;
    if (file.status === "A" && isAllowedNewTestFile(rel)) continue;
    errors.push(`凍結対象の変更を検出: ${file.status} ${rel}`);
  }
  return { ok: errors.length === 0, errors };
}

function parseField(body: string, names: readonly string[]): string | null {
  for (const name of names) {
    const match = body.match(
      new RegExp(`^(?:[^\\S\\r\\n]*[-*+][^\\S\\r\\n]+)?[^\\S\\r\\n]*${name}\\s*[:：]\\s*(.+)$`, "m"),
    );
    if (match) return stripWrapping(match[1]!.trim());
  }
  return null;
}

/** 値の前後を囲むバッククォートや引用符を取り除く。 */
function stripWrapping(value: string): string {
  const wraps = new Set(["`", "\"", "'", "「", "」", "『", "』", "“", "”", "‘", "’"]);
  let result = value.trim();
  while (result.length >= 2 && wraps.has(result[0]!) && wraps.has(result.at(-1)!)) {
    result = result.slice(1, -1).trim();
  }
  return result;
}

/** 承認記録の行頭マーカーに一致するか。文中の言及では発動しない。 */
export function hasRecordMarker(body: string): boolean {
  return /^Red承認記録\s*$/m.test(body);
}

/** Issue コメントから Red 承認記録を取り出す。Issue 欄が無い場合は対象 Issue を補う。 */
export function parseApprovalComment(
  comment: ApprovalComment,
  defaultIssue?: number,
): RedApproval | null {
  const { body, author } = comment;
  if (!hasRecordMarker(body)) return null;
  const issueText = parseField(body, ["Issue"]);
  const branch = parseField(body, ["対象ブランチ"]);
  const redSha = parseField(body, ["Red SHA"]);
  const approver = parseField(body, ["承認者"]);
  if (!branch || !redSha || !approver) return null;
  let issue: number;
  if (issueText) {
    issue = Number(issueText.replace(/^#/, "").trim());
    if (!Number.isInteger(issue) || issue <= 0) return null;
  } else if (defaultIssue !== undefined && Number.isInteger(defaultIssue) && defaultIssue > 0) {
    issue = defaultIssue;
  } else {
    return null;
  }
  if (!redSha.trim() || !branch.trim() || !approver.trim()) return null;
  return {
    issue,
    branch: branch.trim(),
    redSha: redSha.trim(),
    approver: approver.trim(),
    commentAuthor: author,
  };
}

/** 該当 Issue・ブランチの最新承認記録を選ぶ。 */
export function selectLatestApproval(
  comments: readonly ApprovalComment[],
  issue: number,
  branch: string,
): RedApproval | null {
  let latest: RedApproval | null = null;
  for (const comment of comments) {
    const approval = parseApprovalComment(comment, issue);
    if (!approval) continue;
    if (approval.issue !== issue) continue;
    if (approval.branch !== branch) continue;
    latest = approval;
  }
  return latest;
}

/** 承認記録と head の整合を検証する。 */
export function validateApproval(
  approval: RedApproval | null,
  headSha: string,
  isAncestor: boolean,
): { ok: boolean; errors: string[] } {
  if (!approval) return { ok: false, errors: ["承認記録がありません"] };
  const errors: string[] = [];
  if (!headSha.trim()) errors.push("head SHA が指定されていません");
  if (approval.commentAuthor !== approval.approver) {
    errors.push("承認者とコメント投稿者が一致しません");
  }
  if (!isAncestor) {
    errors.push("Red SHA が PR head の祖先にありません");
  }
  return { ok: errors.length === 0, errors };
}

function github(args: string[]): string {
  return execFileSync("gh", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

function gitShow(args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

/** PR 本文から対象 Issue 番号を取り出す。GitHub のクローズキーワードに対応する。 */
export function extractIssueNumbers(body: string): string[] {
  const visible = body
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}\1[ \t]*\r?$|$)/gm, "")
    .replace(/`[^`\n]*`/g, "");
  const ids: string[] = [];
  const keywordLists =
    /\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+((?:[\w.-]+\/[\w.-]+)?#\d+(?:\s*,\s*(?:[\w.-]+\/[\w.-]+)?#\d+)*)/gi;
  for (const match of visible.matchAll(keywordLists)) {
    for (const number of match[1]!.matchAll(/#([1-9]\d*)\b/g)) {
      ids.push(number[1]!);
    }
  }
  return [...new Set(ids)];
}

/** Issue コメント取得結果を ApprovalComment 配列に変換する。ページ配列の入れ子も平坦化する。 */
export function decodeCommentsJson(raw: string): ApprovalComment[] {
  const parsed: unknown = JSON.parse(raw);
  if (!Array.isArray(parsed)) {
    throw new Error("承認記録の取得結果を解釈できませんでした");
  }
  const entries: unknown[] = [];
  for (const page of parsed) {
    if (Array.isArray(page)) entries.push(...page);
    else entries.push(page);
  }
  const comments: ApprovalComment[] = [];
  for (const entry of entries) {
    if (typeof entry !== "object" || entry === null) {
      throw new Error("承認記録の取得結果を解釈できませんでした");
    }
    const record = entry as Record<string, unknown>;
    const body = record.body ?? "";
    let author: string | null = null;
    if (typeof record.author === "string") {
      author = record.author;
    } else if (record.user !== null && typeof record.user === "object") {
      const login = (record.user as Record<string, unknown>).login;
      if (typeof login === "string") author = login;
    }
    if (typeof body !== "string" || author === null) {
      throw new Error("承認記録の取得結果を解釈できませんでした");
    }
    comments.push({ body, author });
  }
  return comments;
}

function fetchComments(repository: string, issue: string): ApprovalComment[] {
  const raw = github([
    "api",
    `repos/${repository}/issues/${issue}/comments`,
    "--paginate",
    "--slurp",
  ]);
  return decodeCommentsJson(raw);
}

/** `git diff --name-status -z` の出力を凍結検査の差分形式に変換する。改名は新旧両方を残す。 */
export function parseNameStatus(parts: readonly string[]): FreezeChangedFile[] {
  const changed: FreezeChangedFile[] = [];
  let index = 0;
  while (index < parts.length) {
    const status = parts[index++]!;
    const code = status.slice(0, 1).toUpperCase();
    if (code === "R") {
      const oldPath = parts[index++] ?? "";
      const newPath = parts[index++] ?? oldPath;
      if (oldPath) changed.push({ path: oldPath, status: "R" });
      if (newPath && newPath !== oldPath) changed.push({ path: newPath, status: "R" });
    } else {
      const filePath = parts[index++] ?? "";
      if (!filePath) continue;
      changed.push({
        path: filePath,
        status: code === "A" ? "A" : code === "D" ? "D" : "M",
      });
    }
  }
  return changed;
}

function collectChanged(base: string, head: string): FreezeChangedFile[] {
  const raw = gitShow(["diff", "--name-status", "--find-renames", "-z", base, head, "--"]).split("\0").filter(Boolean);
  return parseNameStatus(raw);
}

function isAncestorCommit(redSha: string, head: string): boolean {
  const result = spawnSync("git", ["merge-base", "--is-ancestor", "--", redSha, head], { encoding: "utf8" });
  return result.status === 0;
}

/** 該当 Issue に有効な Red 承認記録が一つでもあるか。 */
export function hasAnyApproval(comments: readonly ApprovalComment[], issue: number): boolean {
  return comments.some((comment) => parseApprovalComment(comment, issue)?.issue === issue);
}

/** Red承認記録らしいコメントがあるか（解析可否を問わない）。 */
export function hasApprovalMarker(comments: readonly ApprovalComment[]): boolean {
  return comments.some((comment) => hasRecordMarker(comment.body));
}

/** Red push としてテスト実行を緩和できる差分か。全件が凍結対象の追加・変更のみ。 */
export function isTestOnlyChange(changed: readonly FreezeChangedFile[]): boolean {
  return (
    changed.length > 0 &&
    changed.every(
      (file) =>
        (file.status === "A" || file.status === "M") && isFrozenPath(normalizePath(file.path)),
    )
  );
}

/** Issue 一件分の凍結ゲートを純粋に判定する。取得・祖先判定・差分は呼び出し側で行う。 */
export function resolveIssueGate(
  issue: number,
  comments: readonly ApprovalComment[],
  branch: string,
  head: string,
  isAncestor: boolean,
  changed: readonly FreezeChangedFile[],
): string[] {
  if (!hasApprovalMarker(comments)) return [];
  const approval = selectLatestApproval(comments, issue, branch);
  if (!approval) return [`#${issue} このブランチの承認記録がありません`];
  const errors: string[] = [];
  for (const error of validateApproval(approval, head, isAncestor).errors) {
    errors.push(`#${issue} ${error}`);
  }
  if (!isAncestor) return errors;
  for (const error of validateFreezeDiff(changed, approval.redSha).errors) {
    errors.push(`#${issue} ${error}`);
  }
  return errors;
}

function check(mode: string): void {
  let body: string;
  let repository: string;
  let head: string;
  let branch: string;
  if (mode === "ci" && process.env.GITHUB_EVENT_PATH) {
    const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
    const pr = event.pull_request;
    body = pr.body ?? "";
    repository = event.repository.full_name;
    head = pr.head.sha;
    branch = pr.head.ref;
  } else if (mode === "local") {
    const pr = JSON.parse(github(["pr", "view", "--json", "body,headRefName,headRefOid,baseRefName"]));
    body = pr.body ?? "";
    branch = pr.headRefName;
    head = pr.headRefOid;
    repository = github(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]).trim();
  } else {
    throw new Error("使い方: node scripts/check-red-freeze.mts ci|local");
  }
  const errors: string[] = [];
  for (const issue of extractIssueNumbers(body)) {
    let comments: ApprovalComment[];
    try {
      comments = fetchComments(repository, issue);
    } catch {
      errors.push(`#${issue} 承認記録を取得できませんでした`);
      continue;
    }
    const approval = selectLatestApproval(comments, Number(issue), branch);
    if (!approval && !hasApprovalMarker(comments)) continue;
    const ancestor = approval ? isAncestorCommit(approval.redSha, head) : false;
    const changed = approval && ancestor ? collectChanged(approval.redSha, head) : [];
    for (const error of resolveIssueGate(Number(issue), comments, branch, head, ancestor, changed)) {
      errors.push(error);
    }
  }
  if (errors.length) {
    console.error(errors.join("\n"));
    process.exitCode = 1;
  }
}

if (import.meta.main) {
  const mode = process.argv[2] ?? "";
  try {
    check(mode);
  } catch (error) {
    console.error(`[Red凍結] ${error instanceof Error ? error.message : String(error)}`);
    process.exitCode = 1;
  }
}

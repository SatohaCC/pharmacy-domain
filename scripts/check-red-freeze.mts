/** Red 凍結検査。Red SHA と PR head の差分が凍結対象を侵していないか検証する。 */
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  parseRedCommand,
  parseRedProbe,
  RED_FAILURE_SCOPE,
  type RedProbe,
  verifyRedFailure,
  verifyRedResult,
} from "./verify-red-result.mts";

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
  /** 承認コメント自体の本文。失敗再現の記録はここから取る。 */
  body: string;
  probe?: RedProbe;
}

export interface CommitIdentity {
  authorName: string;
  authorEmail: string;
  committerName: string;
  committerEmail: string;
}

const DEPENDABOT_AUTHOR = {
  name: "dependabot[bot]",
  email: "49699333+dependabot[bot]@users.noreply.github.com",
};

/**
 * 全コミットが Dependabot 自身のものか。
 * PR 作者と変更パスだけでは、追加コミットによる任意変更（package.json の
 * scripts やワークフローの書き換え等）まで免除されてしまうため、
 * author と committer の両方を確認する。人間が amend すると committer が
 * 変わるので検出できる。
 */
export function isDependabotOnlyCommits(commits: readonly CommitIdentity[]): boolean {
  return (
    commits.length > 0 &&
    commits.every(
      (commit) =>
        commit.authorName === DEPENDABOT_AUTHOR.name &&
        commit.authorEmail === DEPENDABOT_AUTHOR.email &&
        ((commit.committerName === DEPENDABOT_AUTHOR.name &&
          commit.committerEmail === DEPENDABOT_AUTHOR.email) ||
          (commit.committerName === "GitHub" && commit.committerEmail === "noreply@github.com")),
    )
  );
}

/** `git log --format=%an%x00%ae%x00%cn%x00%ce%x1e` の出力を解釈する。 */
export function parseCommitIdentities(raw: string): CommitIdentity[] {
  return raw
    .split("\x1e")
    .map((record) => record.replace(/^\n/, ""))
    .filter((record) => record.trim().length > 0)
    .map((record) => {
      const [authorName = "", authorEmail = "", committerName = "", committerEmail = ""] =
        record.split("\0");
      return { authorName, authorEmail, committerName, committerEmail };
    });
}

/** base..head のコミット作者・コミッタ一覧を返す。 */
export function collectCommitIdentities(base: string, head: string): CommitIdentity[] {
  return parseCommitIdentities(
    gitShow(["log", "--format=%an%x00%ae%x00%cn%x00%ce%x1e", `${base}..${head}`]),
  );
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
  "backend/conftest.py (pytest の収集フック。新設も再記録)",
  "backend/pytest.ini (pytest の収集・実行設定。pyproject.toml より優先。新設も再記録)",
  "frontend/src/**/*.test.{ts,tsx} (Vitest のテスト本体)",
  "frontend/src/**/*.test-utils.*・*.test-helpers.*・*.fixtures.*・frontend/src/test/** (Vitest の共有テストヘルパー。新設も再記録)",
  "frontend/__mocks__/** (Vitest の自動モック。新設も再記録)",
  "frontend/vite.config.* (Vite の実行設定。新設も再記録)",
  "frontend/vitest.config.* (Vitest の収集・実行設定。拡張子違いの新設も再記録)",
  "frontend/vitest.setup.ts (Vitest の共通セットアップ)",
  "frontend/playwright.config.*・frontend/playwright.storybook.config.* (E2E の実行設定。拡張子違いの新設も再記録)",
  "frontend/tsconfig.json・frontend/biome.json・frontend/biome.jsonc (設定の参照先)",
  "frontend/config/** (Biome・Vitest などが参照するプラグインと設定)",
  "package.json・frontend/package.json (実行スクリプト・packageManager。新設も再記録)",
  "pnpm-workspace.yaml (workspace 定義。新設も再記録)",
  "pnpm-lock.yaml・backend/pylock.toml (依存定義。免除 PR 以外は再記録)",
  "patches/** (パッチ適用。新設も再記録)",
  ".agents/hooks.json (フック定義)",
  ".githooks/** (フック本体)",
  "scripts/**/*.py (スクリプトの検査・補助。新設も再記録)",
  "frontend/e2e/** (*.spec.ts と共有ヘルパーを含む)",
  "frontend/playwright.config.ts (E2E の実行設定)",
  "frontend/storybook-tests/** (*.spec.ts と contrast.ts を含む)",
  "frontend/playwright.storybook.config.ts (Storybook テストの実行設定)",
  "frontend/.storybook/** (Storybook の設定)",
  "scripts/*.test.mts (スクリプトのテスト本体)",
  "scripts/*.mts (テストと共有する検査実装。本体・CI 配線の変更時は再記録)",
  "scripts/verify-red-pytest.py (Red の失敗を再現する検査)",
  "scripts/tsconfig.json (スクリプトテストの実行設定)",
  ".github/workflows/** (検査配線。ゲート自体の弱体化・削除も含め変更時は再記録)",
  "**/__snapshots__/** (スナップショット)",
];
// 対象外: backend/tox.ini・setup.cfg は pyproject.toml の [tool.pytest.ini_options] が存在する限り pytest に読まれないため対象外。
// vitest.workspace.* は CI で --workspace を使わないため対象外。
// 依存定義・実行スクリプト・workspace 定義は #626 で凍結範囲に含めた。マニフェスト変更は通常検査、lockfile 単独は dependabot の免除 PR で扱う。

const FROZEN_PREFIXES = [
  "backend/tests/",
  "frontend/e2e/",
  "frontend/storybook-tests/",
  "frontend/.storybook/",
  "frontend/config/",
  "patches/",
  ".githooks/",
];

const FROZEN_EXACT = new Set([
  "backend/pyproject.toml",
  "backend/conftest.py",
  "backend/pytest.ini",
  "frontend/vitest.setup.ts",
  "frontend/tsconfig.json",
  "frontend/biome.json",
  "frontend/biome.jsonc",
  "package.json",
  "frontend/package.json",
  "pnpm-workspace.yaml",
  "pnpm-lock.yaml",
  "backend/pylock.toml",
  ".agents/hooks.json",
  "scripts/tsconfig.json",
  "scripts/verify-red-pytest.py",
]);

const SNAPSHOT_SEGMENT = "__snapshots__/";
const MOCKS_SEGMENT = "__mocks__/";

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
  // helper 変更を伴う Red も許可し、helper ごと凍結対象に含める。
  return (
    file.includes(".test-utils.") ||
    file.includes(".test-helpers.") ||
    file.includes(".fixtures.") ||
    file.startsWith("frontend/src/test/")
  );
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

/** 存在しない場合に新設できる Vite の実行設定。vitest.config.mts と同じく収集・実行に影響する。 */
function isFrontendViteConfig(file: string): boolean {
  return /^frontend\/vite\.config\.(?:mts|cts|ts|js|cjs|mjs)$/.test(file);
}

/** 拡張子違いの新設で既存設定を上書きできないよう、Vitest の設定は拡張子を問わず凍結する。 */
function isFrontendVitestConfig(file: string): boolean {
  return /^frontend\/vitest\.config\.(?:mts|cts|ts|js|cjs|mjs)$/.test(file);
}

/** 拡張子違いの新設で既存設定を上書きできないよう、Playwright の設定は拡張子を問わず凍結する。 */
function isFrontendPlaywrightConfig(file: string): boolean {
  return /^frontend\/playwright(?:\.storybook)?\.config\.(?:mts|cts|ts|js|cjs|mjs)$/.test(file);
}

/** スクリプト配下の Python 検査・補助も凍結する。 */
function isScriptsPython(file: string): boolean {
  return file.startsWith("scripts/") && file.endsWith(".py");
}

/** 凍結対象パスかを判定する。 */
export function isFrozenPath(file: string): boolean {
  const rel = normalizePath(file);
  if (FROZEN_EXACT.has(rel)) return true;
  if (rel.includes(SNAPSHOT_SEGMENT)) return true;
  if (rel.includes(MOCKS_SEGMENT)) return true;
  if (isFrontendViteConfig(rel)) return true;
  if (isFrontendVitestConfig(rel)) return true;
  if (isFrontendPlaywrightConfig(rel)) return true;
  if (isScriptsPython(rel)) return true;
  if (isFrontendUnitTest(rel)) return true;
  if (isFrontendTestHelper(rel)) return true;
  if (isBackendTestFile(rel)) return true;
  if (isE2eSpec(rel)) return true;
  if (isStorybookSpec(rel)) return true;
  if (isScriptsTest(rel)) return true;
  if (rel.startsWith(".github/workflows/")) return true;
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

export function parseField(body: string, names: readonly string[]): string | null {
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
  const probe = parseRedProbe(parseField(body, ["テスト名"]), parseField(body, ["想定した失敗結果"]));
  return {
    issue,
    branch: branch.trim(),
    redSha: redSha.trim(),
    approver: approver.trim(),
    commentAuthor: author,
    body,
    ...(probe ? { probe } : {}),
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

export function github(args: string[]): string {
  return execFileSync("gh", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

function gitShow(args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

/** PR 本文から対象 Issue 番号を取り出す。GitHub のクローズキーワードに対応する。 */
function visibleMarkdown(body: string): string {
  return body
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}\1[ \t]*\r?$|$)/gm, "")
    .replace(/`[^`\n]*`/g, "");
}

export function extractIssueNumbers(body: string, repository?: string): string[] {
  const visible = visibleMarkdown(body);
  const ids: string[] = [];
  const keywordLists =
    /\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+((?:[\w.-]+\/[\w.-]+)?#\d+(?:\s*,\s*(?:[\w.-]+\/[\w.-]+)?#\d+)*)/gi;
  for (const match of visible.matchAll(keywordLists)) {
    for (const reference of match[1]!.matchAll(/(?:([\w.-]+\/[\w.-]+))?#([1-9]\d*)\b/g)) {
      if (!repository || !reference[1] || reference[1].toLowerCase() === repository.toLowerCase()) {
        ids.push(reference[2]!);
      }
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

/** 試行の承認主体は Issue の起票者とする。 */
export function loadPilotApproval(repository: string, issue: string, branch: string): RedApproval & { initialRedSha: string } {
  const approver = github(["api", `repos/${repository}/issues/${issue}`, "--jq", ".user.login"]).trim();
  return selectPilotApproval(fetchComments(repository, issue), approver, issue, branch);
}

export function selectPilotApproval(
  comments: readonly ApprovalComment[], approver: string, issue: string, branch: string,
): RedApproval & { initialRedSha: string } {
  const authored = comments.filter((comment) => comment.author === approver);
  const records = authored.map((comment) => parseApprovalComment(comment, Number(issue)))
    .filter((record) => record !== null)
    .filter((record) => record.issue === Number(issue) && record.branch === branch);
  const valid = (record: RedApproval) => record.approver === approver && !!record.probe && /^[a-f0-9]{40}$/.test(record.redSha);
  const initial = records.find(valid);
  const approval = records.at(-1);
  if (!initial || !approval || !valid(approval)) {
    throw new Error(`#${issue} 起票者による対象ブランチの Red 承認記録がありません`);
  }
  if (initial.probe?.nodeid !== approval.probe?.nodeid) {
    throw new Error(`#${issue} 再承認するテストは初回 Red と同じテスト ID が必要です`);
  }
  return { ...approval, initialRedSha: initial.redSha };
}

export function pilotIssueNumber(body: string, repository: string): string | undefined {
  const markers = [...visibleMarkdown(body).matchAll(/^Red-freeze: #([1-9]\d*)[ \t]*\r?$/gm)];
  if (markers.length === 0) return undefined;
  const issue = markers[0]?.[1];
  if (markers.length !== 1 || !issue || !extractIssueNumbers(body, repository).includes(issue)) {
    throw new Error("試行対象には単一の Red-freeze と対応する Closes の Issue を指定してください");
  }
  return issue;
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

/** 再承認は初回 Red の実装を保持したコミットに限る。 */
export function verifyRedBaseline(initial: string, current: string): void {
  if (!/^[a-f0-9]{40}$/.test(initial) || !/^[a-f0-9]{40}$/.test(current) || !isAncestorCommit(initial, current)) {
    throw new Error("再承認する Red は初回 Red の履歴を含む必要があります");
  }
  if (collectChanged(initial, current).some(({ path }) => !isFrozenPath(path))) {
    throw new Error("再承認する Red に初回 Red からの実装変更が含まれています");
  }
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

/** `gh pr view --json ...` の結果を local モードの入力へ変換する。base SHA と作者も含める。 */
export function parseLocalPrView(raw: string): {
  body: string;
  branch: string;
  head: string;
  baseBranch: string;
  baseSha: string;
  author: string | null;
} {
  const pr = JSON.parse(raw) as {
    body?: string | null;
    headRefName?: string;
    headRefOid?: string;
    baseRefName?: string;
    baseRefOid?: string;
    author?: { login?: string } | null;
  };
  return {
    body: pr.body ?? "",
    branch: pr.headRefName ?? "",
    head: pr.headRefOid ?? "",
    baseBranch: pr.baseRefName ?? "",
    baseSha: pr.baseRefOid ?? "",
    author: pr.author?.login ?? null,
  };
}

function check(mode: string): void {
  let body: string;
  let repository: string;
  let head: string;
  let branch: string;
  let baseBranch: string;
  let baseSha = "";
  let author: string | null = null;
  if (mode === "ci" && process.env.GITHUB_EVENT_PATH) {
    const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
    const pr = event.pull_request;
    body = pr.body ?? "";
    repository = event.repository.full_name;
    head = pr.head.sha;
    branch = pr.head.ref;
    baseBranch = pr.base.ref;
    baseSha = pr.base.sha;
    author = pr.user?.login ?? null;
  } else if (mode === "local") {
    const pr = parseLocalPrView(
      github(["pr", "view", "--json", "body,headRefName,headRefOid,baseRefName,baseRefOid,author"]),
    );
    body = pr.body;
    branch = pr.branch;
    head = pr.head;
    baseBranch = pr.baseBranch;
    baseSha = pr.baseSha;
    author = pr.author;
    repository = github(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]).trim();
  } else {
    throw new Error("使い方: node scripts/check-red-freeze.mts ci|local");
  }
  const issue = pilotIssueNumber(body, repository);
  if (!issue) {
    verifyRedFailureInCi(body, repository, baseSha, head, branch, author);
    return;
  }
  if (baseBranch !== "main") throw new Error("Red 凍結の試行対象は main 向け PR です");
  const approval = loadPilotApproval(repository, issue, branch);
  const validation = validateApproval(approval, head, isAncestorCommit(approval.redSha, head));
  if (!validation.ok) throw new Error(`#${issue} ${validation.errors.join("\n")}`);
  if (!approval.probe) throw new Error(`#${issue} pytest のテスト ID と想定した AssertionError の記録が必要です`);
  const freeze = validateFreezeDiff(collectChanged(approval.redSha, head), approval.redSha);
  if (!freeze.ok) throw new Error(`#${issue} ${freeze.errors.join("\n")}`);
  verifyRedBaseline(approval.initialRedSha, approval.redSha);
  verifyRedResult(resolve(import.meta.dirname, ".."), approval.redSha, approval.probe, RED_FAILURE_SCOPE);
  console.log(`#${issue} 承認済み Red の失敗を再現し、凍結対象の差分を確認しました`);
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

const CI_DEPENDENCY_FILES = new Set([
  "package.json",
  "frontend/package.json",
  "backend/pyproject.toml",
  "pnpm-lock.yaml",
  "backend/pylock.toml",
]);

/**
 * CI で Red の実失敗を再確認する（pre-push を飛ばしても検出する）。
 * 免除記録の厳密な検証と独立承認 App の固定は必須ゲート
 * （check-required-red-freeze.mts）が担い、ここでは承認記録・凍結差分・
 * 実際の失敗の再現を確認する。再現範囲は pre-push と共通の suite 定義。
 */
export function verifyRedFailureInCi(
  body: string,
  repository: string,
  baseSha: string,
  head: string,
  branch: string,
  author: string | null,
): void {
  const issues = extractIssueNumbers(body, repository);
  if (issues.length !== 1) return;
  const issue = Number(issues[0]);
  if (!/^[a-f0-9]{40}$/.test(baseSha) || !/^[a-f0-9]{40}$/.test(head)) {
    throw new Error(`#${issue} Red 凍結検査にはベース SHA と head SHA が必要です`);
  }
  const baseCommit = gitShow(["merge-base", baseSha, head]).trim();
  const files = collectChanged(baseCommit, head);
  const docsOnly = files.length > 0 && files.every(({ path }) => /^docs\/.*\.md$/.test(path) || path === "README.md");
  const dependencyOnly =
    author === "dependabot[bot]" &&
    isDependabotOnlyCommits(collectCommitIdentities(baseCommit, head)) &&
    files.length > 0 &&
    files.every(
      ({ path, status }) =>
        status === "M" &&
        (CI_DEPENDENCY_FILES.has(path) ||
          (/^\.github\/workflows\/[^/]+\.yml$/.test(path) &&
            path !== ".github/workflows/ci.yml" &&
            path !== ".github/workflows/red-freeze.yml")),
    );
  if (docsOnly || dependencyOnly || /^Red-freeze-exempt:/m.test(body)) return;
  const comments = fetchComments(repository, String(issue));
  const approval = selectLatestApproval(comments, issue, branch);
  if (!approval || !approval.approver.endsWith("[bot]") || approval.commentAuthor !== approval.approver) {
    throw new Error(`#${issue} 独立承認による Red 承認記録がありません`);
  }
  if (!isAncestorCommit(approval.redSha, head)) {
    throw new Error(`#${issue} Red SHA が PR head の祖先にありません`);
  }
  const freeze = validateFreezeDiff(collectChanged(approval.redSha, head), approval.redSha);
  if (!freeze.ok) throw new Error(`#${issue} ${freeze.errors.join("\n")}`);
  // 失敗再現の記録は承認コメント自体から取る。同じ Red SHA の後続コメントで差し替えさせない。
  const testPath = approval.probe
    ? `backend/${approval.probe.nodeid.split("::")[0]}`
    : parseField(approval.body, ["失敗テストファイル"]);
  if (!testPath || !isAllowedNewTestFile(testPath)) {
    throw new Error(`#${issue} 承認記録の対象テストファイルが不正です`);
  }
  verifyRedFailure(resolve(import.meta.dirname, ".."), approval.redSha, {
    command: parseField(approval.body, ["実行コマンド"]),
    expectedFailure: parseField(approval.body, ["想定した失敗結果"]),
    testPath,
    probe: approval.probe,
  });
  console.log(`#${issue} 承認済み Red の実失敗を CI で再確認しました`);
}

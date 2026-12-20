/** 必須 Red 凍結検査。GitHub App の承認記録と Git のツリーを照合する。 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import {
  extractIssueNumbers,
  github,
  isAllowedNewTestFile,
  isFrozenPath,
  parseApprovalComment,
  parseField,
  parseNameStatus,
  validateFreezeDiff,
  verifyRedBaseline,
  type FreezeChangedFile,
} from "./check-red-freeze.mts";
import { parseRedCommand, verifyRedFailure } from "./verify-red-result.mts";

const fullSha = /^[a-f0-9]{40}$/;
const context = "Red freeze";
const dependencyFiles = new Set([
  "package.json",
  "frontend/package.json",
  "backend/pyproject.toml",
  "pnpm-lock.yaml",
  "backend/pylock.toml",
]);
const gateWorkflows = new Set([".github/workflows/ci.yml", ".github/workflows/red-freeze.yml"]);

/** dependencies 免除は dependabot の作者確認付きで、依存定義だけの変更を許可する。 */
function isDependabotAuthor(author: string | null | undefined): boolean {
  return author === "dependabot[bot]";
}

function isDependencyOnlyChange(files: readonly FreezeChangedFile[]): boolean {
  return (
    files.length > 0 &&
    files.every(
      ({ path, status }) =>
        status === "M" &&
        (dependencyFiles.has(path) ||
          (/^\.github\/workflows\/[^/]+\.yml$/.test(path) && !gateWorkflows.has(path))),
    )
  );
}

export function exemption(body: string, files: readonly FreezeChangedFile[], author?: string | null): "docs" | "dependencies" | null {
  const visible = body.replace(/<!--[\s\S]*?-->/g, "")
    .replace(/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}\1[ \t]*\r?$|$)/gm, "");
  const records = [...visible.matchAll(/^Red-freeze-exempt:[ \t]*(.*)$/gm)];
  if (!records.length) {
    // 通常の Dependabot PR は免除記録を書かないため、作者と変更範囲が
    // 依存定義だけに限る場合に限り自動で免除する（必須ゲートとの不整合解消）。
    if (!/^Red-freeze:/m.test(visible) && isDependabotAuthor(author) && isDependencyOnlyChange(files)) {
      return "dependencies";
    }
    return null;
  }
  const record = records[0]?.[1]?.trim();
  // 指示系（AGENTS.md・.agents 配下）は docs 免除の対象外とし、文書更新だけを通す。
  const docsOnly = files.every(({ path }) =>
    /^docs\/.*\.md$/.test(path) || path === "README.md");
  const matches = record === "docs"
    ? docsOnly
    : record === "dependencies" && isDependabotAuthor(author) && isDependencyOnlyChange(files);
  if (records.length !== 1 || !files.length || !matches || /^Red-freeze:/m.test(visible)) {
    throw new Error("Red 凍結の免除記録と PR の変更内容が一致しません");
  }
  return record === "docs" ? "docs" : "dependencies";
}

interface AppComment {
  body: string;
  created_at: string;
  updated_at: string;
  user: { login: string; type: string };
  performed_via_github_app: { id: number; slug: string } | null;
}

interface Target {
  repository: string;
  branch: string;
  baseBranch: string;
  baseCommit: string;
}

function isApprovalAuthor(comment: AppComment, appId: string): boolean {
  const app = comment.performed_via_github_app;
  return String(app?.id) === appId && comment.user.type === "Bot" &&
    comment.user.login === `${app?.slug}[bot]`;
}

function matchesTarget(comment: AppComment, issue: string, target: Target): boolean {
  const lines = comment.body.split(/\r?\n/);
  return [
    `Issue: #${issue}`,
    `対象リポジトリ: ${target.repository}`,
    `対象ブランチ: ${target.branch}`,
    `ベースブランチ: ${target.baseBranch}`,
    `ベース SHA: ${target.baseCommit}`,
  ].every((line) => lines.filter((value) => value === line).length === 1);
}

export function selectUpperApproval(comments: readonly AppComment[], appId: string, issue: string, target: Target, revokedThrough = "") {
  if (!/^[1-9]\d*$/.test(appId) || !fullSha.test(target.baseCommit)) {
    throw new Error("独立承認 App ID と Red の基点 SHA が必要です");
  }
  // 編集で記録行を消してもフォールバックさせないよう、承認 App の編集済みコメントがあれば失敗させる。
  const tampered = comments.some((comment) =>
    isApprovalAuthor(comment, appId) && comment.updated_at !== comment.created_at);
  if (tampered) {
    throw new Error(`#${issue} 編集済みの承認記録があります。編集済みの記録を削除し、独立承認を取り直してください`);
  }
  const records = comments.flatMap((comment) => {
    if (!isApprovalAuthor(comment, appId) || !matchesTarget(comment, issue, target)) return [];
    const approval = parseApprovalComment({ author: comment.user.login, body: comment.body });
    if (!approval || approval.issue !== Number(issue) || approval.branch !== target.branch) return [];
    const testName = parseField(comment.body, ["テスト名"]);
    const expectedFailure = parseField(comment.body, ["想定した失敗結果"]);
    const testPath = approval.probe
      ? `backend/${approval.probe.nodeid.split("::")[0]}`
      : parseField(comment.body, ["失敗テストファイル"]);
    return [{ ...approval, createdAt: comment.created_at, testName, expectedFailure, testPath, command: parseField(comment.body, ["実行コマンド"]) }];
  });
  const valid = (record: typeof records[number]) => record.approver === record.commentAuthor &&
    fullSha.test(record.redSha) && !!record.testName && !!record.command &&
    (record.expectedFailure?.length ?? 0) >= 8 && record.testPath !== null &&
    isAllowedNewTestFile(record.testPath) &&
    (record.probe
      ? record.testPath.startsWith("backend/")
      : parseRedCommand(record.command)?.testPath === record.testPath);
  const initial = records.find(valid);
  const latest = records.at(-1);
  if (!initial || !latest || !valid(latest) || !latest.testPath) {
    throw new Error(`#${issue} 独立承認 App による対象ベースの Red 承認記録がありません`);
  }
  if (latest.createdAt <= revokedThrough) {
    throw new Error(`#${issue} 削除された記録より新しい Red 承認が必要です`);
  }
  if (initial.testName !== latest.testName || initial.testPath !== latest.testPath) {
    throw new Error("再承認には初回 Red と同じテストが必要です");
  }
  return { ...latest, testPath: latest.testPath, initialRedSha: initial.redSha };
}

export function loadUpperApproval(repository: string, issue: string, target: Target, appId: string, revokedThrough = "") {
  const pages: AppComment[][] = JSON.parse(github([
    "api", `repos/${repository}/issues/${issue}/comments?per_page=100`, "--paginate", "--slurp",
  ]));
  return selectUpperApproval(pages.flat(), appId, issue, target, revokedThrough);
}

function git(...args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

function changed(from: string, to: string): FreezeChangedFile[] {
  return parseNameStatus(git("diff", "--no-ext-diff", "--no-renames", "--name-status", "-z", from, to, "--")
    .split("\0").filter(Boolean));
}

export function mergeBase(base: string, head: string): string {
  if (!fullSha.test(base) || !fullSha.test(head)) throw new Error("ベースと head の完全な SHA が必要です");
  const common = git("merge-base", "--all", base, head).trim();
  if (!fullSha.test(common)) throw new Error("Red 凍結検査には単一の共通祖先が必要です");
  return common;
}

export function verifyApprovedTrees(base: string, head: string, merge: string, approval: ReturnType<typeof selectUpperApproval>): void {
  if (mergeBase(approval.redSha, head) !== approval.redSha || mergeBase(base, approval.initialRedSha) !== base) {
    throw new Error("承認された Red の履歴が現在の PR と一致しません");
  }
  verifyRedBaseline(approval.initialRedSha, approval.redSha);
  const redFiles = changed(base, approval.initialRedSha);
  if (!redFiles.some(({ path, status }) => path === approval.testPath && status !== "D") ||
      redFiles.some(({ path }) => !isFrozenPath(path))) {
    throw new Error("初回 Red の基点からの差分は失敗を確認したテストを含む凍結対象に限ります");
  }
  const freeze = validateFreezeDiff(changed(approval.redSha, head), approval.redSha);
  if (!freeze.ok) throw new Error(freeze.errors.join("\n"));
  if (changed(head, merge).some(({ path }) => isFrozenPath(path))) {
    throw new Error("ベースの凍結対象が更新されました。同期して独立承認を取り直してください");
  }
}

interface PullRequest {
  state: string;
  body: string | null;
  merge_commit_sha: string | null;
  base: { ref: string; sha: string };
  head: { ref: string; sha: string; repo: { full_name: string } };
  user: { login: string } | null;
}

/** success 投稿直前に承認を取り直して凍結を再検証する。撤回・編集・削除のすり抜けを塞ぐ。 */
export function confirmFreshApproval(
  reload: () => ReturnType<typeof selectUpperApproval>,
  base: string,
  head: string,
  merge: string,
): void {
  verifyApprovedTrees(base, head, merge, reload());
}

function inspect(repository: string, number: string): PullRequest {
  return JSON.parse(github(["api", `repos/${repository}/pulls/${number}`]));
}

function report(sha: string, state: string, description: string, statusContext = context): void {
  const token = process.env.RED_FREEZE_STATUS_TOKEN;
  if (!token) throw new Error("凍結検査の結果投稿 App の認証がありません");
  execFileSync("gh", ["api", "--method", "POST", `repos/${process.env.GITHUB_REPOSITORY}/statuses/${sha}`,
    "-f", `state=${state}`, "-f", `context=${statusContext}`, "-f", `description=${description}`,
    "-f", `target_url=${process.env.GITHUB_SERVER_URL}/${process.env.GITHUB_REPOSITORY}/actions/runs/${process.env.GITHUB_RUN_ID}`,
  ], { env: { ...process.env, GH_TOKEN: token }, stdio: "ignore" });
}

const timestamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

function recordDeletion(issue: string, target: Target, appId: string, statusContext: string): void {
  const eventPath = process.env.GITHUB_EVENT_PATH;
  if (eventPath && process.env.GITHUB_EVENT_NAME === "issue_comment") {
    const event: { action: string; issue: { number: number }; comment: AppComment } =
      JSON.parse(readFileSync(eventPath, "utf8"));
    if (event.action === "deleted" && String(event.issue.number) === issue &&
      isApprovalAuthor(event.comment, appId) && matchesTarget(event.comment, issue, target) &&
      timestamp.test(event.comment.created_at)) {
      report(target.baseCommit, "failure", event.comment.created_at, statusContext);
    }
  }
}

function loadRevocation(repository: string, baseCommit: string, statusContext: string): string {
  const pages: { context: string; description: string | null }[][] = JSON.parse(github([
    "api", `repos/${repository}/commits/${baseCommit}/statuses?per_page=100`, "--paginate", "--slurp",
  ]));
  return pages.flat().reduce((latest, status) => {
    const date = status.description ?? "";
    return status.context === statusContext && timestamp.test(date) && date > latest ? date : latest;
  }, "");
}

function run(repository: string, number: string): void {
  if (!/^[1-9]\d*$/.test(number)) throw new Error("PR 番号が不正です");
  const pr = inspect(repository, number);
  if (pr.state !== "open") return;
  const merge = git("rev-parse", "--verify", "refs/red-freeze/merge").trim();
  if (merge !== pr.merge_commit_sha || !fullSha.test(merge) ||
    git("show", "-s", "--format=%P", merge).trim() !== `${pr.base.sha} ${pr.head.sha}`) {
    throw new Error("GitHub の試験マージコミットが現在の PR に一致しません。再実行してください");
  }

  report(merge, "pending", "Red freeze is being verified");
  try {
    const body = pr.body ?? "";
    const exempt = exemption(body, changed(pr.base.sha, merge), pr.user?.login ?? null);
    // 承認の取り直しは検査直後の PR 状態で行い、古い本文・base での再検証を塞ぐ。
    const appId = process.env.RED_FREEZE_APPROVER_APP_ID ?? "";
    const freshApproval = (snapshot: Pick<PullRequest, "body" | "base" | "head">, recordEvent = false) => {
      const snapshotBody = snapshot.body ?? "";
      const snapshotBase = mergeBase(snapshot.base.sha, snapshot.head.sha);
      const issues = extractIssueNumbers(snapshotBody, repository);
      const issue = issues.length === 1 ? issues[0] : undefined;
      if (!issue) throw new Error("Red 凍結検査には対応する Issue を指定してください");
      const target = {
        repository: pr.head.repo.full_name, branch: pr.head.ref, baseBranch: pr.base.ref, baseCommit: snapshotBase,
      };
      // 同じ承認範囲で PR の head が変わっても撤回を保持する。
      const statusContext = `Red freeze revocation / PR #${number} / Issue #${issue}`;
      if (recordEvent) recordDeletion(issue, target, appId, statusContext);
      const revokedThrough = loadRevocation(repository, snapshotBase, statusContext);
      return { snapshotBase, approval: loadUpperApproval(repository, issue, target, appId, revokedThrough) };
    };
    const first = exempt ? null : freshApproval(pr, true);
    if (first) verifyApprovedTrees(first.snapshotBase, pr.head.sha, merge, first.approval);
    const current = inspect(repository, number);
    if (current.state !== "open" || current.body !== pr.body || current.base.ref !== pr.base.ref ||
      current.base.sha !== pr.base.sha || current.head.sha !== pr.head.sha || current.merge_commit_sha !== merge) {
      throw new Error("検査中に PR が更新されました。再実行してください");
    }
    if (first) {
      confirmFreshApproval(() => {
        const { approval } = freshApproval(current);
        if (approval.createdAt < first.approval.createdAt) {
          throw new Error("検証中に最新の Red 承認が削除されました");
        }
        return approval;
      }, first.snapshotBase, current.head.sha, merge);
    }
    report(merge, "success", exempt ? `Verified exemption: ${exempt}` : "Approved Red and test trees verified");
  } catch (error) {
    report(merge, "failure", "Red freeze verification failed");
    throw error;
  }
}

/**
 * CI（通常の pull_request）で Red の実失敗を再確認する。
 * pre-push を飛ばしても、承認記録・凍結ツリー・実際の失敗がここで検証される。
 * 特権ジョブ（red-freeze.yml）では PR コードを実行しないため、再現は CI 側で行う。
 */
export function verifyRedFailureForCi(): void {
  const eventPath = process.env.GITHUB_EVENT_PATH;
  if (!eventPath) throw new Error("Red 再検証には GitHub イベント情報が必要です");
  const event = JSON.parse(readFileSync(eventPath, "utf8"));
  const pr = event.pull_request;
  const repository: string = event.repository.full_name;
  const body: string = pr.body ?? "";
  const baseCommit = mergeBase(pr.base.sha, pr.head.sha);
  const files = changed(baseCommit, pr.head.sha);
  if (exemption(body, files, pr.user?.login ?? null)) {
    console.log("Red 凍結の免除対象のため、Red の失敗再現を省略しました");
    return;
  }
  const issues = extractIssueNumbers(body, repository);
  const issue = issues.length === 1 ? issues[0] : undefined;
  if (!issue) throw new Error("Red 再検証には対応する Issue を指定してください");
  const approval = loadUpperApproval(repository, issue, {
    repository,
    branch: pr.head.ref,
    baseBranch: pr.base.ref,
    baseCommit,
  }, process.env.RED_FREEZE_APPROVER_APP_ID ?? "");
  verifyApprovedTrees(baseCommit, pr.head.sha, pr.head.sha, approval);
  verifyRedFailure(process.cwd(), approval.redSha, approval);
  console.log(`#${issue} 承認済み Red の実失敗を再確認しました`);
}

if (import.meta.main) {
  try {
    if (process.argv[2] === "ci-red-failure") {
      verifyRedFailureForCi();
    } else {
      run(process.env.GITHUB_REPOSITORY ?? "", process.env.RED_FREEZE_PR_NUMBER ?? "");
    }
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

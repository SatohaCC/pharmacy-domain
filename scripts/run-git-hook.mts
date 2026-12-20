import { spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkLocalPaths } from "./check-local-paths.mts";
import {
  isBiomeFile,
  isRedCommitSubject,
  planPreCommitSteps,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCaptured,
  runPnpmScript,
  selectPrePushSteps,
  selectRedPushSteps,
  summarizeStepOutput,
  type LayerStep,
} from "./check-layers.mts";
import { github, isTestOnlyChange, parseNameStatus, type FreezeChangedFile } from "./check-red-freeze.mts";
import { loadUpperApproval, mergeBase, verifyApprovedTrees } from "./check-required-red-freeze.mts";
import { verifyRedFailure } from "./verify-red-result.mts";

import { stagedReview } from "./implementation-review.mts";

const root = path.resolve(import.meta.dirname, "..");

function isMergeSubject(header: string): boolean {
  if (!/^Merge \S/.test(header)) return false;

  const merge = spawnSync("git", ["-C", root, "rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD"], {
    encoding: "utf8",
  });
  if (merge.status === 0 && existsSync(merge.stdout.trim())) return true;

  // マージコミットを amend するときは、既存の件名をそのまま使える。
  const last = spawnSync("git", ["-C", root, "log", "-1", "--format=%P%n%B"], { encoding: "utf8" });
  const [parents, ...messageLines] = last.stdout.split(/\r?\n/);
  const subject = messageLines.find((line) => line.trim())?.trimEnd();
  return last.status === 0 && (parents?.split(" ").length ?? 0) > 1 && subject === header;
}

function normalizePaths(lines: readonly string[]): string[] {
  return lines.map((line) => line.trim()).filter(Boolean).map((line) => line.replaceAll("\\", "/"));
}

export interface StagedEntry {
  path: string;
  oldPath?: string;
  status: string;
  mode?: string;
}

/**
 * ステージ済み変更を状態・モード付きで返す。削除（D）・型変更（T）・
 * シンボリックリンク（mode 120000）も対象から漏らさない。
 */
export function getStagedEntries(rootDir: string = root): StagedEntry[] | null {
  const result = spawnSync(
    "git",
    ["-C", rootDir, "diff", "--cached", "--name-status", "-z", "--find-renames"],
    { encoding: "utf8" },
  );
  if (result.status !== 0) return null;
  const modes = new Map<string, string>();
  const staged = spawnSync("git", ["-C", rootDir, "ls-files", "--stage", "-z"], { encoding: "utf8" });
  if (staged.status === 0) {
    for (const record of staged.stdout.split("\0").filter(Boolean)) {
      const match = /^(\d+) [0-9a-f]+ \d+\t(.+)$/.exec(record);
      if (match) modes.set(match[2]!, match[1]!);
    }
  }
  const parts = result.stdout.split("\0").filter(Boolean);
  const entries: StagedEntry[] = [];
  for (let i = 0; i < parts.length;) {
    const status = (parts[i++] ?? "").slice(0, 1);
    if (status === "R" || status === "C") {
      const oldPath = parts[i++] ?? "";
      const newPath = parts[i++] ?? oldPath;
      entries.push({ path: newPath, oldPath, status, mode: modes.get(newPath) });
    } else {
      const filePath = parts[i++] ?? "";
      if (filePath) entries.push({ path: filePath, status, mode: modes.get(filePath) });
    }
  }
  return entries;
}

function diffNameOnly(range: string): string[] | null {
  const result = spawnSync("git", ["-C", root, "diff", "--name-only", "-z", range], { encoding: "utf8" });
  if (result.status !== 0) {
    return null;
  }
  return normalizePaths(result.stdout.split("\0"));
}

/** pre-push の標準入力（ref 一覧）を一度だけ読み取る。TTY の場合は空文字を返す。 */
export function readPrePushStdin(): string {
  if (process.stdin.isTTY) {
    return "";
  }
  try {
    return readFileSync(0, "utf8");
  } catch {
    return "";
  }
}

export type DiffNameOnlyFn = (range: string) => string[] | null;
export type MergeBaseFn = (ref: string, sha: string) => string | null;

function defaultMergeBase(ref: string, sha: string): string | null {
  const base = spawnSync("git", ["-C", root, "merge-base", ref, sha], { encoding: "utf8" });
  return base.status === 0 && base.stdout.trim() ? base.stdout.trim() : null;
}

/** pre-push の変更範囲を解決する。解決できない場合は null（全テスト対象）を返す。 */
export function getPrePushChangedFiles(
  stdinText: string,
  diffNameOnlyFn: DiffNameOnlyFn = diffNameOnly,
  mergeBaseFn: MergeBaseFn = defaultMergeBase,
): string[] | null {
  const zeroSha = /^0+$/;
  const changedFiles = new Set<string>();
  let resolvedAnyRef = false;
  let unresolvedRef = false;
  let sawDeletionRef = false;
  for (const line of stdinText.split(/\r?\n/)) {
    const parts = line.trim().split(/\s+/).filter(Boolean);
    if (parts.length < 4) {
      continue;
    }
    const [, localSha, , remoteSha] = parts;
    if (!localSha) {
      continue;
    }
    if (zeroSha.test(localSha)) {
      sawDeletionRef = true;
      continue;
    }
    let changed: string[] | null;
    if (remoteSha && !zeroSha.test(remoteSha)) {
      changed = diffNameOnlyFn(`${remoteSha}..${localSha}`);
    } else {
      const base = mergeBaseFn("origin/main", localSha) ?? mergeBaseFn("main", localSha);
      changed = base && base !== localSha ? diffNameOnlyFn(`${base}..${localSha}`) : null;
    }
    if (changed === null) {
      unresolvedRef = true;
    } else {
      resolvedAnyRef = true;
      for (const file of changed) {
        changedFiles.add(file);
      }
    }
  }
  if (unresolvedRef) {
    return null;
  }
  if (resolvedAnyRef) {
    return [...changedFiles];
  }
  if (sawDeletionRef) {
    return [];
  }
  for (const baseRef of ["origin/main", "main"]) {
    const base = mergeBaseFn(baseRef, "HEAD");
    if (base) {
      const changed = diffNameOnlyFn(`${base}..HEAD`);
      if (changed) {
        return changed;
      }
    }
  }
  return null;
}

function printStepResult(layer: string, step: LayerStep, status: number | null, summary: string): void {
  const state = status === 0 ? "成功" : "失敗";
  console.error(`[${layer}] ${step.label}: ${state}${summary ? `（${summary}）` : ""}`);
}

function summarizeResult(output: string): string {
  return summarizeStepOutput(output, root);
}

/**
 * index の内容だけを一時ディレクトリへ書き出す。設定ファイル・検査スクリプト・
 * 文脈ファイルも index 版を使うため、未ステージの弱体化でステージ済み違反は通らない。
 * 削除済みファイルは含まれず、シンボリックリンクはリンクとして再現される。
 */
export function createStagedSnapshot(
  _stagedFiles: readonly string[],
  rootDir: string = root,
): string | undefined {
  let dir: string | undefined;
  try {
    dir = mkdtempSync(path.join(os.tmpdir(), "precommit-snapshot-"));
    const result = spawnSync(
      "git",
      ["-C", rootDir, "checkout-index", "--all", "--force", `--prefix=${dir}${path.sep}`],
      { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
    );
    if (result.status !== 0) throw new Error(result.stderr || "index を書き出せませんでした");
    return dir;
  } catch {
    if (dir) rmSync(dir, { recursive: true, force: true });
    return undefined;
  }
}

/** Ruff の import 解決に使う backend 配下の .py をスナップショットへ補う。判定対象のステージ済み分は先に複製されており、ここでは上書きしない。 */
const BACKEND_CONTEXT_EXCLUDE = new Set([
  ".venv",
  "node_modules",
  "__pycache__",
  ".pytest_cache",
  ".mypy_cache",
  ".hypothesis",
  ".ruff_cache",
]);

export function copyBackendPythonContext(
  sourceRoot: string,
  snapshotDir: string,
  stagedFiles: readonly string[],
): void {
  if (!stagedFiles.some((file) => file.startsWith("backend/") && file.endsWith(".py"))) return;
  const backendRoot = path.join(sourceRoot, "backend");
  const pending = [backendRoot];
  while (pending.length > 0) {
    const current = pending.pop()!;
    let entries;
    try {
      entries = readdirSync(current, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      const full = path.join(current, entry.name);
      if (entry.isDirectory()) {
        if (!BACKEND_CONTEXT_EXCLUDE.has(entry.name)) pending.push(full);
      } else if (entry.isFile() && entry.name.endsWith(".py")) {
        const destination = path.join(snapshotDir, path.relative(sourceRoot, full));
        if (!existsSync(destination)) {
          mkdirSync(path.dirname(destination), { recursive: true });
          writeFileSync(destination, readFileSync(full));
        }
      }
    }
  }
}

/**
 * docs 検査へ混入しうる未ステージ変更（docs 配下と README）。
 * 追跡ファイルの未ステージ変更だけでなく、未追跡の docs / README も含める。
 * 取得に失敗した場合は null（検査を止める）。
 */
export function unstagedDocsChanges(rootDir: string = root): string[] | null {
  const paths = ["docs", "README.md"];
  const diff = spawnSync("git", ["-C", rootDir, "diff", "--name-only", "-z", "--", ...paths], {
    encoding: "utf8",
  });
  if (diff.status !== 0) return null;
  const untracked = spawnSync(
    "git",
    ["-C", rootDir, "ls-files", "--others", "--exclude-standard", "-z", "--", ...paths],
    { encoding: "utf8" },
  );
  if (untracked.status !== 0) return null;
  return [
    ...diff.stdout.split("\0").filter(Boolean),
    ...untracked.stdout.split("\0").filter(Boolean),
  ];
}

function executePreCommitStep(
  step: LayerStep,
  stagedFiles: readonly string[],
  toolRoot: string,
): number {
  if (step.id === "local-paths") {
    const problems = checkLocalPaths({ root, staged: true });
    const summary =
      problems.length === 0
        ? "問題なし"
        : `${problems.length}件（${problems
            .slice(0, 3)
            .map((problem) => `${problem.file}:${problem.line}`)
            .join(", ")}）`;
    printStepResult("pre-commit", step, problems.length === 0 ? 0 : 1, summary);
    return problems.length === 0 ? 0 : 1;
  }

  if (step.id === "biome-check") {
    const files = stagedFiles
      .filter(isBiomeFile)
      .map((file) => file.slice("frontend/".length));
    const result = runBiome(
      root,
      ["check", "--no-errors-on-unmatched", ...files],
      path.join(toolRoot, "frontend"),
    );
    if (!result) {
      printStepResult("pre-commit", step, 1, "Biomeが見つかりません（依存をインストールしてください）");
      return 1;
    }
    printStepResult("pre-commit", step, result.status, result.status === 0 ? "問題なし" : summarizeResult(result.output));
    return result.status ?? 1;
  }

  if (step.id === "ruff-check") {
    const files = stagedFiles
      .filter((file) => file.startsWith("backend/") && file.endsWith(".py"))
      .map((file) => file.slice("backend/".length));
    const ruff = resolveRuffExe(root);
    if (!ruff) {
      printStepResult("pre-commit", step, 1, "Ruffが見つかりません（依存をインストールしてください）");
      return 1;
    }
    const result = runCaptured(ruff, ["check", ...files], path.join(toolRoot, "backend"));
    printStepResult("pre-commit", step, result.status, result.status === 0 ? "問題なし" : summarizeResult(result.output));
    return result.status ?? 1;
  }

  if (step.id === "weak-assertions") {
    const files = stagedFiles.filter(
      (file) => file.startsWith("backend/tests/") && file.endsWith(".py"),
    );
    const python = resolvePythonExe(root);
    if (!python) {
      printStepResult("pre-commit", step, 1, "Pythonが見つかりません（依存をインストールしてください）");
      return 1;
    }
    const result = runCaptured(
      python,
      [
        "-B",
        "-X",
        "utf8",
        path.join(toolRoot, "scripts", "check-test-assertions.py"),
        "--files",
        ...files,
      ],
      toolRoot,
    );
    printStepResult("pre-commit", step, result.status, result.status === 0 ? "問題なし" : summarizeResult(result.output));
    return result.status ?? 1;
  }

  if (step.id === "docs") {
    // docs 検査は作業ツリーで走るため、未ステージの docs 変更が混入する場合は止める。
    const unstaged = unstagedDocsChanges(root);
    if (unstaged === null || unstaged.length > 0) {
      printStepResult("pre-commit", step, 1, "未ステージの docs 変更があります。ステージしてからコミットしてください");
      return 1;
    }
    const result = runPnpmScript(root, "check:docs");
    printStepResult("pre-commit", step, result.status, result.status === 0 ? "問題なし" : summarizeResult(result.output));
    return result.status ?? 1;
  }

  return 0;
}

function executePreCommit(): boolean {
  const entries = getStagedEntries();
  if (!entries) {
    console.error("ステージ済みファイル一覧を取得できませんでした。");
    return false;
  }
  // 計画は削除・改名元も含めて立て、ツール実行は index に残る通常ファイルだけを対象にする。
  const planningFiles = entries.flatMap((entry) => (entry.oldPath ? [entry.oldPath, entry.path] : [entry.path]));
  const stagedFiles = entries
    .filter((entry) => entry.status !== "D" && entry.mode !== "120000")
    .map((entry) => entry.path);
  const snapshotDir = createStagedSnapshot(stagedFiles);
  if (!snapshotDir) {
    console.error("ステージ済みファイルの検査用スナップショットを作成できませんでした。");
    return false;
  }
  let failed = false;
  try {
    for (const step of planPreCommitSteps(planningFiles)) {
      if (executePreCommitStep(step, stagedFiles, snapshotDir) !== 0) {
        failed = true;
      }
    }
  } finally {
    if (snapshotDir) {
      rmSync(snapshotDir, { recursive: true, force: true });
    }
  }
  if (failed) return false;
  if (entries.length === 0 && spawnSync("git", ["-C", root, "diff", "--cached", "--quiet"]).status === 0) return true;
  try {
    stagedReview(root);
    return true;
  } catch {
    console.error("振り返りを記録してください: node scripts/implementation-review.mts record <PR本文ファイル>");
    return false;
  }
}

export type LogSubjectsFn = (range: string) => string[] | null;

function defaultLogSubjects(range: string): string[] | null {
  const logged = spawnSync("git", ["-C", root, "log", "--format=%s", range], { encoding: "utf8" });
  if (logged.status !== 0) {
    return null;
  }
  return logged.stdout.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
}

/** push で運ばれるコミット件名の一覧を返す。解決できない場合は null（通常検証へ）。 */
export function getPushedSubjects(
  stdinText: string,
  logSubjectsFn: LogSubjectsFn = defaultLogSubjects,
  mergeBaseFn: MergeBaseFn = defaultMergeBase,
): string[] | null {
  const zeroSha = /^0+$/;
  const subjects: string[] = [];
  let sawRef = false;
  for (const line of stdinText.split(/\r?\n/)) {
    const parts = line.trim().split(/\s+/).filter(Boolean);
    if (parts.length < 4) {
      continue;
    }
    const [, localSha, , remoteSha] = parts;
    if (!localSha || zeroSha.test(localSha)) {
      continue;
    }
    sawRef = true;
    let range: string;
    if (remoteSha && !zeroSha.test(remoteSha)) {
      range = `${remoteSha}..${localSha}`;
    } else {
      const base = mergeBaseFn("origin/main", localSha) ?? mergeBaseFn("main", localSha);
      if (!base || base === localSha) {
        return null;
      }
      range = `${base}..${localSha}`;
    }
    const logged = logSubjectsFn(range);
    if (logged === null) {
      return null;
    }
    subjects.push(...logged);
  }
  if (!sawRef) {
    return null;
  }
  return subjects;
}

/** Red 公開の候補か。承認と実際の失敗は push の処理で検証する。 */
export function isRedPush(
  subjects: readonly string[] | null,
  changedFiles: readonly string[] | null,
  statuses: readonly FreezeChangedFile[] | null,
): boolean {
  return (
    subjects !== null &&
    subjects.length > 0 &&
    subjects.every(isRedCommitSubject) &&
    changedFiles !== null &&
    statuses !== null &&
    isTestOnlyChange(statuses)
  );
}

export type DiffStatusFn = (range: string) => string[] | null;

function defaultDiffStatus(range: string): string[] | null {
  const result = spawnSync("git", ["-C", root, "diff", "--name-status", "-z", "--find-renames", range], {
    encoding: "utf8",
  });
  if (result.status !== 0) {
    return null;
  }
  return result.stdout.split("\0").filter(Boolean);
}

/** pre-push の変更範囲を凍結検査の差分形式で返す。解決できない場合は null。 */
export function getPrePushFreezeStatuses(
  stdinText: string,
  diffFn: DiffStatusFn = defaultDiffStatus,
  mergeBaseFn: MergeBaseFn = defaultMergeBase,
): FreezeChangedFile[] | null {
  const zeroSha = /^0+$/;
  const parts: string[] = [];
  let resolvedAnyRef = false;
  let unresolvedRef = false;
  let sawDeletionRef = false;
  for (const line of stdinText.split(/\r?\n/)) {
    const lineParts = line.trim().split(/\s+/).filter(Boolean);
    if (lineParts.length < 4) {
      continue;
    }
    const [, localSha, , remoteSha] = lineParts;
    if (!localSha) {
      continue;
    }
    if (zeroSha.test(localSha)) {
      sawDeletionRef = true;
      continue;
    }
    let changed: string[] | null;
    if (remoteSha && !zeroSha.test(remoteSha)) {
      changed = diffFn(`${remoteSha}..${localSha}`);
    } else {
      const base = mergeBaseFn("origin/main", localSha) ?? mergeBaseFn("main", localSha);
      changed = base && base !== localSha ? diffFn(`${base}..${localSha}`) : null;
    }
    if (changed === null) {
      unresolvedRef = true;
    } else {
      resolvedAnyRef = true;
      parts.push(...changed);
    }
  }
  if (unresolvedRef) {
    return null;
  }
  if (resolvedAnyRef) {
    return parseNameStatus(parts);
  }
  if (sawDeletionRef) {
    return [];
  }
  for (const baseRef of ["origin/main", "main"]) {
    const base = mergeBaseFn(baseRef, "HEAD");
    if (base) {
      const changed = diffFn(`${base}..HEAD`);
      if (changed) {
        return parseNameStatus(changed);
      }
    }
  }
  return null;
}

export function redPushTarget(stdinText: string): { branch: string; sha: string } | null {
  const refs = stdinText.trim().split(/\r?\n/);
  if (refs.length !== 1) return null;
  const [, sha, remoteRef] = refs[0]?.trim().split(/\s+/) ?? [];
  if (!sha || !/^[a-f0-9]{40}$/.test(sha) || /^0+$/.test(sha) || !remoteRef?.startsWith("refs/heads/")) return null;
  return { branch: remoteRef.slice("refs/heads/".length), sha };
}

function executePrePush(stdinText: string, remote: string | undefined): boolean {
  const changedFiles = getPrePushChangedFiles(stdinText);
  const statuses = getPrePushFreezeStatuses(stdinText);
  const target = redPushTarget(stdinText);
  // Red 公開は backend（pytest）に加え frontend のテストランナーと
  // scripts/*.mts のテストまで許可する。helper 変更も凍結対象に含めて許可する。
  const red = remote === "origin" && target && statuses !== null &&
    isRedPush(getPushedSubjects(stdinText), changedFiles, statuses);
  if (red) {
    const current = runCaptured("git", ["rev-parse", "HEAD"], root);
    const status = runCaptured("git", ["status", "--porcelain", "--untracked-files=normal"], root);
    if (current.status !== 0 || current.output.trim() !== target.sha || status.status !== 0 || status.output.trim()) {
      throw new Error("Red は push 対象 SHA をチェックアウトし、作業ツリーをクリーンにして公開してください");
    }
  }
  const steps = red ? selectRedPushSteps(changedFiles) : selectPrePushSteps(changedFiles);
  for (const step of steps) {
    const script = step.script ?? step.id;
    const result = runPnpmScript(root, script);
    printStepResult(
      "pre-push",
      step,
      result.status,
      result.status === 0 ? "問題なし" : summarizeResult(result.output),
    );
    if (result.status !== 0) {
      return false;
    }
  }
  if (red) {
    const issue = runCaptured("git", ["log", "-1", "--format=%(trailers:key=Red-Issue,valueonly)", target.sha], root).output.trim();
    if (!/^[1-9]\d*$/.test(issue)) throw new Error("Red 公開コミットには Red-Issue トレーラーが必要です");
    const repository = github(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]).trim();
    const baseBranch = process.env.RED_FREEZE_BASE_BRANCH ?? "main";
    const remoteBase = runCaptured("git", ["rev-parse", "--verify", `refs/remotes/origin/${baseBranch}`], root);
    if (remoteBase.status !== 0) throw new Error("Red 公開前に origin のベースブランチを取得してください");
    const baseCommit = mergeBase(remoteBase.output.trim(), target.sha);
    const approval = loadUpperApproval(repository, issue, {
      repository, branch: target.branch, baseBranch, baseCommit,
    }, process.env.RED_FREEZE_APPROVER_APP_ID ?? "");
    if (approval.redSha !== target.sha) {
      throw new Error("push 対象 SHA と失敗証跡が Red 承認記録と一致しません");
    }
    if (!statuses.some(({ path }) => path === approval.testPath)) {
      throw new Error("承認されたテストが push の差分にありません");
    }
    verifyApprovedTrees(baseCommit, target.sha, target.sha, approval);
    verifyRedFailure(root, target.sha, approval);
    console.log("[pre-push] 承認された Red の失敗を確認しました");
  }
  return true;
}

function runPreviousHooks(event: string, args: readonly string[], inputText?: string): number {
  const previous = spawnSync("git", ["-C", root, "config", "--local", "--get", "template.previousHooksPath"], { encoding: "utf8" });
  if (previous.status !== 0 && previous.status !== 1) throw new Error("以前のGitフック設定を読み込めませんでした。");
  const previousPath = previous.stdout.trim();
  if (previousPath && path.resolve(root, previousPath) !== path.join(root, ".githooks")) {
    const result =
      inputText === undefined
        ? spawnSync("git", ["-C", root, "-c", `core.hooksPath=${previousPath}`, "hook", "run", "--ignore-missing", event, "--", ...args], { stdio: "inherit" })
        : spawnSync("git", ["-C", root, "-c", `core.hooksPath=${previousPath}`, "hook", "run", "--ignore-missing", event, "--", ...args], { stdio: ["pipe", "inherit", "inherit"], input: inputText });
    return result.status ?? 1;
  }
  return 0;
}

function executeCommitMessage(args: readonly string[]): number {
  const [messageFile] = args;
  if (!messageFile) throw new Error("Git からコミットメッセージのパスが渡されませんでした。");
  const cleanup = spawnSync("git", ["-C", root, "config", "--get", "commit.cleanup"], {
    encoding: "utf8",
  });
  if (cleanup.status !== 0 && cleanup.status !== 1) {
    throw new Error("コミットの cleanup 設定を読み込めませんでした。");
  }
  const mode = cleanup.stdout.trim() || "default";
  // エディタを開かない git commit -m などでは、既定でコメント行も保存される。
  const stripComments = mode === "strip" || (mode === "default" && process.env.GIT_EDITOR !== ":");
  const stripArgs = stripComments ? ["stripspace", "--strip-comments"] : ["stripspace"];
  const result = spawnSync("git", ["-C", root, ...stripArgs], {
    input: readFileSync(messageFile, "utf8"),
    encoding: "utf8",
  });
  if (result.status !== 0) throw new Error("コミットメッセージを読み取れませんでした。");
  const header = result.stdout.split("\n", 1)[0] ?? "";
  const conventional =
    /^(?:(?:fixup|squash|amend)! )?[a-z][a-z0-9-]*(?:\([^()\s][^()]*\))?!?: \S/;
  const reverted = /^(?:Revert|Reapply) ".+"$/;
  if (!conventional.test(header) && !reverted.test(header) && !isMergeSubject(header)) {
    console.error("コミットの件名を Conventional Commits 形式にしてください（例: fix(ui): ボタンの表示を修正）。");
    return 1;
  }
  let reviewDigest: string;
  try {
    reviewDigest = stagedReview(root);
  } catch (error) {
    if (spawnSync("git", ["-C", root, "diff", "--cached", "--quiet"]).status === 0) return 0;
    throw error;
  }
  const trailer = spawnSync(
    "git",
    ["-C", root, "interpret-trailers", "--in-place", "--if-exists", "replace",
      "--trailer", `Implementation-Review: ${reviewDigest}`, messageFile],
    { stdio: "inherit" },
  );
  return trailer.status ?? 1;
}

/** Git フックのエントリポイント。終了コードを返す。 */
export function main(argv: readonly string[]): number {
  const [event, ...args] = argv;
  if (event !== "pre-commit" && event !== "commit-msg" && event !== "pre-push") {
    throw new Error("未対応のGitフックです。");
  }

  if (event === "pre-commit" && !executePreCommit()) {
    console.error("コミットを中止しました。ステージ済みの内容を修正してください。");
    return 1;
  }

  // pre-push の ref 一覧は転送前に一度だけ読み取り、転送先へ再送する（stdin の枯渇回避）。
  const prePushStdinText = event === "pre-push" ? readPrePushStdin() : undefined;
  const previousStatus = runPreviousHooks(event, args, prePushStdinText);
  if (previousStatus !== 0) {
    return previousStatus;
  }

  if (event === "pre-push") {
    return executePrePush(prePushStdinText ?? "", args[0]) ? 0 : 1;
  }
  if (event === "commit-msg") {
    return executeCommitMessage(args);
  }
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exit(main(process.argv.slice(2)));
}

import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

import path from "node:path";

const kitPath = ".agent-kit/";
const configPath = ".agents/config/agent-kit.json";
const squashSubject = /^Squashed '\.agent-kit\/'(?=\s|$)/m;
const addLine = /^(?:Add|Merge commit) '[^'\r\n]+' as '\.agent-kit'\s*$/m;
const subtreeTrailer = /^git-subtree-dir: \.agent-kit\s*$/m;

function runGit(...args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8" });
}

function isSubtreeMessage(message: string): boolean {
  return squashSubject.test(message) || addLine.test(message) || subtreeTrailer.test(message);
}

type Git = typeof runGit;

function checkStaged(git: Git): void {
  if (!git("diff", "--cached", "--name-only", "--no-renames", "--", kitPath)) return;
  if (process.env.ALLOW_AGENT_KIT_EDIT === "1") return;

  for (const name of ["MERGE_MSG", "SQUASH_MSG"]) {
    const file = git("rev-parse", "--path-format=absolute", "--git-path", name).trimEnd();
    if (existsSync(file) && isSubtreeMessage(readFileSync(file, "utf8"))) return;
  }
  throw new Error(".agent-kit/ の直接編集は禁止です。プロジェクト固有の変更は .agents/ に置いてください。");
}

function allowCommitTrailer(root: string): boolean {
  let config: { guard?: { allowCommitTrailer?: unknown } };
  try {
    config = JSON.parse(readFileSync(path.join(root, configPath), "utf8"));
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return false;
    throw new Error(`${configPath}: ${String(error)}`);
  }
  const value = config?.guard?.allowCommitTrailer;
  if (value !== undefined && typeof value !== "boolean") {
    throw new Error(`${configPath}: guard.allowCommitTrailer は真偽値で指定してください。`);
  }
  return value === true;
}

function checkBase(git: Git, root: string, base: string): void {
  const allowTrailer = allowCommitTrailer(root);
  const baseCommit = git("rev-parse", "--verify", "--end-of-options", `${base}^{commit}`).trim();
  if (!git("diff", "--name-only", "--no-renames", `${baseCommit}...HEAD`, "--", kitPath)) return;

  const commits = git("rev-list", "--no-merges", `${baseCommit}..HEAD`).trim().split(/\r?\n/).filter(Boolean);
  // マージコミットだけの差分は検査対象外。
  if (commits.length === 0) return;
  const rejected: string[] = [];
  for (const commit of commits) {
    if (!git("diff-tree", "--root", "-r", "--no-commit-id", "--name-only", "--no-renames", commit, "--", kitPath)) continue;
    const message = git("show", "-s", "--format=%B", commit);
    if (isSubtreeMessage(message)) continue;
    const trailers = allowTrailer && git("show", "-s", "--format=%(trailers:key=Allow-Agent-Kit-Edit,valueonly,unfold)", commit);
    if (trailers && trailers.trim()) continue;
    rejected.push(commit);
  }
  if (rejected.length) {
    throw new Error(`.agent-kit/ の未許可コミット: ${rejected.join(", ")}。固有変更は .agents/ に置いてください。`);
  }
}

try {
  const [mode, base, ...extra] = process.argv.slice(2);
  const staged = mode === "--staged" && base === undefined;
  const againstBase = mode === "--base" && extra.length === 0 ? base : undefined;
  if (!staged && !againstBase) {
    throw new Error("Usage: check-agent-kit-readonly.mts --staged | --base <ref>");
  }
  const root = runGit("rev-parse", "--show-toplevel").trimEnd();
  const git: Git = (...args) => runGit("-C", root, ...args);
  if (staged) checkStaged(git);
  else if (againstBase) checkBase(git, root, againstBase);
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
}

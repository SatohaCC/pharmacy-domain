import { execFileSync, spawnSync } from "node:child_process";
import {
  accessSync,
  chmodSync,
  constants,
  existsSync,
  readdirSync,
  readFileSync,
  realpathSync,
  statSync,
} from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const events = ["pre-commit", "commit-msg", "pre-push"];
const previousKey = "template.previousHooksPath";
const originalKey = "template.originalLocalHooksPath";

function git(root: string, ...args: string[]): string {
  return execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
}

function config(root: string, key: string, local = true): string | undefined {
  const result = spawnSync(
    "git",
    ["-C", root, "config", ...(local ? ["--local"] : ["--path"]), "--get", key],
    { encoding: "utf8" },
  );
  if (result.status === 1) return undefined;
  if (result.status !== 0) throw new Error("Git フック設定を読み込めませんでした。");
  return result.stdout.trim();
}

function isProjectPath(root: string, value: string) {
  return path.resolve(root, value) === path.resolve(root, ".githooks");
}

function matchesLauncher(root: string, event: string, requireExecutable: boolean) {
  const file = path.join(root, ".githooks", event);
  try {
    if (requireExecutable) accessSync(file, constants.X_OK);
    const expected = `#!/bin/sh\nexec node scripts/shared/run-git-hook.mts ${event} "$@"`;
    return (
      readFileSync(file, "utf8").trim() === expected &&
      existsSync(path.join(root, "scripts/shared/run-git-hook.mts"))
    );
  } catch {
    return false;
  }
}

/** 個人フックを実行せず、Git が選ぶ起動経路を診断する。 */
function diagnose(root: string): boolean {
  let connected = true;
  for (const event of events) {
    const location = git(root, "rev-parse", "--git-path", `hooks/${event}`);
    const expected = path.resolve(root, ".githooks", event);
    let status = "未接続";
    if (path.resolve(root, location) === expected) {
      status = matchesLauncher(root, event, true) ? "有効" : "判定不能";
    }
    console.log(`${event}: ${status}`);
    if (status !== "有効") connected = false;
  }
  if (!connected)
    console.log(
      "未接続なら既存設定を確認して pnpm hooks:coexist、判定不能なら .githooks の内容と実行権限を確認してください。",
    );
  return connected;
}

function restore(root: string): boolean {
  const previous = config(root, previousKey);
  if (!previous || config(root, "core.hooksPath") !== ".githooks") return false;
  const original = config(root, originalKey);
  if (original === "") git(root, "config", "--local", "--unset", "core.hooksPath");
  else git(root, "config", "--local", "core.hooksPath", original ?? previous);
  git(root, "config", "--local", "--unset", previousKey);
  if (original !== undefined) git(root, "config", "--local", "--unset", originalKey);
  return true;
}

export function installGitHooks(root: string, coexist = false): boolean {
  const topLevel = spawnSync("git", ["-C", root, "rev-parse", "--show-toplevel"], {
    encoding: "utf8",
  });
  if (topLevel.status !== 0 || path.resolve(topLevel.stdout.trim()) !== path.resolve(root))
    return false;
  const current = config(root, "core.hooksPath", false);
  const installed = current !== undefined && isProjectPath(root, current);
  const saved = config(root, previousKey);
  const previous = installed ? saved : (current ?? git(root, "rev-parse", "--git-path", "hooks"));
  const original = config(root, "core.hooksPath");
  if (
    config(root, "extensions.worktreeConfig") === "true" &&
    spawnSync("git", ["-C", root, "config", "--worktree", "--get", "core.hooksPath"]).status === 0
  ) {
    console.warn("worktree 固有の core.hooksPath を維持するため設定を中止しました。");
    return false;
  }
  if (
    previous !== undefined &&
    (!previous ||
      (existsSync(path.resolve(root, previous)) &&
        !statSync(path.resolve(root, previous)).isDirectory()))
  ) {
    console.warn("既存のフックパスをディレクトリとして確認できません。");
    return false;
  }
  if (!installed && (saved !== undefined || config(root, originalKey) !== undefined)) {
    console.warn("導入時の退避設定が残っています。現在の Git 設定を確認してください。");
    return false;
  }

  if (previous) {
    const dir = path.resolve(root, previous);
    const explicit = coexist || (installed && config(root, originalKey) !== undefined);
    if (existsSync(dir)) {
      const projectDir = path.join(root, ".githooks");
      const recursive = existsSync(projectDir) && realpathSync(dir) === realpathSync(projectDir);
      const unsupported = readdirSync(dir, { withFileTypes: true }).some(
        (entry) =>
          !entry.isDirectory() &&
          !entry.name.endsWith(".sample") &&
          !events.includes(entry.name) &&
          !(explicit && entry.name.includes(".")),
      );
      if (recursive || unsupported) {
        if (installed && !coexist && !recursive) restore(root);
        console.warn(
          "既存の Git フックを保護するため、再帰または引き継ぎ対象外のフックがある設定をスキップしました。",
        );
        return false;
      }
    }
  }
  if (!events.every((event) => matchesLauncher(root, event, false))) {
    console.warn("プロジェクトのフックまたは起動スクリプトを確認してください。");
    return false;
  }
  for (const event of events) chmodSync(path.join(root, ".githooks", event), 0o755);
  if (!installed && previous) {
    git(root, "config", "--local", previousKey, current ?? path.resolve(root, previous));
    try {
      git(root, "config", "--local", originalKey, original ?? "");
      git(root, "config", "--local", "core.hooksPath", ".githooks");
    } catch (error) {
      git(root, "config", "--local", "--unset", previousKey);
      if (config(root, originalKey) !== undefined)
        git(root, "config", "--local", "--unset", originalKey);
      throw error;
    }
  }
  return true;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const root = path.resolve(import.meta.dirname, "../..");
  const mode = process.argv[2];
  if (mode === "--diagnose") {
    if (!diagnose(root)) process.exitCode = 1;
  } else if (mode === "--restore") {
    if (!restore(root)) {
      console.error("復旧できる退避設定がないか、導入後に設定が変更されています。");
      process.exitCode = 1;
    }
  } else if (mode === "--coexist") {
    if (!installGitHooks(root, true) || !diagnose(root)) process.exitCode = 1;
  } else if (
    !process.env.CI &&
    spawnSync("git", ["-C", root, "rev-parse", "--show-toplevel"]).status === 0
  ) {
    // 既存設定がある環境では、依存関係のインストールは診断にとどめる。
    const current = config(root, "core.hooksPath", false);
    const defaultDir = path.resolve(root, git(root, "rev-parse", "--git-path", "hooks"));
    const existing =
      existsSync(defaultDir) &&
      statSync(defaultDir).isDirectory() &&
      readdirSync(defaultDir).some((entry) => !entry.endsWith(".sample"));
    if (current === ".githooks" || (current === undefined && !existing)) installGitHooks(root);
    diagnose(root);
  }
}

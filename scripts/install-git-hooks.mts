import { execFileSync, spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const MANAGED_EVENTS = ["pre-commit", "commit-msg", "pre-push"] as const;

function shellQuote(value: string): string {
  return `'${value.replaceAll("'", "'\\''")}'`;
}

/**
 * Git フックを導入する。
 * `core.hooksPath` には実行環境で解決した絶対パスを書き込む（相対パスは
 * サブディレクトリから実行したときに解決先が変わり、フックが無言で消える）。
 * 絶対パス自体はローカル Git 設定と `.git` 配下のラッパーにだけ置き、
 * リポジトリへは固定しない。
 * 既存フックがある場合も導入を諦めず、管理対象イベントは
 * `run-git-hook.mts` が以前のフックへ連鎖し、それ以外のイベントは
 * ラッパーディレクトリから以前のフックへ委譲する。後から既存フックが
 * 増えた場合は再導入で取り込み、導入済みを解除しない。
 */
export function installGitHooks(root: string): boolean {
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  const topLevel = spawnSync("git", ["-C", root, "rev-parse", "--show-toplevel"], { encoding: "utf8" });
  if (topLevel.status !== 0 || path.resolve(topLevel.stdout.trim()) !== path.resolve(root)) return false;

  // --path は相対パスを実行時の cwd 基準で展開するため使わず、root 基準で解決する。
  const current = spawnSync("git", ["-C", root, "config", "--show-origin", "--get", "core.hooksPath"], { encoding: "utf8" });
  if (current.status !== 0 && current.status !== 1) throw new Error("Gitフック設定を読み込めませんでした。");
  // コマンドライン由来（実行環境の注入）はユーザーの設定ではないため無視する。
  const originMatch = /^([^\t]+)\t(.*)$/s.exec(current.stdout.trim());
  const rawCurrentPath = originMatch && originMatch[1] !== "command line:" ? originMatch[2]!.trim() : "";
  // 設定ファイルの core.hooksPath=/dev/null はフック無効化の明示設定なので上書きしない。
  if (rawCurrentPath === "/dev/null") return false;
  const currentPath = rawCurrentPath.startsWith("~/")
    ? path.join(process.env.HOME ?? root, rawCurrentPath.slice(2))
    : rawCurrentPath;
  const hooksDir = path.resolve(root, ".githooks");
  const gitDir = path.resolve(root, git("rev-parse", "--git-dir"));
  const commonDir = path.resolve(root, git("rev-parse", "--git-common-dir"));
  const wrapperDir = path.join(gitDir, "template-hooks");
  const resolvedCurrent = currentPath ? path.resolve(root, currentPath) : "";
  const installed = resolvedCurrent === hooksDir || resolvedCurrent === wrapperDir;
  const saved = installed
    ? spawnSync("git", ["-C", root, "config", "--local", "--get", "template.previousHooksPath"], { encoding: "utf8" })
    : undefined;
  if (saved && saved.status !== 0 && saved.status !== 1) {
    throw new Error("以前のGitフック設定を読み込めませんでした。");
  }
  const previous = installed
    ? saved?.stdout.trim()
    : currentPath
      ? currentPath
      : path.join(commonDir, "hooks");
  const previousDir = previous ? path.resolve(root, previous) : path.join(commonDir, "hooks");

  // 以前の設定はローカルGit設定だけに保存し、リポジトリへ書き込まない。
  if (previousDir !== wrapperDir) {
    git("config", "--local", "template.previousHooksPath", previousDir);
  }

  for (const event of MANAGED_EVENTS) chmodSync(path.join(hooksDir, event), 0o755);

  // ラッパーを毎回作り直し、後から増えた既存フックも取り込む。
  rmSync(wrapperDir, { recursive: true, force: true });
  mkdirSync(wrapperDir, { recursive: true });
  const runner = path.join(root, "scripts", "run-git-hook.mts");
  for (const event of MANAGED_EVENTS) {
    const wrapper = path.join(wrapperDir, event);
    writeFileSync(wrapper, `#!/bin/sh\nexec node ${shellQuote(runner)} ${event} "$@"\n`);
    chmodSync(wrapper, 0o755);
  }
  if (existsSync(previousDir) && statSync(previousDir).isDirectory() && previousDir !== wrapperDir) {
    for (const entry of readdirSync(previousDir, { withFileTypes: true })) {
      if (entry.isDirectory() || entry.name.endsWith(".sample")) continue;
      if ((MANAGED_EVENTS as readonly string[]).includes(entry.name)) continue;
      const target = path.join(previousDir, entry.name);
      // 実行権限のない旧フックは無効化されたものとして復活させない。
      try {
        const stat = statSync(target);
        if (!stat.isFile() || (stat.mode & 0o111) === 0) continue;
      } catch {
        continue;
      }
      const wrapper = path.join(wrapperDir, entry.name);
      writeFileSync(wrapper, `#!/bin/sh\nexec ${shellQuote(target)} "$@"\n`);
      chmodSync(wrapper, 0o755);
    }
  }
  git("config", "--local", "core.hooksPath", wrapperDir);
  return true;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const root = path.resolve(import.meta.dirname, "..");
  if (!process.env.CI && installGitHooks(root)) {
    console.log("ローカルパスとコミットメッセージの検査を設定しました。");
  }
}

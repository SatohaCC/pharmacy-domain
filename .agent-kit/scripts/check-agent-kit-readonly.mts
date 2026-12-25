import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** 保護対象の汎用層ディレクトリ（リポジトリ相対）。 */
export const AGENT_KIT_DIR = ".agent-kit";

/** 例外許可トレーラーの名前。 */
export const ALLOW_EDIT_TRAILER = "Allow-Agent-Kit-Edit";

/** 明示許可の環境変数。 */
export const ALLOW_EDIT_ENV = "ALLOW_AGENT_KIT_EDIT";

/** ガード設定の既定パス（リポジトリ相対）。 */
export const DEFAULT_CONFIG_PATH = ".agents/config/agent-kit.json";

/** ガード判定の結果。 */
export interface GuardCheckResult {
  ok: boolean;
  violations: string[];
  errors: string[];
}

/** ガード設定（`agent-kit.json` の `guard` 節）。 */
interface GuardConfig {
  allowCommitTrailer: boolean;
}

function emptyResult(): GuardCheckResult {
  return { ok: true, violations: [], errors: [] };
}

function failResult(violations: string[] = [], errors: string[] = []): GuardCheckResult {
  return { ok: false, violations, errors };
}

/** `git subtree` 由来を示すメッセージ断片に一致するか（実測した add/pull --squash の形式に基づく）。 */
function hasSubtreeMarker(text: string): boolean {
  return (
    text.includes(`Squashed '${AGENT_KIT_DIR}/'`) ||
    text.includes(`as '${AGENT_KIT_DIR}'`) ||
    new RegExp(`^git-subtree-dir: ${AGENT_KIT_DIR}\\s*$`, "m").test(text)
  );
}

/** 理由付きの例外許可トレーラーを含むか（同一行に理由が必要）。 */
function hasAllowTrailer(text: string): boolean {
  return new RegExp(`^${ALLOW_EDIT_TRAILER}:[ \\t]*\\S`, "m").test(text);
}

/** リポジトリ相対パスがルート内を指すことを検証する。 */
function validateRelativeSubpath(value: string, fieldName: string): string {
  if (value.trim() === "" || value.includes("\\")) {
    throw new Error(`${fieldName} は空でない相対パス（/ 区切り）で指定してください。`);
  }
  if (path.posix.isAbsolute(value) || path.win32.isAbsolute(value) || /^[A-Za-z]:/.test(value)) {
    throw new Error(`${fieldName} に絶対パスは使用できません: ${value}`);
  }
  const normalized = path.posix.normalize(value).replace(/\/+$/, "");
  if (normalized === "" || normalized === "." || normalized === ".." || normalized.startsWith("../")) {
    throw new Error(`${fieldName} がリポジトリ外を参照しています: ${value}`);
  }
  return normalized;
}

/** ガード設定を読み込む。欠落時は厳格既定、不正時は例外とする。 */
function loadGuardConfig(root: string, configPath: string): GuardConfig {
  const normalized = validateRelativeSubpath(configPath, "configPath");
  const fullPath = path.resolve(root, normalized);
  const relative = path.relative(path.resolve(root), fullPath);
  if (relative === "" || relative.startsWith("..") || path.isAbsolute(relative)) {
    throw new Error(`configPath がリポジトリ外を参照しています: ${configPath}`);
  }
  if (!existsSync(fullPath)) {
    return { allowCommitTrailer: false };
  }
  let raw: unknown;
  try {
    raw = JSON.parse(readFileSync(fullPath, "utf8"));
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(`設定 JSON の解析に失敗しました (${normalized}): ${detail}`);
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error(`設定 JSON はオブジェクトである必要があります: ${normalized}`);
  }
  const guard = (raw as Record<string, unknown>).guard;
  if (guard === undefined) {
    return { allowCommitTrailer: false };
  }
  if (!guard || typeof guard !== "object" || Array.isArray(guard)) {
    throw new Error("guard はオブジェクトで指定してください。");
  }
  const allowCommitTrailer = (guard as Record<string, unknown>).allowCommitTrailer;
  if (allowCommitTrailer === undefined) {
    return { allowCommitTrailer: false };
  }
  if (typeof allowCommitTrailer !== "boolean") {
    throw new Error("guard.allowCommitTrailer は真偽値で指定してください。");
  }
  return { allowCommitTrailer };
}

interface GitRun {
  status: number | null;
  stdout: string;
  stderr: string;
}

/** git を同期実行し、結果をまとめて返す。 */
function runGit(root: string, args: readonly string[]): GitRun {
  const result = spawnSync("git", ["-C", root, ...args], {
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
  });
  const failure = result.error ? `\n${result.error.message}` : "";
  return {
    status: result.status,
    stdout: result.stdout ?? "",
    stderr: `${result.stderr ?? ""}${failure}`,
  };
}

/** パスが保護対象配下にあるか。 */
function isAgentKitPath(relPath: string): boolean {
  const normalized = relPath.replaceAll("\\", "/").replace(/^\.\//, "");
  return normalized === AGENT_KIT_DIR || normalized.startsWith(`${AGENT_KIT_DIR}/`);
}

/** `git merge --squash` や subtree 同期の進行中メッセージを読む。 */
function readPendingMergeMessage(root: string, fileName: string): string | undefined {
  const gitDir = runGit(root, ["rev-parse", "--absolute-git-dir"]);
  if (gitDir.status !== 0 || !gitDir.stdout.trim()) {
    return undefined;
  }
  const fullPath = path.join(gitDir.stdout.trim(), fileName);
  if (!existsSync(fullPath)) {
    return undefined;
  }
  try {
    return readFileSync(fullPath, "utf8");
  } catch {
    return undefined;
  }
}

/** subtree 同期の途中（マージ解決・squash 取り込み）であるか。 */
function isSubtreeInProgress(root: string): boolean {
  for (const fileName of ["MERGE_MSG", "SQUASH_MSG"]) {
    const message = readPendingMergeMessage(root, fileName);
    if (message !== undefined && hasSubtreeMarker(message)) {
      return true;
    }
  }
  return false;
}

/** ステージ済み差分に対する検査（ローカル pre-commit 用）。 */
export function checkStagedGuard(
  root: string,
  configPath: string = DEFAULT_CONFIG_PATH,
  env: NodeJS.ProcessEnv = process.env,
): GuardCheckResult {
  try {
    loadGuardConfig(root, configPath);
  } catch (error) {
    return failResult([], [error instanceof Error ? error.message : String(error)]);
  }

  // 改名検出を無効化し、改名前の保護対象パスも列挙する（改名による持ち出しの素通り防止）。
  const staged = runGit(root, [
    "diff",
    "--cached",
    "--name-only",
    "-z",
    "--no-renames",
    "--diff-filter=ACDMRT",
  ]);
  if (staged.status !== 0) {
    return failResult([], [`ステージ済み差分を取得できませんでした: ${staged.stderr.trim()}`]);
  }
  const changed = staged.stdout.split("\0").filter(Boolean).filter(isAgentKitPath);
  if (changed.length === 0) {
    return emptyResult();
  }
  if (env[ALLOW_EDIT_ENV] === "1") {
    return emptyResult();
  }
  if (isSubtreeInProgress(root)) {
    return emptyResult();
  }
  return failResult(changed);
}

/** ベース差分のコミット単位検査（CI の PR 差分用）。マージコミットは除外する。 */
export function checkBaseGuard(
  root: string,
  base: string,
  configPath: string = DEFAULT_CONFIG_PATH,
): GuardCheckResult {
  let config: GuardConfig;
  try {
    config = loadGuardConfig(root, configPath);
  } catch (error) {
    return failResult([], [error instanceof Error ? error.message : String(error)]);
  }
  if (base.trim() === "") {
    return failResult([], ["ベースリビジョンが空です。"]);
  }

  // 改名検出を無効化し、改名前後の両パスで列挙を確定させる（実測上は両側マッチで検出できるため堅牢化）。
  const diff = runGit(root, [
    "diff",
    "--name-only",
    "-z",
    "--no-renames",
    `${base}...HEAD`,
    "--",
    `${AGENT_KIT_DIR}/`,
  ]);
  if (diff.status !== 0) {
    return failResult([], [`ベース差分を取得できませんでした (${base}): ${diff.stderr.trim()}`]);
  }
  if (diff.stdout.split("\0").filter(Boolean).length === 0) {
    return emptyResult();
  }

  const log = runGit(root, [
    "log",
    "--no-merges",
    "--no-renames",
    "--format=%H",
    `${base}..HEAD`,
    "--",
    `${AGENT_KIT_DIR}/`,
  ]);
  if (log.status !== 0) {
    return failResult([], [`対象コミットを取得できませんでした (${base}): ${log.stderr.trim()}`]);
  }
  const violations: string[] = [];
  for (const sha of log.stdout.split(/\r?\n/).map((line) => line.trim()).filter(Boolean)) {
    const body = runGit(root, ["log", "-1", "--format=%B", sha]);
    if (body.status !== 0) {
      return failResult([], [`コミット本文を取得できませんでした (${sha}): ${body.stderr.trim()}`]);
    }
    if (hasSubtreeMarker(body.stdout)) {
      continue;
    }
    if (config.allowCommitTrailer && hasAllowTrailer(body.stdout)) {
      continue;
    }
    const subject = runGit(root, ["log", "-1", "--format=%h %s", sha]);
    violations.push(subject.status === 0 && subject.stdout.trim() ? subject.stdout.trim() : sha);
  }
  if (violations.length === 0) {
    return emptyResult();
  }
  return failResult(violations);
}

const USAGE = `使い方:
  node check-agent-kit-readonly.mts --staged [--config <path>] [--root <dir>]
  node check-agent-kit-readonly.mts --base <ref> [--config <path>] [--root <dir>]

${AGENT_KIT_DIR}/ の無許可変更を検出して非ゼロ終了する。--staged は pre-commit 用、
--base は CI の PR 差分用。許可条件は ${ALLOW_EDIT_ENV}=1、git subtree 同期由来、
理由付き ${ALLOW_EDIT_TRAILER}: トレーラー（設定で有効化時）。`;

/** 検査結果を出力し、終了コードを返す。 */
function report(result: GuardCheckResult, modeLabel: string): number {
  for (const error of result.errors) {
    console.error(`エラー: ${error}`);
  }
  if (result.violations.length > 0) {
    console.error(`${AGENT_KIT_DIR}/ への直接変更が検出されました（${modeLabel}・${result.violations.length}件）。`);
    for (const violation of result.violations.slice(0, 10)) {
      console.error(`- ${violation}`);
    }
    console.error(
      `汎用層は git subtree で共有されるため、プロジェクト固有の変更は .agents/ へ記載してください。整備のために許可する場合は ${ALLOW_EDIT_ENV}=1 を設定するか、理由付きの ${ALLOW_EDIT_TRAILER}: トレーラーを使ってください。`,
    );
    return 1;
  }
  if (result.errors.length > 0) {
    return 1;
  }
  console.log(`${AGENT_KIT_DIR}/ の無許可変更はありません。`);
  return 0;
}

/** CLI の入口。終了コードを返す。 */
export function main(argv: readonly string[], cwd?: string): number {
  let staged = false;
  let base: string | undefined;
  let configPath = DEFAULT_CONFIG_PATH;
  let rootOpt: string | undefined;
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--help" || arg === "-h") {
      console.log(USAGE);
      return 0;
    } else if (arg === "--staged") {
      staged = true;
    } else if (arg === "--base") {
      const value = argv[i + 1];
      if (!value) {
        console.error(USAGE);
        return 2;
      }
      base = value;
      i += 1;
    } else if (arg === "--config") {
      const value = argv[i + 1];
      if (!value) {
        console.error(USAGE);
        return 2;
      }
      configPath = value;
      i += 1;
    } else if (arg === "--root") {
      const value = argv[i + 1];
      if (!value) {
        console.error(USAGE);
        return 2;
      }
      rootOpt = value;
      i += 1;
    } else {
      console.error(`不明な引数です: ${arg}\n${USAGE}`);
      return 2;
    }
  }
  if (staged === (base !== undefined)) {
    console.error(USAGE);
    return 2;
  }

  const root = path.resolve(cwd ?? process.cwd(), rootOpt ?? ".");
  if (staged) {
    return report(checkStagedGuard(root, configPath), "ステージ済み差分");
  }
  return report(checkBaseGuard(root, base as string, configPath), `ベース差分 ${base}`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}

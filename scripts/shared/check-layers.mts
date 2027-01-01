import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  existsSync,
  lstatSync,
  readFileSync,
  readlinkSync,
  renameSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  type CommandResult,
  resolveBiomeLauncher,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCaptured,
} from "./tool-runner.mts";

export {
  type CommandResult,
  resolveBiomeLauncher,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCaptured,
};

/** 検査層の1ステップ。pnpm-script は既存 Script を参照し、tool は対象ファイルを直接検査する。 */
export interface LayerStep {
  id: string;
  label: string;
  kind: "pnpm-script" | "tool";
  script?: string;
}

const BIOME_EXTENSIONS = new Set([
  ".ts",
  ".tsx",
  ".js",
  ".jsx",
  ".mjs",
  ".cjs",
  ".mts",
  ".cts",
  ".json",
  ".css",
]);

function normalizeRelPath(filePath: string): string {
  return filePath.replaceAll("\\", "/").replace(/^\.\//, "");
}

/** frontend 配下の Biome 対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isFrontendBiomeFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return rel.startsWith("frontend/") && BIOME_EXTENSIONS.has(path.extname(rel).toLowerCase());
}

/** 束の Script か（`.agents/skills/` 配下の Skill 別 `scripts/`）。 */
export function isBundleScriptFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return rel.startsWith(".agents/skills/") && rel.includes("/scripts/");
}

/** scripts 配下の Biome 対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isScriptsBiomeFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return (
    (rel.startsWith("scripts/") || isBundleScriptFile(rel)) &&
    BIOME_EXTENSIONS.has(path.extname(rel).toLowerCase())
  );
}

/** Biome の対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isBiomeFile(relPath: string): boolean {
  return isFrontendBiomeFile(relPath) || isScriptsBiomeFile(relPath);
}

/** Ruff の対象 Python ファイルか（backend/ と scripts/ の両方を対象にする）。 */
export function isRuffPythonFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return (
    (rel.startsWith("backend/") || rel.startsWith("scripts/") || isBundleScriptFile(rel)) &&
    rel.endsWith(".py")
  );
}

function isBackendTestPython(relPath: string): boolean {
  return relPath.startsWith("backend/tests/") && relPath.endsWith(".py");
}

/** 変更ファイルへの読み取り専用の Biome 検査（整形・lint を自動修正せず違反だけを報告する）。 */
const biomeCheckStep = (): LayerStep => ({
  id: "biome-check",
  label: "Biome検査",
  kind: "tool",
});
/** 変更ファイルへの読み取り専用の Ruff 検査（lint と整形を自動修正せず違反だけを報告する）。 */
const ruffCheckStep = (): LayerStep => ({
  id: "ruff-check",
  label: "Ruff検査",
  kind: "tool",
});
const typecheckStep = (): LayerStep => ({
  id: "typecheck",
  label: "型検査",
  kind: "pnpm-script",
  script: "typecheck",
});
const docsStep = (): LayerStep => ({
  id: "docs",
  label: "docs整合",
  kind: "pnpm-script",
  script: "check:docs",
});
const testScriptsStep = (): LayerStep => ({
  id: "test-scripts",
  label: "スクリプトテスト",
  kind: "pnpm-script",
  script: "test:scripts",
});
const testBackendStep = (): LayerStep => ({
  id: "test-backend",
  label: "バックエンドテスト",
  kind: "pnpm-script",
  script: "test:backend",
});
const testFrontendStep = (): LayerStep => ({
  id: "test-frontend",
  label: "フロントエンドテスト",
  kind: "pnpm-script",
  script: "test:frontend",
});

/** docs 検査の対象になる OKF 設定ファイル（設定だけの変更でも文書整合に影響する）。 */
const DOCS_CONFIG_FILES = new Set([
  ".agents/project/config/okf.config.json",
  ".agents/project/config/okf-migration-targets.json",
]);

/** docs 配下か docs 検査に影響する OKF 設定ファイルか。 */
export function isDocsRelatedFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return rel.startsWith("docs/") || DOCS_CONFIG_FILES.has(rel);
}

/** ステージ済みファイルに対する pre-commit の検査計画。 */
export function planPreCommitSteps(stagedFiles: readonly string[]): LayerStep[] {
  const files = stagedFiles.map(normalizeRelPath);
  const steps: LayerStep[] = [{ id: "local-paths", label: "ローカル絶対パス検査", kind: "tool" }];
  if (files.some(isBiomeFile)) {
    steps.push({ id: "biome-check", label: "Biome検査", kind: "tool" });
  }
  if (files.some(isRuffPythonFile)) {
    steps.push({ id: "ruff-check", label: "Ruff検査", kind: "tool" });
  }
  if (files.some(isBackendTestPython)) {
    steps.push({ id: "weak-assertions", label: "弱いアサーション検査", kind: "tool" });
  }
  if (files.some(isDocsRelatedFile)) {
    steps.push(docsStep());
  }
  return steps;
}

function relatedTestSteps(changedFiles: readonly string[] | null): LayerStep[] {
  if (changedFiles === null) {
    return [testScriptsStep(), testBackendStep(), testFrontendStep()];
  }
  const files = changedFiles.map(normalizeRelPath);
  if (files.includes("pnpm-lock.yaml") || files.includes("pnpm-workspace.yaml")) {
    return [testScriptsStep(), testBackendStep(), testFrontendStep()];
  }
  const steps: LayerStep[] = [];
  if (
    files.some(
      (file) =>
        file.startsWith("scripts/") ||
        file.startsWith(".githooks/") ||
        file.startsWith(".agents/") ||
        file === "package.json",
    )
  ) {
    steps.push(testScriptsStep());
  }
  if (files.some((file) => file.startsWith("backend/"))) {
    steps.push(testBackendStep());
  }
  if (files.some((file) => file.startsWith("frontend/"))) {
    steps.push(testFrontendStep());
  }
  return steps;
}

/**
 * 変更一式コマンドのステップ選択。changedFiles が null の場合は全テストを対象にする。
 * 自動整形は含めず、変更ファイルの読み取り専用検査で整形・lint 違反を報告する。
 */
export function selectChangedSteps(changedFiles: readonly string[] | null): LayerStep[] {
  const steps: LayerStep[] = [];
  if (changedFiles === null || changedFiles.some(isBiomeFile)) {
    steps.push(biomeCheckStep());
  }
  if (changedFiles === null || changedFiles.some(isRuffPythonFile)) {
    steps.push(ruffCheckStep());
  }
  steps.push(typecheckStep(), ...relatedTestSteps(changedFiles), docsStep());
  return steps;
}

/** pre-push のステップ選択。changedFiles が null の場合は全テストを対象にする。 */
export function selectPrePushSteps(changedFiles: readonly string[] | null): LayerStep[] {
  return [typecheckStep(), ...relatedTestSteps(changedFiles)];
}

/** git status --porcelain -z の出力から変更パス一覧を取り出す（引用・改行区切りに依存しない）。 */
export function parseGitStatusPathsZ(output: string): string[] {
  const paths: string[] = [];
  const entries = output.split("\0");
  for (let i = 0; i < entries.length; i += 1) {
    const entry = entries[i] ?? "";
    if (entry.length < 4) {
      continue;
    }
    const filePath = entry.slice(3);
    if (filePath) {
      paths.push(normalizeRelPath(filePath));
    }
    // リネーム/コピーは次エントリが元のパスになるため読み飛ばす。
    if (entry[0] === "R" || entry[0] === "C" || entry[1] === "R" || entry[1] === "C") {
      i += 1;
    }
  }
  return paths;
}

/** git status --porcelain の出力から変更パス一覧を取り出す。 */
export function parseGitStatusPaths(output: string): string[] {
  const paths: string[] = [];
  for (const line of output.split(/\r?\n/)) {
    if (line.length < 4) {
      continue;
    }
    let filePath = line.slice(3).trim();
    if (filePath.includes(" -> ")) {
      filePath = filePath.split(" -> ").at(-1) ?? filePath;
    }
    if (
      filePath.length >= 2 &&
      ((filePath.startsWith('"') && filePath.endsWith('"')) ||
        (filePath.startsWith("'") && filePath.endsWith("'")))
    ) {
      filePath = filePath.slice(1, -1);
    }
    if (filePath) {
      paths.push(normalizeRelPath(filePath));
    }
  }
  return paths;
}

const ANSI_ESCAPE_RE = new RegExp(`${String.fromCharCode(27)}\\[[0-9;?]*[ -/]*[@-~]`, "g");

// TypeScript の TSxxxx や一般単語との誤衝突を避けるため、既知の Ruff ルール接頭辞を明示する。
const RUFF_CODE_PREFIXES =
  "TID|RUF|PLC|PLE|PLR|PLW|ASYNC|PERF|FURB|TRY|SIM|RET|ARG|PTH|ERA|PGH|PIE|PYI|DTZ|BLE|FBT|ISC|ICN|INP|LOG|SLF|SLOT|INT|FIX|NPY|FAST|AIR|DOC|YTT|ANN|COM|EXE|T10|T20|UP|C4|C90|EM|FA|PT|DJ|PD|TD|PL|E|W|F|I|N|D|S|B|A|G|Q";
const RUFF_HEADER_RE = new RegExp(
  `^(?:${RUFF_CODE_PREFIXES})\\d{3,4}\\s+(?:\\[[^\\]]+\\]\\s+)?\\S`,
);
const EXCEPTION_CLASSES =
  "AssertionError|SyntaxError|TypeError|ReferenceError|ValueError|ImportError|ModuleNotFoundError|AttributeError|KeyError|RuntimeError|ParserError";
const EXCEPTION_LINE_RE = new RegExp(`^(?:E\\s+)?(?:${EXCEPTION_CLASSES}):`);

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function stripAnsi(text: string): string {
  return text.replace(ANSI_ESCAPE_RE, "");
}

function sanitizeText(text: string, root: string, maxLength = 240): string {
  const resolvedRoot = path.resolve(root);
  const candidates = Array.from(
    new Set([
      root,
      resolvedRoot,
      resolvedRoot.replaceAll("\\", "/"),
      resolvedRoot.replaceAll("/", "\\"),
    ]),
  )
    .filter(Boolean)
    .sort((a, b) => b.length - a.length);

  let sanitized = stripAnsi(text);
  for (const candidate of candidates) {
    sanitized = sanitized.replace(new RegExp(escapeRegExp(candidate), "gi"), "<workspace>");
  }

  sanitized = sanitized.replace(/\s+/g, " ").trim();
  if (sanitized.length > maxLength) {
    return `${sanitized.slice(0, maxLength - 3)}...`;
  }
  return sanitized;
}

function isNoiseLine(line: string): boolean {
  if (!line) {
    return true;
  }
  return (
    /^Error:\s*ERR_PNPM_/i.test(line) ||
    /^\[ELIFECYCLE\]\s*Command failed/i.test(line) ||
    /^ELIFECYCLE\b/.test(line) ||
    /^[×✖]\s+"pnpm\b/.test(line) ||
    /^│/.test(line) ||
    /^Log:\s/i.test(line) ||
    /^[╔╗╚╝║═─━┌┐└┘├┤┬┴┼▶◀▲▼\s]+$/.test(line)
  );
}

function addUniqueSnippet(collected: string[], seen: Set<string>, line: string): void {
  const cleaned = line.replace(/\s*━+\s*$/, "").trim();
  if (!cleaned || seen.has(cleaned)) {
    return;
  }
  seen.add(cleaned);
  collected.push(cleaned);
}

/** コマンド出力から pnpm ラッパー等を除いた具体的なエラー診断行を最大 2 行抽出する。 */
export function extractDiagnosticSnippet(output: string, root: string): string | null {
  const rawLines = stripAnsi(output)
    .split(/\r?\n/)
    .map((line) => line.trim());

  const collected: string[] = [];
  const seen = new Set<string>();

  for (let i = 0; i < rawLines.length && collected.length < 2; i += 1) {
    const line = rawLines[i] ?? "";
    if (isNoiseLine(line)) {
      continue;
    }

    const isBiomeHeader = /\blint\/[a-zA-Z0-9/_-]+\b/.test(line) || /\bformat\s+━+/.test(line);
    const isHighSignal =
      /\berror\s+TS\d{4}:/.test(line) ||
      isBiomeHeader ||
      /^[^\s:]+:\d+:\d+:\s+[A-Z]{1,4}\d{3,4}\b/.test(line) ||
      RUFF_HEADER_RE.test(line) ||
      /^Would reformat:\s+\S/.test(line) ||
      /\bFile would be reformatted\b/.test(line) ||
      /^\s*-->\s+\S+:\d+:\d+/.test(line) ||
      /^[^\s:]+:\d+(?::\d+)?:\s+error:\s+/.test(line) ||
      /\bBROKEN\b/.test(line) ||
      /^Contracts:\s+\d+\s+kept,\s+[1-9]\d*\s+broken\b/.test(line) ||
      /^FAIL\s+\S/.test(line) ||
      /^FAILED\s+\S/.test(line) ||
      /^not ok\s+\d+\s+-\s+/.test(line) ||
      EXCEPTION_LINE_RE.test(line);

    if (!isHighSignal) {
      continue;
    }

    addUniqueSnippet(collected, seen, line);

    if (isBiomeHeader && collected.length < 2) {
      for (let j = i + 1; j <= Math.min(rawLines.length - 1, i + 3); j += 1) {
        const nextLine = rawLines[j] ?? "";
        if (!isNoiseLine(nextLine) && /^[×✖]\s+\S/.test(nextLine)) {
          addUniqueSnippet(collected, seen, nextLine);
          break;
        }
      }
    }
  }

  if (collected.length === 0) {
    for (let i = 0; i < rawLines.length && collected.length < 2; i += 1) {
      const line = rawLines[i] ?? "";
      if (isNoiseLine(line)) {
        continue;
      }
      const isFallbackError =
        /^(?:fatal|error|Error|ParserError|CommandNotFoundException):/.test(line) ||
        (/\berror:\s+\S/i.test(line) && !/\b(?:0|no)\s+errors?\b/i.test(line)) ||
        /^[×✖]\s+\S/.test(line);
      if (isFallbackError) {
        addUniqueSnippet(collected, seen, line);
      }
    }
  }

  if (collected.length === 0) {
    return null;
  }

  return sanitizeText(collected.join(" | "), root, 240);
}

/** 検査出力から、違反箇所と対処が分かる短い要約を作る。 */
export function summarizeStepOutput(output: string, root: string): string {
  const snippet = extractDiagnosticSnippet(output, root);
  if (snippet) {
    return snippet;
  }
  const fallbackLines = stripAnsi(output)
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !/^\$ pnpm\b/.test(line) && !/ELIFECYCLE/.test(line))
    .slice(0, 2)
    .join(" | ");
  if (fallbackLines.length > 240) {
    return `${fallbackLines.slice(0, 237)}...`;
  }
  return fallbackLines;
}

/** このスクリプトが属するリポジトリルートを返す。 */
export function scriptRepoRoot(): string {
  return path.resolve(import.meta.dirname, "../..");
}

/** 既存の pnpm Script を単一の定義として実行する（引数は固定の Script 名のみ）。 */
export function runPnpmScript(
  root: string,
  script: string,
  env?: NodeJS.ProcessEnv,
): CommandResult {
  if (!/^[a-zA-Z0-9][a-zA-Z0-9:_-]*$/.test(script)) {
    throw new Error(`不正な pnpm script 名です: ${script}`);
  }
  // Windows の shell: true + args 配列による Node 26 DEP0190 警告を避けるため cmd.exe 経由で渡す。
  const result =
    process.platform === "win32"
      ? spawnSync("cmd.exe", ["/d", "/s", "/c", `pnpm ${script}`], {
          cwd: root,
          env,
          encoding: "utf8",
          maxBuffer: 16 * 1024 * 1024,
        })
      : spawnSync("pnpm", [script], {
          cwd: root,
          env,
          encoding: "utf8",
          maxBuffer: 16 * 1024 * 1024,
        });
  const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
  return { status: result.status, output };
}

/**
 * HEAD に対する変更ファイル一覧を返す。取得できない場合は null（全対象）を表す。
 * index を書き戻さないよう optional locks を無効化し、未追跡ファイルも個別に列挙する。
 * `git diff HEAD` は optional locks 無効時も index を更新するため収集には使わない。
 */
export function collectChangedFiles(root: string): string[] | null {
  const status = spawnSync(
    "git",
    ["--no-optional-locks", "-C", root, "status", "--porcelain", "-z", "--untracked-files=all"],
    { encoding: "utf8" },
  );
  if (status.status !== 0) {
    return null;
  }
  return [...new Set(parseGitStatusPathsZ(status.stdout))];
}

/** Biome の位置引数として確実に渡すため、ハイフン始まりの相対パスに `./` を付ける。 */
function biomePositionalPath(relPath: string): string {
  return relPath.startsWith("-") ? `./${relPath}` : relPath;
}

export interface BiomeCheckTarget {
  args: string[];
  cwd: string;
}

/** 変更一式コマンドが Biome に渡す対象を選ぶ。 */
export function selectBiomeCheckTargets(
  root: string,
  changedFiles: readonly string[] | null,
): BiomeCheckTarget[] {
  const targets: BiomeCheckTarget[] = [];
  if (changedFiles === null) {
    targets.push(
      { args: ["check", "."], cwd: path.join(root, "frontend") },
      {
        args: ["check", "--config-path", path.join(root, "scripts", "biome.json"), "."],
        cwd: path.join(root, "scripts"),
      },
      {
        args: [
          "check",
          "--config-path",
          path.join(root, "scripts", "biome.json"),
          ".agents/skills/docs-maintenance/scripts",
          ".agents/skills/issue-refinement/scripts",
          ".agents/skills/issue-router/scripts",
        ],
        cwd: root,
      },
    );
    return targets;
  }

  const existing = changedFiles.filter((file) => existsSync(path.join(root, file)));
  const frontendFiles = existing
    .filter(isFrontendBiomeFile)
    .map((file) => biomePositionalPath(path.posix.relative("frontend", normalizeRelPath(file))));
  const scriptsFiles = existing
    .filter((file) => isScriptsBiomeFile(file) && !isBundleScriptFile(file))
    .map((file) => biomePositionalPath(path.posix.relative("scripts", normalizeRelPath(file))));
  const bundleFiles = existing
    .filter((file) => isScriptsBiomeFile(file) && isBundleScriptFile(file))
    .map((file) => biomePositionalPath(normalizeRelPath(file)));
  if (frontendFiles.length > 0) {
    targets.push({
      args: ["check", "--no-errors-on-unmatched", ...frontendFiles],
      cwd: path.join(root, "frontend"),
    });
  }
  if (scriptsFiles.length > 0) {
    targets.push({
      args: [
        "check",
        "--no-errors-on-unmatched",
        "--config-path",
        path.join(root, "scripts", "biome.json"),
        ...scriptsFiles,
      ],
      cwd: path.join(root, "scripts"),
    });
  }
  if (bundleFiles.length > 0) {
    targets.push({
      args: [
        "check",
        "--no-errors-on-unmatched",
        "--config-path",
        path.join(root, "scripts", "biome.json"),
        ...bundleFiles,
      ],
      cwd: root,
    });
  }
  return targets;
}

/**
 * 変更一式コマンドの読み取り専用ツール検査を実行する。
 * 作業ツリーの変更ファイルだけを対象にし、ソースと Git index を変更しない。
 * changedFiles が null（判定不能）の場合は対象ディレクトリ全体を検査する。
 */
function runChangedToolStep(
  root: string,
  stepId: string,
  changedFiles: readonly string[] | null,
): CommandResult {
  if (stepId === "biome-check") {
    const targets = selectBiomeCheckTargets(root, changedFiles);
    const outputs: string[] = [];
    let failed = false;
    for (const target of targets) {
      const result = runBiome(root, target.args, target.cwd);
      if (!result) {
        return { status: 1, output: "Biomeが見つかりません（依存をインストールしてください）" };
      }
      if (result.status !== 0) {
        failed = true;
      }
      outputs.push(result.output);
    }
    return { status: failed ? 1 : 0, output: outputs.join("\n") };
  }

  if (stepId === "ruff-check") {
    const ruff = resolveRuffExe(root);
    if (!ruff) {
      return { status: 1, output: "Ruffが見つかりません（依存をインストールしてください）" };
    }
    const targets =
      changedFiles === null
        ? [".", "../scripts"]
        : changedFiles
            .filter(isRuffPythonFile)
            .filter((file) => existsSync(path.join(root, file)))
            .map((file) => path.posix.relative("backend", normalizeRelPath(file)));
    if (targets.length === 0) {
      return { status: 0, output: "" };
    }
    const backendDir = path.join(root, "backend");
    const lint = runCaptured(ruff, ["check", ...targets], backendDir);
    const formatting = runCaptured(ruff, ["format", "--check", ...targets], backendDir);
    const failed = lint.status !== 0 || formatting.status !== 0;
    return {
      status: failed ? 1 : 0,
      output: [lint.output, formatting.output].filter(Boolean).join("\n"),
    };
  }

  return { status: 1, output: `未対応の検査ステップです: ${stepId}` };
}

/** 再利用可能な検査結果（check:changed と pre-push で共通）。 */
export interface StepExecutionResult extends CommandResult {
  reused: boolean;
}

interface CheckCacheEntry {
  fingerprint: string;
  status: 0;
}

interface CheckCacheFile {
  version: 1;
  steps: Record<string, CheckCacheEntry>;
}

const CACHEABLE_SCRIPTS = new Set(["typecheck", "test:scripts", "test:frontend", "test:backend"]);
const CHECK_CACHE_FILENAME = "pharmacy-check-cache.json";
const ZERO_SHA_RE = /^0+$/;
const ENV_KEYS_IGNORED_EXACT = new Set([
  "INIT_CWD",
  "NODE",
  "NPM_COMMAND",
  "NPM_CONFIG_USER_AGENT",
  "NPM_EXECPATH",
  "NPM_NODE_EXECPATH",
  "PNPM_CONFIG_VERIFY_DEPS_BEFORE_RUN",
  "SHLVL",
  "PWD",
  "OLDPWD",
  "_",
]);
const ENV_KEYS_IGNORED_RE = /^(?:PNPM_|NPM_LIFECYCLE_|NPM_PACKAGE_)/i;

function runGitReadOnly(root: string, args: readonly string[], input?: string) {
  return spawnSync("git", ["--no-optional-locks", "-C", root, ...args], {
    encoding: "utf8",
    input,
    maxBuffer: 64 * 1024 * 1024,
  });
}

/** worktree ごとの検査キャッシュ保存先（Git 管理ディレクトリ配下・作業ツリー外）。 */
export function getCheckCachePath(root: string): string | null {
  const result = runGitReadOnly(root, ["rev-parse", "--absolute-git-dir"]);
  if (result.status !== 0) {
    return null;
  }
  const gitDir = result.stdout.trim();
  if (!gitDir) {
    return null;
  }
  return path.join(gitDir, CHECK_CACHE_FILENAME);
}

function parseDirtyPathsZ(output: string): { updates: string[]; deletes: string[] } | null {
  const updates = new Set<string>();
  const deletes = new Set<string>();
  const entries = output.split("\0");
  for (let i = 0; i < entries.length; i += 1) {
    const entry = entries[i] ?? "";
    if (entry.length === 0) {
      continue;
    }
    if (entry.length < 4) {
      return null;
    }
    const xy = entry.slice(0, 2);
    const filePath = normalizeRelPath(entry.slice(3));
    if (!filePath) {
      continue;
    }
    if (xy.includes("U") || xy === "AA" || xy === "DD") {
      return null;
    }
    if (xy.includes("R") || xy.includes("C")) {
      const oldEntry = entries[i + 1];
      if (!oldEntry) {
        return null;
      }
      i += 1;
      if (xy.includes("R")) {
        deletes.add(normalizeRelPath(oldEntry));
      }
      updates.add(filePath);
      continue;
    }
    if (xy[1] === "D" || (xy[0] === "D" && xy[1] === " ")) {
      deletes.add(filePath);
    } else {
      updates.add(filePath);
    }
  }
  return { updates: [...updates], deletes: [...deletes] };
}

function computeContentDigest(root: string): string | null {
  // assume-unchanged（小文字タグ）や skip-worktree（S）で隠れた変更がある場合は安全側でキャッシュしない。
  const lsFiles = runGitReadOnly(root, ["ls-files", "-v", "-z"]);
  if (lsFiles.status !== 0) {
    return null;
  }
  for (const record of lsFiles.stdout.split("\0")) {
    if (!record) {
      continue;
    }
    const tag = record[0];
    if (tag && (tag === "S" || (tag >= "a" && tag <= "z"))) {
      return null;
    }
  }

  const lsTree = runGitReadOnly(root, ["ls-tree", "-r", "-z", "HEAD"]);
  if (lsTree.status !== 0) {
    return null;
  }
  const treeMap = new Map<string, string>();
  for (const record of lsTree.stdout.split("\0")) {
    if (!record) {
      continue;
    }
    const tabIndex = record.indexOf("\t");
    if (tabIndex === -1) {
      return null;
    }
    const meta = record.slice(0, tabIndex).split(" ");
    const mode = meta[0];
    const oid = meta[2];
    const rel = normalizeRelPath(record.slice(tabIndex + 1));
    if (!mode || !oid || !rel) {
      return null;
    }
    treeMap.set(rel, `${mode}:${oid}`);
  }

  const status = runGitReadOnly(root, ["status", "--porcelain", "-z", "--untracked-files=all"]);
  if (status.status !== 0) {
    return null;
  }
  const dirty = parseDirtyPathsZ(status.stdout);
  if (dirty === null) {
    return null;
  }
  for (const delPath of dirty.deletes) {
    treeMap.delete(delPath);
  }

  const regularPaths: string[] = [];
  for (const rel of dirty.updates) {
    const abs = path.join(root, rel);
    let stat: ReturnType<typeof lstatSync>;
    try {
      stat = lstatSync(abs);
    } catch (error) {
      if (
        error &&
        typeof error === "object" &&
        "code" in error &&
        (error as { code?: unknown }).code === "ENOENT"
      ) {
        treeMap.delete(rel);
        continue;
      }
      // ENOENT 以外（権限・一時ロック等）は削除済み扱いせず安全側でキャッシュしない。
      return null;
    }
    if (stat.isSymbolicLink()) {
      try {
        treeMap.set(rel, `120000:symlink:${readlinkSync(abs)}`);
      } catch {
        return null;
      }
      continue;
    }
    if (stat.isFile()) {
      if (rel.includes("\n") || rel.includes("\r") || rel.startsWith('"')) {
        return null;
      }
      regularPaths.push(rel);
      continue;
    }
    // 想定外のディレクトリ・特殊ファイルが混ざる場合は安全側でキャッシュしない。
    return null;
  }

  if (regularPaths.length > 0) {
    const hashed = runGitReadOnly(
      root,
      ["hash-object", "--stdin-paths"],
      `${regularPaths.join("\n")}\n`,
    );
    if (hashed.status !== 0) {
      return null;
    }
    const oids = hashed.stdout
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    if (oids.length !== regularPaths.length) {
      return null;
    }
    for (let i = 0; i < regularPaths.length; i += 1) {
      const rel = regularPaths[i] as string;
      const oid = oids[i] as string;
      const previousMode = treeMap.get(rel)?.split(":")[0];
      let mode = previousMode ?? "100644";
      if (process.platform !== "win32") {
        try {
          mode = (lstatSync(path.join(root, rel)).mode & 0o111) !== 0 ? "100755" : "100644";
        } catch {
          return null;
        }
      }
      treeMap.set(rel, `${mode}:${oid}`);
    }
  }

  const hash = createHash("sha256");
  const sortedKeys = [...treeMap.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  for (const key of sortedKeys) {
    hash.update(key);
    hash.update("\0");
    hash.update(treeMap.get(key) ?? "");
    hash.update("\n");
  }
  return hash.digest("hex");
}

function hashFileIfExists(hash: ReturnType<typeof createHash>, root: string, rel: string): void {
  const abs = path.join(root, rel);
  hash.update(`marker:${rel}\0`);
  if (!existsSync(abs)) {
    hash.update("MISSING\n");
    return;
  }
  try {
    const fileHash = createHash("sha256").update(readFileSync(abs)).digest("hex");
    hash.update(`${fileHash}\n`);
  } catch {
    hash.update("UNREADABLE\n");
  }
}

function normalizePathForDigest(rawPath: string, root: string): string {
  const canonical = (p: string): string => {
    const resolved = path.resolve(p).replace(/[\\/]+$/, "");
    return process.platform === "win32" ? resolved.toLowerCase() : resolved;
  };
  const pnpmInjectedDirs = new Set([
    canonical(path.join(root, "node_modules", ".bin")),
    canonical(path.join(root, ".venv", "Scripts")),
    canonical(path.join(root, ".venv", "bin")),
  ]);
  return rawPath
    .split(path.delimiter)
    .filter((entry) => entry.length > 0 && !pnpmInjectedDirs.has(canonical(entry)))
    .join(path.delimiter);
}

function computeEnvDigest(root: string, env: NodeJS.ProcessEnv): string {
  const hash = createHash("sha256");
  hash.update(
    `platform:${process.platform}\narch:${process.arch}\nnode:${process.version}\nexec:${process.execPath}\n`,
  );
  hashFileIfExists(hash, root, "node_modules/.modules.yaml");
  hashFileIfExists(hash, root, "frontend/node_modules/.modules.yaml");
  hashFileIfExists(hash, root, "backend/.venv/pyvenv.cfg");
  hashFileIfExists(hash, root, ".env");
  hashFileIfExists(hash, root, ".env.local");
  hashFileIfExists(hash, root, "backend/.env");
  hashFileIfExists(hash, root, "frontend/.env");
  hashFileIfExists(hash, root, "frontend/.env.local");
  const relevantKeys = Object.keys(env)
    .filter((key) => {
      const upper = key.toUpperCase();
      return !ENV_KEYS_IGNORED_EXACT.has(upper) && !ENV_KEYS_IGNORED_RE.test(key);
    })
    .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  for (const key of relevantKeys) {
    const upper = key.toUpperCase();
    const rawValue = env[key] ?? "";
    const value = upper === "PATH" ? normalizePathForDigest(rawValue, root) : rawValue;
    hash.update(`env:${upper}=${value}\n`);
  }
  return hash.digest("hex");
}

/**
 * 検査ステップの入力・依存関係・設定・実行環境の完全一致フィンガープリントを返す。
 * 取得できない場合は null を返し、呼び出し元が安全側で通常実行する。
 */
export function computeReusableStepFingerprint(
  root: string,
  script: string,
  options?: { env?: NodeJS.ProcessEnv },
): string | null {
  if (!CACHEABLE_SCRIPTS.has(script)) {
    return null;
  }
  const contentDigest = computeContentDigest(root);
  if (contentDigest === null) {
    return null;
  }
  const envDigest = computeEnvDigest(root, options?.env ?? process.env);
  return createHash("sha256")
    .update(`v1\0${script}\0${contentDigest}\0${envDigest}\n`)
    .digest("hex");
}

function readCheckCache(cachePath: string): CheckCacheFile {
  try {
    const parsed = JSON.parse(readFileSync(cachePath, "utf8")) as Partial<CheckCacheFile>;
    if (
      parsed.version === 1 &&
      parsed.steps &&
      typeof parsed.steps === "object" &&
      !Array.isArray(parsed.steps)
    ) {
      return { version: 1, steps: { ...parsed.steps } };
    }
  } catch {
    // 欠損・破損時はキャッシュなしとして扱う。
  }
  return { version: 1, steps: {} };
}

function writeCheckCache(cachePath: string, cache: CheckCacheFile): void {
  const tempPath = `${cachePath}.${process.pid}.tmp`;
  try {
    writeFileSync(tempPath, `${JSON.stringify(cache, null, 2)}\n`, {
      encoding: "utf8",
      mode: 0o600,
    });
    renameSync(tempPath, cachePath);
  } catch {
    try {
      rmSync(tempPath, { force: true });
    } catch {
      // 一時ファイルの片付け失敗は無視し、検査結果の返却を優先する。
    }
  }
}

/**
 * pre-push 時に先行成功済みの検査キャッシュを再利用してよいか判定する。
 * 差分不明、別コミットの push、作業ツリーに未コミット・未追跡変更がある場合は拒否する。
 */
export function canReusePrePushCache(
  root: string,
  stdinText: string,
  changedFiles: readonly string[] | null,
): boolean {
  if (changedFiles === null) {
    return false;
  }
  const head = runGitReadOnly(root, ["rev-parse", "--verify", "HEAD"]);
  if (head.status !== 0) {
    return false;
  }
  const headSha = head.stdout.trim();
  if (!headSha) {
    return false;
  }
  for (const line of stdinText.split(/\r?\n/)) {
    const parts = line.trim().split(/\s+/).filter(Boolean);
    if (parts.length < 4) {
      continue;
    }
    const localSha = parts[1];
    if (!localSha || ZERO_SHA_RE.test(localSha)) {
      continue;
    }
    if (localSha !== headSha) {
      return false;
    }
  }
  const status = runGitReadOnly(root, ["status", "--porcelain", "-z", "--untracked-files=all"]);
  if (status.status !== 0 || status.stdout.length > 0) {
    return false;
  }
  return true;
}

/**
 * 同一内容・同一条件で成功済みの検査ステップだけを再利用し、それ以外は実行して結果を更新する。
 * キャッシュにはフィンガープリントと成功状態（status: 0）のみを記録し、秘密値や生出力は保存しない。
 */
export function runCachedPnpmScript(
  root: string,
  script: string,
  options?: {
    canReuse?: boolean;
    env?: NodeJS.ProcessEnv;
    runner?: (root: string, script: string, env?: NodeJS.ProcessEnv) => CommandResult;
  },
): StepExecutionResult {
  const canReuse = options?.canReuse ?? true;
  const env = options?.env;
  const runner = options?.runner ?? runPnpmScript;
  if (!CACHEABLE_SCRIPTS.has(script)) {
    return { ...runner(root, script, env), reused: false };
  }
  const cachePath = getCheckCachePath(root);
  const fingerprint = cachePath ? computeReusableStepFingerprint(root, script, { env }) : null;
  if (canReuse && cachePath && fingerprint) {
    const cache = readCheckCache(cachePath);
    const entry = cache.steps[script];
    if (entry && entry.status === 0 && entry.fingerprint === fingerprint) {
      return { status: 0, output: "", reused: true };
    }
  }
  const result = runner(root, script, env);
  if (cachePath) {
    if (result.status === 0 && fingerprint) {
      const cache = readCheckCache(cachePath);
      cache.steps[script] = { fingerprint, status: 0 };
      writeCheckCache(cachePath, cache);
    } else if (result.status !== 0) {
      const cache = readCheckCache(cachePath);
      if (script in cache.steps) {
        delete cache.steps[script];
        writeCheckCache(cachePath, cache);
      }
    }
  }
  return { ...result, reused: false };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const mode = process.argv[2];
  if (mode !== "changed") {
    console.error("使い方: node scripts/shared/check-layers.mts changed");
    process.exit(2);
  }
  const root = scriptRepoRoot();
  const changedFiles = collectChangedFiles(root);
  const steps = selectChangedSteps(changedFiles);
  let failed = false;
  for (const step of steps) {
    const result: StepExecutionResult =
      step.kind === "tool"
        ? { ...runChangedToolStep(root, step.id, changedFiles), reused: false }
        : runCachedPnpmScript(root, step.script ?? step.id);
    if (result.status !== 0) {
      const summary = summarizeStepOutput(result.output, root);
      console.error(`[check:changed] ${step.label}: 失敗${summary ? `（${summary}）` : ""}`);
      failed = true;
      break;
    }
    console.log(
      result.reused
        ? `[check:changed] ${step.label}: 再利用（同一内容・同一条件で成功済み）`
        : `[check:changed] ${step.label}: 成功（実行）`,
    );
  }
  process.exit(failed ? 1 : 0);
}

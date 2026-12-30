import { spawnSync } from "node:child_process";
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

/** scripts 配下の Biome 対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isScriptsBiomeFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return rel.startsWith("scripts/") && BIOME_EXTENSIONS.has(path.extname(rel).toLowerCase());
}

/** Biome の対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isBiomeFile(relPath: string): boolean {
  return isFrontendBiomeFile(relPath) || isScriptsBiomeFile(relPath);
}

/** Ruff の対象 Python ファイルか（backend/ と scripts/ の両方を対象にする）。 */
export function isRuffPythonFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return (rel.startsWith("backend/") || rel.startsWith("scripts/")) && rel.endsWith(".py");
}

function isBackendTestPython(relPath: string): boolean {
  return relPath.startsWith("backend/tests/") && relPath.endsWith(".py");
}

const formatCheckStep = (): LayerStep => ({
  id: "format-check",
  label: "lint検査",
  kind: "pnpm-script",
  script: "lint",
});
const backendFormatCheckStep = (): LayerStep => ({
  id: "backend-format-check",
  label: "Ruff整形検査",
  kind: "pnpm-script",
  script: "check:backend-format",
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
  if (files.some((file) => file.startsWith("docs/"))) {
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

/** 整形検査の対象ファイルか（Biome・Ruff の検査対象）。 */
function shouldRunFormatCheck(changedFiles: readonly string[] | null): boolean {
  if (changedFiles === null) {
    return true;
  }
  return changedFiles
    .map(normalizeRelPath)
    .some((file) => isBiomeFile(file) || isRuffPythonFile(file));
}

/** Ruff整形検査の対象ファイルか（backend・scripts 配下の Python）。 */
function shouldRunBackendFormatCheck(changedFiles: readonly string[] | null): boolean {
  if (changedFiles === null) {
    return true;
  }
  return changedFiles.map(normalizeRelPath).some((file) => isRuffPythonFile(file));
}

/** 変更一式コマンドのステップ選択。changedFiles が null の場合は全テストを対象にする。 */
export function selectChangedSteps(changedFiles: readonly string[] | null): LayerStep[] {
  const formatCheck = shouldRunFormatCheck(changedFiles) ? [formatCheckStep()] : [];
  const backendFormatCheck = shouldRunBackendFormatCheck(changedFiles)
    ? [backendFormatCheckStep()]
    : [];
  return [
    ...formatCheck,
    ...backendFormatCheck,
    typecheckStep(),
    ...relatedTestSteps(changedFiles),
    docsStep(),
  ];
}

/** pre-push のステップ選択。changedFiles が null の場合は全テストを対象にする。 */
export function selectPrePushSteps(changedFiles: readonly string[] | null): LayerStep[] {
  return [typecheckStep(), ...relatedTestSteps(changedFiles)];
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
export function runPnpmScript(root: string, script: string): CommandResult {
  if (!/^[a-zA-Z0-9][a-zA-Z0-9:_-]*$/.test(script)) {
    throw new Error(`不正な pnpm script 名です: ${script}`);
  }
  // Windows の shell: true + args 配列による Node 26 DEP0190 警告を避けるため cmd.exe 経由で渡す。
  const result =
    process.platform === "win32"
      ? spawnSync("cmd.exe", ["/d", "/s", "/c", `pnpm ${script}`], {
          cwd: root,
          encoding: "utf8",
          maxBuffer: 16 * 1024 * 1024,
        })
      : spawnSync("pnpm", [script], {
          cwd: root,
          encoding: "utf8",
          maxBuffer: 16 * 1024 * 1024,
        });
  const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
  return { status: result.status, output };
}

/** HEAD に対する変更ファイル一覧を返す。取得できない場合は null（全対象）を表す。 */
export function collectChangedFiles(root: string): string[] | null {
  const diff = spawnSync("git", ["-C", root, "diff", "HEAD", "--name-only", "-z"], {
    encoding: "utf8",
  });
  const status = spawnSync("git", ["-C", root, "status", "--porcelain"], { encoding: "utf8" });
  if (diff.status !== 0 && status.status !== 0) {
    return null;
  }
  const files = new Set<string>();
  if (diff.status === 0) {
    for (const line of diff.stdout.split("\0")) {
      const trimmed = line.trim();
      if (trimmed) {
        files.add(normalizeRelPath(trimmed));
      }
    }
  }
  if (status.status === 0) {
    for (const file of parseGitStatusPaths(status.stdout)) {
      files.add(file);
    }
  }
  return [...files];
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const mode = process.argv[2];
  if (mode !== "changed") {
    console.error("使い方: node scripts/shared/check-layers.mts changed");
    process.exit(2);
  }
  const root = scriptRepoRoot();
  const steps = selectChangedSteps(collectChangedFiles(root));
  let failed = false;
  for (const step of steps) {
    const script = step.script ?? step.id;
    const result = runPnpmScript(root, script);
    if (result.status !== 0) {
      const summary = summarizeStepOutput(result.output, root);
      console.error(`[check:changed] ${step.label}: 失敗${summary ? `（${summary}）` : ""}`);
      failed = true;
      break;
    }
    console.log(`[check:changed] ${step.label}: 成功`);
  }
  process.exit(failed ? 1 : 0);
}

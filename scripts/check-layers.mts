import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { extractDiagnosticSnippet } from "./lint-review-hook.mts";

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

/** Biome の対象ファイルか（計画と実行で共有する単一の判定）。 */
export function isBiomeFile(relPath: string): boolean {
  const rel = normalizeRelPath(relPath);
  return rel.startsWith("frontend/") && BIOME_EXTENSIONS.has(path.extname(rel).toLowerCase());
}

function isBackendPython(relPath: string): boolean {
  return relPath.startsWith("backend/") && relPath.endsWith(".py");
}

function isBackendTestPython(relPath: string): boolean {
  return relPath.startsWith("backend/tests/") && relPath.endsWith(".py");
}

const formatStep = (): LayerStep => ({
  id: "format",
  label: "整形と安全なlint修正",
  kind: "pnpm-script",
  script: "format",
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

/** 編集直後に1ファイルへ適用する検査計画（型検査・関連テストは含めない）。 */
export function planEditedFileChecks(relPath: string): LayerStep[] {
  const rel = normalizeRelPath(relPath);
  if (isBiomeFile(rel)) {
    const steps: LayerStep[] = [
      { id: "biome-format", label: "整形", kind: "tool" },
      { id: "biome-lint", label: "lint", kind: "tool" },
    ];
    if (/^frontend\/(?:src\/.*\.test\.[cm]?[jt]sx?|e2e\/.*\.spec\.ts)$/.test(rel)) {
      steps.push({ id: "weak-assertions", label: "弱いアサーション検査", kind: "tool" });
    }
    return steps;
  }
  if (isBackendPython(rel)) {
    const steps: LayerStep[] = [
      { id: "ruff-format", label: "整形", kind: "tool" },
      { id: "ruff-check", label: "lint", kind: "tool" },
    ];
    if (isBackendTestPython(rel)) {
      steps.push({ id: "weak-assertions", label: "弱いアサーション検査", kind: "tool" });
    }
    return steps;
  }
  return [];
}

/** ステージ済みファイルに対する pre-commit の検査計画。 */
export function planPreCommitSteps(stagedFiles: readonly string[]): LayerStep[] {
  const files = stagedFiles.map(normalizeRelPath);
  const steps: LayerStep[] = [{ id: "local-paths", label: "ローカル絶対パス検査", kind: "tool" }];
  if (files.some(isBiomeFile)) {
    steps.push({ id: "biome-check", label: "Biome検査", kind: "tool" });
  }
  if (files.some(isBackendPython)) {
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

/** 変更一式コマンドのステップ選択。changedFiles が null の場合は全テストを対象にする。 */
export function selectChangedSteps(changedFiles: readonly string[] | null): LayerStep[] {
  return [formatStep(), typecheckStep(), ...relatedTestSteps(changedFiles), docsStep()];
}

/** pre-push のステップ選択。changedFiles が null の場合は全テストを対象にする。 */
export function selectPrePushSteps(changedFiles: readonly string[] | null): LayerStep[] {
  return [typecheckStep(), ...relatedTestSteps(changedFiles)];
}

/** Red 公開コミットの件名か（TDD の Red を push する際の合図）。 */
export function isRedCommitSubject(subject: string): boolean {
  return /^test\(red\):\s+\S/.test(subject.trim());
}

/** Red push 時のステップ選択。型検査のみを行い、意図したテスト失敗を通す。 */
export function selectRedPushSteps(): LayerStep[] {
  return [typecheckStep()];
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

/** 検査出力から、違反箇所と対処が分かる短い要約を作る。 */
export function summarizeStepOutput(output: string, root: string): string {
  const snippet = extractDiagnosticSnippet(output, root);
  if (snippet) {
    return snippet;
  }
  const fallbackLines = output
    .replace(ANSI_ESCAPE_RE, "")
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

/** PostToolUse ペイロードから編集対象ファイルパスを取り出す。 */
export function extractEditedFilePath(payload: unknown): string | undefined {
  if (!payload || typeof payload !== "object") {
    return undefined;
  }
  const rootObject = payload as Record<string, unknown>;
  const scopes: Record<string, unknown>[] = [];
  const toolCall = rootObject.toolCall;
  if (toolCall && typeof toolCall === "object") {
    const callObject = toolCall as Record<string, unknown>;
    if (callObject.args && typeof callObject.args === "object") {
      scopes.push(callObject.args as Record<string, unknown>);
    }
    scopes.push(callObject);
  }
  if (rootObject.args && typeof rootObject.args === "object") {
    scopes.push(rootObject.args as Record<string, unknown>);
  }
  for (const nestedKey of ["toolInput", "tool_input", "input"]) {
    const nested = rootObject[nestedKey];
    if (nested && typeof nested === "object") {
      scopes.push(nested as Record<string, unknown>);
    }
  }
  scopes.push(rootObject);

  const keys = [
    "Path",
    "path",
    "TargetFile",
    "targetFile",
    "filePath",
    "FilePath",
    "file_path",
    "file",
  ];
  for (const scope of scopes) {
    for (const key of keys) {
      const value = scope[key];
      if (typeof value === "string" && value) {
        return value;
      }
    }
  }
  return undefined;
}

/** このスクリプトが属するリポジトリルートを返す。 */
export function scriptRepoRoot(): string {
  return path.resolve(import.meta.dirname, "..");
}

function firstExisting(candidates: readonly string[]): string | undefined {
  return candidates.find((candidate) => existsSync(candidate));
}

/** backend 仮想環境の Python 実行ファイルを解決する。 */
export function resolvePythonExe(root: string): string | undefined {
  return firstExisting([
    path.join(root, "backend", ".venv", "Scripts", "python.exe"),
    path.join(root, "backend", ".venv", "bin", "python"),
  ]);
}

/** backend 仮想環境の Ruff 実行ファイルを解決する。 */
export function resolveRuffExe(root: string): string | undefined {
  return firstExisting([
    path.join(root, "backend", ".venv", "Scripts", "ruff.exe"),
    path.join(root, "backend", ".venv", "bin", "ruff"),
  ]);
}

/** Biome の起動スクリプト（Node ランチャー）を解決する。 */
export function resolveBiomeLauncher(root: string): string | undefined {
  return firstExisting([path.join(root, "frontend", "node_modules", "@biomejs", "biome", "bin", "biome")]);
}

export interface CommandResult {
  status: number | null;
  output: string;
}

/** コマンドを同期実行し、標準出力と標準エラーを合わせて返す。 */
export function runCaptured(command: string, args: readonly string[], cwd: string, env?: NodeJS.ProcessEnv): CommandResult {
  const result = spawnSync(command, [...args], {
    cwd,
    env,
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
  });
  const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
  return { status: result.status, output };
}

/** Biome を Node ランチャー経由で実行する。起動ファイルが無ければ undefined を返す。 */
export function runBiome(
  root: string,
  args: readonly string[],
  cwd: string,
): CommandResult | undefined {
  const launcher = resolveBiomeLauncher(root);
  if (!launcher) {
    return undefined;
  }
  return runCaptured(process.execPath, [launcher, ...args], cwd);
}

/** 既存の pnpm Script を単一の定義として実行する（引数は固定の Script 名のみ）。 */
export function runPnpmScript(root: string, script: string): CommandResult {
  const result = spawnSync("pnpm", [script], {
    cwd: root,
    encoding: "utf8",
    shell: process.platform === "win32",
    maxBuffer: 16 * 1024 * 1024,
  });
  const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
  return { status: result.status, output };
}

/** HEAD に対する変更ファイル一覧を返す。取得できない場合は null（全対象）を表す。 */
export function collectChangedFiles(root: string): string[] | null {
  const diff = spawnSync("git", ["-C", root, "diff", "HEAD", "--name-only", "-z"], { encoding: "utf8" });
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

/** 作業ツリー内容の要約。整形ステップが書き換えたかを検出する（#628）。 */
export function workingTreeDigest(root: string): string {
  const hash = createHash("sha256");
  const diff = spawnSync("git", ["-C", root, "diff", "HEAD"], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  hash.update(diff.stdout ?? "");
  const untracked = spawnSync(
    "git",
    ["-C", root, "ls-files", "--others", "--exclude-standard", "-z"],
    { encoding: "utf8" },
  );
  for (const file of (untracked.stdout ?? "").split("\0").filter(Boolean).sort()) {
    hash.update(file);
    try {
      hash.update(readFileSync(path.join(root, file)));
    } catch {
      // 読めない未追跡ファイルは名前だけを要約に含める
    }
  }
  return hash.digest("hex");
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const mode = process.argv[2];
  if (mode !== "changed") {
    console.error("使い方: node scripts/check-layers.mts changed");
    process.exit(2);
  }
  const root = scriptRepoRoot();
  const steps = selectChangedSteps(collectChangedFiles(root));
  let failed = false;
  for (const step of steps) {
    const script = step.script ?? step.id;
    const beforeDigest = script === "format" ? workingTreeDigest(root) : undefined;
    const result = runPnpmScript(root, script);
    if (script === "format" && result.status === 0 && workingTreeDigest(root) !== beforeDigest) {
      // 整形で書き換わった差分を成功として通さない。再実行で確認させる（#628）
      console.error(`[check:changed] ${step.label}: 整形でファイルが書き換わりました。差分を確認して再実行してください`);
      failed = true;
      break;
    }
    if (script === "format") {
      const fixes = result.output.matchAll(
        /\b(?:Fixed [1-9]\d* files?|[1-9]\d* files? reformatted|Found \d+ errors? \([1-9]\d* fixed, \d+ remaining\))/gi,
      );
      for (const match of fixes) {
        console.log(`[check:changed] ${step.label}: ${match[0]}`);
      }
    }
    if (result.status !== 0) {
      const summary = summarizeStepOutput(result.output, root);
      console.error(`[check:changed] ${step.label}: 失敗${summary ? `（${summary}）` : ""}`);
      failed = true;
      break;
    }
    console.log(`[check:changed] ${step.label}: 成功`);
  }
  if (!failed) {
    const coverage = runPnpmScript(root, "check:ac-coverage");
    console.log(coverage.output.trim());
    failed = coverage.status !== 0;
  }
  process.exit(failed ? 1 : 0);
}

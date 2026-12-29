import { spawnSync } from "node:child_process";
import {
  type Dirent,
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
import process from "node:process";
import { fileURLToPath } from "node:url";
import {
  isFrontendBiomeFile,
  isRuffPythonFile,
  isScriptsBiomeFile,
  type LayerStep,
  planPreCommitSteps,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCaptured,
  runPnpmScript,
  selectPrePushSteps,
  summarizeStepOutput,
} from "./check-layers.mts";
import { checkLocalPaths } from "./check-local-paths.mts";

const root = path.resolve(import.meta.dirname, "../..");

function isMergeSubject(header: string): boolean {
  if (!/^Merge \S/.test(header)) return false;

  const merge = spawnSync(
    "git",
    ["-C", root, "rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD"],
    {
      encoding: "utf8",
    },
  );
  if (merge.status === 0 && existsSync(merge.stdout.trim())) return true;

  // マージコミットを amend するときは、既存の件名をそのまま使える。
  const last = spawnSync("git", ["-C", root, "log", "-1", "--format=%P%n%B"], { encoding: "utf8" });
  const [parents, ...messageLines] = last.stdout.split(/\r?\n/);
  const subject = messageLines.find((line) => line.trim())?.trimEnd();
  return last.status === 0 && (parents?.split(" ").length ?? 0) > 1 && subject === header;
}

function normalizePaths(lines: readonly string[]): string[] {
  return lines
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => line.replaceAll("\\", "/"));
}

function getStagedFiles(): string[] | null {
  const result = spawnSync(
    "git",
    ["-C", root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"],
    { encoding: "utf8" },
  );
  if (result.status !== 0) {
    return null;
  }
  return result.stdout.split("\0").filter(Boolean);
}

function diffNameOnly(range: string): string[] | null {
  const result = spawnSync("git", ["-C", root, "diff", "--name-only", "-z", range], {
    encoding: "utf8",
  });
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

function printStepResult(
  layer: string,
  step: LayerStep,
  status: number | null,
  summary: string,
): void {
  const state = status === 0 ? "成功" : "失敗";
  console.error(`[${layer}] ${step.label}: ${state}${summary ? `（${summary}）` : ""}`);
}

function summarizeResult(output: string): string {
  return summarizeStepOutput(output, root);
}

/**
 * ステージ済み内容だけを一時ディレクトリへ書き出す（部分ステージ時の取りこぼし防止）。
 * 設定ファイルと検査スクリプトも同じ相対位置へ複製し、ツールが実ツリーと同じ設定で判定できるようにする。
 */
export function createStagedSnapshot(stagedFiles: readonly string[]): string | undefined {
  let dir: string | undefined;
  try {
    dir = mkdtempSync(path.join(os.tmpdir(), "precommit-snapshot-"));
    for (const file of stagedFiles) {
      const shown = spawnSync("git", ["-C", root, "show", `:${file}`], {
        maxBuffer: 64 * 1024 * 1024,
      });
      if (shown.status !== 0 || !shown.stdout) {
        throw new Error(`ステージ済みファイルを読み取れませんでした: ${file}`);
      }
      const destination = path.join(dir, file);
      mkdirSync(path.dirname(destination), { recursive: true });
      writeFileSync(destination, shown.stdout);
    }
    copyBackendPythonContext(root, dir, stagedFiles);
    // Biome の Grit プラグイン群も同じ相対位置へ複製する（biome.json の plugins が参照する）。
    const frontendConfigSource = path.join(root, "frontend", "config");
    if (existsSync(frontendConfigSource)) {
      copyTreeSkipExisting(frontendConfigSource, path.join(dir, "frontend", "config"));
    }
    for (const rel of [
      "ruff.toml",
      "backend/pyproject.toml",
      "frontend/biome.json",
      "scripts/biome.json",
      "scripts/backend/check-test-assertions.py",
      ".agents/config/assertions.config.json",
    ]) {
      const source = path.join(root, rel);
      if (!existsSync(source)) {
        continue;
      }
      const destination = path.join(dir, rel);
      if (existsSync(destination)) {
        continue;
      }
      mkdirSync(path.dirname(destination), { recursive: true });
      writeFileSync(destination, readFileSync(source));
    }
    return dir;
  } catch {
    if (dir) {
      rmSync(dir, { recursive: true, force: true });
    }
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
    let entries: Dirent[];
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

/** 既存の宛先ファイルを上書きせずにツリーを複製する（ステージ済み側を優先する）。 */
function copyTreeSkipExisting(sourceDir: string, destinationDir: string): void {
  mkdirSync(destinationDir, { recursive: true });
  for (const entry of readdirSync(sourceDir, { withFileTypes: true })) {
    const source = path.join(sourceDir, entry.name);
    const destination = path.join(destinationDir, entry.name);
    if (entry.isDirectory()) {
      copyTreeSkipExisting(source, destination);
    } else if (entry.isFile() && !existsSync(destination)) {
      writeFileSync(destination, readFileSync(source));
    }
  }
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
    const frontendFiles = stagedFiles
      .filter(isFrontendBiomeFile)
      .map((file) => path.posix.relative("frontend", file.replaceAll("\\", "/")));
    const scriptsFiles = stagedFiles
      .filter(isScriptsBiomeFile)
      .map((file) => path.posix.relative("scripts", file.replaceAll("\\", "/")));
    const targets: Array<{ args: string[]; cwd: string }> = [];
    if (frontendFiles.length > 0) {
      targets.push({
        args: ["check", "--no-errors-on-unmatched", ...frontendFiles],
        cwd: path.join(toolRoot, "frontend"),
      });
    }
    if (scriptsFiles.length > 0) {
      targets.push({
        args: [
          "check",
          "--no-errors-on-unmatched",
          "--config-path",
          path.join(toolRoot, "scripts", "biome.json"),
          ...scriptsFiles,
        ],
        cwd: path.join(toolRoot, "scripts"),
      });
    }
    let failed = false;
    const outputs: string[] = [];
    for (const target of targets) {
      const result = runBiome(root, target.args, target.cwd);
      if (!result) {
        printStepResult(
          "pre-commit",
          step,
          1,
          "Biomeが見つかりません（依存をインストールしてください）",
        );
        return 1;
      }
      if (result.status !== 0) {
        failed = true;
        outputs.push(result.output);
      }
    }
    const status = failed ? 1 : 0;
    printStepResult(
      "pre-commit",
      step,
      status,
      status === 0 ? "問題なし" : summarizeResult(outputs.join("\n")),
    );
    return status;
  }

  if (step.id === "ruff-check") {
    const files = stagedFiles
      .filter(isRuffPythonFile)
      .map((file) => path.posix.relative("backend", file.replaceAll("\\", "/")));
    const ruff = resolveRuffExe(root);
    if (!ruff) {
      printStepResult(
        "pre-commit",
        step,
        1,
        "Ruffが見つかりません（依存をインストールしてください）",
      );
      return 1;
    }
    const result = runCaptured(ruff, ["check", ...files], path.join(toolRoot, "backend"));
    printStepResult(
      "pre-commit",
      step,
      result.status,
      result.status === 0 ? "問題なし" : summarizeResult(result.output),
    );
    return result.status ?? 1;
  }

  if (step.id === "weak-assertions") {
    const files = stagedFiles.filter(
      (file) => file.startsWith("backend/tests/") && file.endsWith(".py"),
    );
    const python = resolvePythonExe(root);
    if (!python) {
      printStepResult(
        "pre-commit",
        step,
        1,
        "Pythonが見つかりません（依存をインストールしてください）",
      );
      return 1;
    }
    const configArgs = existsSync(
      path.join(toolRoot, ".agents", "config", "assertions.config.json"),
    )
      ? ["--config", ".agents/config/assertions.config.json"]
      : [];
    const result = runCaptured(
      python,
      [
        "-B",
        "-X",
        "utf8",
        path.join(toolRoot, "scripts", "backend", "check-test-assertions.py"),
        ...configArgs,
        "--files",
        ...files,
      ],
      toolRoot,
    );
    printStepResult(
      "pre-commit",
      step,
      result.status,
      result.status === 0 ? "問題なし" : summarizeResult(result.output),
    );
    return result.status ?? 1;
  }

  if (step.id === "docs") {
    const result = runPnpmScript(root, "check:docs");
    printStepResult(
      "pre-commit",
      step,
      result.status,
      result.status === 0 ? "問題なし" : summarizeResult(result.output),
    );
    return result.status ?? 1;
  }

  return 0;
}

function executePreCommit(): boolean {
  const stagedFiles = getStagedFiles();
  if (!stagedFiles) {
    console.error("ステージ済みファイル一覧を取得できませんでした。");
    return false;
  }
  const snapshotDir = createStagedSnapshot(stagedFiles);
  if (!snapshotDir) {
    console.error("ステージ済みファイルの検査用スナップショットを作成できませんでした。");
    return false;
  }
  let failed = false;
  try {
    for (const step of planPreCommitSteps(stagedFiles)) {
      if (executePreCommitStep(step, stagedFiles, snapshotDir) !== 0) {
        failed = true;
      }
    }
  } finally {
    if (snapshotDir) {
      rmSync(snapshotDir, { recursive: true, force: true });
    }
  }
  return !failed;
}

function executePrePush(stdinText: string): boolean {
  const changedFiles = getPrePushChangedFiles(stdinText);
  const steps = selectPrePushSteps(changedFiles);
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
  return true;
}

function runPreviousHooks(event: string, args: readonly string[], inputText?: string): number {
  const previous = spawnSync(
    "git",
    ["-C", root, "config", "--local", "--get", "template.previousHooksPath"],
    { encoding: "utf8" },
  );
  if (previous.status !== 0 && previous.status !== 1)
    throw new Error("以前のGitフック設定を読み込めませんでした。");
  const previousPath = previous.stdout.trim();
  if (previousPath && path.resolve(root, previousPath) !== path.join(root, ".githooks")) {
    if (process.env.PHARMACY_RELAY_EVENT === event) {
      console.error("既存フックからの再帰呼び出しを検出しました。");
      return 1;
    }
    // git hook run は通常のパイプ入力をフックへ渡さないため、ref 一覧を明示的に指定する。
    const dir =
      inputText === undefined ? undefined : mkdtempSync(path.join(os.tmpdir(), "hook-refs-"));
    try {
      const stdinArgs: string[] = [];
      if (dir && inputText !== undefined) {
        const file = path.join(dir, "refs");
        writeFileSync(file, inputText, { mode: 0o600 });
        stdinArgs.push(`--to-stdin=${file}`);
      }
      const result = spawnSync(
        "git",
        [
          "-C",
          root,
          "-c",
          `core.hooksPath=${previousPath}`,
          "hook",
          "run",
          "--ignore-missing",
          ...stdinArgs,
          event,
          "--",
          ...args,
        ],
        { stdio: "inherit", env: { ...process.env, PHARMACY_RELAY_EVENT: event } },
      );
      return result.status ?? 1;
    } finally {
      if (dir) rmSync(dir, { recursive: true, force: true });
    }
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
  const conventional = /^(?:(?:fixup|squash|amend)! )?[a-z][a-z0-9-]*(?:\([^()\s][^()]*\))?!?: \S/;
  const reverted = /^(?:Revert|Reapply) ".+"$/;
  if (!conventional.test(header) && !reverted.test(header) && !isMergeSubject(header)) {
    console.error(
      "コミットの件名を Conventional Commits 形式にしてください（例: fix(ui): ボタンの表示を修正）。",
    );
    return 1;
  }
  return 0;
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
    return executePrePush(prePushStdinText ?? "") ? 0 : 1;
  }
  if (event === "commit-msg") {
    return executeCommitMessage(args);
  }
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exit(main(process.argv.slice(2)));
}

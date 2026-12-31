import { spawnSync } from "node:child_process";
import {
  type Dirent,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";
import {
  canReusePrePushCache,
  isFrontendBiomeFile,
  isRuffPythonFile,
  isScriptsBiomeFile,
  type LayerStep,
  planPreCommitSteps,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCachedPnpmScript,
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

/**
 * ステージ済み変更の一覧。planningFiles は削除・改名元も含む検査計画用の一覧、
 * contentFiles はコミット予定の内容が存在するファイルだけの一覧（内容検査用）。
 */
interface StagedEntries {
  planningFiles: string[];
  contentFiles: string[];
}

function getStagedEntries(): StagedEntries | null {
  const result = spawnSync(
    "git",
    ["-C", root, "diff", "--cached", "--name-status", "-z", "--diff-filter=ACMRDT"],
    { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 },
  );
  if (result.status !== 0) {
    console.error(result.stderr || result.error?.message);
    return null;
  }
  const planningFiles: string[] = [];
  const contentFiles: string[] = [];
  const tokens = result.stdout.split("\0");
  let index = 0;
  while (index < tokens.length) {
    const status = tokens[index++]?.replaceAll("\\", "/");
    if (!status) {
      continue;
    }
    if (status.startsWith("R") || status.startsWith("C")) {
      // -z 形式の改名・コピーは「状態 <NUL> 改名元 <NUL> 改名先」の順で並ぶ。
      const oldPath = tokens[index++]?.replaceAll("\\", "/");
      const newPath = tokens[index++]?.replaceAll("\\", "/");
      if (oldPath) {
        planningFiles.push(oldPath);
      }
      if (newPath) {
        planningFiles.push(newPath);
        contentFiles.push(newPath);
      }
    } else {
      const file = tokens[index++]?.replaceAll("\\", "/");
      if (!file) {
        continue;
      }
      planningFiles.push(file);
      if (!status.startsWith("D")) {
        contentFiles.push(file);
      }
    }
  }
  return { planningFiles, contentFiles };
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

// 補完先の親をルートから確認し、ステージ済みのリンクやファイルをたどらない。
function ensureSnapshotDirectory(root: string, directory: string): boolean {
  const relative = path.relative(root, directory);
  let current = root;
  for (const part of relative.split(path.sep).filter(Boolean)) {
    current = path.join(current, part);
    const entry = lstatSync(current, { throwIfNoEntry: false });
    if (entry && !entry.isDirectory()) return false;
    if (!entry) mkdirSync(current);
  }
  return true;
}

function canSupplement(root: string, destination: string): boolean {
  return (
    ensureSnapshotDirectory(root, path.dirname(destination)) &&
    !lstatSync(destination, { throwIfNoEntry: false })
  );
}

/** スナップショットへ実ツリーの実行時依存をリンクする。 */
function linkSnapshotDependency(root: string, source: string, destination: string): void {
  if (existsSync(source) && canSupplement(root, destination)) {
    symlinkSync(source, destination, process.platform === "win32" ? "junction" : "dir");
  }
}

/** コミット元の Git コンテキストをスナップショット側に引き継がない。 */
function snapshotGitEnv(): NodeJS.ProcessEnv {
  const listed = spawnSync("git", ["rev-parse", "--local-env-vars"], { encoding: "utf8" });
  if (listed.status !== 0) throw new Error("Git のローカル環境変数を取得できませんでした。");
  const env = { ...process.env };
  for (const key of listed.stdout.trim().split(/\s+/)) delete env[key];
  return env;
}

/** split index も含め、コミット予定のエントリを独立した index に展開する。 */
function materializeSnapshotIndex(indexFile: string): NodeJS.ProcessEnv {
  const entries = spawnSync("git", ["-C", root, "ls-files", "--stage", "-z"], {
    maxBuffer: 16 * 1024 * 1024,
  });
  if (entries.status !== 0) throw new Error("Git index のエントリを取得できませんでした。");

  const env = { ...process.env, GIT_INDEX_FILE: indexFile };
  const populated = spawnSync(
    "git",
    [
      "-C",
      root,
      "-c",
      "core.splitIndex=false",
      "-c",
      "core.fsmonitor=false",
      "update-index",
      "-z",
      "--index-info",
    ],
    { env, input: entries.stdout },
  );
  if (populated.status !== 0) throw new Error("検査用 Git index を作成できませんでした。");
  return env;
}

/** HEAD に追跡されているパスか（HEAD が無い初回コミットでは false）。ステージ削除されたファイルと未追跡の新規ファイルを区別する。 */
function isTrackedInHead(relPath: string): boolean {
  const result = spawnSync("git", ["-C", root, "cat-file", "-e", `HEAD:${relPath}`], {
    encoding: "utf8",
  });
  return result.status === 0;
}

/**
 * コミット予定の内容（index の状態）を一時ディレクトリへ書き出す。
 * 作業ツリーと Git index には一切触れず、削除済みファイルは含まれない。
 * 文書検査が `git ls-files` を使うため、同じ index の複製も併せて配置する。
 * `forDocs` のスナップショットは docs 検査専用に、OKF 設定や backend の Python 文脈など
 * 作業ツリーからの補完が文書判定の入力（対象文書・設定・ドメイン型の走査結果）を変えないよう、
 * 文書検査のデータとスクリプトは index に限定する。
 */
export function createStagedSnapshot(
  stagedFiles: readonly string[],
  options?: { forDocs?: boolean },
): string | undefined {
  let dir: string | undefined;
  try {
    dir = mkdtempSync(path.join(os.tmpdir(), "precommit-snapshot-"));
    const gitDir = path.join(dir, ".git");
    if (options?.forDocs) {
      const format = spawnSync("git", ["-C", root, "rev-parse", "--show-object-format"], {
        encoding: "utf8",
      });
      if (format.status !== 0) throw new Error("Git オブジェクトの形式を取得できませんでした。");
      const initialized = spawnSync(
        "git",
        ["init", "--quiet", `--object-format=${format.stdout.trim()}`, dir],
        { env: snapshotGitEnv() },
      );
      if (initialized.status !== 0)
        throw new Error("検査用 Git リポジトリを作成できませんでした。");
    } else {
      mkdirSync(gitDir);
    }
    const indexFile = path.join(gitDir, "index");
    const env = materializeSnapshotIndex(indexFile);
    const prefix = process.platform === "win32" ? dir.replaceAll(path.sep, "/") : dir;
    const exported = spawnSync(
      "git",
      [
        "--no-optional-locks",
        "-C",
        root,
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.fsmonitor=false",
        "checkout-index",
        "-a",
        "-f",
        `--prefix=${prefix}/`,
      ],
      { env, encoding: "utf8", maxBuffer: 16 * 1024 * 1024 },
    );
    if (exported.status !== 0) {
      throw new Error(
        `Git index を検査用ディレクトリに展開できませんでした: ${exported.stderr?.split(/\r?\n/, 1)[0] ?? ""}`,
      );
    }
    if (options?.forDocs) {
      // 文書検査の入力とスクリプトは index の内容を使う。
      const packageSource = path.join(root, "package.json");
      const packageDestination = path.join(dir, "package.json");
      if (
        existsSync(packageSource) &&
        !isTrackedInHead("package.json") &&
        canSupplement(dir, packageDestination)
      ) {
        writeFileSync(packageDestination, readFileSync(packageSource));
      }
    } else {
      // index に無い検査ツール・設定は作業ツリーから補う（index の内容がある場合はそちらを優先する）。
      // OKF 設定は docs 検査の入力のため補わない（docs 専用スナップショットでも index だけに限定する）。
      if (existsSync(path.join(root, "scripts"))) {
        copyTreeSkipExisting(dir, path.join(root, "scripts"), path.join(dir, "scripts"));
      }
      for (const bundle of [
        "docs-maintenance",
        "domain-glossary-sync",
        "frontend-development",
        "test-design",
        "ddd-onion-bestpractices",
      ]) {
        const bundleScripts = path.join(root, ".agents", "skills", bundle, "scripts");
        if (existsSync(bundleScripts)) {
          copyTreeSkipExisting(
            dir,
            bundleScripts,
            path.join(dir, ".agents", "skills", bundle, "scripts"),
          );
        }
      }
      if (existsSync(path.join(root, "frontend", "config"))) {
        copyTreeSkipExisting(
          dir,
          path.join(root, "frontend", "config"),
          path.join(dir, "frontend", "config"),
        );
      }
      copyBackendPythonContext(root, dir, stagedFiles);
      for (const rel of [
        "package.json",
        "ruff.toml",
        "backend/pyproject.toml",
        "frontend/biome.json",
        "scripts/biome.json",
        "scripts/config/assertions.config.json",
      ]) {
        const source = path.join(root, rel);
        const destination = path.join(dir, rel);
        if (!existsSync(source) || !canSupplement(dir, destination)) {
          continue;
        }
        writeFileSync(destination, readFileSync(source));
      }
    }
    linkSnapshotDependency(
      dir,
      path.join(root, "node_modules", "yaml"),
      path.join(dir, "node_modules", "yaml"),
    );
    linkSnapshotDependency(
      dir,
      path.join(root, "backend", ".venv"),
      path.join(dir, "backend", ".venv"),
    );
    if (!options?.forDocs) rmSync(gitDir, { recursive: true, force: true });
    return dir;
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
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
        if (canSupplement(snapshotDir, destination)) {
          writeFileSync(destination, readFileSync(full));
        }
      }
    }
  }
}

/** 既存の宛先ファイルを上書きせずにツリーを複製する（ステージ済み側を優先する）。 */
function copyTreeSkipExisting(root: string, sourceDir: string, destinationDir: string): void {
  if (!ensureSnapshotDirectory(root, destinationDir)) return;
  for (const entry of readdirSync(sourceDir, { withFileTypes: true })) {
    const source = path.join(sourceDir, entry.name);
    const destination = path.join(destinationDir, entry.name);
    if (entry.isDirectory()) {
      copyTreeSkipExisting(root, source, destination);
    } else if (entry.isFile() && !lstatSync(destination, { throwIfNoEntry: false })) {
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
      .filter(
        (file) => isScriptsBiomeFile(file) && file.replaceAll("\\", "/").startsWith("scripts/"),
      )
      .map((file) => path.posix.relative("scripts", file.replaceAll("\\", "/")));
    const bundleFiles = stagedFiles
      .filter(
        (file) =>
          isScriptsBiomeFile(file) &&
          file.replaceAll("\\", "/").startsWith(".agents/skills/") &&
          file.replaceAll("\\", "/").includes("/scripts/"),
      )
      .map((file) => file.replaceAll("\\", "/"));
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
    if (bundleFiles.length > 0) {
      targets.push({
        args: [
          "check",
          "--no-errors-on-unmatched",
          "--config-path",
          path.join(toolRoot, "scripts", "biome.json"),
          ...bundleFiles,
        ],
        cwd: toolRoot,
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
    if (files.length === 0) {
      printStepResult("pre-commit", step, 0, "問題なし");
      return 0;
    }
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
    if (files.length === 0) {
      printStepResult("pre-commit", step, 0, "問題なし");
      return 0;
    }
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
      path.join(toolRoot, "scripts", "config", "assertions.config.json"),
    )
      ? ["--config", "scripts/config/assertions.config.json"]
      : [];
    const result = runCaptured(
      python,
      [
        "-B",
        "-X",
        "utf8",
        path.join(toolRoot, "scripts", "backend", "check_test_assertions.py"),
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
    // コミット予定の状態（スナップショット）で検査し、作業ツリーの未ステージ編集に左右されない。
    const result = runPnpmScript(toolRoot, "check:docs", snapshotGitEnv());
    printStepResult(
      "pre-commit",
      step,
      result.status,
      result.status === 0 ? "問題なし" : summarizeStepOutput(result.output, toolRoot),
    );
    return result.status ?? 1;
  }

  return 0;
}

function executePreCommit(): boolean {
  const staged = getStagedEntries();
  if (!staged) {
    console.error("ステージ済みファイル一覧を取得できませんでした。");
    return false;
  }
  const steps = planPreCommitSteps(staged.planningFiles);
  const needsToolSnapshot = steps.some((step) => step.id !== "local-paths" && step.id !== "docs");
  const snapshotDir = needsToolSnapshot ? createStagedSnapshot(staged.contentFiles) : undefined;
  if (needsToolSnapshot && !snapshotDir) {
    console.error("ステージ済みファイルの検査用スナップショットを作成できませんでした。");
    return false;
  }
  // Ruff 用の補完が文書の判定に混入しないよう、docs は専用スナップショットで検査する。
  const needsDocsSnapshot = steps.some((step) => step.id === "docs");
  const docsSnapshotDir = needsDocsSnapshot
    ? createStagedSnapshot(staged.contentFiles, { forDocs: true })
    : undefined;
  if (needsDocsSnapshot && !docsSnapshotDir) {
    if (snapshotDir) rmSync(snapshotDir, { recursive: true, force: true });
    console.error("ステージ済みファイルの検査用スナップショットを作成できませんでした。");
    return false;
  }
  let failed = false;
  try {
    for (const step of steps) {
      const toolRoot = (step.id === "docs" ? docsSnapshotDir : snapshotDir) ?? root;
      if (executePreCommitStep(step, staged.contentFiles, toolRoot) !== 0) {
        failed = true;
      }
    }
  } finally {
    if (snapshotDir) rmSync(snapshotDir, { recursive: true, force: true });
    if (docsSnapshotDir) {
      rmSync(docsSnapshotDir, { recursive: true, force: true });
    }
  }
  return !failed;
}

function executePrePush(stdinText: string): boolean {
  const changedFiles = getPrePushChangedFiles(stdinText);
  const steps = selectPrePushSteps(changedFiles);
  const canReuse = canReusePrePushCache(root, stdinText, changedFiles);
  for (const step of steps) {
    const script = step.script ?? step.id;
    const result = runCachedPnpmScript(root, script, { canReuse });
    if (result.reused) {
      console.error(`[pre-push] ${step.label}: 再利用（同一内容・同一条件で成功済み）`);
      continue;
    }
    printStepResult(
      "pre-push",
      step,
      result.status,
      result.status === 0 ? "実行・問題なし" : summarizeResult(result.output),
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

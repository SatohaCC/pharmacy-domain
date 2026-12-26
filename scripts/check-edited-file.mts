import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  type CommandResult,
  isFrontendBiomeFile,
  isScriptsBiomeFile,
  type LayerStep,
  planEditedFileChecks,
  resolvePythonExe,
  resolveRuffExe,
  runBiome,
  runCaptured,
  scriptRepoRoot,
  summarizeStepOutput,
} from "./check-layers.mts";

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

function resolveRoot(payload: unknown): string {
  let candidate: string | undefined;
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    if (Array.isArray(record.workspacePaths) && typeof record.workspacePaths[0] === "string") {
      candidate = record.workspacePaths[0];
    } else if (typeof record.cwd === "string") {
      candidate = record.cwd;
    }
  }
  if (candidate) {
    const topLevel = spawnSync("git", ["-C", candidate, "rev-parse", "--show-toplevel"], {
      encoding: "utf8",
    });
    const resolved = topLevel.status === 0 ? topLevel.stdout.trim() : "";
    return resolved || scriptRepoRoot();
  }
  return scriptRepoRoot();
}

function readText(filePath: string): string | undefined {
  try {
    return readFileSync(filePath, "utf8");
  } catch {
    return undefined;
  }
}

function describeResult(step: LayerStep, result: CommandResult | undefined, root: string): string {
  if (!result) {
    return `- ${step.id}: ツール未検出（スキップ）`;
  }
  if (result.status === 0) {
    return `- ${step.id}: 問題なし`;
  }
  const summary = summarizeStepOutput(result.output, root);
  return `- ${step.id}: 違反あり${summary ? `（${summary}）` : ""}`;
}

function describeFormatStep(
  step: LayerStep,
  result: CommandResult | undefined,
  root: string,
  absPath: string,
  before: string | undefined,
): string {
  if (!result) {
    return `- ${step.id}: ツール未検出（スキップ）`;
  }
  if (result.status !== 0) {
    const summary = summarizeStepOutput(result.output, root);
    return `- ${step.id}: 失敗${summary ? `（${summary}）` : ""}`;
  }
  const after = readText(absPath);
  return `- ${step.id}: ${before !== undefined && after !== before ? "整形しました" : "変更なし"}`;
}

function runMain(): void {
  let payload: unknown;
  try {
    payload = JSON.parse(readFileSync(0, "utf8")) as unknown;
  } catch {
    payload = undefined;
  }

  const root = resolveRoot(payload);
  const targetRaw = extractEditedFilePath(payload);
  if (!targetRaw) {
    console.log("編集直後チェック: 対象外（編集ファイルが特定できませんでした）");
    return;
  }

  const absPath = path.resolve(root, targetRaw);
  const relPath = path.relative(root, absPath);
  if (!relPath || relPath.startsWith("..") || path.isAbsolute(relPath)) {
    console.log("編集直後チェック: 対象外（リポジトリ外のファイルです）");
    return;
  }

  const relNorm = relPath.replaceAll("\\", "/");
  const plan = planEditedFileChecks(relNorm);
  if (plan.length === 0) {
    console.log(`編集直後チェック: 対象外（${relNorm}）`);
    return;
  }

  const frontendDir = path.join(root, "frontend");
  const scriptsDir = path.join(root, "scripts");
  const backendDir = path.join(root, "backend");
  const fromBackend = path.posix.relative("backend", relNorm);
  const lines = [`編集直後チェック: ${relNorm}`];

  for (const step of plan) {
    if (step.id === "biome-format") {
      const before = readText(absPath);
      const result = isFrontendBiomeFile(relNorm)
        ? runBiome(root, ["format", "--write", relNorm.slice("frontend/".length)], frontendDir)
        : isScriptsBiomeFile(relNorm)
          ? runBiome(
              root,
              [
                "format",
                "--write",
                "--config-path",
                path.join(scriptsDir, "biome.json"),
                relNorm.slice("scripts/".length),
              ],
              scriptsDir,
            )
          : undefined;
      lines.push(describeFormatStep(step, result, root, absPath, before));
    } else if (step.id === "biome-lint") {
      const result = isFrontendBiomeFile(relNorm)
        ? runBiome(root, ["lint", relNorm.slice("frontend/".length)], frontendDir)
        : isScriptsBiomeFile(relNorm)
          ? runBiome(
              root,
              [
                "lint",
                "--config-path",
                path.join(scriptsDir, "biome.json"),
                relNorm.slice("scripts/".length),
              ],
              scriptsDir,
            )
          : undefined;
      lines.push(describeResult(step, result, root));
    } else if (step.id === "ruff-format") {
      const before = readText(absPath);
      const ruff = resolveRuffExe(root);
      const result = ruff ? runCaptured(ruff, ["format", fromBackend], backendDir) : undefined;
      lines.push(describeFormatStep(step, result, root, absPath, before));
    } else if (step.id === "ruff-check") {
      const ruff = resolveRuffExe(root);
      const result = ruff ? runCaptured(ruff, ["check", fromBackend], backendDir) : undefined;
      lines.push(describeResult(step, result, root));
    } else if (step.id === "weak-assertions") {
      const python = resolvePythonExe(root);
      const configArgs = existsSync(path.join(root, ".agents", "config", "assertions.config.json"))
        ? ["--config", ".agents/config/assertions.config.json"]
        : [];
      const result = python
        ? runCaptured(
            python,
            [
              "-B",
              "-X",
              "utf8",
              path.join(root, "scripts", "check-test-assertions.py"),
              ...configArgs,
              "--files",
              relNorm,
            ],
            root,
          )
        : undefined;
      lines.push(describeResult(step, result, root));
    }
  }

  console.log(lines.join("\n"));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    runMain();
  } catch (error) {
    console.log(
      `編集直後チェック: 対象外（実行エラー: ${error instanceof Error ? error.message : String(error)}）`,
    );
  }
  process.exit(0);
}

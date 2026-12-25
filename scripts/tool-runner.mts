import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

function firstExisting(candidates: readonly string[]): string | undefined {
  return candidates.find((candidate) => existsSync(candidate));
}

/** 起動用に、実行環境に対応する Python のパスを返す。 */
export function backendPythonPath(root: string): string {
  return process.platform === "win32"
    ? path.join(root, "backend", ".venv", "Scripts", "python.exe")
    : path.join(root, "backend", ".venv", "bin", "python");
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

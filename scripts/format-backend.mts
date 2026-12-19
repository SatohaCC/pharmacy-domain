import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

export interface FormatCommandResult {
  status: number | null;
  output: string;
}

export type RuffCommandRunner = (args: readonly string[]) => FormatCommandResult;

const root = path.resolve(import.meta.dirname, "..");
const backendDir = path.join(root, "backend");
const ruff = [
  path.join(backendDir, ".venv", "Scripts", "ruff.exe"),
  path.join(backendDir, ".venv", "bin", "ruff"),
].find(existsSync);

function runRuff(args: readonly string[]): FormatCommandResult {
  if (!ruff) {
    return {
      status: null,
      output: "backend/.venv の Ruff が見つかりません。pnpm install を実行してください。\n",
    };
  }
  const result = spawnSync(ruff, [...args], {
    cwd: backendDir,
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
  });
  return {
    status: result.status,
    output: (result.stdout ?? "") + (result.stderr ?? "") + (result.error ? "\n" + result.error.message : ""),
  };
}

/** Ruff lint and formatting both run, while either command's failure remains a failure. */
export function runBackendFormatting(
  run: RuffCommandRunner = runRuff,
): { exitCode: number; output: string } {
  const lint = run(["check", "--fix", "--output-format", "concise", "."]);
  const formatting = run(["format", "."]);

  return {
    exitCode: lint.status === 0 && formatting.status === 0 ? 0 : 1,
    output: lint.output + formatting.output,
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const result = runBackendFormatting();
  process.stdout.write(result.output);
  process.exitCode = result.exitCode;
}

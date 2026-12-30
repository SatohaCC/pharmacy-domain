import path from "node:path";
import { fileURLToPath } from "node:url";
import { type CommandResult, resolveRuffExe, runCaptured } from "../shared/tool-runner.mts";

export type FormatCommandResult = CommandResult;

export type RuffCommandRunner = (args: readonly string[]) => FormatCommandResult;

const root = path.resolve(import.meta.dirname, "../..");
const backendDir = path.join(root, "backend");

function runRuff(args: readonly string[]): FormatCommandResult {
  const ruff = resolveRuffExe(root);
  if (!ruff) {
    return {
      status: null,
      output: "backend/.venv の Ruff が見つかりません。pnpm install を実行してください。\n",
    };
  }
  return runCaptured(ruff, args, backendDir);
}

/** Ruff の lint 自動修正と整形を順に実行し、いずれかが失敗した場合は失敗扱いにする。 */
export function runBackendFormatting(run: RuffCommandRunner = runRuff): {
  exitCode: number;
  output: string;
} {
  const lint = run([
    "check",
    "--fix",
    "--output-format",
    "concise",
    ".",
    "../scripts",
    "../.agents/skills",
  ]);
  const formatting = run(["format", ".", "../scripts", "../.agents/skills"]);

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

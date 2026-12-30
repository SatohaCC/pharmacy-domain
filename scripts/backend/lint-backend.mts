import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { resolvePythonExe, resolveRuffExe } from "../shared/tool-runner.mts";

/** バックエンド lint の 1 ステップ定義。 */
export interface BackendLintStep {
  id: string;
  label: string;
  command: string;
  args: readonly string[];
  cwd: string;
}

export type BackendLintStepRunner = (step: BackendLintStep) => number;

/** バックエンド lint の全 6 ステップを実行順に構築する。 */
export function buildBackendLintSteps(
  root: string,
  tools: { node: string; python: string; ruff: string },
): BackendLintStep[] {
  const backendDir = path.join(root, "backend");
  return [
    {
      id: "store-domain-layout",
      label: "店舗ドメイン配置検査",
      command: tools.node,
      args: [".agents/skills/domain-glossary-sync/scripts/check-store-domain-layout.mts"],
      cwd: root,
    },
    {
      id: "weak-assertions",
      label: "弱いアサーション検査",
      command: tools.python,
      args: [
        "-B",
        "-X",
        "utf8",
        "../.agents/skills/test-design/scripts/check-test-assertions.py",
        "--config",
        ".agents/project/config/assertions.config.json",
      ],
      cwd: backendDir,
    },
    {
      id: "backend-dead-code",
      label: "バックエンド未使用コード検査",
      command: tools.python,
      args: [
        "-B",
        "-X",
        "utf8",
        "../scripts/backend/check-backend-dead-code.py",
        "--config",
        ".agents/project/config/dead-code.config.json",
      ],
      cwd: backendDir,
    },
    {
      id: "ruff-check",
      label: "Ruff lint",
      command: tools.ruff,
      args: ["check", ".", "../scripts", "../.agents/skills"],
      cwd: backendDir,
    },
    {
      id: "import-linter",
      label: "import-linter",
      command: tools.python,
      args: [
        "-B",
        "-X",
        "utf8",
        "-c",
        "from importlinter.cli import lint_imports_command; lint_imports_command()",
        "--cache-dir",
        "../.cache/import-linter",
      ],
      cwd: backendDir,
    },
    {
      id: "application-import-contracts",
      label: "Application import 契約検査",
      command: tools.python,
      args: [
        "-B",
        "-X",
        "utf8",
        "../.agents/skills/ddd-onion-bestpractices/scripts/check-application-import-contracts.py",
      ],
      cwd: backendDir,
    },
  ];
}

function defaultStepRunner(step: BackendLintStep): number {
  const result = spawnSync(step.command, [...step.args], {
    cwd: step.cwd,
    stdio: "inherit",
  });
  if (result.error) {
    process.stderr.write(`${step.label} の実行に失敗しました: ${result.error.message}\n`);
    return 1;
  }
  return result.status ?? 1;
}

/** バックエンド lint の全ステップを順に実行し、最初の失敗で非 0 終了コードを返す。 */
export function runBackendLint(
  root: string = path.resolve(import.meta.dirname, "../.."),
  options: {
    resolvePython?: (repoRoot: string) => string | undefined;
    resolveRuff?: (repoRoot: string) => string | undefined;
    runStep?: BackendLintStepRunner;
    writeError?: (message: string) => void;
  } = {},
): number {
  const writeError = options.writeError ?? ((message: string) => process.stderr.write(message));
  const python = (options.resolvePython ?? resolvePythonExe)(root);
  if (!python) {
    writeError("backend/.venv の Python が見つかりません。pnpm install を実行してください。\n");
    return 1;
  }
  const ruff = (options.resolveRuff ?? resolveRuffExe)(root);
  if (!ruff) {
    writeError("backend/.venv の Ruff が見つかりません。pnpm install を実行してください。\n");
    return 1;
  }
  const steps = buildBackendLintSteps(root, { node: process.execPath, python, ruff });
  const runStep = options.runStep ?? defaultStepRunner;
  for (const step of steps) {
    const status = runStep(step);
    if (status !== 0) {
      return status;
    }
  }
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = runBackendLint();
}

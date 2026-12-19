import { existsSync, realpathSync, statSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

type FormatterScope = "frontend" | "backend";

interface CommandResult {
  status: number | null;
  output: string;
}

function runCommand(command: string, args: readonly string[], cwd: string): CommandResult {
  const result = spawnSync(command, [...args], {
    cwd,
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
  });
  return {
    status: result.status,
    output: (result.stdout ?? "") + (result.stderr ?? "") + (result.error ? "\n" + result.error.message : ""),
  };
}

function runBiome(root: string, args: readonly string[], cwd: string): CommandResult | undefined {
  const launcher = path.join(root, "frontend", "node_modules", "@biomejs", "biome", "bin", "biome");
  return existsSync(launcher) ? runCommand(process.execPath, [launcher, ...args], cwd) : undefined;
}

function findRuff(root: string): string | undefined {
  const candidates = [
    path.join(root, "backend", ".venv", "Scripts", "ruff.exe"),
    path.join(root, "backend", ".venv", "bin", "ruff"),
  ];
  return candidates.find(existsSync);
}

function formatFiles(scope: FormatterScope, repoRelativePaths: readonly string[]): number {
  const root = path.resolve(import.meta.dirname, "..");
  const packageDir = path.join(root, scope);
  const packageRelativePaths = repoRelativePaths.map((rawPath) => {
    const absolutePath = realpathSync(path.resolve(root, rawPath));
    const repoRelativePath = path.relative(root, absolutePath);
    const packagePrefix = scope + path.sep;

    if (!repoRelativePath.startsWith(packagePrefix) || !statSync(absolutePath).isFile()) {
      throw new Error(
        "ファイルはリポジトリルート相対の " +
          scope +
          "/... または " +
          scope +
          " 配下の絶対パスで指定してください: " +
          rawPath,
      );
    }

    return path.relative(packageDir, absolutePath);
  });

  const result =
    scope === "frontend"
      ? runBiome(root, ["format", "--write", ...packageRelativePaths], packageDir)
      : (() => {
          const ruff = findRuff(root);
          return ruff ? runCommand(ruff, ["format", ...packageRelativePaths], packageDir) : undefined;
        })();

  if (!result) {
    process.stderr.write(scope + " formatter を見つけられませんでした。依存関係を確認してください。\n");
    return 1;
  }

  process.stdout.write(result.output);
  return result.status === 0 ? 0 : 1;
}

function main(args: readonly string[]): number {
  const [scopeArg] = args;
  const paths = args[1] === "--" ? args.slice(2) : args.slice(1);
  if (scopeArg !== "frontend" && scopeArg !== "backend") {
    process.stderr.write(
      "使い方: pnpm format:file:frontend -- frontend/<file> または pnpm format:file:backend -- backend/<file>\n",
    );
    return 2;
  }
  if (paths.length === 0) {
    process.stderr.write("リポジトリルート相対の " + scopeArg + "/... ファイルを1つ以上指定してください。\n");
    return 2;
  }

  try {
    return formatFiles(scopeArg, paths);
  } catch (error) {
    process.stderr.write((error instanceof Error ? error.message : String(error)) + "\n");
    return 2;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}

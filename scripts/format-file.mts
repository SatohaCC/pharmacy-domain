import { realpathSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { resolveRuffExe, runBiome, runCaptured } from "./tool-runner.mts";

type FormatterScope = "frontend" | "backend";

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
          const ruff = resolveRuffExe(root);
          return ruff
            ? runCaptured(ruff, ["format", ...packageRelativePaths], packageDir)
            : undefined;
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

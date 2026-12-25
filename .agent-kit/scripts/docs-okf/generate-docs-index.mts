import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  findStaleIndexes,
  generateDocsIndex,
  resolveConfigArg,
  resolveRootArg,
} from "./docs-okf.mts";

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const fallbackRoot = path.resolve(import.meta.dirname, "../../..");
  let root: string;
  let configPath: string;
  try {
    root = resolveRootArg(args, fallbackRoot);
    configPath = resolveConfigArg(args);
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }
  if (args.includes("--check")) {
    const problems = findStaleIndexes(root, undefined, configPath);
    if (problems.length > 0) {
      for (const problem of problems) {
        console.error(problem);
      }
      process.exitCode = 1;
    } else {
      console.log("索引は最新です。");
    }
  } else {
    try {
      const written = generateDocsIndex({ root, configPath });
      for (const rel of written) {
        console.log(`${rel} を生成しました。`);
      }
    } catch (error) {
      console.error(error instanceof Error ? error.message : String(error));
      process.exitCode = 1;
    }
  }
}

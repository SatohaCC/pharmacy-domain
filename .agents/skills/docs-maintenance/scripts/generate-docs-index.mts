import path from "node:path";
import { fileURLToPath } from "node:url";
import { findStaleIndexes, generateDocsIndex, resolveRootArg } from "./docs-okf.mts";

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const fallbackRoot = path.resolve(import.meta.dirname, "../../../..");
  const root = resolveRootArg(process.argv.slice(2), fallbackRoot);
  if (process.argv.includes("--check")) {
    const problems = findStaleIndexes(root);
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
      const written = generateDocsIndex({ root });
      for (const rel of written) {
        console.log(`${rel} を生成しました。`);
      }
    } catch (error) {
      console.error(error instanceof Error ? error.message : String(error));
      process.exitCode = 1;
    }
  }
}

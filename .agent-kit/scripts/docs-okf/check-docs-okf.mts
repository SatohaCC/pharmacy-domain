import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkDocsOkf, resolveConfigArg, resolveRootArg } from "./docs-okf.mts";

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
  const problems = checkDocsOkf({ root, configPath });
  if (problems.length > 0) {
    for (const problem of problems) {
      console.error(problem);
    }
    console.error(`${problems.length} 件の問題を検出しました。`);
    process.exitCode = 1;
  } else {
    console.log("OKF 文書検査に問題はありませんでした。");
  }
}

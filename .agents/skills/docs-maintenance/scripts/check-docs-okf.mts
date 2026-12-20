import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkDocsOkf, resolveRootArg } from "./docs-okf.mts";

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const fallbackRoot = path.resolve(import.meta.dirname, "../../../..");
  const root = resolveRootArg(process.argv.slice(2), fallbackRoot);
  const problems = checkDocsOkf({ root });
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

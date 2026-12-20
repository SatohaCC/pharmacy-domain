import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { listTargetSpecFiles, parseSpecTestRefs } from "./check-usecase-e2e-coverage.mts";
import { findUseCaseDocs, parseFrontmatter, resolveRootArg } from "./docs-okf.mts";

const catalog = "docs/usecase-catalog.md";

function link(label: string, target: string): string {
  const safeLabel = label.replace(/[\\\[\]`*_<>]/g, "\\$&");
  return `[${safeLabel}](${target.split("/").map(encodeURIComponent).join("/")})`;
}

export function renderUsecaseCatalog(root: string): string {
  const docs = new Set(findUseCaseDocs(root).filter((file) => {
    const metadata = parseFrontmatter(readFileSync(path.join(root, file), "utf8"));
    return metadata.ok && metadata.data["type"] === "UseCase";
  }));
  const entries = new Map<string, string[]>();
  for (const file of listTargetSpecFiles(root)) {
    const { tests } = parseSpecTestRefs(readFileSync(path.join(root, file), "utf8"));
    for (const test of tests) {
      for (const ref of new Set(test.refs)) {
        if (!docs.has(ref)) {
          // 02〜08 の移行途中文書は TARGET_DOCS 編入前でも、type: UseCase なら注記を受け付ける。
          // 編入前は E2E 注記を付けられず移行完了条件を満たせない、という詰まりを避ける（#630）。
          const absolute = path.join(root, ref);
          const metadata = existsSync(absolute)
            ? parseFrontmatter(readFileSync(absolute, "utf8"))
            : null;
          if (!metadata?.ok || metadata.data["type"] !== "UseCase") {
            throw new Error(`${file}:${test.line}: 対応ユースケースの参照先が UseCase 文書ではありません: ${ref}`);
          }
        }
        if (!test.valid) continue;
        const lines = entries.get(ref) ?? [];
        lines.push(`- ${link(test.title || "タイトルを静的に取得できないテスト", `../${file}`)}（${test.line} 行）`);
        entries.set(ref, lines);
      }
    }
  }

  const output = [
    "# E2E で確認するユースケース一覧",
    "",
    "<!-- scripts/generate-usecase-catalog.mts の生成物です。手で編集しないでください。 -->",
    "",
    "入力源は [Playwright の E2E テスト](../frontend/e2e/) の対応ユースケース注記です。業務上の意図や禁止事項は各仕様を、一覧の生成方針は [Issue #584](https://github.com/SatohaCC/pharmacy-domain/issues/584) を参照してください。",
    "",
  ];
  for (const ref of [...entries.keys()].sort()) {
    const rel = path.posix.relative("docs", ref);
    output.push(`## ${link(path.posix.basename(ref, ".md"), rel)}`, "", ...entries.get(ref)!, "");
  }
  const uncovered = [...docs].filter((ref) => !entries.has(ref));
  if (uncovered.length) {
    output.push("## E2E 未対応のユースケース", "");
    for (const ref of uncovered) {
      output.push(`- ${link(path.posix.basename(ref, ".md"), path.posix.relative("docs", ref))}`);
    }
    output.push("");
  }
  return output.join("\n");
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  const root = resolveRootArg(args, path.resolve(import.meta.dirname, ".."));
  const target = path.join(root, catalog);
  const output = (() => {
    try {
      return renderUsecaseCatalog(root);
    } catch (error) {
      console.error(error instanceof Error ? error.message : String(error));
      process.exit(1);
    }
  })();
  if (args.includes("--check")) {
    if (!existsSync(target) || readFileSync(target, "utf8").replaceAll("\r\n", "\n") !== output) {
      console.error(`${catalog} が入力源と一致しません。pnpm gen:usecase-catalog を実行してください。`);
      process.exitCode = 1;
    }
  } else {
    writeFileSync(target, output, "utf8");
  }
}

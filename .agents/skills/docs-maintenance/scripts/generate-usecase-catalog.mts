import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { listTargetSpecFiles, parseSpecTestRefs } from "./check-usecase-e2e-coverage.mts";
import {
  findUseCaseDocs,
  loadOkfConfig,
  type OkfConfig,
  parseFrontmatter,
  parseOkfCliArgs,
} from "./docs-okf.mts";

function link(label: string, target: string): string {
  const safeLabel = label.replace(/[\\[\]`*_<>]/g, "\\$&");
  return `[${safeLabel}](${target.split("/").map(encodeURIComponent).join("/")})`;
}

export function renderUsecaseCatalog(root: string, config?: OkfConfig): string {
  const cfg = config ?? loadOkfConfig(root);
  const catalog = cfg.usecaseCatalogPath;
  const catalogDir = path.posix.dirname(catalog);

  const docs = new Set(
    findUseCaseDocs(root, cfg).filter((file) => {
      const metadata = parseFrontmatter(readFileSync(path.join(root, file), "utf8"));
      return metadata.ok && metadata.data.type === "UseCase";
    }),
  );
  const entries = new Map<string, string[]>();
  for (const file of listTargetSpecFiles(root, cfg)) {
    const { tests } = parseSpecTestRefs(readFileSync(path.join(root, file), "utf8"), cfg.bundleDir);
    for (const test of tests) {
      for (const ref of new Set(test.refs)) {
        if (!docs.has(ref)) {
          throw new Error(
            `${file}:${test.line}: 対応ユースケースの参照先が UseCase 文書ではありません: ${ref}`,
          );
        }
        if (!test.valid) continue;
        const lines = entries.get(ref) ?? [];
        const relSpec = path.posix.relative(catalogDir, file);
        lines.push(
          `- ${link(test.title || "タイトルを静的に取得できないテスト", relSpec)}（${test.line} 行）`,
        );
        entries.set(ref, lines);
      }
    }
  }

  const output = [
    "# E2E で確認するユースケース一覧",
    "",
    "<!-- .agents/skills/docs-maintenance/scripts/generate-usecase-catalog.mts の生成物です。手で編集しないでください。 -->",
    "",
    cfg.usecaseCatalogIntro,
    "",
  ];
  for (const ref of [...entries.keys()].sort()) {
    const rel = path.posix.relative(catalogDir, ref);
    output.push(`## ${link(path.posix.basename(ref, ".md"), rel)}`, "", ...entries.get(ref)!, "");
  }
  const uncovered = [...docs].filter((ref) => !entries.has(ref));
  if (uncovered.length) {
    output.push("## E2E 未対応のユースケース", "");
    for (const ref of uncovered) {
      output.push(
        `- ${link(path.posix.basename(ref, ".md"), path.posix.relative(catalogDir, ref))}`,
      );
    }
    output.push("");
  }
  return output.join("\n");
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  const fallbackRoot = path.resolve(import.meta.dirname, "../../../../");
  let root: string;
  let cfg: OkfConfig;
  let flags: Set<string>;
  let output: string;
  try {
    let configPath: string;
    ({ root, configPath, flags } = parseOkfCliArgs(args, {
      fallbackRoot,
      allowedFlags: ["--check"],
    }));
    cfg = loadOkfConfig(root, configPath);
    output = renderUsecaseCatalog(root, cfg);
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }
  const catalog = cfg.usecaseCatalogPath;
  const target = path.join(root, catalog);
  if (flags.has("--check")) {
    if (!existsSync(target) || readFileSync(target, "utf8").replaceAll("\r\n", "\n") !== output) {
      console.error(
        `${catalog} が入力源と一致しません。pnpm gen:usecase-catalog を実行してください。`,
      );
      process.exitCode = 1;
    }
  } else {
    mkdirSync(path.dirname(target), { recursive: true });
    writeFileSync(target, output, "utf8");
  }
}

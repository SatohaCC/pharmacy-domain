import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { formatDefaultRootFrontmatter, loadOkfConfig, type OkfConfig } from "./okf-config.mts";
import {
  type ConceptMeta,
  normalizeContent,
  parseFrontmatter,
  readConceptMeta,
} from "./okf-frontmatter.mts";

function dirTitle(dirRel: string, config: OkfConfig): string {
  return config.dirTitles[dirRel] ?? path.posix.basename(dirRel);
}

/** 対象文書のあるディレクトリとその祖先（バンドルルートまで）を順序付けして返す。 */
function indexDirs(config: OkfConfig): string[] {
  const dirs = new Set<string>();
  for (const rel of config.targetDocs) {
    let dir = path.posix.dirname(rel);
    for (;;) {
      dirs.add(dir);
      if (dir === config.bundleDir || dir === "." || dir === "/") break;
      dir = path.posix.dirname(dir);
    }
  }
  return [...dirs].sort();
}

function transitiveDocCount(dirRel: string, config: OkfConfig): number {
  const prefix = `${dirRel}/`;
  return config.targetDocs.filter((rel) => rel.startsWith(prefix)).length;
}

function childIndexDirs(dirRel: string, allDirs: string[]): string[] {
  return allDirs.filter((dir) => path.posix.dirname(dir) === dirRel).sort();
}

/** リンクテキストを Markdown の構造を壊さない形にエスケープする。 */
function escapeLinkText(text: string): string {
  return text
    .replaceAll("\n", " ")
    .replaceAll("\\", "\\\\")
    .replaceAll("[", "\\[")
    .replaceAll("]", "\\]");
}

/** リンク先説明を Markdown の構造を壊さない形にエスケープする。 */
function escapeDescriptionText(text: string): string {
  return text.replaceAll("\n", " ").replaceAll("\\", "\\\\");
}

function renderEntriesSection(
  dirRel: string,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
  config: OkfConfig,
): string[] {
  const lines: string[] = [];
  const directDocs = config.targetDocs.filter((rel) => path.posix.dirname(rel) === dirRel).sort();
  if (directDocs.length > 0) {
    lines.push("## 文書", "");
    for (const rel of directDocs) {
      const meta = metas.get(rel);
      if (!meta) throw new Error(`${rel}: メタデータを取得できません`);
      lines.push(
        `* [${escapeLinkText(meta.title)}](${path.posix.basename(rel)}) - ${escapeDescriptionText(meta.description)}`,
      );
    }
    lines.push("");
  }
  const children = childIndexDirs(dirRel, allDirs);
  if (children.length > 0) {
    lines.push("## 子索引", "");
    for (const child of children) {
      lines.push(
        `* [${dirTitle(child, config)}](${path.posix.basename(child)}/index.md) - 文書 ${transitiveDocCount(child, config)} 件を含む索引`,
      );
    }
    lines.push("");
  }
  return lines;
}

const GENERATED_COMMENT = "<!-- generated: pnpm gen:docs-index。直接編集しないでください。 -->";

function renderSubdirectoryIndex(
  dirRel: string,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
  config: OkfConfig,
): string {
  const lines = [
    `# ${dirTitle(dirRel, config)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(dirRel, metas, allDirs, config),
  ];
  return `${lines.join("\n").trimEnd()}\n`;
}

function renderRootIndex(
  existing: string | null,
  metas: Map<string, ConceptMeta>,
  allDirs: string[],
  config: OkfConfig,
): string {
  const parsed = existing === null ? null : parseFrontmatter(existing);
  if (parsed && !parsed.ok) throw new Error(`${config.rootIndexPath}: ${parsed.error}`);
  const frontmatterRaw = parsed?.ok
    ? parsed.data.okf_version === undefined
      ? `okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)}\n${parsed.raw}`
      : parsed.raw
    : formatDefaultRootFrontmatter(config);
  const bodyLines = [
    `# ${dirTitle(config.bundleDir, config)}`,
    "",
    GENERATED_COMMENT,
    "",
    ...renderEntriesSection(config.bundleDir, metas, allDirs, config),
  ];
  const body = `${bodyLines.join("\n").trimEnd()}\n`;
  return `---\n${frontmatterRaw}\n---\n\n${body}`;
}

/**
 * 索引ファイル群の内容を決定論的にレンダリングする。
 * 対象文書のあるディレクトリとその祖先だけを対象とし、対象外ディレクトリの索引は生成しない。
 * 戻り値はリポジトリ相対パスをキーとするマップ（パス順）。
 */
export function renderDocsIndexes(root: string, config?: OkfConfig): Map<string, string> {
  const cfg = config ?? loadOkfConfig(root);
  const metas = new Map<string, ConceptMeta>();
  for (const rel of cfg.targetDocs) {
    metas.set(rel, readConceptMeta(root, rel));
  }
  const allDirs = indexDirs(cfg);
  const rendered = new Map<string, string>();
  for (const dirRel of allDirs) {
    if (dirRel === cfg.bundleDir) {
      const absolute = path.join(root, cfg.rootIndexPath);
      const existing = existsSync(absolute) ? readFileSync(absolute, "utf8") : null;
      rendered.set(
        cfg.rootIndexPath,
        normalizeContent(renderRootIndex(existing, metas, allDirs, cfg)),
      );
    } else {
      rendered.set(
        `${dirRel}/index.md`,
        normalizeContent(renderSubdirectoryIndex(dirRel, metas, allDirs, cfg)),
      );
    }
  }
  return new Map([...rendered.entries()].sort(([a], [b]) => a.localeCompare(b)));
}

/** 索引ファイル群を生成・書き込み、書き込んだリポジトリ相対パスの一覧を返す。 */
export function generateDocsIndex({
  root,
  config,
  configPath,
}: {
  root: string;
  config?: OkfConfig;
  configPath?: string;
}): string[] {
  const cfg = config ?? loadOkfConfig(root, configPath);
  const rendered = renderDocsIndexes(root, cfg);
  const written: string[] = [];
  for (const [rel, content] of rendered) {
    const absolute = path.join(root, rel);
    mkdirSync(path.dirname(absolute), { recursive: true });
    writeFileSync(absolute, content, "utf8");
    written.push(rel);
  }
  return written;
}

/** 生成索引と実ファイルの差分を検出する。ファイルは書き換えない。 */
export function findStaleIndexes(root: string, config?: OkfConfig, configPath?: string): string[] {
  let expected: Map<string, string>;
  try {
    const cfg = config ?? loadOkfConfig(root, configPath);
    expected = renderDocsIndexes(root, cfg);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return [`索引を生成できません: ${message}`];
  }
  const problems: string[] = [];
  for (const [rel, content] of expected) {
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) {
      problems.push(`${rel}: 索引が存在しません（pnpm gen:docs-index を実行してください）`);
      continue;
    }
    const actual = normalizeContent(readFileSync(absolute, "utf8"));
    if (actual !== content) {
      problems.push(`${rel}: 索引が古いです（pnpm gen:docs-index を実行してください）`);
    }
  }
  return problems;
}

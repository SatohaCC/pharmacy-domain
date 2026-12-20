#!/usr/bin/env node
/**
 * docs/reference の根拠資料マニフェストを生成・検査する。
 *
 * #601 の成果物。公的PDF自体は Git に入れず、発行元・文書名・版・取得日・
 * ハッシュ・入手先URLを記録した一覧だけをコミットする。一覧は手書きせず、
 * .agents/skills/docs-maintenance/scripts/reference-sources.json（入力メタデータ）とローカルPDFの走査から
 * 生成し、再生成比較で手編集・再生成漏れを検出する。
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, posix, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { stringify as stringifyYaml } from "yaml";
import { resolveRootArg } from "./docs-okf.mts";

export interface ReferenceSource {
  name: string;
  file: string;
  issuer: string;
  title: string;
  edition: string;
  acquired: string;
  sha256: string;
  url: string;
}

export interface ManifestEntry extends ReferenceSource {}

export const REQUIRED_FIELDS = [
  "name",
  "file",
  "issuer",
  "title",
  "edition",
  "acquired",
  "sha256",
  "url",
] as const;

const SHA256_PATTERN = /^[0-9a-f]{64}$/;
const NAME_PATTERN = /^[^\s()[\]"]+$/;
const ACQUIRED_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const MANIFEST_REL = "docs/reference/manifest.yaml";
const SOURCES_REL = ".agents/skills/docs-maintenance/scripts/reference-sources.json";
const REFERENCE_DIR = "docs/reference";
const REF_PATTERN = /\]\(reference:([^()\s"]+)(?:\s+"[^"\n]*")?\)/g;

function isReferencePdf(file: string): boolean {
  if (!file.toLowerCase().endsWith(".pdf")) return false;
  const segments = file.split("/");
  if (segments.length < 3 || segments[0] !== "docs" || segments[1] !== "reference") return false;
  return !segments.slice(2).some((segment) => segment === ".." || segment === "" || segment === ".");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function validateSources(sources: unknown): { sources: ReferenceSource[]; errors: string[] } {
  const errors: string[] = [];
  if (!Array.isArray(sources)) {
    return { sources: [], errors: ["入力メタデータは配列である必要があります"] };
  }
  const entries: ReferenceSource[] = [];
  const names = new Set<string>();
  sources.forEach((item, index) => {
    if (!isRecord(item)) {
      errors.push(`sources[${index}] はマッピングである必要があります`);
      return;
    }
    let invalid = false;
    for (const field of REQUIRED_FIELDS) {
      const value = item[field];
      if (typeof value !== "string" || value.trim() === "") {
        errors.push(`sources[${index}].${field} は必須で空でない文字列である必要があります`);
        invalid = true;
      }
    }
    if (typeof item["acquired"] === "string" && item["acquired"] !== "") {
      if (!ACQUIRED_PATTERN.test(item["acquired"])) {
        errors.push(`sources[${index}].acquired はYYYY-MM-DD形式である必要があります`);
        invalid = true;
      } else {
        const [year = 0, month = 1, day = 1] = item["acquired"].split("-").map(Number); // ACQUIRED_PATTERN 検証済み
        const date = new Date(Date.UTC(year, month - 1, day));
        if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
          errors.push(`sources[${index}].acquired は存在する日付である必要があります`);
          invalid = true;
        }
      }
    }
    if (typeof item["name"] === "string" && item["name"] !== "" && !NAME_PATTERN.test(item["name"])) {
      errors.push(`sources[${index}].name に空白や括弧、引用符は使えません`);
      invalid = true;
    }
    if (typeof item["sha256"] === "string" && item["sha256"] !== "" && !SHA256_PATTERN.test(item["sha256"])) {
      errors.push(`sources[${index}].sha256 は64桁の16進数（SHA-256）である必要があります`);
      invalid = true;
    }
    if (typeof item["url"] === "string" && item["url"] !== "" && !/^https?:\/\//.test(item["url"])) {
      errors.push(`sources[${index}].url はhttp(s)から始まる必要があります`);
      invalid = true;
    }
    if (typeof item["file"] === "string" && item["file"] !== "" && !isReferencePdf(item["file"])) {
      errors.push(`sources[${index}].file は${REFERENCE_DIR}/ 配下のPDFである必要があります`);
      invalid = true;
    }
    if (invalid) return;
    const entry = item as unknown as ReferenceSource;
    if (names.has(entry.name)) {
      errors.push(`登録名が重複しています: ${entry.name}`);
      return;
    }
    if (entries.some((existing) => existing.file === entry.file)) {
      errors.push(`同一ファイルが重複して登録されています: ${entry.file}`);
      return;
    }
    names.add(entry.name);
    entries.push(entry);
  });
  return { sources: entries, errors };
}

export function validateManifestEntries(entries: ManifestEntry[]): string[] {
  const errors: string[] = [];
  for (const entry of entries) {
    if (!SHA256_PATTERN.test(entry.sha256)) {
      errors.push(`${entry.name}: sha256 が64桁の16進数ではありません`);
    }
  }
  return errors;
}

export function renderManifest(entries: ManifestEntry[]): string {
  const sorted = [...entries].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  const body = stringifyYaml({
    sources: sorted.map((entry) => ({
      name: entry.name,
      file: entry.file,
      issuer: entry.issuer,
      title: entry.title,
      edition: entry.edition,
      acquired: entry.acquired,
      sha256: entry.sha256,
      url: entry.url,
    })),
  });
  return `# ${MANIFEST_REL} は .agents/skills/docs-maintenance/scripts/generate-reference-manifest.mts の生成物です。手で編集しないでください。\n${body}`;
}

export interface BuildOptions {
  hashOf: (file: string) => string | undefined;
  pdfFiles: string[];
  refreshHashes: boolean;
}

export function buildManifest(
  sourcesJson: unknown,
  options: BuildOptions,
): { text: string; errors: string[]; sources: ReferenceSource[] } {
  const { sources, errors } = validateSources(sourcesJson);
  if (errors.length > 0) return { text: "", errors, sources: [] };
  const unregistered = findUnregisteredPdfs(options.pdfFiles, sources);
  if (unregistered.length > 0) {
    return {
      text: "",
      errors: unregistered.map((file) => `未登録のPDFがあります。一覧へ登録してください: ${file}`),
      sources: [],
    };
  }
  const entries: ManifestEntry[] = [];
  const resolveErrors: string[] = [];
  for (const source of sources) {
    const computed = options.hashOf(source.file);
    if (computed !== undefined && computed !== source.sha256 && !options.refreshHashes) {
      resolveErrors.push(
        `${source.file} のハッシュが登録値と一致しません。原典の改版の可能性があります。改版を確認した場合は pnpm gen:reference-manifest --refresh-hashes で登録値を更新してください`,
      );
      continue;
    }
    const sha256 = computed !== undefined && options.refreshHashes ? computed : source.sha256;
    entries.push({ ...source, sha256 });
  }
  if (resolveErrors.length > 0) return { text: "", errors: resolveErrors, sources: [] };
  const entryErrors = validateManifestEntries(entries);
  if (entryErrors.length > 0) return { text: "", errors: entryErrors, sources: [] };
  return { text: renderManifest(entries), errors: [], sources: entries };
}

export function findUnregisteredPdfs(pdfFiles: string[], sources: ReferenceSource[]): string[] {
  const registered = new Set(sources.map((source) => source.file));
  return pdfFiles.filter((file) => !registered.has(file)).sort();
}

export function extractReferenceNames(markdown: string): string[] {
  const names: string[] = [];
  for (const match of markdown.matchAll(REF_PATTERN)) {
    if (match[1] && !names.includes(match[1])) names.push(match[1]);
  }
  return names;
}

export function findUnknownRefs(names: string[], known: Set<string>): string[] {
  return names.filter((name) => !known.has(name)).sort();
}

function maskInlineCode(line: string): string {
  let result = "";
  let i = 0;
  while (i < line.length) {
    const open = /^(`+)/.exec(line.slice(i));
    if (open === null) {
      result += line[i];
      i += 1;
      continue;
    }
    const ticks = open[1] ?? "";
    const rest = line.slice(i + ticks.length);
    const close = new RegExp(`\`{${ticks.length},}`).exec(rest);
    if (close === null) {
      result += ticks;
      i += ticks.length;
      continue;
    }
    result += "``";
    i += ticks.length + close.index + close[0].length;
  }
  return result;
}

export function maskMarkdownCode(markdown: string): string {
  const lines = markdown.split("\n");
  const out: string[] = [];
  let fenced: { char: string; length: number } | undefined;
  for (const line of lines) {
    const fence = line.match(/^ {0,3}(`{3,}|~{3,})/);
    const marker = fence?.[1];
    if (marker !== undefined && fenced === undefined) {
      fenced = { char: marker[0] ?? "", length: marker.length };
      out.push("");
      continue;
    }
    if (marker !== undefined && marker[0] === fenced?.char && marker.length >= (fenced?.length ?? 0)) {
      // 閉じフェンスに情報文字列は付けられないため、余分な文字がある行は内容として扱う。
      if (/^ {0,3}(`{3,}|~{3,})[ \t]*$/.test(line)) {
        fenced = undefined;
        out.push("");
        continue;
      }
    }
    if (fenced !== undefined) {
      out.push("");
      continue;
    }
    out.push(maskInlineCode(line));
  }
  return out.join("\n");
}

export function extractDocRefs(markdown: string): string[] {
  return extractReferenceNames(maskMarkdownCode(markdown));
}

export function findTrackedPdfs(trackedFiles: string[]): string[] {
  return trackedFiles.filter((file) => file.toLowerCase().endsWith(".pdf")).sort();
}

function listFilesRecursive(rootDir: string, relDir: string, suffix: string, out: string[]): void {
  const absolute = join(rootDir, relDir);
  if (!existsSync(absolute)) return;
  for (const entry of readdirSync(absolute, { withFileTypes: true })) {
    const rel = relDir === "" ? entry.name : `${relDir}/${entry.name}`;
    if (entry.isDirectory()) {
      listFilesRecursive(rootDir, rel, suffix, out);
    } else if (entry.name.toLowerCase().endsWith(suffix)) {
      out.push(rel.split(sep).join(posix.sep));
    }
  }
}

function sha256Of(rootDir: string, rel: string): string | undefined {
  const absolute = join(rootDir, rel);
  if (!existsSync(absolute)) return undefined;
  return createHash("sha256").update(readFileSync(absolute)).digest("hex");
}

function collectDocRefs(rootDir: string): { file: string; names: string[] }[] {
  const docs: string[] = [];
  listFilesRecursive(rootDir, "docs", ".md", docs);
  const refs: { file: string; names: string[] }[] = [];
  for (const file of docs) {
    if (file === MANIFEST_REL || file.startsWith(`${REFERENCE_DIR}/`)) continue;
    const names = extractDocRefs(readFileSync(join(rootDir, file), "utf8"));
    if (names.length > 0) refs.push({ file, names });
  }
  return refs;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const rootDir = resolveRootArg(args, process.cwd());
  const fail = (message: string): never => {
    console.error(message);
    process.exit(1);
    throw new Error(message);
  };
  let sourcesJson: unknown;
  try {
    sourcesJson = JSON.parse(readFileSync(join(rootDir, SOURCES_REL), "utf8"));
  } catch {
    fail(`入力メタデータがありません: ${SOURCES_REL}`);
  }
  const pdfFiles: string[] = [];
  listFilesRecursive(rootDir, REFERENCE_DIR, ".pdf", pdfFiles);
  pdfFiles.sort();
  const oldManifestPath = join(rootDir, MANIFEST_REL);
  const checking = args.includes("--check");
  const refreshing = args.includes("--refresh-hashes");
  const built = buildManifest(sourcesJson, {
    hashOf: (file) => sha256Of(rootDir, file),
    pdfFiles,
    refreshHashes: refreshing,
  });
  if (built.errors.length > 0) {
    for (const error of built.errors) console.error(error);
    process.exit(1);
  }
  const known = new Set(built.sources.map((entry) => entry.name));
  const unknown: string[] = [];
  for (const ref of collectDocRefs(rootDir)) {
    for (const name of findUnknownRefs(ref.names, known)) {
      unknown.push(`${ref.file}: 未登録の根拠資料への参照があります: ${name}`);
    }
  }
  let tracked: string[] = [];
  try {
    tracked = execFileSync("git", ["ls-files", "-z"], { cwd: rootDir, encoding: "utf8" }).split("\0").filter(Boolean);
  } catch {
    fail("Git管理下ファイルの一覧を取得できません。Gitリポジトリ内で実行してください");
  }
  for (const file of findTrackedPdfs(tracked)) {
    unknown.push(`Git管理下にPDFがあります。PDFはリポジトリに入れず、一覧へ登録してください: ${file}`);
  }
  if (unknown.length > 0) {
    for (const error of unknown) console.error(error);
    process.exit(1);
  }
  if (checking) {
    const current = existsSync(oldManifestPath) ? readFileSync(oldManifestPath, "utf8").replaceAll("\r\n", "\n") : "";
    if (current !== built.text) {
      fail(`${MANIFEST_REL} が入力と一致しません。pnpm gen:reference-manifest を実行してください。`);
    }
    console.log("根拠資料の一覧に問題はありませんでした。");
  } else {
    writeFileSync(oldManifestPath, built.text);
    if (refreshing) {
      writeFileSync(join(rootDir, SOURCES_REL), `${JSON.stringify(built.sources, null, 2)}\n`);
      console.log(`ハッシュを更新しました: ${SOURCES_REL}`);
    }
    console.log(`生成しました: ${MANIFEST_REL}`);
  }
}

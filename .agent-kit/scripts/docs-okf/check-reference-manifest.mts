#!/usr/bin/env node
/**
 * docs/reference/manifest.yaml（根拠資料一覧の正本）と文書内の引用を検査する。
 *
 * 公的PDF自体は Git に入れず、各環境で必要に応じてダウンロードする。
 * 発行元・文書名・版・取得日・SHA-256・入手先URLは manifest.yaml を直接編集し、
 * このスクリプトで必須項目・形式・ハッシュ一致（ローカルPDFがある場合）・
 * 未登録PDF・Git管理下PDF・本文引用（reference:<登録名>）を検証する。
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, posix, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";
import { loadOkfConfig, resolveConfigArg, resolveRootArg, type OkfConfig } from "./docs-okf.mts";

export interface ManifestEntry {
  name: string;
  file: string;
  issuer: string;
  title: string;
  edition: string;
  acquired: string;
  sha256: string;
  url: string;
  note?: string;
}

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
const REFERENCE_DIR = "docs/reference";
const REF_PATTERN = /\]\(reference:([^()\s"]+)(?:\s+"[^"\n]*")?\)/g;

function isReferencePdf(file: string, referenceDir = "docs/reference"): boolean {
  if (!file.toLowerCase().endsWith(".pdf")) return false;
  const refPrefix = `${referenceDir}/`;
  if (!file.startsWith(refPrefix)) return false;
  const rest = file.slice(refPrefix.length);
  const segments = rest.split("/");
  if (segments.length < 1) return false;
  return !segments.some((segment) => segment === ".." || segment === "" || segment === ".");
}

const ALLOWED_ENTRY_FIELDS = new Set<string>([...REQUIRED_FIELDS, "note"]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function validateManifestSources(
  sources: unknown,
  referenceDir = REFERENCE_DIR,
): { sources: ManifestEntry[]; errors: string[] } {
  const errors: string[] = [];
  if (!Array.isArray(sources)) {
    return { sources: [], errors: ["manifest.yaml の sources は配列である必要があります"] };
  }
  const entries: ManifestEntry[] = [];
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
    for (const key of Object.keys(item)) {
      if (!ALLOWED_ENTRY_FIELDS.has(key)) {
        errors.push(`sources[${index}] に未対応のキーがあります: ${key}`);
        invalid = true;
      }
    }
    if (item["note"] !== undefined && (typeof item["note"] !== "string" || item["note"].trim() === "")) {
      errors.push(`sources[${index}].note は空でない文字列である必要があります`);
      invalid = true;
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
    if (typeof item["file"] === "string" && item["file"] !== "" && !isReferencePdf(item["file"], referenceDir)) {
      errors.push(`sources[${index}].file は${referenceDir}/ 配下のPDFである必要があります`);
      invalid = true;
    }
    if (invalid) return;
    const entry = item as unknown as ManifestEntry;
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

export function parseManifestYaml(
  text: string,
  options: { manifestRel?: string; referenceDir?: string } = {},
): { sources: ManifestEntry[]; errors: string[] } {
  const manifestRel = options.manifestRel ?? MANIFEST_REL;
  const referenceDir = options.referenceDir ?? REFERENCE_DIR;
  let parsed: unknown;
  try {
    parsed = parseYaml(text, { uniqueKeys: true });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return { sources: [], errors: [`${manifestRel} のYAML構文が不正です: ${message}`] };
  }
  if (!isRecord(parsed)) {
    return { sources: [], errors: [`${manifestRel} のルートはマッピングである必要があります`] };
  }
  const unknownRootKeys = Object.keys(parsed).filter((key) => key !== "sources");
  if (unknownRootKeys.length > 0) {
    return {
      sources: [],
      errors: unknownRootKeys.map((key) => `${manifestRel} に未対応のルートキーがあります: ${key}`),
    };
  }
  return validateManifestSources(parsed["sources"], referenceDir);
}

export function checkLocalPdfHashes(
  sources: ManifestEntry[],
  hashOf: (file: string) => string | undefined,
  manifestRel = MANIFEST_REL,
): string[] {
  const errors: string[] = [];
  for (const source of sources) {
    const computed = hashOf(source.file);
    if (computed !== undefined && computed !== source.sha256) {
      errors.push(
        `${source.file} のハッシュが登録値と一致しません。原典の改版の可能性があります。改版を確認した場合は ${manifestRel} の版・取得日・sha256 を更新してください`,
      );
    }
  }
  return errors;
}

export function findUnregisteredPdfs(pdfFiles: string[], sources: ManifestEntry[]): string[] {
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
  const lines = markdown.replaceAll("\r\n", "\n").split("\n");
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
    if (entry.isSymbolicLink()) {
      throw new Error(`シンボリックリンクは許可されていません: ${rel}`);
    }
    if (entry.isDirectory()) {
      listFilesRecursive(rootDir, rel, suffix, out);
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith(suffix)) {
      out.push(rel.split(sep).join(posix.sep));
    }
  }
}

function sha256Of(rootDir: string, rel: string): string | undefined {
  const absolute = join(rootDir, rel);
  if (!existsSync(absolute)) return undefined;
  return createHash("sha256").update(readFileSync(absolute)).digest("hex");
}

function collectDocRefs(
  rootDir: string,
  manifestRel: string,
  referenceDir: string,
  docsRootDir = "docs",
): { file: string; names: string[] }[] {
  const docs: string[] = [];
  listFilesRecursive(rootDir, docsRootDir, ".md", docs);
  const refs: { file: string; names: string[] }[] = [];
  for (const file of docs) {
    if (file === manifestRel || file.startsWith(`${referenceDir}/`)) continue;
    const names = extractDocRefs(readFileSync(join(rootDir, file), "utf8"));
    if (names.length > 0) refs.push({ file, names });
  }
  return refs;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const fail = (message: string): never => {
    console.error(message);
    process.exit(1);
    throw new Error(message);
  };
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === "--root" || arg === "--config") {
      i += 1;
      continue;
    }
    if (arg !== undefined && (arg.startsWith("--root=") || arg.startsWith("--config="))) {
      continue;
    }
    if (arg !== undefined && arg.startsWith("-")) {
      fail(`未対応の引数です: ${arg}`);
    }
  }
  const fallbackRoot = resolve(import.meta.dirname, "../../..");
  let rootDir = fallbackRoot;
  let config: OkfConfig;
  try {
    rootDir = resolveRootArg(args, fallbackRoot);
    const configPath = resolveConfigArg(args);
    config = loadOkfConfig(rootDir, configPath);
  } catch (error) {
    fail(error instanceof Error ? error.message : String(error));
  }
  const manifestRel = config!.referenceManifestPath;
  const referenceDir = config!.referenceDir;
  const docsRootDir = config!.bundleDir.split("/")[0] ?? "docs";
  const manifestPath = join(rootDir, manifestRel);
  let manifestText = "";
  try {
    manifestText = readFileSync(manifestPath, "utf8");
  } catch {
    fail(`根拠資料の一覧がありません: ${manifestRel}`);
  }
  const parsed = parseManifestYaml(manifestText, { manifestRel, referenceDir });
  if (parsed.errors.length > 0) {
    for (const error of parsed.errors) console.error(error);
    process.exit(1);
  }
  const pdfFiles: string[] = [];
  const problems: string[] = [];
  let docRefs: { file: string; names: string[] }[] = [];
  try {
    listFilesRecursive(rootDir, referenceDir, ".pdf", pdfFiles);
    pdfFiles.sort();
    docRefs = collectDocRefs(rootDir, manifestRel, referenceDir, docsRootDir);
  } catch (error) {
    fail(error instanceof Error ? error.message : String(error));
  }
  for (const file of findUnregisteredPdfs(pdfFiles, parsed.sources)) {
    problems.push(`未登録のPDFがあります。${manifestRel} へ登録してください: ${file}`);
  }
  problems.push(...checkLocalPdfHashes(parsed.sources, (file) => sha256Of(rootDir, file), manifestRel));
  const known = new Set(parsed.sources.map((entry) => entry.name));
  for (const ref of docRefs) {
    for (const name of findUnknownRefs(ref.names, known)) {
      problems.push(`${ref.file}: 未登録の根拠資料への参照があります: ${name}`);
    }
  }
  let tracked: string[] = [];
  try {
    tracked = execFileSync("git", ["ls-files", "-z"], { cwd: rootDir, encoding: "utf8" }).split("\0").filter(Boolean);
  } catch {
    fail("Git管理下ファイルの一覧を取得できません。Gitリポジトリ内で実行してください");
  }
  for (const file of findTrackedPdfs(tracked)) {
    problems.push(`Git管理下にPDFがあります。PDFはリポジトリに入れず、${manifestRel} へ登録してください: ${file}`);
  }
  if (problems.length > 0) {
    for (const error of problems) console.error(error);
    process.exit(1);
  }
  console.log("根拠資料の一覧に問題はありませんでした。");
}

import {
  type Dirent,
  existsSync,
  readdirSync,
  readFileSync,
  realpathSync,
  statSync,
} from "node:fs";
import path from "node:path";
import { isRecord, loadOkfConfig, type OkfConfig } from "./okf-config.mts";
import { isValidRfc3339DateTime, normalizeNewlines, parseFrontmatter } from "./okf-frontmatter.mts";

/** 予約ファイル名（小文字）。Concept として扱わない。 */
const RESERVED_FILENAMES = new Set(["index.md", "log.md"]);

/** 移行対象外として明示的に除外するファイル名（小文字）。 */
const EXCLUDED_FILENAMES = new Set(["readme.md", "discussion-log.md"]);

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const URI_SCHEME = /^[A-Za-z][A-Za-z0-9+.-]*:/;
const PATH_LIKE = /[/\\?#%]|^\.|\.[A-Za-z0-9]+$/;

type LocalRefResult = { ok: true } | { ok: false; reason: string };

function resolveLocalRef(anchor: string, directory: string, rawPath: string): LocalRefResult {
  if (!rawPath || rawPath.endsWith("/")) {
    return { ok: false, reason: "参照先はファイルではありません" };
  }
  const boundary = realpathSync(anchor);
  let current = directory;
  try {
    for (const part of rawPath.split("/")) {
      const segment = decodeURIComponent(part);
      if (!segment || /[/\\\0]/.test(segment)) {
        return { ok: false, reason: "参照パスが無効です" };
      }
      if (segment !== "." && segment !== "..") {
        const entries = readdirSync(current);
        if (!entries.includes(segment)) {
          const differentCase = entries.some(
            (entry) => entry.toLowerCase() === segment.toLowerCase(),
          );
          return {
            ok: false,
            reason: differentCase
              ? "参照先の大小文字が実在ファイルと一致しません"
              : "参照先が実在しません",
          };
        }
      } else if (!statSync(current).isDirectory()) {
        return { ok: false, reason: "参照パスが無効です" };
      }
      current = realpathSync(path.join(current, segment));
      const relative = path.relative(boundary, current);
      if (relative === ".." || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) {
        return { ok: false, reason: "参照が範囲外を指しています" };
      }
    }
    return statSync(current).isFile()
      ? { ok: true }
      : { ok: false, reason: "参照先はファイルではありません" };
  } catch (error) {
    return {
      ok: false,
      reason: error instanceof URIError ? "参照パスが無効です" : "参照先が実在しません",
    };
  }
}

function validateRef(
  root: string,
  config: OkfConfig,
  fromRel: string,
  value: unknown,
  label: string,
  problems: string[],
): void {
  if (typeof value !== "string" || value.trim() === "") {
    problems.push(`${fromRel}: ${label} は空でない文字列である必要があります`);
    return;
  }
  const reference = value.trim();
  const reject = (reason: string) => {
    problems.push(`${fromRel}: ${label} の参照 ${reference} は無効です（${reason}）`);
  };
  if (/^[A-Za-z]:/.test(reference)) {
    reject("ドライブ指定のパスは使用できません");
    return;
  }
  if (URI_SCHEME.test(reference)) {
    if (!URL.canParse(reference)) reject("有効な外部 URL ではありません");
    return;
  }

  const anchor = path.join(root, config.bundleDir);
  const startsAtAnchor = reference.startsWith("/");
  const directory = startsAtAnchor ? anchor : path.dirname(path.join(root, fromRel));
  const unqualifiedName = !PATH_LIKE.test(reference);
  // 既存のローカル項目と同名の場合は、外部資料名よりファイルの検査を優先する。
  if (
    unqualifiedName &&
    !readdirSync(directory).some((name) => name.toLowerCase() === reference.toLowerCase())
  ) {
    return;
  }
  const rawPath = (reference.split(/[?#]/, 1)[0] ?? "").replace(/^\//, "");
  const result = resolveLocalRef(anchor, directory, rawPath);
  if (!result.ok) reject(result.reason);
}

/** 単一のマッピング／文字列も1件のリストとして扱う（OKF §11.2）。 */
function asList(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [value];
}

function requireNonEmptyString(
  data: Record<string, unknown>,
  key: string,
  fromRel: string,
  problems: string[],
): string | null {
  const value = data[key];
  if (typeof value !== "string" || value.trim() === "") {
    problems.push(`${fromRel}: ${key} は必須で空でない文字列である必要があります`);
    return null;
  }
  return value;
}

function validateTimestampField(
  value: unknown,
  label: string,
  fromRel: string,
  problems: string[],
): void {
  if (!isValidRfc3339DateTime(value)) {
    problems.push(
      `${fromRel}: ${label} は時差付き RFC 3339 日時である必要があります（指定値: ${String(value)}）`,
    );
  }
}

function validateConceptData(
  root: string,
  config: OkfConfig,
  fromRel: string,
  data: Record<string, unknown>,
  problems: string[],
): void {
  const type = requireNonEmptyString(data, "type", fromRel, problems);
  if (type !== null && !config.allowedTypes.includes(type)) {
    problems.push(
      `${fromRel}: type ${type} は固定${config.allowedTypes.length}種（${config.allowedTypes.join(" / ")}）のいずれかである必要があります`,
    );
  }
  const title = requireNonEmptyString(data, "title", fromRel, problems);
  if (title?.includes("\n")) {
    problems.push(`${fromRel}: title は1行である必要があります`);
  }
  const description = requireNonEmptyString(data, "description", fromRel, problems);
  if (description !== null) {
    const trimmed = description.trim();
    const sentenceEnders = trimmed.match(/[。.]/g) ?? [];
    const endsWithSentence = trimmed.endsWith("。") || trimmed.endsWith(".");
    if (trimmed.includes("\n") || sentenceEnders.length !== 1 || !endsWithSentence) {
      problems.push(`${fromRel}: description は1文である必要があります`);
    }
  }
  const status = requireNonEmptyString(data, "status", fromRel, problems);
  if (status !== null && !config.allowedStatuses.includes(status)) {
    problems.push(
      `${fromRel}: status ${status} は ${config.allowedStatuses.join(" / ")} のいずれかである必要があります`,
    );
  }
  if (data.resource !== undefined) {
    validateRef(root, config, fromRel, data.resource, "resource", problems);
  }
  if (data.sources !== undefined) {
    for (const [index, entry] of asList(data.sources).entries()) {
      if (!isRecord(entry)) {
        problems.push(`${fromRel}: sources[${index}] はマッピングである必要があります`);
        continue;
      }
      validateRef(root, config, fromRel, entry.resource, `sources[${index}].resource`, problems);
    }
  }
  if (data.generated !== undefined) {
    if (!isRecord(data.generated)) {
      problems.push(`${fromRel}: generated はマッピングである必要があります`);
    } else if (data.generated.at !== undefined) {
      validateTimestampField(data.generated.at, "generated.at", fromRel, problems);
    }
  }
  if (data.verified !== undefined) {
    for (const [index, entry] of asList(data.verified).entries()) {
      if (!isRecord(entry)) {
        problems.push(`${fromRel}: verified[${index}] はマッピングである必要があります`);
        continue;
      }
      if (entry.at === undefined) {
        problems.push(`${fromRel}: verified[${index}].at は必須です`);
        continue;
      }
      validateTimestampField(entry.at, `verified[${index}].at`, fromRel, problems);
    }
  }
  if (data.stale_after !== undefined) {
    validateTimestampField(data.stale_after, "stale_after", fromRel, problems);
  }
}

/** 移行対象文書のメタデータと参照を検証し、問題の一覧を返す（書き込みは行わない）。 */
export function validateTargetDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  for (const rel of cfg.targetDocs) {
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) {
      problems.push(`${rel}: 移行対象文書が存在しません`);
      continue;
    }
    const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
    if (!parsed.ok) {
      problems.push(`${rel}: ${parsed.error}`);
      continue;
    }
    validateConceptData(root, cfg, rel, parsed.data, problems);
  }
  return problems;
}

function collectMarkdownFiles(dirAbs: string, relPrefix: string, out: string[]): void {
  let entries: Dirent[];
  try {
    entries = readdirSync(dirAbs, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    const rel = `${relPrefix}/${entry.name}`;
    if (entry.isDirectory()) {
      collectMarkdownFiles(path.join(dirAbs, entry.name), rel, out);
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith(".md")) {
      out.push(rel);
    }
  }
}

/**
 * 移行対象外ファイルのうち、type を持つフロントマターを持つ未登録文書を検出する。
 * 予約ファイル・移行対象外ファイル・未移行領域は対象としない。
 */
export function findUnregisteredConcepts(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const bundleAbs = path.join(root, cfg.bundleDir);
  if (!existsSync(bundleAbs)) return problems;
  const bundleSegmentsCount = cfg.bundleDir.split("/").length;
  const registered = new Set(cfg.targetDocs);
  const files: string[] = [];
  collectMarkdownFiles(bundleAbs, cfg.bundleDir, files);
  for (const rel of files) {
    if (registered.has(rel)) continue;
    const segments = rel.split("/");
    // bundleDir/<領域>/... のうち未移行領域は除外する。
    if (
      segments.length > bundleSegmentsCount + 1 &&
      cfg.nonMigratedDirs.has(segments[bundleSegmentsCount] ?? "")
    ) {
      continue;
    }
    const filename = segments[segments.length - 1]?.toLowerCase() ?? "";
    if (RESERVED_FILENAMES.has(filename) || EXCLUDED_FILENAMES.has(filename)) continue;
    if (cfg.strictScopeDir !== null && rel.startsWith(`${cfg.strictScopeDir}/`)) {
      if (cfg.excludedDocs.has(rel)) continue;
      problems.push(
        `${rel}: ${cfg.strictScopeDir} 配下の未登録文書です。okf.config.json の targetDocs への登録または excludedDocs の更新が必要です`,
      );
      continue;
    }
    const content = readFileSync(path.join(root, rel), "utf8");
    if (!normalizeNewlines(content).startsWith("---\n")) continue;
    const parsed = parseFrontmatter(content);
    if (!parsed.ok) {
      problems.push(`${rel}: ${parsed.error}`);
      continue;
    }
    if (Object.hasOwn(parsed.data, "type")) {
      problems.push(
        `${rel}: type を持つ未登録文書です。okf.config.json の targetDocs への移行登録が必要です`,
      );
    }
  }
  return problems;
}

/** UseCase 文書に必須とする見出しのキーワード。 */
const USECASE_REQUIRED_SECTION_KEYWORDS: readonly string[] = [
  "事前条件",
  "認可境界",
  "基本フロー",
  "例外・拒否フロー",
  "受入条件",
];

/**
 * `use-cases` ディレクトリ配下の Markdown 文書を再帰的に列挙する（索引・除外ファイルを除く）。
 * 未移行領域配下は対象としない。
 */
export function findUseCaseDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const bundleAbs = path.join(root, cfg.bundleDir);
  if (!existsSync(bundleAbs)) return [];
  const bundleSegmentsCount = cfg.bundleDir.split("/").length;
  const files: string[] = [];
  collectMarkdownFiles(bundleAbs, cfg.bundleDir, files);
  return files
    .filter((rel) => {
      const segments = rel.split("/");
      if (!segments.includes("use-cases")) return false;
      if (
        segments.length > bundleSegmentsCount + 1 &&
        cfg.nonMigratedDirs.has(segments[bundleSegmentsCount] ?? "")
      ) {
        return false;
      }
      const filename = segments[segments.length - 1]?.toLowerCase() ?? "";
      return !RESERVED_FILENAMES.has(filename) && !EXCLUDED_FILENAMES.has(filename);
    })
    .sort();
}

function parseHeading(line: string): { level: number; text: string } | null {
  const match = /^(#{1,6})\s+(.+?)\s*$/.exec(line);
  if (!match) return null;
  return { level: match[1]?.length ?? 0, text: match[2] ?? "" };
}

/** 条件に一致する見出しの直後から、同レベル以上の次の見出し直前までの行を返す。 */
function sectionLines(
  lines: readonly string[],
  predicate: (headingText: string) => boolean,
): string[] {
  const start = lines.findIndex((line) => {
    const heading = parseHeading(line);
    return heading !== null && predicate(heading.text);
  });
  if (start < 0) return [];
  const startLevel = parseHeading(lines[start] ?? "")?.level ?? 1;
  const collected: string[] = [];
  for (const line of lines.slice(start + 1)) {
    const heading = parseHeading(line);
    if (heading !== null && heading.level <= startLevel) break;
    collected.push(line);
  }
  return collected;
}

/** コード例に含む表や見出しを文書構造として扱わない。 */
function removeFencedCodeBlocks(lines: readonly string[]): string[] {
  const kept: string[] = [];
  let fence = "";
  for (const line of lines) {
    const marker = /^ {0,3}(`{3,}|~{3,})/.exec(line);
    if (!fence) {
      if (marker) fence = marker[1] ?? "";
      else kept.push(/^(?: {4}|\t)/.test(line) ? "" : line);
    } else if (marker?.[1]?.startsWith(fence) && line.slice(marker[0].length).trim() === "") {
      fence = "";
      kept.push("");
    }
  }
  return kept;
}

/**
 * 受入条件セクションに期待結果の実質的な記載があるかを判定する。
 * 表の見出しのみ・区切り行のみ・水平線・空の箇条書きは記載として扱わない。
 */
function hasExpectedResultLines(lines: string[]): boolean {
  let inTable = false;
  let tableDataStarted = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed === "" || parseHeading(line) !== null) continue;
    // 水平線は記載として扱わない
    if (/^[-*_]{3,}$/.test(trimmed.replace(/\s/g, ""))) {
      inTable = false;
      tableDataStarted = false;
      continue;
    }
    if (trimmed.startsWith("|")) {
      const cells = trimmed
        .replace(/^\||\|$/g, "")
        .split("|")
        .map((c) => c.trim());
      if (cells.every((c) => c === "")) continue;
      // 区切り行（| --- | --- |）以降をデータ行とする
      if (cells.every((c) => /^:?-{1,}:?$/.test(c))) {
        tableDataStarted = true;
        inTable = true;
        continue;
      }
      if (inTable && tableDataStarted) return true;
      // 区切り前の行は表の見出しとして扱い、記載には数えない
      inTable = true;
      continue;
    }
    inTable = false;
    tableDataStarted = false;
    // 空の箇条書きは記載として扱わない
    if (/^[-*+](\s+\[[ xX]\])?\s*$/.test(trimmed)) continue;
    return true;
  }
  return false;
}

/**
 * 登録済み UseCase 文書1件の固有検査を行う。
 * 受入条件には期待結果の記載を必須とするが、形式（自然文・箇条書き・表）は問わない。
 * 参照値そのものの実在検査は `validateConceptData` が担当する。
 */
export function validateUseCaseDocument(root: string, rel: string): string[] {
  const problems: string[] = [];
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) return problems;
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) return problems;
  if (parsed.data.type !== "UseCase") {
    problems.push(`${rel}: use-cases 配下の文書の type は UseCase である必要があります`);
    return problems;
  }
  const bodyLines = removeFencedCodeBlocks(normalizeNewlines(parsed.body).split("\n"));
  const headingTexts = bodyLines
    .map(parseHeading)
    .filter((heading): heading is { level: number; text: string } => heading !== null)
    .map((heading) => heading.text);
  for (const keyword of USECASE_REQUIRED_SECTION_KEYWORDS) {
    if (!headingTexts.some((text) => text.includes(keyword))) {
      problems.push(`${rel}: 必須セクション「${keyword}」を含む見出しが不足しています`);
    }
  }
  const commentStrippedLines = bodyLines
    .join("\n")
    .replace(/<!--[\s\S]*?(?:-->|$)/g, "")
    .split("\n");
  const hasExpectedResults = hasExpectedResultLines(
    sectionLines(commentStrippedLines, (text) => text.includes("受入条件")),
  );
  if (!hasExpectedResults) {
    problems.push(
      `${rel}: 受入条件（期待結果）が不足しています（自然文・箇条書き・表で期待結果を記載してください）`,
    );
  }
  return problems;
}

/**
 * `use-cases` 配下の再帰スキャンで見つかる文書は必須登録とし、登録済み文書には
 * `validateUseCaseDocument` の固有検査を適用する。
 */
export function validateUseCaseDocs(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const discovered = findUseCaseDocs(root, cfg);
  const registered = new Set(cfg.targetDocs);
  for (const rel of discovered) {
    if (!registered.has(rel)) {
      problems.push(
        `${rel}: use-cases 配下の文書は okf.config.json の targetDocs への必須登録が必要です`,
      );
      continue;
    }
    problems.push(...validateUseCaseDocument(root, rel));
  }
  return problems;
}

function isDirectionScoped(rel: string, config: OkfConfig): boolean {
  if (rel === config.commonGlossaryPath) return true;
  if (config.directionScopePrefix !== null && rel.startsWith(config.directionScopePrefix)) {
    return true;
  }
  const domainGlossaryPattern = new RegExp(
    `^${escapeRegExp(config.bundleDir)}/\\d{2}-[^/]+/glossary\\.md$`,
  );
  return domainGlossaryPattern.test(rel);
}

/** `<bundleDir>/<NN-context>/...` から領域ディレクトリ名を返す（共通文書は `null`）。 */
function contextNameOf(rel: string, config: OkfConfig): string | null {
  const bundlePrefix = `${config.bundleDir}/`;
  if (!rel.startsWith(bundlePrefix)) {
    return null;
  }
  const rest = rel.slice(bundlePrefix.length).split("/");
  if (rest.length < 2) {
    return null;
  }
  const name = rest[0];
  return name !== undefined && /^\d{2}-/.test(name) ? name : null;
}

/** 参照元 `type` から許可する内部参照先の `type`（領域 Glossary は共通 Glossary のみに限定する）。 */
function allowedSourceTypes(
  fromRel: string,
  fromType: string,
  config: OkfConfig,
): readonly string[] | null {
  if (fromRel === config.commonGlossaryPath) return [];
  switch (fromType) {
    case "Glossary":
      return ["Glossary"];
    case "DomainContract":
      return ["Glossary"];
    case "DomainModel":
      return ["Glossary", "DomainContract", "DomainModel"];
    case "UseCase":
      return ["DomainModel", "DomainContract"];
    default:
      return null;
  }
}

/**
 * 内部 `sources` 参照をリポジトリ相対の POSIX パスへ解決する。
 * 外部 URL・外部資料名・解決できない参照は `null`（方向検査の対象外）を返す。
 * 実在検査自体は `validateConceptData` が担当する。
 */
export function resolveSourceTarget(
  root: string,
  fromRel: string,
  resource: string,
  config?: OkfConfig,
): string | null {
  const reference = resource.trim();
  if (reference === "" || /^[A-Za-z]:/.test(reference) || URI_SCHEME.test(reference)) {
    return null;
  }
  const rawPath = reference.split(/[?#]/, 1)[0] ?? "";
  const fromDirRel = path.posix.dirname(fromRel);
  // 拡張子もスラッシュもない名前は外部資料名として扱う（同名ファイルがある場合を除く）。
  if (!PATH_LIKE.test(rawPath)) {
    const candidate = path.posix.join(fromDirRel, rawPath);
    if (!existsSync(path.join(root, candidate))) return null;
  }
  let joined: string;
  if (rawPath.startsWith("/")) {
    const bundleDir = (config ?? loadOkfConfig(root)).bundleDir;
    joined = path.posix.join(bundleDir, rawPath.replace(/^\//, ""));
  } else {
    joined = path.posix.join(fromDirRel, rawPath);
  }
  const decoded = joined
    .split("/")
    .map((segment) => {
      try {
        return decodeURIComponent(segment);
      } catch {
        return segment;
      }
    })
    .join("/");
  const normalized = path.posix.normalize(decoded);
  if (normalized === ".." || normalized.startsWith("../") || path.posix.isAbsolute(normalized)) {
    return null;
  }
  return normalized;
}

interface DirectionDoc {
  type: string;
  status: string;
  /** 解決済み内部参照先（リポジトリ相対 POSIX パス）。重複は除く。 */
  targets: string[];
}

function readDirectionDoc(root: string, rel: string, config: OkfConfig): DirectionDoc | null {
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) return null;
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) return null;
  const { type, status } = parsed.data;
  if (typeof type !== "string" || typeof status !== "string") return null;
  const targets: string[] = [];
  if (parsed.data.sources !== undefined) {
    for (const entry of asList(parsed.data.sources)) {
      if (!isRecord(entry) || typeof entry.resource !== "string") continue;
      const target = resolveSourceTarget(root, rel, entry.resource, config);
      if (target !== null && !targets.includes(target)) targets.push(target);
    }
  }
  return { type, status, targets };
}

/**
 * 登録済み文書の `sources` 依存グラフに、許可しない方向・循環・自己参照がないかを検査する。
 * 安定版 UseCase に DomainModel への参照が1件以上あることも求める（draft は参照の記載があれば方向検査のみ行う）。
 */
export function validateSourceDirections(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of cfg.targetDocs) {
    if (!isDirectionScoped(rel, cfg)) continue;
    const doc = readDirectionDoc(root, rel, cfg);
    if (doc !== null) docs.set(rel, doc);
  }

  for (const [rel, doc] of docs) {
    const allowed = allowedSourceTypes(rel, doc.type, cfg);
    if (allowed === null) continue;
    let hasModelTarget = false;
    for (const target of doc.targets) {
      if (target === rel) {
        problems.push(`${rel}: sources の参照 ${target} は自己参照です`);
        continue;
      }
      const fromContext = contextNameOf(rel, cfg);
      const targetContext = contextNameOf(target, cfg);
      if (fromContext !== null && targetContext !== null && fromContext !== targetContext) {
        const allowedContexts = cfg.allowedContextDependencies[fromContext];
        if (allowedContexts !== undefined && !allowedContexts.includes(targetContext)) {
          problems.push(
            `${rel}: sources の参照 ${target}（領域 ${targetContext}）は領域 ${fromContext} から許可されていません`,
          );
          continue;
        }
      }
      const targetDoc = docs.get(target);
      // 登録済み文書でない参照先は通常実在検査に委ねるが、Glossary の場合は内部参照制限を先に適用する。
      if (targetDoc === undefined) {
        if (
          doc.type === "Glossary" &&
          (rel === cfg.commonGlossaryPath || target !== cfg.commonGlossaryPath)
        ) {
          problems.push(`${rel}: sources の参照 ${target} は Glossary から許可されていません`);
        }
        continue;
      }
      if (targetDoc.type === "DomainModel") hasModelTarget = true;
      const permitted =
        allowed.includes(targetDoc.type) &&
        // 領域用語集が参照できる Glossary は共通用語集に限る。
        !(doc.type === "Glossary" && target !== cfg.commonGlossaryPath);
      if (!permitted) {
        problems.push(
          `${rel}: sources の参照 ${target}（${targetDoc.type}）は ${doc.type} から許可されていません`,
        );
      }
    }
    if (doc.type === "UseCase" && doc.status === "stable" && !hasModelTarget) {
      problems.push(`${rel}: 安定版 UseCase は DomainModel への sources 参照が1件以上必要です`);
    }
  }

  // 循環検出（表記ゆれは解決済みパスで同一ノードに正規化される）。
  const state = new Map<string, "visiting" | "done">();
  const stack: string[] = [];
  const visit = (rel: string): void => {
    state.set(rel, "visiting");
    stack.push(rel);
    for (const target of docs.get(rel)?.targets ?? []) {
      if (!docs.has(target) || target === rel) continue;
      if (state.get(target) === "visiting") {
        const cycle = [...stack.slice(stack.indexOf(target)), target];
        problems.push(`${cycle.join(" → ")}: sources の参照が循環しています`);
      } else if (!state.has(target)) {
        visit(target);
      }
    }
    stack.pop();
    state.set(rel, "done");
  };
  for (const rel of docs.keys()) {
    if (!state.has(rel)) visit(rel);
  }

  return problems;
}

/** CommonMark 準拠で複数バッククォートを含むインラインコードスパンを除去する。 */
function stripInlineCodeSpans(line: string): string {
  let result = "";
  let i = 0;
  while (i < line.length) {
    if (line[i] === "`") {
      let tickCount = 0;
      while (i + tickCount < line.length && line[i + tickCount] === "`") {
        tickCount++;
      }
      const delimiter = "`".repeat(tickCount);
      let searchPos = i + tickCount;
      let closeIdx = -1;
      while (searchPos < line.length) {
        const candidate = line.indexOf(delimiter, searchPos);
        if (candidate === -1) break;
        const beforeIsTick = candidate > 0 && line[candidate - 1] === "`";
        const afterIsTick =
          candidate + tickCount < line.length && line[candidate + tickCount] === "`";
        if (!beforeIsTick && !afterIsTick) {
          closeIdx = candidate;
          break;
        }
        searchPos = candidate + 1;
      }
      if (closeIdx !== -1) {
        i = closeIdx + tickCount;
        continue;
      }
      result += delimiter;
      i += tickCount;
      continue;
    }
    result += line[i];
    i++;
  }
  return result;
}

/** Markdown 参照リンクのラベルを正規化する。 */
function normalizeRefLabel(label: string): string {
  return label.trim().replace(/\s+/g, " ").toLowerCase();
}

/** 本文リンクのパスをリポジトリ相対 POSIX パスへ解決する。リポジトリ外・ドライブ指定は null。 */
function resolveBodyLinkTarget(fromRel: string, rawPath: string, bundleDir: string): string | null {
  if (/^[A-Za-z]:/.test(rawPath)) {
    return null;
  }
  const fromDirRel = path.posix.dirname(fromRel);
  const joined = rawPath.startsWith("/")
    ? path.posix.join(bundleDir, rawPath.replace(/^\//, ""))
    : path.posix.join(fromDirRel, rawPath);
  const decoded = joined
    .split("/")
    .map((segment) => {
      try {
        return decodeURIComponent(segment);
      } catch {
        return segment;
      }
    })
    .join("/");
  const normalized = path.posix.normalize(decoded);
  if (normalized === ".." || normalized.startsWith("../") || path.posix.isAbsolute(normalized)) {
    return null;
  }
  return normalized;
}

/**
 * 検査対象ディレクトリ配下の登録文書について、本文中の内部 Markdown リンクを検査する。
 * 1. リンク先ファイルの実在（リンク切れ検出）
 * 2. UseCase 本文から DomainModel / DomainContract へのリンクが `sources` に記載されていること
 */
export function validateBodyLinks(root: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(root);
  const problems: string[] = [];
  const docs = new Map<string, DirectionDoc>();
  for (const rel of cfg.targetDocs) {
    if (!isDirectionScoped(rel, cfg)) continue;
    const doc = readDirectionDoc(root, rel, cfg);
    if (doc !== null) docs.set(rel, doc);
  }

  const refDefPattern =
    /^\s{0,3}\[([^\]]+)\]:\s*(?:<([^>\r\n]+)>|([^\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*$/;
  const inlineLinkPattern =
    /(?<!!)\[[^\]]*\]\(\s*(?:<([^>\r\n]+)>|([^)\s]+))(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)/g;
  const refLinkPattern = /(?<!!)\[([^\]]*)\]\[([^\]]*)\]/g;

  for (const [rel, doc] of docs) {
    if (cfg.directionScopePrefix === null || !rel.startsWith(cfg.directionScopePrefix)) continue;
    const absolute = path.join(root, rel);
    if (!existsSync(absolute)) continue;
    const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
    if (!parsed.ok) continue;
    const bodyLines = removeFencedCodeBlocks(normalizeNewlines(parsed.body).split("\n"));
    const sourceSet = new Set(doc.targets);
    const seenMissingSources = new Set<string>();
    const seenBroken = new Set<string>();

    // 先に参照リンク定義行（[ref]: target）を収集する。
    const refDefs = new Map<string, string>();
    const contentLines: string[] = [];
    for (const line of bodyLines) {
      const defMatch = refDefPattern.exec(line);
      if (defMatch !== null) {
        const label = normalizeRefLabel(defMatch[1] ?? "");
        const target = (defMatch[2] ?? defMatch[3] ?? "").trim();
        if (label !== "" && target !== "" && !refDefs.has(label)) {
          refDefs.set(label, target);
        }
        continue;
      }
      contentLines.push(line);
    }

    const rawTargets: string[] = [];
    for (const line of contentLines) {
      // インラインコード内の例示リンクは除外する（複数バッククォート対応）。
      const stripped = stripInlineCodeSpans(line);
      for (const match of stripped.matchAll(inlineLinkPattern)) {
        rawTargets.push((match[1] ?? match[2] ?? "").trim());
      }
      for (const match of stripped.matchAll(refLinkPattern)) {
        const label = normalizeRefLabel((match[2] !== "" ? match[2] : match[1]) ?? "");
        const target = refDefs.get(label);
        if (target !== undefined) {
          rawTargets.push(target);
        }
      }
    }
    // 本文から参照されていない定義行もリンク切れ検査の対象に含める。
    for (const target of refDefs.values()) {
      rawTargets.push(target);
    }

    for (const raw of rawTargets) {
      if (raw === "" || raw.startsWith("#") || URI_SCHEME.test(raw)) {
        continue;
      }
      const rawPath = raw.split(/[?#]/, 1)[0] ?? "";
      if (rawPath === "") continue;
      const resolved = resolveBodyLinkTarget(rel, rawPath, cfg.bundleDir);
      if (resolved === null) {
        if (!seenBroken.has(raw)) {
          seenBroken.add(raw);
          problems.push(`${rel}: 本文リンク ${raw} はリポジトリ外または解決不能なパスです`);
        }
        continue;
      }
      if (!existsSync(path.join(root, resolved))) {
        if (!seenBroken.has(resolved)) {
          seenBroken.add(resolved);
          problems.push(`${rel}: 本文リンク ${raw}（解決先 ${resolved}）が存在しません`);
        }
        continue;
      }
      if (doc.type === "UseCase") {
        const targetDoc = docs.get(resolved);
        if (
          targetDoc !== undefined &&
          (targetDoc.type === "DomainModel" || targetDoc.type === "DomainContract") &&
          !sourceSet.has(resolved) &&
          !seenMissingSources.has(resolved)
        ) {
          seenMissingSources.add(resolved);
          problems.push(
            `${rel}: 本文で参照している ${resolved}（${targetDoc.type}）が sources に記載されていません`,
          );
        }
      }
    }
  }
  return problems;
}

/**
 * OKF 文書検査（メタデータ・参照・未登録文書・UseCase 固有検査）を実行する。ファイルは書き換えない。
 * 索引の鮮度検査は `findStaleIndexes`（`generate-docs-index.mts --check`）が担当する。
 */
export function checkDocsOkf({
  root,
  config,
  configPath,
}: {
  root: string;
  config?: OkfConfig;
  configPath?: string;
}): string[] {
  let cfg: OkfConfig;
  try {
    cfg = config ?? loadOkfConfig(root, configPath);
  } catch (error) {
    return [error instanceof Error ? error.message : String(error)];
  }
  return [
    ...validateTargetDocs(root, cfg),
    ...validateRootIndexFrontmatter(root, cfg),
    ...findUnregisteredConcepts(root, cfg),
    ...validateUseCaseDocs(root, cfg),
    ...validateSourceDirections(root, cfg),
    ...validateBodyLinks(root, cfg),
  ];
}

function validateRootIndexFrontmatter(root: string, config: OkfConfig): string[] {
  const absolute = path.join(root, config.rootIndexPath);
  if (!existsSync(absolute)) return [];
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) {
    return [
      `${config.rootIndexPath}: okf_version: ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)} を持つフロントマターが必要です（${parsed.error}）`,
    ];
  }
  if (parsed.data.okf_version !== config.defaultRootFrontmatter.okfVersion) {
    return [
      `${config.rootIndexPath}: okf_version は ${JSON.stringify(config.defaultRootFrontmatter.okfVersion)} である必要があります`,
    ];
  }
  return [];
}

#!/usr/bin/env node
/**
 * OKF移行の完了条件を検査し、領域ごとの進捗を生成する。
 *
 * 分母は OKF 設定の migrationTargetsPath に明示登録し、
 * 完了条件は既存の OKF 検査（frontmatter・sources）と E2E 対応検査と整合させる。
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { listTargetSpecFiles, parseSpecTestRefs } from "./check-usecase-e2e-coverage.mts";
import {
  DEFAULT_ALLOWED_STATUSES,
  DEFAULT_ALLOWED_TYPES,
  loadOkfConfig,
  type OkfConfig,
  parseFrontmatter,
  parseOkfCliArgs,
  resolveSourceTarget,
} from "./docs-okf.mts";

export interface RegistryArea {
  area: string;
  status: "確定" | "未確定";
  docs: string[];
}

export interface MigrationRegistry {
  areas: RegistryArea[];
}

export interface FileSnapshot {
  exists: boolean;
  content: string;
}

export interface E2ECoverage {
  covered: Set<string>;
  referencedOnly: Set<string>;
}

export interface UndoneDoc {
  doc: string;
  reasons: string[];
}

export interface AreaProgress {
  area: string;
  state: "移行済み" | "移行途中" | "対象0件" | "未確定";
  total: number;
  done: number;
  undone: UndoneDoc[];
}

const COMPLETION_NOTES = [
  "Model 系（DomainModel/SystemModel）：frontmatter の type・status が揃い、status が stable、sources の参照先がすべて存在すること。sources は `{resource: ...}` のマッピング形式（単一マッピングも可）で、文書相対または `/` 始まり（バンドル起点）で記述する。",
  "UseCase 系：Model 系の条件に加え、安定版は DomainModel への sources 参照が1件以上あり、実行対象の E2E テストに対応付けられていること（参照のみ・未対応は未完了）。",
  "README・diagram・index は移行対象から除外する（手運用・生成物のため）。",
] as const;

export type SourceResolver = (fromRel: string, resource: string) => string | null;

export function loadRegistry(rootDir = process.cwd(), config?: OkfConfig): MigrationRegistry {
  const cfg = config ?? loadOkfConfig(rootDir);
  const raw = readFileSync(join(rootDir, cfg.migrationTargetsPath), "utf8");
  return validateRegistry(JSON.parse(raw) as MigrationRegistry);
}

export function validateRegistry(registry: MigrationRegistry): MigrationRegistry {
  const seen = new Map<string, string>();
  for (const area of registry.areas) {
    for (const doc of area.docs) {
      const owner = seen.get(doc);
      if (owner !== undefined) {
        throw new Error(`登録文書が重複しています: ${doc}（${owner} / ${area.area}）`);
      }
      seen.set(doc, area.area);
    }
  }
  return registry;
}

function sourceEntries(sources: unknown): unknown[] {
  return Array.isArray(sources) ? sources : [sources];
}

function targetType(files: Map<string, FileSnapshot>, target: string): string | undefined {
  const snapshot = files.get(target);
  if (snapshot === undefined || !snapshot.exists) return undefined;
  const parsed = parseFrontmatter(snapshot.content);
  if (!parsed.ok || typeof parsed.data.type !== "string") return undefined;
  return parsed.data.type;
}

function judgeDoc(
  doc: string,
  files: Map<string, FileSnapshot>,
  e2e: E2ECoverage,
  resolveSource: SourceResolver,
  allowedTypes: readonly string[],
  allowedStatuses: readonly string[],
): string[] {
  const snapshot = files.get(doc);
  if (snapshot === undefined || !snapshot.exists) {
    return ["ファイルが存在しません"];
  }
  const parsed = parseFrontmatter(snapshot.content);
  if (!parsed.ok) {
    return ["frontmatter がありません"];
  }
  const type = parsed.data.type;
  const status = parsed.data.status;
  const reasons: string[] = [];
  if (typeof type !== "string" || !allowedTypes.includes(type)) {
    reasons.push(`type が不正です: ${String(type)}`);
  }
  if (typeof status !== "string" || !allowedStatuses.includes(status)) {
    reasons.push(`status が不正です: ${String(status)}`);
  } else if (status !== "stable") {
    reasons.push(`status が stable ではありません: ${status}`);
  }
  // sources は正準形式（OKF §11.2）のマッピングで、正準の解決規則に従う。
  const sources = parsed.data.sources;
  if (sources === undefined) {
    reasons.push("sources がありません");
  } else {
    const entries = sourceEntries(sources);
    let hasModelRef = false;
    for (const [index, entry] of entries.entries()) {
      if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
        reasons.push(`sources[${index}] がマッピングではありません`);
        continue;
      }
      const resource = (entry as Record<string, unknown>).resource;
      if (typeof resource !== "string" || resource.trim() === "") {
        reasons.push(`sources[${index}].resource が空または文字列ではありません`);
        continue;
      }
      const target = resolveSource(doc, resource);
      if (target === null) {
        continue;
      }
      const targetSnapshot = files.get(target);
      if (targetSnapshot === undefined || !targetSnapshot.exists) {
        reasons.push(`sources の参照先が存在しません: ${resource}`);
      } else if (targetType(files, target) === "DomainModel") {
        hasModelRef = true;
      }
    }
    if (type === "UseCase" && status === "stable" && !hasModelRef) {
      reasons.push("安定版 UseCase に DomainModel への sources 参照がありません");
    }
  }
  if (type === "UseCase" && status === "stable") {
    if (!e2e.covered.has(doc)) {
      reasons.push(
        e2e.referencedOnly.has(doc)
          ? "E2E から参照されていますが実行対象外（skip/fixme/only/orphan）です"
          : "対応する E2E テストがありません",
      );
    }
  }
  return reasons;
}

export function computeProgressFrom(
  registry: MigrationRegistry,
  files: Map<string, FileSnapshot>,
  e2e: E2ECoverage,
  resolveSource: SourceResolver,
  options?: { allowedTypes?: readonly string[]; allowedStatuses?: readonly string[] },
): AreaProgress[] {
  const allowedTypes = options?.allowedTypes ?? DEFAULT_ALLOWED_TYPES;
  const allowedStatuses = options?.allowedStatuses ?? DEFAULT_ALLOWED_STATUSES;
  return registry.areas.map((area) => {
    if (area.status === "未確定") {
      return {
        area: area.area,
        state: "未確定",
        total: area.docs.length,
        done: 0,
        undone: area.docs.map((doc) => ({ doc, reasons: ["対象一覧が未確定です"] })),
      };
    }
    if (area.docs.length === 0) {
      return {
        area: area.area,
        state: "対象0件",
        total: 0,
        done: 0,
        undone: [],
      };
    }
    const undone: UndoneDoc[] = [];
    for (const doc of area.docs) {
      const reasons = judgeDoc(doc, files, e2e, resolveSource, allowedTypes, allowedStatuses);
      if (reasons.length > 0) {
        undone.push({ doc, reasons });
      }
    }
    const done = area.docs.length - undone.length;
    return {
      area: area.area,
      state: done === area.docs.length ? "移行済み" : "移行途中",
      total: area.docs.length,
      done,
      undone,
    };
  });
}

export function renderProgress(areas: AreaProgress[]): string {
  const lines: string[] = [
    "# OKF移行の進捗",
    "",
    "この文書は `.agents/skills/docs-maintenance/scripts/generate-okf-migration-progress.mts` が生成します。手編集しないでください。",
    "",
    "## 完了条件",
    "",
    ...COMPLETION_NOTES.map((note) => `- ${note}`),
    "",
    "## 領域別の進捗",
    "",
    "| 領域 | 状態 | 移行済み / 対象 |",
    "| --- | --- | ---: |",
    ...areas.map((area) => `| ${area.area} | ${area.state} | ${area.done} / ${area.total} |`),
    "",
  ];
  for (const area of areas) {
    if (area.undone.length === 0) continue;
    lines.push(`### ${area.area} の未完了文書`, "");
    for (const item of area.undone) {
      lines.push(`- \`${item.doc}\`: ${item.reasons.join("／")}`);
    }
    lines.push("");
  }
  const total = areas.reduce((sum, area) => sum + area.total, 0);
  const done = areas.reduce((sum, area) => sum + area.done, 0);
  lines.push(`合計: ${done} / ${total} 文書が移行済みです。`, "");
  return `${lines.join("\n")}`;
}

function loadFileSnapshots(
  rootDir: string,
  docs: string[],
  config: OkfConfig,
): Map<string, FileSnapshot> {
  const files = new Map<string, FileSnapshot>();
  const register = (doc: string): void => {
    if (files.has(doc)) return;
    const filePath = join(rootDir, doc);
    files.set(
      doc,
      existsSync(filePath)
        ? { exists: true, content: readFileSync(filePath, "utf8") }
        : { exists: false, content: "" },
    );
  };
  for (const doc of docs) {
    register(doc);
    const snapshot = files.get(doc);
    if (snapshot?.exists) {
      const parsed = parseFrontmatter(snapshot.content);
      if (parsed.ok && parsed.data.sources !== undefined) {
        for (const entry of sourceEntries(parsed.data.sources)) {
          if (typeof entry !== "object" || entry === null || Array.isArray(entry)) continue;
          const resource = (entry as Record<string, unknown>).resource;
          if (typeof resource !== "string") continue;
          const target = resolveSourceTarget(rootDir, doc, resource, config);
          if (target !== null) register(target);
        }
      }
    }
  }
  return files;
}

function loadE2ECoverage(rootDir: string, config: OkfConfig): E2ECoverage {
  const covered = new Set<string>();
  const referencedOnly = new Set<string>();
  for (const specRel of listTargetSpecFiles(rootDir, config)) {
    const { tests, orphans } = parseSpecTestRefs(
      readFileSync(join(rootDir, specRel), "utf8"),
      config.bundleDir,
    );
    for (const entry of tests) {
      for (const ref of entry.refs) {
        if (entry.valid && existsSync(join(rootDir, ref))) {
          covered.add(ref);
        } else {
          referencedOnly.add(ref);
        }
      }
    }
    for (const orphan of orphans) {
      for (const ref of orphan.refs) {
        referencedOnly.add(ref);
      }
    }
  }
  return { covered, referencedOnly };
}

/** 改行コード差を無視して進捗文書が最新かどうかを判定する。 */
export function isProgressUpToDate(current: string, expected: string): boolean {
  return current.replaceAll("\r\n", "\n") === expected.replaceAll("\r\n", "\n");
}

/** OKF 移行進捗文書が最新の計算結果と一致するか検査し、差分があればエラーメッセージを返す。 */
export function checkOkfMigrationProgress(rootDir: string, config?: OkfConfig): string[] {
  const cfg = config ?? loadOkfConfig(rootDir);
  const registry = loadRegistry(rootDir, cfg);
  const docs = registry.areas.flatMap((area) => area.docs);
  const areas = computeProgressFrom(
    registry,
    loadFileSnapshots(rootDir, docs, cfg),
    loadE2ECoverage(rootDir, cfg),
    (fromRel, resource) => resolveSourceTarget(rootDir, fromRel, resource, cfg),
    { allowedTypes: cfg.allowedTypes, allowedStatuses: cfg.allowedStatuses },
  );
  const output = renderProgress(areas);
  const outputPath = join(rootDir, cfg.migrationProgressPath);
  const current = existsSync(outputPath) ? readFileSync(outputPath, "utf8") : "";
  if (!isProgressUpToDate(current, output)) {
    return [
      `${cfg.migrationProgressPath} が最新ではありません。pnpm gen:okf-migration-progress を実行してください。`,
    ];
  }
  return [];
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const fallbackRoot = resolve(import.meta.dirname, "../../../../");
  let rootDir: string;
  let config: OkfConfig;
  let flags: Set<string>;
  try {
    let configPath: string;
    ({
      root: rootDir,
      configPath,
      flags,
    } = parseOkfCliArgs(args, {
      fallbackRoot,
      allowedFlags: ["--write", "--check"],
    }));
    config = loadOkfConfig(rootDir, configPath);
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }

  if (flags.has("--check") && flags.has("--write")) {
    console.error("--write と --check は同時に指定できません。");
    process.exit(1);
  }
  const mode = flags.has("--check") ? "--check" : flags.has("--write") ? "--write" : "";

  try {
    if (mode === "--check") {
      const problems = checkOkfMigrationProgress(rootDir, config);
      if (problems.length > 0) {
        for (const problem of problems) {
          console.error(problem);
        }
        process.exitCode = 1;
      }
    } else {
      const registry = loadRegistry(rootDir, config);
      const docs = registry.areas.flatMap((area) => area.docs);
      const areas = computeProgressFrom(
        registry,
        loadFileSnapshots(rootDir, docs, config),
        loadE2ECoverage(rootDir, config),
        (fromRel, resource) => resolveSourceTarget(rootDir, fromRel, resource, config),
        { allowedTypes: config.allowedTypes, allowedStatuses: config.allowedStatuses },
      );
      const output = renderProgress(areas);
      const outputPath = join(rootDir, config.migrationProgressPath);
      mkdirSync(dirname(outputPath), { recursive: true });
      writeFileSync(outputPath, output, "utf8");
      console.log(`生成しました: ${config.migrationProgressPath}（${areas.length} 領域）`);
    }
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }
}

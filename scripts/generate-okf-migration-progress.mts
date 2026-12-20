#!/usr/bin/env node
/**
 * OKF移行の完了条件を検査し、領域ごとの進捗を生成する。
 *
 * #595 の成果物。分母は `scripts/okf-migration-targets.json` に明示登録し、
 * 完了条件は既存の OKF 検査（frontmatter・sources）と E2E 対応検査と整合させる。
 * LLM による意味的ずれ検出は #591 の結論により条件に含めない。
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  ALLOWED_STATUSES,
  ALLOWED_TYPES,
  externalRefProblem,
  parseFrontmatter,
  resolveSourceTarget,
} from "./docs-okf.mts";
import { listTargetSpecFiles, parseSpecTestRefs } from "./check-usecase-e2e-coverage.mts";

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
  "type は固定5種（DomainModel / DomainContract / Workflow / Glossary / UseCase）のいずれかで、status が stable であること。",
  "sources は任意（安定版 UseCase の DomainModel 参照を除く）。書く場合は `{resource: ...}` のマッピング形式（単一マッピングも可）で、内部参照は文書相対または `/` 始まり（バンドル起点）で実在し、外部参照は http(s) URL か `reference:<登録名>` で書くこと。",
  "UseCase 系：安定版は DomainModel への sources 参照が1件以上あり、実行対象の E2E テストに対応付けられていること（参照のみ・未対応は未完了）。",
  "README・diagram・index は移行対象から除外する（手運用・生成物のため）。",
] as const;

export type SourceResolver = (fromRel: string, resource: string) => string | null;

export function loadRegistry(rootDir = process.cwd()): MigrationRegistry {
  const raw = readFileSync(join(rootDir, "scripts", "okf-migration-targets.json"), "utf8");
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
  if (!parsed.ok || typeof parsed.data["type"] !== "string") return undefined;
  return parsed.data["type"];
}

function judgeDoc(
  doc: string,
  files: Map<string, FileSnapshot>,
  e2e: E2ECoverage,
  resolve: SourceResolver,
  rootDir: string,
): string[] {
  const snapshot = files.get(doc);
  if (snapshot === undefined || !snapshot.exists) {
    return ["ファイルが存在しません"];
  }
  const parsed = parseFrontmatter(snapshot.content);
  if (!parsed.ok) {
    return ["frontmatter がありません"];
  }
  const type = parsed.data["type"];
  const status = parsed.data["status"];
  const reasons: string[] = [];
  if (typeof type !== "string" || !ALLOWED_TYPES.includes(type)) {
    reasons.push(`type が不正です: ${String(type)}`);
  }
  if (typeof status !== "string" || !ALLOWED_STATUSES.includes(status)) {
    reasons.push(`status が不正です: ${String(status)}`);
  } else if (status !== "stable") {
    reasons.push(`status が stable ではありません: ${status}`);
  }
  // sources は任意（安定版 UseCase の DomainModel 参照を除く）。書く場合は
  // 正準形式（OKF §11.2）のマッピングで、正準の解決規則に従う。
  const sources = parsed.data["sources"];
  let hasModelTarget = false;
  if (sources !== undefined) {
    for (const [index, entry] of sourceEntries(sources).entries()) {
      if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
        reasons.push(`sources[${index}] はマッピングである必要があります`);
        continue;
      }
      const resource = (entry as Record<string, unknown>)["resource"];
      if (typeof resource !== "string" || resource.trim() === "") {
        reasons.push(`sources[${index}].resource は空でない文字列である必要があります`);
        continue;
      }
      const target = resolve(doc, resource);
      if (target === null) {
        const problem = externalRefProblem(rootDir, resource.trim());
        if (problem !== null) reasons.push(`sources[${index}].resource は${problem}`);
        continue;
      }
      const resolved = files.get(target);
      if (resolved === undefined || !resolved.exists) {
        reasons.push(`sources の参照先が存在しません: ${target}`);
        continue;
      }
      if (targetType(files, target) === "DomainModel") hasModelTarget = true;
    }
  }
  if (type === "UseCase" && status === "stable" && !hasModelTarget) {
    reasons.push("安定版 UseCase は DomainModel への sources 参照が1件以上必要です");
  }
  if (type === "UseCase") {
    if (e2e.covered.has(doc)) {
      // 実行対象の対応あり
    } else if (e2e.referencedOnly.has(doc)) {
      reasons.push("E2E の参照はありますが実行対象外です");
    } else {
      reasons.push("実行対象の E2E がありません");
    }
  }
  return reasons;
}

export function computeProgressFrom(
  registry: MigrationRegistry,
  files: Map<string, FileSnapshot>,
  e2e: E2ECoverage,
  resolve: SourceResolver,
  rootDir: string = process.cwd(),
): AreaProgress[] {
  return registry.areas.map((area) => {
    if (area.status !== "確定") {
      return {
        area: area.area,
        state: "未確定",
        total: area.docs.length,
        done: 0,
        undone: area.docs.map((doc) => ({ doc, reasons: ["対象が未確定です"] })),
      };
    }
    if (area.docs.length === 0) {
      return { area: area.area, state: "対象0件", total: 0, done: 0, undone: [] };
    }
    const undone: UndoneDoc[] = [];
    for (const doc of area.docs) {
      const reasons = judgeDoc(doc, files, e2e, resolve, rootDir);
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
    "この文書は `scripts/generate-okf-migration-progress.mts` が生成します。手編集しないでください。",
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

function loadFileSnapshots(rootDir: string, docs: string[]): Map<string, FileSnapshot> {
  const files = new Map<string, FileSnapshot>();
  const register = (doc: string): void => {
    if (files.has(doc)) return;
    const path = join(rootDir, doc);
    files.set(
      doc,
      existsSync(path)
        ? { exists: true, content: readFileSync(path, "utf8") }
        : { exists: false, content: "" },
    );
  };
  for (const doc of docs) {
    register(doc);
    const snapshot = files.get(doc);
    if (snapshot !== undefined && snapshot.exists) {
      const parsed = parseFrontmatter(snapshot.content);
      if (parsed.ok && parsed.data["sources"] !== undefined) {
        for (const entry of sourceEntries(parsed.data["sources"])) {
          if (typeof entry !== "object" || entry === null || Array.isArray(entry)) continue;
          const resource = (entry as Record<string, unknown>)["resource"];
          if (typeof resource !== "string") continue;
          const target = resolveSourceTarget(rootDir, doc, resource);
          if (target !== null) register(target);
        }
      }
    }
  }
  return files;
}

function loadE2ECoverage(rootDir: string): E2ECoverage {
  const covered = new Set<string>();
  const referencedOnly = new Set<string>();
  for (const specRel of listTargetSpecFiles(rootDir)) {
    const { tests, orphans } = parseSpecTestRefs(
      readFileSync(join(rootDir, specRel), "utf8"),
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

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const mode = process.argv[2] ?? "";
  const rootDir = process.cwd();
  const registry = loadRegistry(rootDir);
  const docs = registry.areas.flatMap((area) => area.docs);
  const areas = computeProgressFrom(
    registry,
    loadFileSnapshots(rootDir, docs),
    loadE2ECoverage(rootDir),
    (fromRel, resource) => resolveSourceTarget(rootDir, fromRel, resource),
    rootDir,
  );
  const output = renderProgress(areas);
  const outputPath = join(rootDir, "docs", "okf-migration-progress.md");
  if (mode === "--check") {
    const current = existsSync(outputPath) ? readFileSync(outputPath, "utf8") : "";
    if (current !== output) {
      console.error(
        "docs/okf-migration-progress.md が最新ではありません。pnpm gen:okf-migration-progress を実行してください。",
      );
      process.exitCode = 1;
    }
  } else if (mode === "--write" || mode === "") {
    writeFileSync(outputPath, output);
    console.log(`生成しました: docs/okf-migration-progress.md（${areas.length} 領域）`);
  } else {
    console.error("使い方: node scripts/generate-okf-migration-progress.mts [--write|--check]");
    process.exitCode = 1;
  }
}

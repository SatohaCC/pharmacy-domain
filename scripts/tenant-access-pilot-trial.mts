import { readFileSync } from "node:fs";
import path from "node:path";

export interface TrialSpecRef {
  file: string;
  quote: string;
}

export interface TrialTestRef {
  file: string;
  name: string;
}

export interface TrialItem {
  id: string;
  area: "認可" | "状態遷移" | "エラーコード";
  spec: TrialSpecRef;
  expected: string;
  test: TrialTestRef;
  mutation: { quote: string; description: string };
}

export interface TrialReport {
  total: number;
  contract: { passed: string[]; failed: string[] };
  references: { resolved: string[]; missing: string[] };
  mutations: { detected: string[]; missed: string[] };
  falsePositives: string[];
}

const fixtureRel = "scripts/tenant-access-pilot-fixtures.json";

export function loadFixture(root: string): TrialItem[] {
  const raw = readFileSync(path.join(root, fixtureRel), "utf8");
  return JSON.parse(raw) as TrialItem[];
}

function readRootFile(root: string, rel: string): string | undefined {
  try {
    return readFileSync(path.join(root, rel), "utf8");
  } catch {
    return undefined;
  }
}

export function checkContractTable(
  items: TrialItem[],
  root: string,
): { passed: string[]; failed: string[] } {
  const passed: string[] = [];
  const failed: string[] = [];
  for (const item of items) {
    const content = readRootFile(root, item.spec.file);
    (content !== undefined && content.includes(item.spec.quote) ? passed : failed).push(item.id);
  }
  return { passed, failed };
}

function escapesRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function hasTestDefinition(content: string, file: string, name: string): boolean {
  if (file.endsWith(".py")) {
    const pattern = new RegExp(`^\\s*(?:async\\s+)?def\\s+${escapesRegExp(name)}\\s*\\(`, "m");
    return pattern.test(content);
  }
  return content.includes(name);
}

export function checkReferences(
  items: TrialItem[],
  root: string,
): { resolved: string[]; missing: string[] } {
  const resolved: string[] = [];
  const missing: string[] = [];
  for (const item of items) {
    const content = readRootFile(root, item.test.file);
    (content !== undefined && hasTestDefinition(content, item.test.file, item.test.name)
      ? resolved
      : missing
    ).push(item.id);
  }
  return { resolved, missing };
}

const trialAreas = ["認可", "状態遷移", "エラーコード"] as const;

export function validateFixture(items: TrialItem[]): void {
  const ids = items.map((item) => item.id);
  if (new Set(ids).size !== ids.length) {
    throw new Error("フィクスチャのIDが重複しています");
  }
  for (const area of trialAreas) {
    const count = items.filter((item) => item.area === area).length;
    if (count !== 2) {
      throw new Error(`フィクスチャの分類 ${area} が${count}件です（2件が必要です）`);
    }
  }
}

export function detectMutations(
  items: TrialItem[],
  root: string,
): { detected: string[]; missed: string[] } {
  const detected: string[] = [];
  const missed: string[] = [];
  for (const item of items) {
    if (item.mutation.quote === item.spec.quote) {
      throw new Error(`不正フィクスチャ: ${item.id} の変異が原文と同一です`);
    }
    const content = readRootFile(root, item.spec.file);
    if (content === undefined) {
      missed.push(item.id);
      continue;
    }
    const mutated = content.replace(item.spec.quote, item.mutation.quote);
    (mutated.includes(item.spec.quote) ? missed : detected).push(item.id);
  }
  return { detected, missed };
}

export function runTrial(root: string): TrialReport {
  const items = loadFixture(root);
  if (items.length === 0) {
    throw new Error("試行対象が0件です");
  }
  validateFixture(items);
  const contract = checkContractTable(items, root);
  const references = checkReferences(items, root);
  const mutations = detectMutations(items, root);
  const falsePositives = items.map((item) => item.id).filter((id) => contract.failed.includes(id));
  return { total: items.length, contract, references, mutations, falsePositives };
}

if (import.meta.main) {
  const root = path.resolve(import.meta.dirname, "..");
  const report = runTrial(root);
  const line = (label: string, ok: number, total: number) =>
    `${label}: ${ok}/${total}`;
  console.log(`[tenant-access-pilot] 対象 ${report.total}件`);
  console.log(
    line("契約表の一致", report.contract.passed.length, report.total),
  );
  console.log(
    line("参照の解決", report.references.resolved.length, report.total),
  );
  console.log(
    line("変異の検出", report.mutations.detected.length, report.total),
  );
  console.log(
    line("誤検知", report.falsePositives.length, report.total),
  );
  const failed = [
    ...report.contract.failed,
    ...report.references.missing,
    ...report.mutations.missed,
    ...report.falsePositives,
  ];
  if (failed.length > 0) {
    console.error(`不一致: ${[...new Set(failed)].join(", ")}`);
    process.exitCode = 1;
  } else {
    console.log("判定: 合格");
  }
}

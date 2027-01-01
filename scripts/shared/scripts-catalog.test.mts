import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const repoRoot = path.resolve(import.meta.dirname, "../..");
const scriptsDir = path.join(repoRoot, "scripts");
const catalogPath = path.join(repoRoot, ".agents", "references", "scripts-catalog.md");

function collectNonTestScriptFiles(dir: string, prefix = ""): string[] {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    if (entry.name === "__pycache__") {
      continue;
    }
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) {
      files.push(...collectNonTestScriptFiles(path.join(dir, entry.name), rel));
    } else if (
      entry.isFile() &&
      !entry.name.endsWith(".test.mts") &&
      !entry.name.endsWith(".test.mjs")
    ) {
      files.push(rel);
    }
  }
  return files.sort();
}

test("scripts-catalog.md は scripts/ 配下の非テストファイルと過不足・重複なく 1 対 1 一致する", () => {
  const actualFiles = collectNonTestScriptFiles(scriptsDir);
  const catalog = readFileSync(catalogPath, "utf8");
  const matches = [...catalog.matchAll(/\]\(\.\.\/\.\.\/scripts\/([^)#\s]+)\)/g)].map((m) => m[1]!);

  const seen = new Set<string>();
  const duplicates: string[] = [];
  for (const file of matches) {
    if (seen.has(file)) {
      duplicates.push(file);
    }
    seen.add(file);
  }
  assert.deepEqual(
    duplicates,
    [],
    `scripts-catalog.md に重複リンクがあります: ${duplicates.join(", ")}`,
  );

  const listedFiles = [...seen].sort();
  assert.deepEqual(listedFiles, actualFiles);
});

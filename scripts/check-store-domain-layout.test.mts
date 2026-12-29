import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { checkDomainLayout, TEMPORARY_EXEMPTIONS } from "./check-store-domain-layout.mts";

test("現行 backend/app/domain は一時免除19件を含め違反0件で通過する", () => {
  const repoRoot = path.resolve(import.meta.dirname, "..");
  const violations = checkDomainLayout(repoRoot);
  assert.deepEqual(violations, []);
});

test("一時免除リストは19件すべてに理由が記載されている", () => {
  const entries = Object.entries(TEMPORARY_EXEMPTIONS);
  assert.equal(entries.length, 19);
  for (const [file, reason] of entries) {
    assert.ok(reason.trim().length > 0, `${file} の免除理由が空です`);
  }
});

test("標準外ファイルとサブパッケージの新規追加を検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-test-"));
  try {
    const ctxDir = path.join(root, "backend/app/domain/sample");
    const subDir = path.join(ctxDir, "subpkg");
    mkdirSync(subDir, { recursive: true });
    writeFileSync(path.join(ctxDir, "__init__.py"), "");
    writeFileSync(path.join(ctxDir, "entities.py"), "");
    writeFileSync(path.join(ctxDir, "extra_topic.py"), "");
    writeFileSync(path.join(subDir, "nested.py"), "");

    const violations = checkDomainLayout(root, {});
    const files = violations.map((v) => v.file).sort();
    assert.deepEqual(files, [
      "backend/app/domain/sample/extra_topic.py",
      "backend/app/domain/sample/subpkg/nested.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("理由が空の一時免除は違反として検出する", () => {
  const root = mkdtempSync(path.join(tmpdir(), "domain-layout-reason-"));
  try {
    mkdirSync(path.join(root, "backend/app/domain/sample"), { recursive: true });
    const violations = checkDomainLayout(root, {
      "backend/app/domain/sample/extra.py": "   ",
    });
    assert.equal(violations.length, 1);
    assert.equal(violations[0]?.file, "backend/app/domain/sample/extra.py");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

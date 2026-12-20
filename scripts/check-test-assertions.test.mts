import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { test } from "node:test";
import { resolvePythonExe } from "./check-layers.mts";

const root = path.resolve(import.meta.dirname, "..");
const checker = path.join(root, "scripts", "check-test-assertions.py");

test("弱い監査件数アサーションを変数別名・否定・bool比較経由でも検出する", () => {
  const python = resolvePythonExe(root) ?? "python";
  const code = [
    "import importlib.util, sys",
    "spec = importlib.util.spec_from_file_location('assertion_checker', sys.argv[1])",
    "checker = importlib.util.module_from_spec(spec)",
    "sys.modules[spec.name] = checker",
    "spec.loader.exec_module(checker)",
    "weak = '\\n'.join([",
    "    'def test_weak(db):',",
    "    '    count = _audit_count(db)',",
    "    '    alias = count',",
    "    '    assert alias >= 1',",
    "    '    assert not (alias == 0)',",
    "    '    assert not (alias < 1)',",
    "    '    assert bool(alias) == True',",
    "])",
    "found = checker.scan_python_test_assertions('backend/tests/test_probe.py', weak)",
    "assert len([item for item in found if item.kind == 'audit-count-gte']) == 4, found",
    "strong = '\\n'.join([",
    "    'def test_strong(db):',",
    "    '    count = _audit_count(db)',",
    "    '    assert count == 3',",
    "    '    assert not count',",
    "    '    assert not (count != 0)',",
    "])",
    "found = checker.scan_python_test_assertions('backend/tests/test_probe.py', strong)",
    "assert not found, found",
  ].join("\n");
  const result = spawnSync(python, ["-B", "-X", "utf8", "-c", code, checker], {
    cwd: root,
    encoding: "utf8",
    timeout: 30_000,
  });
  assert.equal(result.status, 0, (result.stdout ?? "") + (result.stderr ?? ""));
});

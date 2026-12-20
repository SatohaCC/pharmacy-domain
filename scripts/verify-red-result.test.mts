import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import { resolvePythonExe, runCaptured } from "./check-layers.mts";
import { parseRedCommand, parseRedProbe, RED_FAILURE_SCOPE } from "./verify-red-result.mts";

const root = resolve(import.meta.dirname, "..");
const nodeid = "tests/test_probe.py::test_probe";

test("AC-01: pytest のテスト ID と期待する AssertionError 断片を取り出す", () => {
  assert.deepEqual(parseRedProbe(nodeid, "AssertionError: red proof"), { nodeid, message: "red proof" });
  assert.equal(parseRedProbe("tests/../test_probe.py::test_probe", "AssertionError: red proof"), null);
  assert.equal(parseRedProbe(nodeid, "AssertionError:"), null);
});

test("AC-01: 想定した失敗結果が短すぎる場合は受理しない", () => {
  assert.equal(parseRedProbe(nodeid, "AssertionError: too shy"), null);
  assert.deepEqual(parseRedProbe(nodeid, "AssertionError: too shy!"), { nodeid, message: "too shy!" });
});

test("AC-04: 再承認 SHA に実装変更が含まれていると失敗する", () => {
  const cwd = mkdtempSync(join(tmpdir(), "red-baseline-test-"));
  const git = (...args: string[]) => execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
  try {
    git("init", "-q");
    git("config", "user.name", "Red trial");
    git("config", "user.email", "red-trial@example.invalid");
    git("config", "core.hooksPath", ".unused-hooks");
    mkdirSync(join(cwd, "backend", "tests"), { recursive: true });
    const testPath = join(cwd, "backend", "tests", "test_probe.py");
    writeFileSync(testPath, "# 初回 Red\n");
    git("add", ".");
    git("commit", "-qm", "test: record Red");
    const initial = git("rev-parse", "HEAD");
    const check = () => {
      const module = pathToFileURL(join(root, "scripts", "check-red-freeze.mts")).href;
      const current = git("rev-parse", "HEAD");
      return runCaptured(process.execPath, ["--input-type=module", "-e",
        `import { verifyRedBaseline } from ${JSON.stringify(module)}; verifyRedBaseline(${JSON.stringify(initial)}, ${JSON.stringify(current)});`,
      ], cwd);
    };
    writeFileSync(testPath, "# 修正版 Red\n");
    git("commit", "-qam", "test: revise Red");
    assert.equal(check().status, 0);
    writeFileSync(join(cwd, "backend", "implementation.py"), "# 実装変更\n");
    git("add", ".");
    git("commit", "-qm", "fix: change implementation");
    const failure = check();
    assert.equal(failure.status, 1);
    assert.match(failure.output, /初回 Red からの実装変更/);
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
});

test("AC-01 AC-05: 承認したアサーション失敗だけを受け入れる", () => {
  const python = resolvePythonExe(root);
  assert.ok(python, "backend の依存をセットアップしてください");
  const cwd = mkdtempSync(join(tmpdir(), "red-pytest-test-"));
  try {
    mkdirSync(join(cwd, "tests"));
    const check = (source: string, scope: "suite" | "case" = "case") => {
      writeFileSync(join(cwd, "tests", "test_probe.py"), source);
      return runCaptured(python, ["-B", join(root, "scripts", "verify-red-pytest.py"), nodeid, "red proof", scope], cwd);
    };
    const red = "def test_probe():\n    assert False, 'red proof'\n";
    const valid = check(red);
    assert.equal(valid.status, 0, valid.output);
    assert.equal(check("def test_probe():\n    assert True\n").status, 1);
    assert.equal(check("def test_probe():\n    assert False, 'different reason'\n").status, 1);
    assert.equal(check("def test_probe():\n    raise RuntimeError('red proof')\n").status, 1);
    assert.equal(check("def test_probe(\n").status, 1);
    assert.equal(check("raise AssertionError('red proof')\n" + red).status, 1);
    assert.equal(check(red + "\ndef test_other():\n    assert False, 'another failure'\n", "suite").status, 1);
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
});

test("AC-01: Red の失敗再現は pre-push と必須ゲートで同じ suite 定義を使う", () => {
  assert.equal(RED_FAILURE_SCOPE, "suite");
});

test("AC-02: frontend / scripts の Red 実行コマンドを許可リストで解釈する", () => {
  assert.deepEqual(parseRedCommand("node --test scripts/check-example.test.mts"), {
    kind: "scripts", testPath: "scripts/check-example.test.mts",
  });
  assert.deepEqual(parseRedCommand("pnpm --filter frontend exec vitest run src/features/auth/api.test.ts"), {
    kind: "frontend-vitest", testPath: "frontend/src/features/auth/api.test.ts",
  });
  assert.deepEqual(parseRedCommand("pnpm -C frontend exec vitest run frontend/src/app/page.test.tsx"), {
    kind: "frontend-vitest", testPath: "frontend/src/app/page.test.tsx",
  });
  // シェル連結・任意コマンド・対象外パスは受理しない。
  assert.equal(parseRedCommand("node --test scripts/check-example.test.mts && rm -rf ."), null);
  assert.equal(parseRedCommand("pnpm test:scripts"), null);
  assert.equal(parseRedCommand("node --test scripts/run-git-hook.mts"), null);
  assert.equal(parseRedCommand("pnpm --filter frontend exec vitest run src/app/page.tsx"), null);
});

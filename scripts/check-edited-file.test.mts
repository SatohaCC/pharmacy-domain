import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const root = path.resolve(import.meta.dirname, "..");
const runner = path.join(root, "scripts", "check-edited-file.mts");

function runEditedFileHook(payload: unknown): {
  status: number | null;
  stdout: string;
  elapsedMs: number;
} {
  const startedAt = Date.now();
  const result = spawnSync(process.execPath, [runner], {
    cwd: root,
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30_000,
  });
  return {
    status: result.status,
    stdout: `${result.stdout ?? ""}${result.stderr ?? ""}`,
    elapsedMs: Date.now() - startedAt,
  };
}

test("編集直後のfrontendファイルは整形されlint違反が要約で返る", () => {
  const probe = path.join(root, "frontend", "src", "__edited_file_probe__.ts");
  try {
    writeFileSync(probe, "export const probeValue = 1;;\ndebugger;\n", "utf8");

    const result = runEditedFileHook({
      cwd: root,
      workspacePaths: [root],
      toolCall: { name: "edit_file", args: { Path: probe } },
    });

    assert.equal(result.status, 1, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.ts/);
    assert.match(result.stdout, /^- biome-lint: 違反あり[^\r\n]*noDebugger/m);
    assert.ok(result.elapsedMs < 2000, `elapsed ${result.elapsedMs}ms`);
    assert.equal(readFileSync(probe, "utf8").includes(";;"), false);
  } finally {
    rmSync(probe, { force: true });
  }
});

test("編集直後のbackendテストは弱いアサーションが要約で返る", () => {
  // pytest の収集対象（test_*.py）にならない名前で置き、並行実行中の収集と衝突させない。
  const probe = path.join(root, "backend", "tests", "edited_file_probe_fixture.py");
  try {
    writeFileSync(
      probe,
      "def test_probe(db) -> None:\n    assert _audit_count(db, 'action') >= 1\n",
      "utf8",
    );

    const result = runEditedFileHook({
      cwd: root,
      workspacePaths: [root],
      toolCall: { name: "write_file", args: { path: probe } },
    });

    assert.equal(result.status, 1, result.stdout);
    assert.match(result.stdout, /^- weak-assertions: 違反あり[^\r\n]*audit-count-gte/m);
    assert.ok(result.elapsedMs < 2000, `elapsed ${result.elapsedMs}ms`);
    assert.equal(readFileSync(probe, "utf8").includes('"action"'), true);
  } finally {
    rmSync(probe, { force: true });
  }
});

test("編集対象でないツール実行では対象なしの要約を返して成功する", () => {
  const result = runEditedFileHook({
    cwd: root,
    workspacePaths: [root],
    toolCall: { name: "run_command", args: { CommandLine: "git status" } },
  });

  assert.equal(result.status, 0);
  assert.match(result.stdout, /対象外|対象なし/);
});

test("AC-01: 例外・不正ペイロードでは成功表示せず非ゼロで終わる", () => {
  const result = spawnSync(process.execPath, [runner], {
    cwd: root,
    input: "{not-json",
    encoding: "utf8",
    timeout: 30_000,
  });
  assert.notEqual(result.status, 0, `${result.stdout}${result.stderr}`);
});

test("AC-02: 対象外ツール実行は従来どおり成功する", () => {
  const result = runEditedFileHook({
    cwd: root,
    workspacePaths: [root],
    toolCall: { name: "run_command", args: { CommandLine: "git status" } },
  });
  assert.equal(result.status, 0);
  assert.match(result.stdout, /対象外|対象なし/);
});

test("AC-03: ツール名や編集対象を特定できないペイロードは失敗する", () => {
  for (const payload of [
    { cwd: root },
    { cwd: root, toolCall: { name: "edit_file", args: {} } },
  ]) {
    const result = runEditedFileHook(payload);
    assert.notEqual(result.status, 0, result.stdout);
    assert.match(result.stdout, /失敗/);
  }
});

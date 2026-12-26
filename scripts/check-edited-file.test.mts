import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { extractEditedFilePath } from "./check-edited-file.mts";

const root = path.resolve(import.meta.dirname, "..");
const runner = path.join(root, "scripts", "check-edited-file.mts");

function runEditedFileHook(payload: unknown): {
  status: number | null;
  stdout: string;
} {
  const result = spawnSync(process.execPath, [runner], {
    cwd: root,
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30_000,
  });
  return {
    status: result.status,
    stdout: `${result.stdout ?? ""}${result.stderr ?? ""}`,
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

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.ts/);
    assert.match(result.stdout, /^- biome-lint: 違反あり[^\r\n]*noDebugger/m);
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

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /^- weak-assertions: 違反あり[^\r\n]*audit-count-gte/m);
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

test("編集ペイロードから対象ファイルを取り出す", () => {
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "edit_file", args: { Path: "frontend/a.ts" } } }),
    "frontend/a.ts",
  );
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "write_file", args: { path: "backend/a.py" } } }),
    "backend/a.py",
  );
  assert.equal(
    extractEditedFilePath({
      toolCall: { name: "edit_file", args: { TargetFile: "scripts/a.ts" } },
    }),
    "scripts/a.ts",
  );
  assert.equal(
    extractEditedFilePath({
      toolCall: { name: "edit_file", args: { file_path: "frontend/b.ts" } },
    }),
    "frontend/b.ts",
  );
  assert.equal(
    extractEditedFilePath({ tool_input: { file_path: "backend/b.py" } }),
    "backend/b.py",
  );
  assert.equal(extractEditedFilePath({ toolCall: { name: "run_command", args: {} } }), undefined);
  assert.equal(extractEditedFilePath(null), undefined);
  assert.equal(extractEditedFilePath("frontend/a.ts"), undefined);
});

test("編集直後のscripts配下のmtsファイルはBiomeで整形されlint違反が要約で返る", () => {
  // *.test.mts にしないことで node --test の収集と衝突させない。
  const probe = path.join(root, "scripts", "__edited_file_probe__.mts");
  try {
    writeFileSync(probe, "export const probeValue = 1;;\ndebugger;\n", "utf8");

    const result = runEditedFileHook({
      cwd: root,
      workspacePaths: [root],
      toolCall: { name: "edit_file", args: { Path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.mts/);
    assert.match(result.stdout, /^- biome-lint: 違反あり[^\r\n]*noDebugger/m);
    assert.equal(readFileSync(probe, "utf8").includes(";;"), false);
  } finally {
    rmSync(probe, { force: true });
  }
});

test("編集直後のscripts配下のpyファイルはRuffのみ実行されweak-assertionsは動かない", () => {
  const probe = path.join(root, "scripts", "__edited_file_probe__.py");
  try {
    writeFileSync(probe, "import os\nvalue={'a':1}\n", "utf8");

    const result = runEditedFileHook({
      cwd: root,
      workspacePaths: [root],
      toolCall: { name: "write_file", args: { path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.py/);
    assert.match(result.stdout, /^- ruff-format: 整形しました/m);
    assert.match(result.stdout, /^- ruff-check: 違反あり[^\r\n]*F401/m);
    assert.doesNotMatch(result.stdout, /weak-assertions/);
    assert.equal(readFileSync(probe, "utf8"), 'import os\n\nvalue = {"a": 1}\n');
  } finally {
    rmSync(probe, { force: true });
  }
});

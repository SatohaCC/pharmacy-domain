import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmdirSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { extractEditedFilePath } from "./check-edited-file.mts";

const root = path.resolve(import.meta.dirname, "..");
const runner = path.join(root, "scripts", "check-edited-file.mts");

function runEditedFileHook(
  cwd: string,
  payload: unknown,
): {
  status: number | null;
  stdout: string;
} {
  const result = spawnSync(process.execPath, [runner], {
    cwd,
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30_000,
  });
  return {
    status: result.status,
    stdout: `${result.stdout ?? ""}${result.stderr ?? ""}`,
  };
}

/** 実作業ツリーへの書き込みと並列テスト競合を防ぐため、一時 Git リポジトリで実行する。 */
function withTempRepo(run: (tempRoot: string) => void): void {
  const tmpBase = realpathSync(os.tmpdir());
  const tempRoot = realpathSync(mkdtempSync(path.join(tmpBase, "edited-file-test-")));
  const venvLink = path.join(tempRoot, "backend", ".venv");
  const frontendNodeModules = path.join(tempRoot, "frontend", "node_modules");
  const biomeScopeDir = path.join(frontendNodeModules, "@biomejs");
  const biomeLink = path.join(biomeScopeDir, "biome");
  const linkType = process.platform === "win32" ? "junction" : "dir";
  try {
    execFileSync("git", ["-C", tempRoot, "init", "--quiet", "--initial-branch=main"], {
      encoding: "utf8",
    });

    for (const dir of ["frontend/src", "backend/tests", "scripts"]) {
      mkdirSync(path.join(tempRoot, dir), { recursive: true });
    }
    for (const rel of [
      "ruff.toml",
      "backend/pyproject.toml",
      "frontend/biome.json",
      "scripts/biome.json",
      "scripts/check-test-assertions.py",
      ".agents/config/assertions.config.json",
    ]) {
      const dest = path.join(tempRoot, rel);
      mkdirSync(path.dirname(dest), { recursive: true });
      cpSync(path.join(root, rel), dest);
    }
    cpSync(path.join(root, "frontend", "config"), path.join(tempRoot, "frontend", "config"), {
      recursive: true,
    });

    const realVenv = path.join(root, "backend", ".venv");
    assert.equal(existsSync(realVenv), true, "backend の仮想環境が存在すること");
    symlinkSync(realVenv, venvLink, linkType);

    // node_modules 全体ではなく biome パッケージだけをリンクする（pnpm の相対リンクを壊さないため）。
    mkdirSync(biomeScopeDir, { recursive: true });
    const realBiome = path.join(root, "frontend", "node_modules", "@biomejs", "biome");
    assert.equal(existsSync(realBiome), true, "frontend の @biomejs/biome が存在すること");
    symlinkSync(realBiome, biomeLink, linkType);

    run(tempRoot);
  } finally {
    assert.equal(path.dirname(tempRoot), tmpBase);
    for (const linkPath of [venvLink, biomeLink, biomeScopeDir, frontendNodeModules]) {
      try {
        rmdirSync(linkPath);
      } catch {
        // 作成前に失敗したリンクはそのまま無視する。
      }
    }
    rmSync(tempRoot, { recursive: true, force: true });
  }
}

test("編集直後のfrontendファイルは整形されlint違反が要約で返る", () => {
  withTempRepo((tempRoot) => {
    const probe = path.join(tempRoot, "frontend", "src", "__edited_file_probe__.ts");
    writeFileSync(probe, "export const probeValue = 1;;\ndebugger;\n", "utf8");

    const result = runEditedFileHook(tempRoot, {
      cwd: tempRoot,
      workspacePaths: [tempRoot],
      toolCall: { name: "edit_file", args: { Path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.ts/);
    assert.match(result.stdout, /^- biome-lint: 違反あり[^\r\n]*noDebugger/m);
    assert.equal(readFileSync(probe, "utf8").includes(";;"), false);
  });
});

test("編集直後のbackendテストは弱いアサーションが要約で返る", () => {
  withTempRepo((tempRoot) => {
    // pytest の収集対象（test_*.py）にならない名前で置き、将来の収集と衝突させない。
    const probe = path.join(tempRoot, "backend", "tests", "edited_file_probe_fixture.py");
    writeFileSync(
      probe,
      "def test_probe(db) -> None:\n    assert _audit_count(db, 'action') >= 1\n",
      "utf8",
    );

    const result = runEditedFileHook(tempRoot, {
      cwd: tempRoot,
      workspacePaths: [tempRoot],
      toolCall: { name: "write_file", args: { path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /^- weak-assertions: 違反あり[^\r\n]*audit-count-gte/m);
    assert.equal(readFileSync(probe, "utf8").includes('"action"'), true);
  });
});

test("編集対象でないツール実行では対象なしの要約を返して成功する", () => {
  const result = runEditedFileHook(root, {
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
  withTempRepo((tempRoot) => {
    const probe = path.join(tempRoot, "scripts", "__edited_file_probe__.mts");
    writeFileSync(probe, "export const probeValue = 1;;\ndebugger;\n", "utf8");

    const result = runEditedFileHook(tempRoot, {
      cwd: tempRoot,
      workspacePaths: [tempRoot],
      toolCall: { name: "edit_file", args: { Path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.mts/);
    assert.match(result.stdout, /^- biome-lint: 違反あり[^\r\n]*noDebugger/m);
    assert.equal(readFileSync(probe, "utf8").includes(";;"), false);
  });
});

test("編集直後のscripts配下のpyファイルはRuffのみ実行されweak-assertionsは動かない", () => {
  withTempRepo((tempRoot) => {
    const probe = path.join(tempRoot, "scripts", "__edited_file_probe__.py");
    writeFileSync(probe, "import os\nvalue={'a':1}\n", "utf8");

    const result = runEditedFileHook(tempRoot, {
      cwd: tempRoot,
      workspacePaths: [tempRoot],
      toolCall: { name: "write_file", args: { path: probe } },
    });

    assert.equal(result.status, 0, result.stdout);
    assert.match(result.stdout, /__edited_file_probe__\.py/);
    assert.match(result.stdout, /^- ruff-format: 整形しました/m);
    assert.match(result.stdout, /^- ruff-check: 違反あり[^\r\n]*F401/m);
    assert.doesNotMatch(result.stdout, /weak-assertions/);
    assert.equal(readFileSync(probe, "utf8"), 'import os\n\nvalue = {"a": 1}\n');
  });
});

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  utimesSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import {
  extractDiagnosticSnippet,
  parseGitStatusPaths,
  parseGitStatusPathsZ,
  planPreCommitSteps,
  runPnpmScript,
  selectChangedSteps,
  selectPrePushSteps,
  summarizeStepOutput,
} from "./check-layers.mts";

const stepIds = (steps: readonly { id: string }[]): string[] => steps.map((step) => step.id);

test("pre-commitプランは対象領域だけを高速に検査しdocs検査はdocs変更時のみ含む", () => {
  const steps = planPreCommitSteps([
    "frontend/src/app/page.tsx",
    "backend/app/domain/model.py",
    "backend/tests/test_sample.py",
    "docs/pharmacy/README.md",
    "README.md",
  ]);
  assert.deepEqual(stepIds(steps), [
    "local-paths",
    "biome-check",
    "ruff-check",
    "weak-assertions",
    "docs",
  ]);
  assert.doesNotMatch(stepIds(steps).join(","), /typecheck|pytest|vitest|format/);

  assert.deepEqual(stepIds(planPreCommitSteps(["README.md"])), ["local-paths"]);
  assert.deepEqual(stepIds(planPreCommitSteps([])), ["local-paths"]);
  assert.deepEqual(
    stepIds(
      planPreCommitSteps([
        ".agents/skills/domain-glossary-sync/scripts/check-glossary-sync.py",
        "scripts/shared/check-layers.mts",
      ]),
    ),
    ["local-paths", "biome-check", "ruff-check"],
  );
});

test("変更一式コマンドは既存Scriptへの委譲と変更領域に応じたテスト選択を行う", () => {
  const backendSteps = selectChangedSteps(["backend/app/domain/model.py"]);
  assert.deepEqual(stepIds(backendSteps), ["ruff-check", "typecheck", "test-backend", "docs"]);
  assert.equal(
    backendSteps.some((step) => step.id === "format" || step.script === "format"),
    false,
  );
  assert.deepEqual(
    backendSteps.filter((step) => step.kind === "pnpm-script").map((step) => step.script),
    ["typecheck", "test:backend", "check:docs"],
  );

  const frontendSteps = selectChangedSteps(["frontend/src/app/page.tsx"]);
  assert.equal(stepIds(frontendSteps).includes("biome-check"), true);
  assert.equal(stepIds(frontendSteps).includes("test-frontend"), true);
  assert.equal(stepIds(frontendSteps).includes("test-backend"), false);

  const scriptsSteps = selectChangedSteps(["package.json"]);
  assert.equal(stepIds(scriptsSteps).includes("test-scripts"), true);

  const docsOnly = selectChangedSteps(["docs/pharmacy/README.md"]);
  assert.deepEqual(stepIds(docsOnly), ["typecheck", "docs"]);

  const unknown = selectChangedSteps(null);
  assert.deepEqual(stepIds(unknown), [
    "biome-check",
    "ruff-check",
    "typecheck",
    "test-scripts",
    "test-backend",
    "test-frontend",
    "docs",
  ]);
});

test("pre-pushは型検査と変更領域のテストだけを選び、判定不能時は全部選ぶ", () => {
  assert.deepEqual(stepIds(selectPrePushSteps(["backend/app/domain/model.py"])), [
    "typecheck",
    "test-backend",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps(["frontend/src/app/page.tsx"])), [
    "typecheck",
    "test-frontend",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps(["scripts/shared/check-layers.mts"])), [
    "typecheck",
    "test-scripts",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps([])), ["typecheck"]);
  assert.deepEqual(stepIds(selectPrePushSteps(null)), [
    "typecheck",
    "test-scripts",
    "test-backend",
    "test-frontend",
  ]);
});

test("git status出力から変更パスを取り出す", () => {
  const output = [
    " M backend/app/domain/model.py",
    "?? scripts/new-check.mts",
    "R  src/old.ts -> frontend/src/new.ts",
    "",
  ].join("\n");
  assert.deepEqual(parseGitStatusPaths(output), [
    "backend/app/domain/model.py",
    "scripts/new-check.mts",
    "frontend/src/new.ts",
  ]);
});

test("git status -z 出力から引用・改行区切りに依存せず変更パスを取り出す", () => {
  const output = [
    "R  frontend/src/new.ts",
    "frontend/src/old.ts",
    "?? frontend/src/new-dir/example.ts",
    " M backend/a b.py",
    "",
  ].join("\0");
  assert.deepEqual(parseGitStatusPathsZ(output), [
    "frontend/src/new.ts",
    "frontend/src/new-dir/example.ts",
    "backend/a b.py",
  ]);
});

test("検査出力の要約は診断行に絞られ長大な生ログにならない", () => {
  const output = [
    "$ pnpm lint:backend",
    "[ELIFECYCLE] Command failed with exit code 1.",
    "backend/tests/test_sample.py:3:5: F401 `os` imported but unused",
    "Found 1 error.",
    "x".repeat(400),
  ].join("\n");
  const summary = summarizeStepOutput(output, path.resolve("..", "repo"));
  assert.match(summary, /test_sample\.py:3:5: F401/);
  assert.doesNotMatch(summary, /ELIFECYCLE/);
  assert.ok(summary.length <= 260, `summary too long: ${summary.length}`);
});

test("CI・変更一式が単一定義を参照し廃止済みフック設定が残っていない", () => {
  const root = path.resolve(import.meta.dirname, "../..");
  const read = (rel: string) => readFileSync(path.join(root, rel), "utf8");

  // AC-04 の連鎖証跡: CI は pnpm check を実行し、その be-lint は弱いアサーション検査を含む。
  assert.match(read(".github/workflows/ci.yml"), /run: pnpm check/);
  const packageJson = JSON.parse(read("package.json")) as {
    scripts: Record<string, string>;
  };
  assert.match(packageJson.scripts.check ?? "", /pnpm lint:backend/);
  assert.match(packageJson.scripts["lint:backend"] ?? "", /scripts\/backend\/lint-backend\.mts/);
  assert.match(read("scripts/backend/lint-backend.mts"), /check-test-assertions\.py/);

  // 変更一式コマンドはツール名を直接持たず、既存 Script へ委譲する単一の定義である。
  assert.match(packageJson.scripts["check:changed"] ?? "", /check-layers\.mts changed/);
  assert.doesNotMatch(
    packageJson.scripts["check:changed"] ?? "",
    /\bbiome\b|\bruff\b|\btsc\b|\bmypy\b/,
  );

  // PostToolUse の編集直後フック設定は廃止済み。
  assert.equal(existsSync(path.join(root, ".agents", "hooks.json")), false);
});

test("runPnpmScript は不正なスクリプト名を拒否する", () => {
  assert.throws(() => runPnpmScript(path.resolve(".."), "check && whoami"), /不正な/);
});

test("extractDiagnosticSnippet は pnpm ラッパーと ANSI を除外しワークスペースパスを伏せる", () => {
  const root = path.resolve("..", "repo");
  const slashRoot = root.replaceAll("\\", "/");
  const esc = String.fromCharCode(27);
  const directSnippet = extractDiagnosticSnippet(
    [
      "Error: ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL",
      "[ELIFECYCLE] Command failed with exit code 1.",
      `${esc}[31m${slashRoot}/frontend/src/main.ts(3,1): error TS5033: Could not write file.${esc}[0m`,
    ].join("\n"),
    root,
  );
  assert.match(directSnippet ?? "", /<workspace>\/frontend\/src\/main\.ts\(3,1\): error TS5033/);
  assert.equal((directSnippet ?? "").includes("ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL"), false);
  assert.equal((directSnippet ?? "").includes("ELIFECYCLE"), false);
  assert.equal((directSnippet ?? "").includes(esc), false);
  assert.equal((directSnippet ?? "").includes(slashRoot), false);
});

test("extractDiagnosticSnippet は Ruff 接頭辞の誤マッチで TAP ヘッダ等を拾わない", () => {
  const root = path.resolve("..", "repo");
  const tapFailure = [
    "TAP version 13",
    "# Subtest: reports a failure",
    "not ok 1 - reports a failure",
    "  ---",
    "  duration_ms: 1.23",
    "  ...",
    "AssertionError: expected 1 to equal 2",
  ].join("\n");

  const tapSnippet = extractDiagnosticSnippet(tapFailure, root);
  assert.equal(tapSnippet, "not ok 1 - reports a failure | AssertionError: expected 1 to equal 2");

  const ruffSnippet = extractDiagnosticSnippet(
    "F401 [*] `os` imported but unused\nTID251 Banned import",
    root,
  );
  assert.equal(ruffSnippet, "F401 [*] `os` imported but unused | TID251 Banned import");
});

test("pre-commitプランは削除のみの変更で内容ステップを計画しない", () => {
  assert.deepEqual(stepIds(planPreCommitSteps([])), ["local-paths"]);
  assert.equal(
    stepIds(planPreCommitSteps(["backend/tests/test_new.py"])).includes("weak-assertions"),
    true,
  );
});

test("AC-03: pre-commitプランはOKF設定ファイルの変更のみでもdocs検査を含む", () => {
  assert.equal(
    stepIds(planPreCommitSteps([".agents/project/config/okf.config.json"])).includes("docs"),
    true,
    "okf.config.json の変更のみで docs ステップが計画されること",
  );
  assert.equal(
    stepIds(planPreCommitSteps([".agents/project/config/okf-migration-targets.json"])).includes(
      "docs",
    ),
    true,
    "okf-migration-targets.json の変更のみで docs ステップが計画されること",
  );
});

/** LF に正規化してファイルを複製する（Windows の CRLF による無関係な Biome 違反を防ぐ）。 */
function copyFileAsLf(src: string, dest: string): void {
  mkdirSync(path.dirname(dest), { recursive: true });
  const content = readFileSync(src, "utf8").replaceAll("\r\n", "\n");
  writeFileSync(dest, content, "utf8");
}

/** Git index ファイルのバイト列を返す（stat キャッシュの書き戻しを検出するため）。 */
function readIndexBytes(root: string): Buffer {
  return readFileSync(path.join(root, ".git", "index"));
}

/** 追跡済みクリーンなファイルの mtime だけをずらし、index の stat 情報を古くする。 */
function makeIndexStatStale(filePath: string): void {
  const stale = new Date(Date.now() - 60_000);
  utimesSync(filePath, stale, stale);
}

/**
 * check:changed の読み取り専用性を検証するための隔離された一時 Git リポジトリを作成する。
 * 実リポジトリの check-layers.mts / Biome / Ruff と package.json を基盤にし、
 * テスト外の重いステップだけを軽量スタブに置き換える。
 */
function createCheckChangedSandbox(): {
  root: string;
  formatMarkerPath: string;
  git: (...args: string[]) => string;
  runCheckChanged: () => { status: number | null; output: string };
  cleanup: () => void;
} {
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const root = mkdtempSync(path.join(os.tmpdir(), "check-changed-readonly-"));
  const formatMarkerPath = path.join(root, ".test-stubs", "format-called.txt");

  const git = (...args: string[]) =>
    execFileSync(
      "git",
      ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", ...args],
      { encoding: "utf8" },
    ).trim();

  git("init", "--quiet", "--initial-branch=main");
  git("config", "--local", "core.autocrlf", "false");
  git("config", "--local", "commit.gpgSign", "false");

  // 対象スクリプトとリンター設定を LF 正規化して配置する。
  for (const rel of [
    "scripts/shared/check-layers.mts",
    "scripts/shared/tool-runner.mts",
    "scripts/biome.json",
    "frontend/biome.json",
    "ruff.toml",
    "backend/pyproject.toml",
  ]) {
    copyFileAsLf(path.join(sourceRoot, rel), path.join(root, rel));
  }
  cpSync(path.join(sourceRoot, "frontend", "config"), path.join(root, "frontend", "config"), {
    recursive: true,
  });

  // 実リポジトリの Biome と Python 仮想環境をリンクする。
  const biomeLinkDir = path.join(root, "frontend", "node_modules", "@biomejs");
  mkdirSync(biomeLinkDir, { recursive: true });
  symlinkSync(
    path.join(sourceRoot, "frontend", "node_modules", "@biomejs", "biome"),
    path.join(biomeLinkDir, "biome"),
    process.platform === "win32" ? "junction" : "dir",
  );
  const realVenv = path.join(sourceRoot, "backend", ".venv");
  if (existsSync(realVenv)) {
    symlinkSync(
      realVenv,
      path.join(root, "backend", ".venv"),
      process.platform === "win32" ? "junction" : "dir",
    );
  }

  // 最小のワークスペース構成とダミーソースを配置する。
  writeFileSync(path.join(root, "pnpm-workspace.yaml"), 'packages:\n  - "frontend"\n', "utf8");
  mkdirSync(path.join(root, "frontend", "src"), { recursive: true });
  writeFileSync(path.join(root, "frontend", "src", "ok.ts"), "export const ok = 1;\n", "utf8");
  writeFileSync(
    path.join(root, "frontend", "package.json"),
    `${JSON.stringify(
      {
        name: "frontend",
        private: true,
        scripts: {
          lint: "node node_modules/@biomejs/biome/bin/biome check .",
          format: "node node_modules/@biomejs/biome/bin/biome check --write .",
          typecheck: "node ../scripts/../.test-stubs/noop.mjs",
          test: "node ../scripts/../.test-stubs/noop.mjs",
        },
      },
      null,
      2,
    )}\n`,
    "utf8",
  );
  mkdirSync(path.join(root, "backend", "app"), { recursive: true });
  writeFileSync(path.join(root, "backend", "app", "__init__.py"), "", "utf8");

  // テスト用スタブ（scripts/ 外に配置して Biome 対象への混入を防ぐ）。
  mkdirSync(path.join(root, ".test-stubs"), { recursive: true });
  writeFileSync(path.join(root, ".test-stubs", "noop.mjs"), "process.exit(0);\n", "utf8");
  // format が呼ばれた場合に呼び出し痕跡を残し、実際に scripts/ を自動修正するスタブ。
  writeFileSync(
    path.join(root, ".test-stubs", "run-format.mjs"),
    [
      'import { spawnSync } from "node:child_process";',
      'import { writeFileSync } from "node:fs";',
      'import path from "node:path";',
      'const root = path.resolve(import.meta.dirname, "..");',
      'writeFileSync(path.join(root, ".test-stubs", "format-called.txt"), "called\\n", "utf8");',
      'const biome = path.join(root, "frontend", "node_modules", "@biomejs", "biome", "bin", "biome");',
      'const res = spawnSync(process.execPath, [biome, "check", "--write", "."], {',
      '  cwd: path.join(root, "scripts"),',
      '  stdio: "inherit",',
      "});",
      "process.exit(res.status ?? 1);",
      "",
    ].join("\n"),
    "utf8",
  );

  // 実リポジトリの package.json をベースに、重いテスト・型・文書ステップのみ軽量化する。
  const sourcePkg = JSON.parse(readFileSync(path.join(sourceRoot, "package.json"), "utf8")) as {
    scripts: Record<string, string>;
  };
  const sandboxPkg = {
    name: "check-changed-sandbox",
    private: true,
    scripts: {
      ...sourcePkg.scripts,
      format: "node .test-stubs/run-format.mjs",
      "format:frontend": "node .test-stubs/run-format.mjs",
      "format:backend": "node .test-stubs/run-format.mjs",
      "format:scripts": "node .test-stubs/run-format.mjs",
      "lint:frontend": "pnpm --filter frontend lint",
      "lint:backend": "node .test-stubs/noop.mjs",
      typecheck: "node .test-stubs/noop.mjs",
      "test:scripts": "node .test-stubs/noop.mjs",
      "test:backend": "node .test-stubs/noop.mjs",
      "test:frontend": "node .test-stubs/noop.mjs",
      "check:docs": "node .test-stubs/noop.mjs",
    },
  };
  writeFileSync(
    path.join(root, "package.json"),
    `${JSON.stringify(sandboxPkg, null, 2)}\n`,
    "utf8",
  );
  writeFileSync(
    path.join(root, ".gitignore"),
    "frontend/node_modules/\nbackend/.venv/\n.test-stubs/format-called.txt\n",
    "utf8",
  );

  // 初期ファイルを作成して初期コミットを行う。
  writeFileSync(path.join(root, "scripts", "tracked.mts"), "export const tracked = 1;\n", "utf8");
  writeFileSync(path.join(root, "scripts", "partial.mts"), "export const partial = 0;\n", "utf8");
  git("add", ".");
  git("commit", "-m", "chore: initial sandbox");

  const runCheckChanged = () => {
    const result = spawnSync(
      process.execPath,
      [path.join(root, "scripts", "shared", "check-layers.mts"), "changed"],
      { cwd: root, encoding: "utf8", timeout: 60_000 },
    );
    const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
    return { status: result.status, output };
  };

  const cleanup = () => {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  };

  return { root, formatMarkerPath, git, runCheckChanged, cleanup };
}

test("AC-01/AC-02: 追跡済み・未追跡・部分ステージが混在し未整形があるとき、ファイルとindexを変更せず対象と原因を示して失敗する", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    const trackedPath = path.join(sandbox.root, "scripts", "tracked.mts");
    const partialPath = path.join(sandbox.root, "scripts", "partial.mts");
    const untrackedPath = path.join(sandbox.root, "scripts", "untracked.mts");

    // 追跡済みファイル: 未整形の差分を作る。
    const trackedBefore = "export const   tracked=1\n";
    writeFileSync(trackedPath, trackedBefore, "utf8");

    // 部分ステージファイル: index には整形済みを載せ、作業ツリーに未整形を残す。
    writeFileSync(partialPath, "export const partial = 1;\n", "utf8");
    sandbox.git("add", "scripts/partial.mts");
    const partialBefore = "export const   partial=2\n";
    writeFileSync(partialPath, partialBefore, "utf8");

    // 未追跡ファイル: 未整形で新規作成する。
    const untrackedBefore = "export const   untracked=3\n";
    writeFileSync(untrackedPath, untrackedBefore, "utf8");

    const stageBefore = sandbox.git("ls-files", "--stage");
    const cachedDiffBefore = sandbox.git("diff", "--cached");
    makeIndexStatStale(path.join(sandbox.root, "frontend", "src", "ok.ts"));
    const indexBefore = readIndexBytes(sandbox.root);

    const result = sandbox.runCheckChanged();

    // 整形違反を自動修正せず非ゼロ終了すること。
    assert.notEqual(result.status, 0, `未整形があるのに成功した: ${result.output}`);
    assert.equal(
      existsSync(sandbox.formatMarkerPath),
      false,
      "check:changed が自動整形コマンドを起動してはならない",
    );

    // ソース内容と Git index が一切変更されていないこと。
    assert.equal(readFileSync(trackedPath, "utf8"), trackedBefore);
    assert.equal(readFileSync(partialPath, "utf8"), partialBefore);
    assert.equal(readFileSync(untrackedPath, "utf8"), untrackedBefore);
    assert.equal(sandbox.git("ls-files", "--stage"), stageBefore);
    assert.equal(sandbox.git("diff", "--cached"), cachedDiffBefore);
    assert.deepEqual(
      readIndexBytes(sandbox.root),
      indexBefore,
      "stat 情報を古くした状態でも検査中に Git index が書き換えられてはならない",
    );

    // 対象と原因が分かる形で出力されること。
    assert.match(
      result.output,
      /tracked\.mts|partial\.mts|untracked\.mts/,
      `対象ファイル名が出力に含まれない: ${result.output}`,
    );
    assert.match(
      result.output,
      /format|lint|整形|Biome/i,
      `失敗原因が出力に含まれない: ${result.output}`,
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-01: 追跡済み・未追跡・部分ステージが混在しすべて整形済みのとき、成功しファイルとindexを変更しない", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    const trackedPath = path.join(sandbox.root, "scripts", "tracked.mts");
    const partialPath = path.join(sandbox.root, "scripts", "partial.mts");
    const untrackedPath = path.join(sandbox.root, "scripts", "untracked.mts");

    const trackedBefore = "export const tracked = 2;\n";
    writeFileSync(trackedPath, trackedBefore, "utf8");

    writeFileSync(partialPath, "export const partial = 1;\n", "utf8");
    sandbox.git("add", "scripts/partial.mts");
    const partialBefore = "export const partial = 2;\n";
    writeFileSync(partialPath, partialBefore, "utf8");

    const untrackedBefore = "export const untracked = 3;\n";
    writeFileSync(untrackedPath, untrackedBefore, "utf8");

    const stageBefore = sandbox.git("ls-files", "--stage");
    const cachedDiffBefore = sandbox.git("diff", "--cached");
    makeIndexStatStale(path.join(sandbox.root, "frontend", "src", "ok.ts"));
    const indexBefore = readIndexBytes(sandbox.root);

    const result = sandbox.runCheckChanged();

    assert.equal(result.status, 0, `整形済みなのに失敗した: ${result.output}`);
    assert.equal(
      existsSync(sandbox.formatMarkerPath),
      false,
      "成功時も自動整形コマンドを起動してはならない",
    );
    assert.equal(readFileSync(trackedPath, "utf8"), trackedBefore);
    assert.equal(readFileSync(partialPath, "utf8"), partialBefore);
    assert.equal(readFileSync(untrackedPath, "utf8"), untrackedBefore);
    assert.equal(sandbox.git("ls-files", "--stage"), stageBefore);
    assert.equal(sandbox.git("diff", "--cached"), cachedDiffBefore);
    assert.deepEqual(
      readIndexBytes(sandbox.root),
      indexBefore,
      "成功時も stat 情報を古くした状態で Git index が書き換えられてはならない",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02: 新規ディレクトリ内の未追跡ファイルが個別に対象となり未整形を報告する", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    const targetPath = path.join(sandbox.root, "frontend", "src", "new-dir", "example.ts");
    mkdirSync(path.dirname(targetPath), { recursive: true });
    const before = "export const   example=1\n";
    writeFileSync(targetPath, before, "utf8");

    const result = sandbox.runCheckChanged();

    assert.notEqual(
      result.status,
      0,
      `未追跡ディレクトリ配下の未整形を検出できなかった: ${result.output}`,
    );
    assert.match(
      result.output,
      /new-dir[/\\]example\.ts/,
      `対象ファイル名が出力に含まれない: ${result.output}`,
    );
    assert.equal(readFileSync(targetPath, "utf8"), before);
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02: ハイフンで始まるファイル名をオプションではなく対象として検査する", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    writeFileSync(
      path.join(sandbox.root, "frontend", "-hyphen.ts"),
      "export const hyphen = 1;\n",
      "utf8",
    );
    writeFileSync(
      path.join(sandbox.root, "scripts", "-hyphen.mts"),
      "export const hyphen = 1;\n",
      "utf8",
    );

    const result = sandbox.runCheckChanged();

    assert.equal(result.status, 0, `ハイフン始まりの整形済みファイルで失敗した: ${result.output}`);
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02/INV-T1: Ruff の整形・lint 違反を非ゼロで報告し Python ファイルを変更しない", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    const unformattedPath = path.join(sandbox.root, "backend", "app", "unformatted.py");
    const unformattedBefore = "value=1\n";
    writeFileSync(unformattedPath, unformattedBefore, "utf8");

    const formatResult = sandbox.runCheckChanged();

    assert.notEqual(formatResult.status, 0, `Ruff 整形違反なのに成功した: ${formatResult.output}`);
    assert.match(
      formatResult.output,
      /unformatted\.py/,
      `対象ファイル名が出力に含まれない: ${formatResult.output}`,
    );
    assert.match(
      formatResult.output,
      /File would be reformatted/,
      `整形違反の原因が出力に含まれない: ${formatResult.output}`,
    );
    assert.equal(readFileSync(unformattedPath, "utf8"), unformattedBefore);
    rmSync(unformattedPath);

    const unusedPath = path.join(sandbox.root, "backend", "app", "unused_import.py");
    const unusedBefore = "import os\n";
    writeFileSync(unusedPath, unusedBefore, "utf8");

    const lintResult = sandbox.runCheckChanged();

    assert.notEqual(lintResult.status, 0, `Ruff lint 違反なのに成功した: ${lintResult.output}`);
    assert.match(
      lintResult.output,
      /unused_import\.py/,
      `対象ファイル名が出力に含まれない: ${lintResult.output}`,
    );
    assert.match(
      lintResult.output,
      /F401/,
      `lint 違反の原因が出力に含まれない: ${lintResult.output}`,
    );
    assert.equal(readFileSync(unusedPath, "utf8"), unusedBefore);
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02: 差分なしおよび文書のみ変更では全体整形を起動しない", () => {
  const sandbox = createCheckChangedSandbox();
  try {
    // 差分なしの状態。
    const cleanResult = sandbox.runCheckChanged();
    assert.equal(cleanResult.status, 0, `差分なしで失敗した: ${cleanResult.output}`);
    assert.equal(
      existsSync(sandbox.formatMarkerPath),
      false,
      "差分なしで全体整形を起動してはならない",
    );

    // 文書のみ変更の状態。
    mkdirSync(path.join(sandbox.root, "docs"), { recursive: true });
    writeFileSync(path.join(sandbox.root, "docs", "sample.md"), "# sample\n", "utf8");
    const docsResult = sandbox.runCheckChanged();
    assert.equal(docsResult.status, 0, `文書のみ変更で失敗した: ${docsResult.output}`);
    assert.equal(
      existsSync(sandbox.formatMarkerPath),
      false,
      "文書のみ変更で全体整形を起動してはならない",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02/AC-03: selectChangedStepsは自動整形を含まず、変更領域と依存ロック・判定不能時に応じてテストを選ぶ", () => {
  const hasAutoFormat = (steps: ReturnType<typeof selectChangedSteps>) =>
    steps.some(
      (step) =>
        step.id === "format" ||
        step.script === "format" ||
        (step.script?.startsWith("format:") ?? false),
    );

  const cases: { name: string; files: readonly string[] | null; expectedTests: string[] }[] = [
    {
      name: "Backend変更",
      files: ["backend/app/domain/model.py"],
      expectedTests: ["test-backend"],
    },
    {
      name: "Frontend変更",
      files: ["frontend/src/app/page.tsx"],
      expectedTests: ["test-frontend"],
    },
    {
      name: "scripts変更",
      files: ["scripts/shared/check-layers.mts"],
      expectedTests: ["test-scripts"],
    },
    {
      name: "package.json変更",
      files: ["package.json"],
      expectedTests: ["test-scripts"],
    },
    {
      name: "依存ロック(pnpm-lock.yaml)変更",
      files: ["pnpm-lock.yaml"],
      expectedTests: ["test-scripts", "test-backend", "test-frontend"],
    },
    {
      name: "ワークスペース定義(pnpm-workspace.yaml)変更",
      files: ["pnpm-workspace.yaml"],
      expectedTests: ["test-scripts", "test-backend", "test-frontend"],
    },
    {
      name: "判定不能(null)",
      files: null,
      expectedTests: ["test-scripts", "test-backend", "test-frontend"],
    },
    {
      name: "差分なし",
      files: [],
      expectedTests: [],
    },
    {
      name: "文書のみ変更",
      files: ["docs/pharmacy/README.md"],
      expectedTests: [],
    },
  ];

  for (const testCase of cases) {
    const steps = selectChangedSteps(testCase.files);
    const ids = stepIds(steps);

    assert.equal(
      hasAutoFormat(steps),
      false,
      `${testCase.name}: selectChangedSteps に自動整形ステップが含まれてはならない (${ids.join(", ")})`,
    );
    assert.equal(ids.includes("typecheck"), true, `${testCase.name}: typecheck を含むこと`);
    assert.equal(ids.includes("docs"), true, `${testCase.name}: docs 検査を含むこと`);
    assert.deepEqual(
      ids.filter((id) => id.startsWith("test-")),
      testCase.expectedTests,
      `${testCase.name}: 選択されるテストが一致すること`,
    );
  }
});

test("AC-04: verification.mdがcheck:changedの読み取り専用性と依存方向の検査入口を正確に案内し、明示的なpnpm formatが維持される", () => {
  const root = path.resolve(import.meta.dirname, "../..");
  const verificationMd = readFileSync(path.join(root, ".agents", "verification.md"), "utf8");
  const packageJson = JSON.parse(readFileSync(path.join(root, "package.json"), "utf8")) as {
    scripts: Record<string, string>;
  };

  // 旧誤記（check:changed を所属レイヤーと依存方向の説明にしている行）が残っていないこと。
  assert.doesNotMatch(
    verificationMd,
    /check-layers.*変更ファイルの所属レイヤーと依存方向/,
    "verification.md に check:changed の誤った依存方向説明が残っている",
  );

  // check:changed の読み取り専用性と、明示的な整形コマンド pnpm format の案内があること。
  assert.match(verificationMd, /pnpm check:changed/);
  assert.match(
    verificationMd,
    /読み取り専用|書き換え(?:ない|ず)|自動修正(?:しない|せず|を行わない)/,
    "verification.md に check:changed が読み取り専用（自動修正しない）である旨を記載すること",
  );
  assert.match(
    verificationMd,
    /pnpm format/,
    "verification.md に明示的な整形コマンド pnpm format の案内を記載すること",
  );

  // 依存方向の検査入口（Backend: lint:backend / import-linter、Frontend: check:frontend-boundaries）が記載されていること。
  assert.match(verificationMd, /pnpm lint:backend|import-linter/);
  assert.match(verificationMd, /pnpm check:frontend-boundaries/);

  // 明示的な pnpm format が引き続き利用できる構成であること。
  assert.equal(
    packageJson.scripts.format,
    "pnpm format:frontend && pnpm format:backend && pnpm format:scripts",
  );
});

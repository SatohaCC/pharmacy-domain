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
  canReusePrePushCache,
  computeReusableStepFingerprint,
  extractDiagnosticSnippet,
  getCheckCachePath,
  parseGitStatusPaths,
  parseGitStatusPathsZ,
  planPreCommitSteps,
  runCachedPnpmScript,
  runPnpmScript,
  selectBiomeCheckTargets,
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
        "scripts/backend/check_glossary_sync.py",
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

test("判定不能時の Biome 全体検査は scripts を含め、移設済み Skill directory を除外する", () => {
  const root = path.resolve(import.meta.dirname, "../..");
  const targets = selectBiomeCheckTargets(root, null);

  assert.deepEqual(targets, [
    { args: ["check", "."], cwd: path.join(root, "frontend") },
    {
      args: ["check", "--config-path", path.join(root, "scripts", "biome.json"), "."],
      cwd: path.join(root, "scripts"),
    },
    {
      args: [
        "check",
        "--config-path",
        path.join(root, "scripts", "biome.json"),
        ".agents/skills/docs-maintenance/scripts",
        ".agents/skills/issue-refinement/scripts",
        ".agents/skills/issue-router/scripts",
      ],
      cwd: root,
    },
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
  assert.match(read("scripts/backend/lint-backend.mts"), /check_test_assertions\.py/);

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

// --- #989: check:changed と pre-push の重複実行削減 ---

function initCacheTestRepo(t: { after: (fn: () => void) => void }): {
  root: string;
  git: (...args: string[]) => string;
} {
  const root = mkdtempSync(path.join(os.tmpdir(), "check-cache-test-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)),
  );
  const git = (...args: string[]): string =>
    execFileSync(
      "git",
      [
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgSign=false",
        "-c",
        "core.hooksPath=.git/hooks",
        "-C",
        root,
        ...args,
      ],
      { env, encoding: "utf8" },
    ).trim();
  git("init", "--quiet", "--initial-branch=main");
  mkdirSync(path.join(root, "frontend", "src"), { recursive: true });
  mkdirSync(path.join(root, "backend", "app"), { recursive: true });
  mkdirSync(path.join(root, ".agents", "skills", "sample"), { recursive: true });
  writeFileSync(path.join(root, "pnpm-lock.yaml"), "lock: v1\n");
  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 1;\n");
  writeFileSync(path.join(root, "backend", "app", "a.py"), "x = 1\n");
  writeFileSync(path.join(root, ".agents", "skills", "sample", "SKILL.md"), "# sample\n");
  git("add", ".");
  git("commit", "--quiet", "-m", "初回");
  return { root, git };
}

test("#989 AC-01: 未コミット変更で成功した検査は同一内容のコミット後に再利用でき起動数を減らす", (t) => {
  const { root, git } = initCacheTestRepo(t);
  let calls = 0;
  const runner = () => {
    calls += 1;
    return { status: 0, output: "ok" };
  };

  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 2;\n");
  const first = runCachedPnpmScript(root, "typecheck", { runner });
  assert.equal(first.status, 0);
  assert.equal(first.reused, false);
  const firstTest = runCachedPnpmScript(root, "test:frontend", { runner });
  assert.equal(firstTest.status, 0);
  assert.equal(firstTest.reused, false);
  assert.equal(calls, 2);

  git("add", "frontend/src/a.tsx");
  git("commit", "--quiet", "-m", "更新");
  const head = git("rev-parse", "HEAD");
  const canReuse = canReusePrePushCache(
    root,
    `refs/heads/main ${head} refs/heads/main ${"0".repeat(40)}\n`,
    ["frontend/src/a.tsx"],
  );
  assert.equal(canReuse, true);

  const second = runCachedPnpmScript(root, "typecheck", { canReuse, runner });
  const secondTest = runCachedPnpmScript(root, "test:frontend", { canReuse, runner });
  assert.equal(second.reused, true);
  assert.equal(secondTest.reused, true);
  assert.equal(calls, 2);
});

test("#989 AC-02: ファイル内容・コマンド・ロックファイル・実行環境が変われば再利用しない", (t) => {
  const { root } = initCacheTestRepo(t);
  const envA: NodeJS.ProcessEnv = { ...process.env, NODE_ENV: "test", TZ: "UTC" };
  const envB: NodeJS.ProcessEnv = { ...process.env, NODE_ENV: "test", TZ: "Asia/Tokyo" };

  const fpBase = computeReusableStepFingerprint(root, "typecheck", { env: envA });
  assert.ok(fpBase);
  assert.notEqual(computeReusableStepFingerprint(root, "test:frontend", { env: envA }), fpBase);
  assert.notEqual(computeReusableStepFingerprint(root, "typecheck", { env: envB }), fpBase);

  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 99;\n");
  assert.notEqual(computeReusableStepFingerprint(root, "typecheck", { env: envA }), fpBase);

  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 1;\n");
  assert.equal(computeReusableStepFingerprint(root, "typecheck", { env: envA }), fpBase);

  writeFileSync(path.join(root, "pnpm-lock.yaml"), "lock: v2\n");
  assert.notEqual(computeReusableStepFingerprint(root, "typecheck", { env: envA }), fpBase);

  // pnpm 実行時の注入環境変数と node_modules/.bin・.venv 前置は同じ環境として扱う
  const pnpmEnv = {
    ...envA,
    INIT_CWD: root,
    NODE: process.execPath,
    PNPM_PACKAGE_NAME: "pharmacy-domain",
    PNPM_SCRIPT_SRC_DIR: root,
    npm_command: "run",
    npm_config_user_agent: "pnpm/12.18.0",
    npm_execpath: "pnpm.mjs",
    npm_node_execpath: process.execPath,
    pnpm_config_verify_deps_before_run: "true",
    PATH: [
      path.join(root, "node_modules", ".bin"),
      path.join(root, ".venv", "Scripts"),
      envA.PATH ?? "",
    ].join(path.delimiter),
  };
  assert.equal(
    computeReusableStepFingerprint(root, "typecheck", { env: pnpmEnv }),
    computeReusableStepFingerprint(root, "typecheck", { env: envA }),
  );

  // テスト・アプリ設定の環境変数（TEST_POSTGRES_URL / DATABASE_PATH / JWT_SECRET / CORS_ORIGINS 等）変化は不一致にする
  for (const extraEnv of [
    { TEST_POSTGRES_URL: "postgres://user:pass@localhost/test_db" },
    { DATABASE_PATH: "alt.sqlite3" },
    { JWT_SECRET: "another-secret" },
    { CORS_ORIGINS: "https://other.example" },
    { DATABASE_URL: "postgres://user:pass@localhost/db" },
  ]) {
    assert.notEqual(
      computeReusableStepFingerprint(root, "test:backend", {
        env: { ...envA, ...extraEnv },
      }),
      computeReusableStepFingerprint(root, "test:backend", { env: envA }),
      JSON.stringify(Object.keys(extraEnv)),
    );
  }

  const fpBeforeEnvFile = computeReusableStepFingerprint(root, "typecheck", { env: envA });
  writeFileSync(path.join(root, ".env"), "APP_MODE=alt\n");
  assert.notEqual(
    computeReusableStepFingerprint(root, "typecheck", { env: envA }),
    fpBeforeEnvFile,
  );
  rmSync(path.join(root, ".env"));

  const fpBeforeMarker = computeReusableStepFingerprint(root, "typecheck", { env: envA });
  mkdirSync(path.join(root, "frontend", "node_modules"), { recursive: true });
  writeFileSync(path.join(root, "frontend", "node_modules", ".modules.yaml"), "hash: 1\n");
  assert.notEqual(computeReusableStepFingerprint(root, "typecheck", { env: envA }), fpBeforeMarker);

  // assume-unchanged で作業ツリー変更が隠れている場合は安全側でキャッシュしない
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  git("update-index", "--assume-unchanged", "frontend/src/a.tsx");
  assert.equal(computeReusableStepFingerprint(root, "typecheck", { env: envA }), null);
  git("update-index", "--no-assume-unchanged", "frontend/src/a.tsx");
});

test("#989 AC-03: 部分ステージ・未追跡・異なるpush先・差分不明では再利用を拒否する", (t) => {
  const { root, git } = initCacheTestRepo(t);
  const head = git("rev-parse", "HEAD");
  const prevSha = "1".repeat(40);
  const stdinHead = `refs/heads/main ${head} refs/heads/main ${"0".repeat(40)}\n`;

  assert.equal(canReusePrePushCache(root, stdinHead, ["frontend/src/a.tsx"]), true);
  assert.equal(canReusePrePushCache(root, stdinHead, null), false);
  assert.equal(
    canReusePrePushCache(root, `refs/heads/other ${prevSha} refs/heads/main ${"0".repeat(40)}\n`, [
      "frontend/src/a.tsx",
    ]),
    false,
  );

  // 複数 ref push（片方が HEAD 一致・片方が別 SHA）
  assert.equal(
    canReusePrePushCache(
      root,
      `${stdinHead}refs/heads/other ${prevSha} refs/heads/other ${"0".repeat(40)}\n`,
      ["frontend/src/a.tsx"],
    ),
    false,
  );

  // 未追跡ファイル
  const untracked = path.join(root, "frontend", "src", "extra.tsx");
  writeFileSync(untracked, "export const x = 1;\n");
  assert.equal(canReusePrePushCache(root, stdinHead, ["frontend/src/a.tsx"]), false);
  rmSync(untracked);

  // 部分ステージ（ステージ済みの内容と作業ツリーの未ステージ変更が乖離）
  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 2;\n");
  git("add", "frontend/src/a.tsx");
  writeFileSync(path.join(root, "frontend", "src", "a.tsx"), "export const a = 3;\n");
  assert.equal(canReusePrePushCache(root, stdinHead, ["frontend/src/a.tsx"]), false);
});

test("#989 AC-03: 別worktreeではキャッシュが分離され再利用しない", (t) => {
  const { root, git } = initCacheTestRepo(t);
  const wtRoot = mkdtempSync(path.join(os.tmpdir(), "check-cache-wt-"));
  rmSync(wtRoot, { recursive: true, force: true });
  t.after(() => {
    try {
      git("worktree", "remove", "--force", wtRoot);
    } catch {
      rmSync(wtRoot, { recursive: true, force: true });
    }
  });
  git("worktree", "add", "-b", "other", wtRoot, "HEAD");

  let calls = 0;
  const runner = () => {
    calls += 1;
    return { status: 0, output: "ok" };
  };
  assert.equal(runCachedPnpmScript(root, "typecheck", { runner }).reused, false);
  assert.equal(runCachedPnpmScript(wtRoot, "typecheck", { runner }).reused, false);
  assert.equal(calls, 2);
});

test("#989 AC-03/04: 破損キャッシュ・前回失敗では再実行し、失敗を伝播し秘密値を保存しない", (t) => {
  const { root, git } = initCacheTestRepo(t);
  const cachePath = getCheckCachePath(root);
  assert.ok(cachePath);

  // 破損JSONでも例外で落ちず通常実行する
  writeFileSync(cachePath, "{broken json");
  let calls = 0;
  const secretEnv = { ...process.env, TEST_SECRET_TOKEN: "super-secret-value-12345" };
  const okRun = runCachedPnpmScript(root, "typecheck", {
    env: secretEnv,
    runner: () => {
      calls += 1;
      return { status: 0, output: "output-contains super-secret-value-12345" };
    },
  });
  assert.equal(okRun.status, 0);
  assert.equal(okRun.reused, false);
  assert.equal(calls, 1);

  const saved = readFileSync(cachePath, "utf8");
  assert.equal(saved.includes("super-secret-value-12345"), false);
  assert.equal(saved.includes("TEST_SECRET_TOKEN"), false);

  // 失敗したらキャッシュを無効化し、次の実行でも必ず再実行する
  const failRun = runCachedPnpmScript(root, "typecheck", {
    canReuse: false,
    env: secretEnv,
    runner: () => {
      calls += 1;
      return { status: 1, output: "TS2322 error" };
    },
  });
  assert.equal(failRun.status, 1);
  assert.equal(failRun.reused, false);

  const retryRun = runCachedPnpmScript(root, "typecheck", {
    env: secretEnv,
    runner: () => {
      calls += 1;
      return { status: 0, output: "ok" };
    },
  });
  assert.equal(retryRun.status, 0);
  assert.equal(retryRun.reused, false);
  assert.equal(calls, 3);

  // 作業ツリー・Git index が汚れていないこと
  assert.equal(git("status", "--porcelain"), "");
});

test("#989 AC-01/04: Frontend・Backend・Skill文書の代表例でcheck:changedからpre-pushの実プロセス起動数を削減し失敗でpushを止める", (t) => {
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const cases = [
    {
      name: "frontend",
      file: "frontend/src/a.tsx",
      content: "export const a = 2;\n",
      expectedScripts: ["typecheck", "test:frontend"],
    },
    {
      name: "backend",
      file: "backend/app/a.py",
      content: "x = 2\n",
      expectedScripts: ["typecheck", "test:backend"],
    },
    {
      name: "skill-doc",
      file: ".agents/skills/sample/SKILL.md",
      content: "# updated\n",
      expectedScripts: ["typecheck", "test:scripts"],
    },
  ];

  for (const tc of cases) {
    const { root, git } = initCacheTestRepo(t);
    mkdirSync(path.join(root, "scripts", "shared"), { recursive: true });
    for (const file of [
      "check-layers.mts",
      "run-git-hook.mts",
      "tool-runner.mts",
      "check-local-paths.mts",
    ]) {
      cpSync(
        path.join(sourceRoot, "scripts", "shared", file),
        path.join(root, "scripts", "shared", file),
      );
    }
    git("add", "scripts/shared");
    git("commit", "--quiet", "-m", "テスト用スクリプト配置");
    const baseSha = git("rev-parse", "HEAD");

    // 呼び出し記録と任意失敗注入ができる擬似 pnpm を配置する。
    const binDir = mkdtempSync(path.join(os.tmpdir(), "fake-pnpm-"));
    t.after(() => rmSync(binDir, { recursive: true, force: true }));
    const logFile = path.join(binDir, "calls.log");
    const shimJs = path.join(binDir, "fake-pnpm.mjs");
    writeFileSync(
      shimJs,
      [
        'import { appendFileSync } from "node:fs";',
        'const script = process.argv[2] ?? "";',
        `appendFileSync(${JSON.stringify(logFile)}, script + "\\n");`,
        'if (process.env.FAKE_PNPM_FAIL_SCRIPT === script) { console.error("injected failure"); process.exit(1); }',
      ].join("\n"),
    );
    if (process.platform === "win32") {
      writeFileSync(path.join(binDir, "pnpm.cmd"), `@node "${shimJs}" %*\r\n`);
    } else {
      const shPath = path.join(binDir, "pnpm");
      writeFileSync(shPath, `#!/bin/sh\nnode "${shimJs}" "$@"\n`, { mode: 0o755 });
    }
    const env = {
      ...process.env,
      PATH: `${binDir}${path.delimiter}${process.env.PATH ?? ""}`,
      NODE_ENV: "test",
    };

    // 変更を未コミット状態で check:changed（biome/ruff が不要なように擬似変更前に実行済み確認）
    writeFileSync(path.join(root, tc.file), tc.content);
    for (const script of tc.expectedScripts) {
      const res = runCachedPnpmScript(root, script, {
        env,
        runner: (r, s, e) => runPnpmScript(r, s, e),
      });
      assert.equal(res.status, 0, `${tc.name}/${script}: ${res.output}`);
      assert.equal(res.reused, false);
    }

    const callsAfterFirst = readFileSync(logFile, "utf8").trim().split(/\r?\n/);
    assert.deepEqual(callsAfterFirst, tc.expectedScripts, `${tc.name}: 初回は全対象を実行`);

    // 同一内容でコミットし、pre-push フックを実行する。
    git("add", tc.file);
    git("commit", "--quiet", "-m", `${tc.name} 更新`);
    const headSha = git("rev-parse", "HEAD");
    const prePush = spawnSync(
      process.execPath,
      [path.join(root, "scripts", "shared", "run-git-hook.mts"), "pre-push"],
      {
        cwd: root,
        env,
        encoding: "utf8",
        input: `refs/heads/main ${headSha} refs/heads/main ${baseSha}\n`,
      },
    );
    assert.equal(prePush.status, 0, `${tc.name} pre-push: ${prePush.stderr}`);
    assert.match(prePush.stderr, /再利用（同一内容・同一条件で成功済み）/, tc.name);

    const callsAfterPrePush = readFileSync(logFile, "utf8").trim().split(/\r?\n/);
    assert.equal(
      callsAfterPrePush.length,
      tc.expectedScripts.length,
      `${tc.name}: 重複する実プロセス起動数が 0 件増加（削減）であること`,
    );

    // 失敗注入時は非ゼロで push を止める（キャッシュを壊して再実行を強制）
    writeFileSync(getCheckCachePath(root) as string, "{}");
    const failPush = spawnSync(
      process.execPath,
      [path.join(root, "scripts", "shared", "run-git-hook.mts"), "pre-push"],
      {
        cwd: root,
        env: { ...env, FAKE_PNPM_FAIL_SCRIPT: "typecheck" },
        encoding: "utf8",
        input: `refs/heads/main ${headSha} refs/heads/main ${baseSha}\n`,
      },
    );
    assert.notEqual(failPush.status, 0, `${tc.name}: 失敗時は push を止める`);
  }
});

test("#989 AC-01/04: check-layers.mts changed CLI（pnpm注入env相当）からpre-push CLI（素のnode env）で再利用できる", (t) => {
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const { root, git } = initCacheTestRepo(t);
  mkdirSync(path.join(root, "scripts", "shared"), { recursive: true });
  for (const file of [
    "check-layers.mts",
    "run-git-hook.mts",
    "tool-runner.mts",
    "check-local-paths.mts",
  ]) {
    cpSync(
      path.join(sourceRoot, "scripts", "shared", file),
      path.join(root, "scripts", "shared", file),
    );
  }
  git("add", "scripts/shared");
  git("commit", "--quiet", "-m", "テスト用スクリプト配置");
  const baseSha = git("rev-parse", "HEAD");

  const binDir = mkdtempSync(path.join(os.tmpdir(), "fake-pnpm-cli-"));
  t.after(() => rmSync(binDir, { recursive: true, force: true }));
  const logFile = path.join(binDir, "calls.log");
  const shimJs = path.join(binDir, "fake-pnpm.mjs");
  writeFileSync(
    shimJs,
    [
      'import { appendFileSync } from "node:fs";',
      'const script = process.argv[2] ?? "";',
      `appendFileSync(${JSON.stringify(logFile)}, script + "\\n");`,
    ].join("\n"),
  );
  if (process.platform === "win32") {
    writeFileSync(path.join(binDir, "pnpm.cmd"), `@node "${shimJs}" %*\r\n`);
  } else {
    writeFileSync(path.join(binDir, "pnpm"), `#!/bin/sh\nnode "${shimJs}" "$@"\n`, { mode: 0o755 });
  }

  const baseEnv = {
    ...process.env,
    PATH: `${binDir}${path.delimiter}${process.env.PATH ?? ""}`,
    NODE_ENV: "test",
    DATABASE_URL: "postgres://u:super-secret-db-pass@localhost/app",
  };
  const pnpmCliEnv = {
    ...baseEnv,
    PNPM_PACKAGE_NAME: "pharmacy-domain",
    PNPM_SCRIPT_SRC_DIR: root,
    PATH: [
      path.join(root, "node_modules", ".bin"),
      path.join(root, ".venv", "Scripts"),
      baseEnv.PATH,
    ].join(path.delimiter),
  };

  // Skill 文書変更（biome/ruff 不要）で check-layers.mts changed CLI を pnpm 相当 env で実行
  writeFileSync(path.join(root, ".agents", "skills", "sample", "SKILL.md"), "# cli test\n");
  const changed = spawnSync(
    process.execPath,
    [path.join(root, "scripts", "shared", "check-layers.mts"), "changed"],
    { cwd: root, env: pnpmCliEnv, encoding: "utf8" },
  );
  assert.equal(changed.status, 0, `${changed.stdout}\n${changed.stderr}`);
  assert.match(changed.stdout, /型検査: 成功（実行）/);
  assert.match(changed.stdout, /スクリプトテスト: 成功（実行）/);
  assert.deepEqual(readFileSync(logFile, "utf8").trim().split(/\r?\n/), [
    "typecheck",
    "test:scripts",
    "check:docs",
  ]);

  // 秘密値（DATABASE_URL のパスワード）がキャッシュに保存されていないこと
  const cacheText = readFileSync(getCheckCachePath(root) as string, "utf8");
  assert.equal(cacheText.includes("super-secret-db-pass"), false);
  assert.equal(cacheText.includes("DATABASE_URL"), false);

  // 同一内容でコミットし、素の node env（PNPM_* や node_modules/.bin 前置なし）で pre-push CLI を実行
  git("add", ".agents/skills/sample/SKILL.md");
  git("commit", "--quiet", "-m", "skill 更新");
  const headSha = git("rev-parse", "HEAD");
  const prePush = spawnSync(
    process.execPath,
    [path.join(root, "scripts", "shared", "run-git-hook.mts"), "pre-push"],
    {
      cwd: root,
      env: baseEnv,
      encoding: "utf8",
      input: `refs/heads/main ${headSha} refs/heads/main ${baseSha}\n`,
    },
  );
  assert.equal(prePush.status, 0, prePush.stderr);
  assert.match(prePush.stderr, /型検査: 再利用（同一内容・同一条件で成功済み）/);
  assert.match(prePush.stderr, /スクリプトテスト: 再利用（同一内容・同一条件で成功済み）/);
  assert.deepEqual(readFileSync(logFile, "utf8").trim().split(/\r?\n/), [
    "typecheck",
    "test:scripts",
    "check:docs",
  ]);
});

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  chmodSync,
  cpSync,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmdirSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import {
  generateDocsIndex,
  loadOkfConfig,
} from "../../.agents/skills/docs-maintenance/scripts/docs-okf.mts";
import {
  computeProgressFrom,
  renderProgress,
} from "../../.agents/skills/docs-maintenance/scripts/generate-okf-migration-progress.mts";
import { renderUsecaseCatalog } from "../../.agents/skills/docs-maintenance/scripts/generate-usecase-catalog.mts";
import { installGitHooks } from "./install-git-hooks.mts";
import { copyBackendPythonContext, getPrePushChangedFiles } from "./run-git-hook.mts";

test("コミットを遮断し、正常なコミットと既存pushフックを維持する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "core.commentChar", "#");
    git("config", "--local", "commit.cleanup", "default");
    git("config", "--local", "commit.gpgSign", "false");
    git("config", "--local", "merge.ff", "true");
    mkdirSync(path.join(root, "scripts", "shared"), { recursive: true });
    mkdirSync(path.join(root, "scripts", "backend"));
    for (const name of [
      "shared/run-git-hook.mts",
      "shared/check-layers.mts",
      "shared/tool-runner.mts",
      "shared/check-local-paths.mts",
    ])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    const assertionsDest = path.join(
      root,
      ".agents",
      "skills",
      "test-design",
      "scripts",
      "check-test-assertions.py",
    );
    mkdirSync(path.dirname(assertionsDest), { recursive: true });
    cpSync(
      path.join(
        sourceRoot,
        ".agents",
        "skills",
        "test-design",
        "scripts",
        "check-test-assertions.py",
      ),
      assertionsDest,
    );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    const previousPush = path.join(root, ".git", "hooks", "pre-push");
    writeFileSync(previousPush, "#!/bin/sh\nexit 23\n");
    chmodSync(previousPush, 0o755);
    const previousCommitMsg = path.join(root, ".git", "hooks", "commit-msg");
    writeFileSync(previousCommitMsg, "#!/bin/sh\nprintf '\\n\\nprevious hook ran\\n' >> \"$1\"\n");
    chmodSync(previousCommitMsg, 0o755);
    installGitHooks(root);
    installGitHooks(root);

    const privatePath = ["C:", "Users", "example", "project"].join("/");
    writeFileSync(path.join(root, "sample.txt"), privatePath);
    git("add", "sample.txt");
    // 作業ツリーが安全でも、ステージ済みの混入を検出する。
    writeFileSync(path.join(root, "sample.txt"), "safe\n");
    const gitArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];
    const commitArgs = [...gitArgs, "commit", "-m"];
    const validHeader = "fix(test): 正常なコミットを確認する";
    const blocked = spawnSync("git", [...commitArgs, validHeader], { encoding: "utf8" });
    assert.notEqual(blocked.status, 0);
    assert.match(blocked.stderr, /コミットを中止/);
    assert.equal(blocked.stderr.includes(privatePath), false);
    git("add", "sample.txt");
    const invalid = spawnSync("git", [...commitArgs, "形式違反"], { encoding: "utf8" });
    assert.notEqual(invalid.status, 0);
    assert.match(invalid.stderr, /Conventional Commits/);

    const unrelatedMerge = spawnSync("git", [...commitArgs, "Merge その他の変更"], {
      encoding: "utf8",
    });
    assert.notEqual(unrelatedMerge.status, 0);
    assert.match(unrelatedMerge.stderr, /Conventional Commits/);

    const commented = spawnSync(
      "git",
      [...commitArgs, "# 件名として保存される行", "-m", validHeader],
      {
        encoding: "utf8",
      },
    );
    assert.notEqual(commented.status, 0);
    assert.match(commented.stderr, /Conventional Commits/);

    const allowed = spawnSync(
      "git",
      [
        ...gitArgs,
        "-c",
        "commit.cleanup=strip",
        "commit",
        "-m",
        "# 取り除かれるコメント",
        "-m",
        validHeader,
      ],
      { encoding: "utf8" },
    );

    assert.equal(allowed.status, 0, allowed.stderr);
    assert.equal(git("log", "-1", "--format=%s"), validHeader);
    assert.match(git("log", "-1", "--format=%B"), /previous hook ran/);
    assert.equal(spawnSync("git", ["-C", root, "hook", "run", "pre-push"]).status, 23);

    git("config", "--local", "core.commentChar", ";");
    const messageFile = path.join(root, ".git", "COMMIT_EDITMSG");
    for (const header of [
      `Revert "${validHeader}"`,
      `Reapply "${validHeader}"`,
      `fixup! ${validHeader}`,
      "feat(api)!: API を変更する",
    ]) {
      writeFileSync(messageFile, `; コメント\n\n${header}\n`);

      const generated = spawnSync(
        "git",
        [...gitArgs, "-c", "commit.cleanup=strip", "hook", "run", "commit-msg", "--", messageFile],
        { encoding: "utf8" },
      );

      assert.equal(generated.status, 0, generated.stderr);
    }

    const main = git("branch", "--show-current");
    git("switch", "-c", "maintenance");
    writeFileSync(path.join(root, "maintenance.txt"), "safe\n");
    git("add", "maintenance.txt");
    git(
      "-c",
      "user.name=Test",
      "-c",
      "user.email=test@example.invalid",
      "commit",
      "-m",
      validHeader,
    );
    git("switch", main);
    const mergeHeader = "Merge https://example.invalid/maintenance";

    git(...gitArgs.slice(2), "merge", "--no-ff", "--no-commit", "maintenance");
    const merge = spawnSync("git", [...gitArgs, "commit", "-m", mergeHeader], { encoding: "utf8" });
    assert.equal(merge.status, 0, merge.stderr);
    assert.equal(git("log", "-1", "--format=%s"), mergeHeader);
    const amend = spawnSync("git", [...gitArgs, "commit", "--amend", "--no-edit"], {
      encoding: "utf8",
    });

    assert.equal(amend.status, 0, amend.stderr);
    assert.equal(git("log", "-1", "--format=%s"), mergeHeader);
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

test("親の Git 設定と引き継ぎ対象外のフックを維持する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-test-"));
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    const nested = path.join(root, "template");
    mkdirSync(nested);
    assert.equal(installGitHooks(nested), false);
    writeFileSync(path.join(root, ".git", "hooks", "post-commit"), "#!/bin/sh\nexit 23\n");
    assert.equal(installGitHooks(root), false);
    assert.equal(git("config", "--local", "--get", "core.hooksPath"), ".git/hooks");
    git("config", "--local", "template.previousHooksPath", ".git/hooks");
    git("config", "--local", "core.hooksPath", ".githooks");
    assert.equal(installGitHooks(root), false);
    assert.equal(
      path.resolve(root, git("config", "--local", "--get", "core.hooksPath")),
      path.join(root, ".git", "hooks"),
    );
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

test("AC-04: hookを飛ばした違反コミットもCIと同じ検査エントリで落ちる", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-ac04-"));
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  const venvLink = path.join(root, "backend", ".venv");
  const frontendLink = path.join(root, "frontend", "node_modules");
  const pythonCandidates = [
    path.join(root, "backend", ".venv", "Scripts", "python.exe"),
    path.join(root, "backend", ".venv", "bin", "python"),
  ];
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "commit.gpgSign", "false");
    mkdirSync(path.join(root, "scripts", "shared"), { recursive: true });
    mkdirSync(path.join(root, "scripts", "backend"));
    mkdirSync(path.join(root, "backend", "tests"), { recursive: true });
    for (const name of [
      "shared/run-git-hook.mts",
      "shared/check-layers.mts",
      "shared/tool-runner.mts",
      "shared/check-local-paths.mts",
    ])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    const assertionsDest = path.join(
      root,
      ".agents",
      "skills",
      "test-design",
      "scripts",
      "check-test-assertions.py",
    );
    mkdirSync(path.dirname(assertionsDest), { recursive: true });
    cpSync(
      path.join(
        sourceRoot,
        ".agents",
        "skills",
        "test-design",
        "scripts",
        "check-test-assertions.py",
      ),
      assertionsDest,
    );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    cpSync(path.join(sourceRoot, "ruff.toml"), path.join(root, "ruff.toml"));
    cpSync(
      path.join(sourceRoot, "backend", "pyproject.toml"),
      path.join(root, "backend", "pyproject.toml"),
    );
    const realVenv = path.join(sourceRoot, "backend", ".venv");
    assert.equal(existsSync(realVenv), true, "backend の仮想環境が存在すること");
    symlinkSync(realVenv, venvLink, process.platform === "win32" ? "junction" : "dir");
    const python = pythonCandidates.find((candidate) => existsSync(candidate));
    assert.ok(python, "backend の Python が見つかること");
    installGitHooks(root);

    // frontend ファイルのコミットがスナップショット検査（Grit プラグイン複製を含む）で通ること。
    mkdirSync(path.join(root, "frontend", "src"), { recursive: true });
    cpSync(
      path.join(sourceRoot, "frontend", "biome.json"),
      path.join(root, "frontend", "biome.json"),
    );
    cpSync(
      path.join(sourceRoot, "scripts", "biome.json"),
      path.join(root, "scripts", "biome.json"),
    );
    cpSync(path.join(sourceRoot, "frontend", "config"), path.join(root, "frontend", "config"), {
      recursive: true,
    });
    // node_modules 全体ではなく biome パッケージだけをリンクする（pnpm の相対リンクを壊さないため）。
    mkdirSync(path.join(frontendLink, "@biomejs"), { recursive: true });
    symlinkSync(
      path.join(sourceRoot, "frontend", "node_modules", "@biomejs", "biome"),
      path.join(frontendLink, "@biomejs", "biome"),
      process.platform === "win32" ? "junction" : "dir",
    );
    const earlyGitArgs = [
      "-C",
      root,
      "-c",
      "user.name=Test",
      "-c",
      "user.email=test@example.invalid",
    ];
    writeFileSync(
      path.join(root, "frontend", "src", "probe.ts"),
      "export const probe = 1;\n",
      "utf8",
    );
    git("add", "frontend/src/probe.ts");
    const cleanFrontendCommit = spawnSync(
      "git",
      [...earlyGitArgs, "commit", "-m", "test: frontendプローブを追加する"],
      { cwd: root, encoding: "utf8" },
    );
    assert.equal(cleanFrontendCommit.status, 0, cleanFrontendCommit.stderr);

    // 空ファイルのコミットがスナップショット検査で誤遮断されないこと。
    writeFileSync(path.join(root, "backend", "tests", "probe_empty.py"), "", "utf8");
    git("add", "backend/tests/probe_empty.py");
    const emptyFileCommit = spawnSync(
      "git",
      [...earlyGitArgs, "commit", "-m", "test: 空ファイルをコミットする"],
      { cwd: root, encoding: "utf8" },
    );
    assert.equal(emptyFileCommit.status, 0, emptyFileCommit.stderr);

    writeFileSync(
      path.join(root, "backend", "tests", "test_probe_violation.py"),
      'def test_probe(db) -> None:\n    assert _audit_count(db, "action") >= 1\n',
      "utf8",
    );
    git("add", "backend/tests/test_probe_violation.py");

    const gitArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];
    const header = "test: 違反プローブをコミットする";
    const blockedStartedAt = Date.now();
    const blocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.ok(Date.now() - blockedStartedAt < 30_000, "pre-commit は30秒以内であること");
    assert.notEqual(blocked.status, 0, "pre-commit が弱いアサーションを止めること");
    assert.match(`${blocked.stdout ?? ""}${blocked.stderr ?? ""}`, /audit-count-gte/);

    const bypassed = spawnSync("git", [...gitArgs, "commit", "--no-verify", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.equal(bypassed.status, 0, bypassed.stderr);

    // CI が実行する pnpm check の be-lint と同じ検査エントリで同じ違反が落ちる。
    const ciEntry = spawnSync(
      python,
      [assertionsDest, "--files", "backend/tests/test_probe_violation.py"],
      { cwd: root, encoding: "utf8" },
    );
    assert.notEqual(ciEntry.status, 0);
    assert.match(`${ciEntry.stdout ?? ""}${ciEntry.stderr ?? ""}`, /audit-count-gte/);

    // CI の既定モード（全体走査）でも同じ違反が落ちる。
    const ciDefault = spawnSync(python, [assertionsDest], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(ciDefault.status, 0);
    assert.match(`${ciDefault.stdout ?? ""}${ciDefault.stderr ?? ""}`, /audit-count-gte/);

    // rename を伴うステージ済み変更も pre-commit の対象から漏れない。
    git("mv", "backend/tests/test_probe_violation.py", "backend/tests/test_probe_renamed.py");
    const renamedBlocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(renamedBlocked.status, 0, "rename 変更も pre-commit が止めること");
    assert.match(`${renamedBlocked.stdout ?? ""}${renamedBlocked.stderr ?? ""}`, /audit-count-gte/);

    // 部分ステージ時はステージ済み内容で判定される（未ステージの修正ではすり抜けない）。
    writeFileSync(
      path.join(root, "backend", "tests", "test_probe_renamed.py"),
      'def test_probe(db) -> None:\n    assert _audit_count(db, "action") == 1\n',
      "utf8",
    );
    const partiallyStagedBlocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(
      partiallyStagedBlocked.status,
      0,
      "ステージ済みの違反は部分ステージでも止めること",
    );
    assert.match(
      `${partiallyStagedBlocked.stdout ?? ""}${partiallyStagedBlocked.stderr ?? ""}`,
      /audit-count-gte/,
    );

    // 違反していた backend テストを正常化して外し、scripts 配下の Ruff（非既定ルール含む）/ Biome 違反が止まることを確認する。
    git("reset", "HEAD", "backend/tests/test_probe_renamed.py");
    writeFileSync(
      path.join(root, "scripts", "backend", "probe_lint.py"),
      "import sys\nimport os\n\n_ = (os, sys)\n",
      "utf8",
    );
    git("add", "scripts/backend/probe_lint.py");
    const scriptsRuffBlocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(
      scriptsRuffBlocked.status,
      0,
      "scripts/backend/*.py の Ruff 非既定ルール違反も pre-commit が止めること",
    );
    assert.match(`${scriptsRuffBlocked.stdout ?? ""}${scriptsRuffBlocked.stderr ?? ""}`, /I001/);
    git("reset", "HEAD", "scripts/backend/probe_lint.py");

    writeFileSync(path.join(root, "scripts", "shared", "probe_lint.mts"), "debugger;\n", "utf8");
    git("add", "scripts/shared/probe_lint.mts");
    const scriptsBiomeBlocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(
      scriptsBiomeBlocked.status,
      0,
      "scripts/shared/*.mts の Biome 違反も pre-commit が止めること",
    );
    assert.match(
      `${scriptsBiomeBlocked.stdout ?? ""}${scriptsBiomeBlocked.stderr ?? ""}`,
      /noDebugger/,
    );
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    try {
      rmdirSync(venvLink);
    } catch {
      // リンクが無い場合はそのまま進む。
    }
    try {
      rmdirSync(path.join(frontendLink, "@biomejs", "biome"));
    } catch {
      // リンクが無い場合はそのまま進む。
    }
    try {
      rmdirSync(frontendLink);
    } catch {
      // リンクが無い場合はそのまま進む。
    }
    rmSync(root, { recursive: true, force: true });
  }
});

test("pre-pushの変更範囲は新規refを含めて解決し、解決できないrefがあれば全対象にする", () => {
  const diff = (range: string): string[] | null => {
    if (range === "remote..local1") return ["notes.txt"];
    if (range === "base..local2") return ["backend/app/domain/model.py"];
    return null;
  };
  const mergeBase = (_ref: string, sha: string): string | null =>
    sha === "local2" ? "base" : null;
  const stdinText = [
    "refs/heads/main local1 refs/heads/main remote",
    "refs/heads/new local2 refs/heads/new 0000000000000000000000000000000000000000",
  ].join("\n");
  assert.deepEqual(getPrePushChangedFiles(stdinText, diff, mergeBase)?.sort(), [
    "backend/app/domain/model.py",
    "notes.txt",
  ]);
  assert.equal(
    getPrePushChangedFiles(stdinText, diff, () => null),
    null,
  );
  assert.deepEqual(
    getPrePushChangedFiles(
      "refs/heads/old 0000000000000000000000000000000000000000 refs/heads/old remote",
      diff,
      mergeBase,
    ),
    [],
  );
});

test("AC-01: 別サブツリーの __init__.py もスナップショットへ補う", () => {
  const source = mkdtempSync(path.join(os.tmpdir(), "hook-source-"));
  const snapshot = mkdtempSync(path.join(os.tmpdir(), "hook-snapshot-"));
  try {
    mkdirSync(path.join(source, "backend", "app", "nested"), { recursive: true });
    mkdirSync(path.join(source, "backend", "tests", "shop"), { recursive: true });
    writeFileSync(path.join(source, "backend", "app", "__init__.py"), "# pkg\n");
    writeFileSync(path.join(source, "backend", "app", "nested", "__init__.py"), "# nested\n");
    writeFileSync(path.join(source, "backend", "app", "greeter.py"), "x = 1\n");
    writeFileSync(path.join(source, "backend", "tests", "shop", "__init__.py"), "# shop\n");
    copyBackendPythonContext(source, snapshot, ["backend/tests/shop/test_a.py"]);
    assert.equal(
      readFileSync(path.join(snapshot, "backend", "app", "__init__.py"), "utf8"),
      "# pkg\n",
    );
    assert.equal(
      readFileSync(path.join(snapshot, "backend", "app", "nested", "__init__.py"), "utf8"),
      "# nested\n",
    );
    assert.equal(
      readFileSync(path.join(snapshot, "backend", "app", "greeter.py"), "utf8"),
      "x = 1\n",
    );
    assert.equal(
      readFileSync(path.join(snapshot, "backend", "tests", "shop", "__init__.py"), "utf8"),
      "# shop\n",
    );
    assert.equal(existsSync(path.join(snapshot, "backend", "tests", "shop", "test_a.py")), false);
  } finally {
    rmSync(source, { recursive: true, force: true });
    rmSync(snapshot, { recursive: true, force: true });
  }
});

test("AC-02: 別サブツリーでもステージ済みを優先し対象外では何もしない", () => {
  const source = mkdtempSync(path.join(os.tmpdir(), "hook-source-"));
  const snapshot = mkdtempSync(path.join(os.tmpdir(), "hook-snapshot-"));
  try {
    mkdirSync(path.join(source, "backend", "app"), { recursive: true });
    mkdirSync(path.join(source, "frontend"), { recursive: true });
    mkdirSync(path.join(snapshot, "backend", "app"), { recursive: true });
    writeFileSync(path.join(source, "backend", "app", "__init__.py"), "# worktree\n");
    writeFileSync(path.join(snapshot, "backend", "app", "__init__.py"), "# staged\n");
    writeFileSync(path.join(source, "frontend", "app.ts"), "export {};\n");
    copyBackendPythonContext(source, snapshot, [
      "backend/app/service.py",
      "frontend/app.ts",
      "backend/missing/deep.py",
      "backend/root.py",
    ]);
    assert.equal(
      readFileSync(path.join(snapshot, "backend", "app", "__init__.py"), "utf8"),
      "# staged\n",
    );
    assert.equal(existsSync(path.join(snapshot, "frontend", "app.ts")), false);
    assert.equal(existsSync(path.join(snapshot, "backend", "missing")), false);
    const empty = mkdtempSync(path.join(os.tmpdir(), "hook-snapshot-"));
    try {
      copyBackendPythonContext(source, empty, ["frontend/app.ts"]);
      assert.equal(existsSync(path.join(empty, "backend")), false);
    } finally {
      rmSync(empty, { recursive: true, force: true });
    }
  } finally {
    rmSync(source, { recursive: true, force: true });
    rmSync(snapshot, { recursive: true, force: true });
  }
});

const EMPTY_GLOSSARY_TABLE = [
  "| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |",
  "| --- | --- | --- | --- | --- | --- |",
].join("\n");

const SUB_GLOSSARY_PATHS = [
  "docs/pharmacy/01-organization/glossary.md",
  "docs/pharmacy/02-reference/glossary.md",
  "docs/pharmacy/03-patient-coverage/glossary.md",
  "docs/pharmacy/04-prescription-dispensing/glossary.md",
  "docs/pharmacy/05-pharmaceutical-care/glossary.md",
  "docs/pharmacy/06-home-care/glossary.md",
  "docs/pharmacy/07-reimbursement-billing/glossary.md",
  "docs/pharmacy/08-inventory-retail/glossary.md",
] as const;

function writeSandboxFile(root: string, rel: string, content: string): void {
  const full = path.join(root, rel);
  mkdirSync(path.dirname(full), { recursive: true });
  writeFileSync(full, content, "utf8");
}

/**
 * Issue #935（pre-commit での文書削除・改名・部分ステージ検査）を実フックと実 check:docs で検証する一時 Git リポジトリを作成する。
 */
function createDocsPreCommitSandbox() {
  const sourceRoot = path.resolve(import.meta.dirname, "../..");
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-docs-935-"));
  const configPath = ".agents/project/config/okf.config.json";
  const venvLink = path.join(root, "backend", ".venv");
  const biomeLink = path.join(root, "frontend", "node_modules", "@biomejs", "biome");
  const yamlLink = path.join(root, "node_modules", "yaml");
  const gitBaseArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];

  const git = (...args: string[]): string =>
    execFileSync("git", [...gitBaseArgs, ...args], { encoding: "utf8" }).trim();

  const commit = (message: string) => {
    const result = spawnSync("git", [...gitBaseArgs, "commit", "-m", message], {
      cwd: root,
      encoding: "utf8",
      timeout: 60_000,
    });
    const output = `${result.stdout ?? ""}${result.stderr ?? ""}${result.error ? `\n${result.error.message}` : ""}`;
    return { status: result.status, output };
  };

  const cleanup = () => {
    assert.equal(path.dirname(root), os.tmpdir());
    for (const link of [venvLink, biomeLink, yamlLink]) {
      try {
        rmdirSync(link);
      } catch {
        // リンクが存在しない場合はそのまま進む。
      }
    }
    rmSync(root, { recursive: true, force: true });
  };

  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.autocrlf", "false");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "commit.gpgSign", "false");

    // フック実行スクリプト・docs-okf・リンター設定を複製する。
    for (const rel of [
      "scripts/shared/run-git-hook.mts",
      "scripts/shared/check-layers.mts",
      "scripts/shared/tool-runner.mts",
      "scripts/shared/check-local-paths.mts",
      "scripts/shared/mask-code.mts",
      ".agents/skills/test-design/scripts/check-test-assertions.py",
      ".agents/skills/domain-glossary-sync/scripts/check-glossary-sync.py",
      "ruff.toml",
      "backend/pyproject.toml",
      "frontend/biome.json",
      "scripts/biome.json",
    ]) {
      const dest = path.join(root, rel);
      mkdirSync(path.dirname(dest), { recursive: true });
      cpSync(path.join(sourceRoot, rel), dest);
    }
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    cpSync(path.join(sourceRoot, "frontend", "config"), path.join(root, "frontend", "config"), {
      recursive: true,
    });

    // 束（docs-maintenance）の本体スクリプト群を複製する（テストファイルは除外）。
    const docsOkfDir = path.join(sourceRoot, ".agents", "skills", "docs-maintenance", "scripts");
    const docsOkfDest = path.join(root, ".agents", "skills", "docs-maintenance", "scripts");
    mkdirSync(docsOkfDest, { recursive: true });
    for (const entry of readdirSync(docsOkfDir)) {
      if (entry.endsWith(".mts") && !entry.endsWith(".test.mts")) {
        cpSync(path.join(docsOkfDir, entry), path.join(docsOkfDest, entry));
      }
    }

    // 実行に必要な依存（Python 仮想環境・Biome・yaml）をリンクする。
    const realVenv = path.join(sourceRoot, "backend", ".venv");
    assert.equal(existsSync(realVenv), true, "backend の仮想環境が存在すること");
    mkdirSync(path.dirname(venvLink), { recursive: true });
    symlinkSync(realVenv, venvLink, process.platform === "win32" ? "junction" : "dir");

    const realBiome = path.join(sourceRoot, "frontend", "node_modules", "@biomejs", "biome");
    assert.equal(existsSync(realBiome), true, "Biome パッケージが存在すること");
    mkdirSync(path.dirname(biomeLink), { recursive: true });
    symlinkSync(realBiome, biomeLink, process.platform === "win32" ? "junction" : "dir");

    const realYaml = path.join(sourceRoot, "node_modules", "yaml");
    assert.equal(existsSync(realYaml), true, "yaml パッケージが存在すること");
    mkdirSync(path.dirname(yamlLink), { recursive: true });
    symlinkSync(realYaml, yamlLink, process.platform === "win32" ? "junction" : "dir");

    // 最小の package.json とバックエンド・フロントエンド・文書の初期構造を配置する。
    writeSandboxFile(
      root,
      "package.json",
      `${JSON.stringify(
        {
          name: "git-hook-docs-935-sandbox",
          private: true,
          scripts: {
            "check:docs":
              "node .agents/skills/docs-maintenance/scripts/check-docs.mts --config .agents/project/config/okf.config.json",
          },
        },
        null,
        2,
      )}\n`,
    );
    writeSandboxFile(root, ".gitignore", "node_modules/\nfrontend/node_modules/\n/backend/.venv\n");
    writeSandboxFile(root, "backend/app/domain/__init__.py", "");
    writeSandboxFile(root, "backend/app/removable.py", "VALUE = 1\n");
    writeSandboxFile(root, "backend/app/keep.py", "VALUE = 2\n");
    writeSandboxFile(
      root,
      "backend/tests/test_removable.py",
      "def test_ok() -> None:\n    assert 1 == 1\n",
    );
    writeSandboxFile(root, "frontend/src/removable.ts", "export const removable = 1;\n");
    writeSandboxFile(root, "frontend/src/keep.ts", "export const keep = 2;\n");
    writeSandboxFile(root, "scripts/shared/removable.mts", "export const removable = 1;\n");

    // OKF 対象文書と用語集を配置する。
    writeSandboxFile(
      root,
      "docs/pharmacy/glossary.md",
      [
        "---",
        "type: Glossary",
        "title: 共通用語",
        "description: 共通の用語を定義する。",
        "status: stable",
        "---",
        "",
        "# 共通用語",
        "",
        EMPTY_GLOSSARY_TABLE,
        "",
      ].join("\n"),
    );
    for (const rel of SUB_GLOSSARY_PATHS) {
      writeSandboxFile(root, rel, `# 用語集\n\n${EMPTY_GLOSSARY_TABLE}\n`);
    }
    writeSandboxFile(
      root,
      "docs/pharmacy/01-core/model.md",
      [
        "---",
        "type: DomainModel",
        "title: サンプルモデル",
        "description: サンプルのモデルを定義する。",
        "status: stable",
        "sources:",
        "  - resource: /glossary.md",
        "---",
        "",
        "# サンプルモデル",
        "",
      ].join("\n"),
    );
    writeSandboxFile(
      root,
      "docs/pharmacy/01-core/consumer.md",
      [
        "---",
        "type: DomainModel",
        "title: 利用側モデル",
        "description: サンプルモデルを参照するモデルを定義する。",
        "status: stable",
        "sources:",
        "  - resource: ./model.md",
        "---",
        "",
        "# 利用側モデル",
        "",
      ].join("\n"),
    );
    writeSandboxFile(
      root,
      "docs/pharmacy/01-core/use-cases/sample-case.md",
      [
        "---",
        "type: UseCase",
        "title: サンプル操作",
        "description: サンプルの操作を定義する。",
        "status: stable",
        "sources:",
        "  - resource: ../model.md",
        "---",
        "",
        "# サンプル操作",
        "",
        "## 事前条件・認可境界",
        "- ログイン済み。",
        "",
        "## 基本フロー",
        "1. 操作する。",
        "",
        "## 例外・拒否フロー",
        "- 不正入力は拒否する。",
        "",
        "## 受入条件",
        "- 成功すること。",
        "",
      ].join("\n"),
    );
    writeSandboxFile(root, "docs/reference/manifest.yaml", "sources: []\n");
    writeSandboxFile(
      root,
      "tests/e2e/sample.spec.ts",
      [
        "/** 対応ユースケース: docs/pharmacy/01-core/use-cases/sample-case.md */",
        'test("サンプル操作が成功する", async () => {});',
        "",
      ].join("\n"),
    );
    writeSandboxFile(
      root,
      ".agents/project/config/okf-migration-targets.json",
      JSON.stringify({ areas: [] }),
    );

    const baseConfig = {
      bundleDir: "docs/pharmacy",
      rootIndexPath: "docs/pharmacy/index.md",
      commonGlossaryPath: "docs/pharmacy/glossary.md",
      targetDocs: [
        "docs/pharmacy/glossary.md",
        "docs/pharmacy/01-core/model.md",
        "docs/pharmacy/01-core/consumer.md",
        "docs/pharmacy/01-core/use-cases/sample-case.md",
      ],
      strictScopeDir: "docs/pharmacy/01-core",
      excludedDocs: [],
      nonMigratedDirs: [],
      allowedContextDependencies: { "01-core": [] },
      directionScopePrefix: "docs/pharmacy/01-core",
      dirTitles: {
        "docs/pharmacy": "サンプル薬局",
        "docs/pharmacy/01-core": "コア領域",
        "docs/pharmacy/01-core/use-cases": "コアのユースケース",
      },
      defaultRootFrontmatter: {
        okfVersion: "0.3",
        title: "サンプル索引",
        description: "サンプルの索引を示す。",
      },
      referenceManifestPath: "docs/reference/manifest.yaml",
      referenceDir: "docs/reference",
      e2eDir: "tests/e2e",
      e2eExcludedSpecs: [],
      usecaseCatalogPath: "docs/usecase-catalog.md",
      usecaseCatalogIntro: "テスト用のユースケース一覧。",
      migrationTargetsPath: ".agents/project/config/okf-migration-targets.json",
      migrationProgressPath: "docs/okf-migration-progress.md",
    };

    const writeConfig = (targetDocs: readonly string[]) => {
      writeSandboxFile(
        root,
        configPath,
        `${JSON.stringify({ ...baseConfig, targetDocs }, null, 2)}\n`,
      );
    };

    const regenerateDocsIndexes = () => {
      generateDocsIndex({ root, configPath });
      const cfg = loadOkfConfig(root, configPath);
      writeSandboxFile(root, cfg.usecaseCatalogPath, renderUsecaseCatalog(root, cfg));
      writeSandboxFile(
        root,
        cfg.migrationProgressPath,
        renderProgress(
          computeProgressFrom(
            { areas: [] },
            new Map(),
            { covered: new Set(), referencedOnly: new Set() },
            () => null,
          ),
        ),
      );
    };

    writeConfig(baseConfig.targetDocs);
    regenerateDocsIndexes();

    // 初期サンドボックス自体が実 check:docs を通過することを前提検証する。
    const initialDocsCheck = spawnSync(
      process.execPath,
      [
        path.join(root, ".agents", "skills", "docs-maintenance", "scripts", "check-docs.mts"),
        "--config",
        configPath,
      ],
      { cwd: root, encoding: "utf8", timeout: 60_000 },
    );
    assert.equal(
      initialDocsCheck.status,
      0,
      `初期サンドボックスの check:docs が失敗した: ${initialDocsCheck.stdout}${initialDocsCheck.stderr}`,
    );

    installGitHooks(root);
    git("add", ".");
    git("commit", "--no-verify", "-m", "chore: 初期サンドボックスを作成する");

    return {
      root,
      configPath,
      git,
      commit,
      writeConfig,
      regenerateDocsIndexes,
      cleanup,
    };
  } catch (error) {
    cleanup();
    throw error;
  }
}

test("AC-01/INV-T1: 参照中ドキュメントの削除・改名で参照切れを拒否し、参照先と索引を整えた削除・改名は通す", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    // 1. 参照中ドキュメントの削除のみをステージすると拒否されること。
    sandbox.git("rm", "docs/pharmacy/01-core/model.md");
    const deleteBlocked = sandbox.commit("docs: 参照中モデルを削除する");
    assert.notEqual(
      deleteBlocked.status,
      0,
      `参照切れを残した削除コミットが通ってしまった: ${deleteBlocked.output}`,
    );
    assert.match(
      deleteBlocked.output,
      /docs整合|model\.md|存在しません/,
      `削除による文書不整合の診断が出力されない: ${deleteBlocked.output}`,
    );
    sandbox.git("reset", "--hard", "HEAD");

    // 2. 参照中ドキュメントの改名のみをステージすると拒否されること。
    sandbox.git("mv", "docs/pharmacy/01-core/model.md", "docs/pharmacy/01-core/model-renamed.md");
    const renameBlocked = sandbox.commit("docs: 参照中モデルを改名する");
    assert.notEqual(
      renameBlocked.status,
      0,
      `参照切れを残した改名コミットが通ってしまった: ${renameBlocked.output}`,
    );
    assert.match(
      renameBlocked.output,
      /docs整合|model\.md|存在しません/,
      `改名による文書不整合の診断が出力されない: ${renameBlocked.output}`,
    );

    // 3. 参照先・設定・索引を整えた改名コミットは通ること。
    writeSandboxFile(
      sandbox.root,
      "docs/pharmacy/01-core/consumer.md",
      [
        "---",
        "type: DomainModel",
        "title: 利用側モデル",
        "description: 改名後のモデルを参照するモデルを定義する。",
        "status: stable",
        "sources:",
        "  - resource: ./model-renamed.md",
        "---",
        "",
        "# 利用側モデル",
        "",
      ].join("\n"),
    );
    writeSandboxFile(
      sandbox.root,
      "docs/pharmacy/01-core/use-cases/sample-case.md",
      [
        "---",
        "type: UseCase",
        "title: サンプル操作",
        "description: サンプルの操作を定義する。",
        "status: stable",
        "sources:",
        "  - resource: ../model-renamed.md",
        "---",
        "",
        "# サンプル操作",
        "",
        "## 事前条件・認可境界",
        "- ログイン済み。",
        "",
        "## 基本フロー",
        "1. 操作する。",
        "",
        "## 例外・拒否フロー",
        "- 不正入力は拒否する。",
        "",
        "## 受入条件",
        "- 成功すること。",
        "",
      ].join("\n"),
    );
    sandbox.writeConfig([
      "docs/pharmacy/glossary.md",
      "docs/pharmacy/01-core/model-renamed.md",
      "docs/pharmacy/01-core/consumer.md",
      "docs/pharmacy/01-core/use-cases/sample-case.md",
    ]);
    sandbox.regenerateDocsIndexes();
    sandbox.git("add", "-A");
    const renameAllowed = sandbox.commit("docs: 参照先と索引を整えてモデルを改名する");
    assert.equal(
      renameAllowed.status,
      0,
      `整合した改名コミットが失敗した: ${renameAllowed.output}`,
    );

    // 4. 参照先・設定・索引を整えた削除コミットは通ること。
    writeSandboxFile(
      sandbox.root,
      "docs/pharmacy/01-core/consumer.md",
      [
        "---",
        "type: DomainModel",
        "title: 利用側モデル",
        "description: 共通用語を参照するモデルを定義する。",
        "status: stable",
        "sources:",
        "  - resource: /glossary.md",
        "---",
        "",
        "# 利用側モデル",
        "",
      ].join("\n"),
    );
    writeSandboxFile(
      sandbox.root,
      "docs/pharmacy/01-core/use-cases/sample-case.md",
      [
        "---",
        "type: UseCase",
        "title: サンプル操作",
        "description: サンプルの操作を定義する。",
        "status: stable",
        "sources:",
        "  - resource: ../consumer.md",
        "---",
        "",
        "# サンプル操作",
        "",
        "## 事前条件・認可境界",
        "- ログイン済み。",
        "",
        "## 基本フロー",
        "1. 操作する。",
        "",
        "## 例外・拒否フロー",
        "- 不正入力は拒否する。",
        "",
        "## 受入条件",
        "- 成功すること。",
        "",
      ].join("\n"),
    );
    sandbox.writeConfig([
      "docs/pharmacy/glossary.md",
      "docs/pharmacy/01-core/consumer.md",
      "docs/pharmacy/01-core/use-cases/sample-case.md",
    ]);
    sandbox.git("rm", "docs/pharmacy/01-core/model-renamed.md");
    sandbox.regenerateDocsIndexes();
    sandbox.git("add", "-A");
    const deleteAllowed = sandbox.commit("docs: 参照先と索引を整えてモデルを削除する");
    assert.equal(
      deleteAllowed.status,
      0,
      `整合した削除コミットが失敗した: ${deleteAllowed.output}`,
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-02/INV-T1: 部分ステージした文書をステージ済み内容で検査し、未ステージ側の状態に左右されない", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    const consumerRel = "docs/pharmacy/01-core/consumer.md";
    const consumerPath = path.join(sandbox.root, consumerRel);
    const brokenContent = [
      "---",
      "type: DomainModel",
      "title: 利用側モデル",
      "description: サンプルモデルを参照するモデルを定義する。",
      "status: stable",
      "sources:",
      "  - resource: ./missing-target.md",
      "---",
      "",
      "# 利用側モデル",
      "",
    ].join("\n");
    const validUpdatedContent = [
      "---",
      "type: DomainModel",
      "title: 利用側モデル",
      "description: サンプルモデルを参照するモデルを定義する。",
      "status: stable",
      "sources:",
      "  - resource: ./model.md",
      "---",
      "",
      "# 利用側モデル",
      "",
      "本文だけを更新した。",
      "",
    ].join("\n");

    // 1. 不正な文書をステージ後、作業ツリーだけ修正しても拒否されること。
    writeSandboxFile(sandbox.root, consumerRel, brokenContent);
    sandbox.git("add", consumerRel);
    writeSandboxFile(sandbox.root, consumerRel, validUpdatedContent);

    const blocked = sandbox.commit("docs: 不正なステージ内容でコミットを試みる");
    assert.notEqual(
      blocked.status,
      0,
      `ステージ済みが不正なのに作業ツリー修正ですり抜けた: ${blocked.output}`,
    );
    assert.equal(
      readFileSync(consumerPath, "utf8"),
      validUpdatedContent,
      "拒否後も作業ツリーの修正内容が保全されること",
    );

    // 2. ステージ済みが正しく未ステージ側だけ不正なら許可されること。
    sandbox.git("add", consumerRel);
    writeSandboxFile(sandbox.root, consumerRel, brokenContent);

    const allowed = sandbox.commit("docs: 正常なステージ内容でコミットする");
    assert.equal(
      allowed.status,
      0,
      `ステージ済みが正常なのに未ステージ側の不正で拒否された: ${allowed.output}`,
    );
    assert.equal(
      readFileSync(consumerPath, "utf8"),
      brokenContent,
      "許可後も作業ツリーの未ステージ編集が保全されること",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-03/INV-T1: 索引・設定・用語集の関連入力もコミット予定の状態で検査し、検査後のindexと作業中ファイルを保全する", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    const untrackedRel = "docs/pharmacy/untracked-note.md";
    const untrackedContent = "# 未追跡の作業メモ\n";
    writeSandboxFile(sandbox.root, untrackedRel, untrackedContent);

    // 1. 索引: ステージ済み索引が古いまま作業ツリー側だけ再生成しても拒否され、index と作業中ファイルが保全されること。
    const modelRel = "docs/pharmacy/01-core/model.md";
    const updatedModel = [
      "---",
      "type: DomainModel",
      "title: サンプルモデル",
      "description: 説明を更新したサンプルモデルを定義する。",
      "status: stable",
      "sources:",
      "  - resource: /glossary.md",
      "---",
      "",
      "# サンプルモデル",
      "",
    ].join("\n");
    writeSandboxFile(sandbox.root, modelRel, updatedModel);
    sandbox.git("add", modelRel);
    sandbox.regenerateDocsIndexes();

    const indexPath = path.join(sandbox.root, "docs/pharmacy/index.md");
    const regeneratedIndex = readFileSync(indexPath, "utf8");
    const stageBefore = sandbox.git("ls-files", "--stage");
    const cachedDiffBefore = sandbox.git("diff", "--cached");

    const staleIndexBlocked = sandbox.commit("docs: 索引未ステージのままモデル説明を更新する");
    assert.notEqual(
      staleIndexBlocked.status,
      0,
      `ステージ済み索引が古いのに作業ツリーの索引ですり抜けた: ${staleIndexBlocked.output}`,
    );
    assert.equal(
      sandbox.git("ls-files", "--stage"),
      stageBefore,
      "拒否後も index が変化しないこと",
    );
    assert.equal(
      sandbox.git("diff", "--cached"),
      cachedDiffBefore,
      "拒否後もステージ差分が変化しないこと",
    );
    assert.equal(
      readFileSync(indexPath, "utf8"),
      regeneratedIndex,
      "拒否後も作業ツリーの索引ファイルが保全されること",
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, untrackedRel), "utf8"),
      untrackedContent,
      "拒否後も未追跡ファイルが保全されること",
    );

    // 索引もステージし、作業ツリーの索引だけを破損させても許可されること。
    sandbox.git("add", "docs/pharmacy/index.md", "docs/pharmacy/01-core/index.md");
    const brokenIndex = "# 破損した未ステージ索引\n";
    writeSandboxFile(sandbox.root, "docs/pharmacy/index.md", brokenIndex);
    const stagedIndexAllowed = sandbox.commit("docs: 索引をステージしてモデル説明を更新する");
    assert.equal(
      stagedIndexAllowed.status,
      0,
      `ステージ済み索引が正常なのに作業ツリーの破損で拒否された: ${stagedIndexAllowed.output}`,
    );
    assert.equal(
      readFileSync(indexPath, "utf8"),
      brokenIndex,
      "許可後も作業ツリーの未ステージ編集が保全されること",
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, untrackedRel), "utf8"),
      untrackedContent,
      "許可後も未追跡ファイルが保全されること",
    );
    // 後続テストのため作業ツリーの索引を HEAD へ戻す。
    sandbox.git("checkout", "--", "docs/pharmacy/index.md");

    // 2. 設定: okf.config.json の不正をステージ後、作業ツリーだけ修復しても拒否されること。
    const validConfig = readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8");
    sandbox.writeConfig([
      "docs/pharmacy/glossary.md",
      "docs/pharmacy/01-core/model.md",
      "docs/pharmacy/01-core/consumer.md",
      "docs/pharmacy/01-core/use-cases/sample-case.md",
      "docs/pharmacy/01-core/not-found.md",
    ]);
    sandbox.git("add", sandbox.configPath);
    writeSandboxFile(sandbox.root, sandbox.configPath, validConfig);
    const configStageBefore = sandbox.git("ls-files", "--stage");
    const configBlocked = sandbox.commit("chore: 不正なOKF設定をステージする");
    assert.notEqual(
      configBlocked.status,
      0,
      `ステージ済み okf.config.json が不正なのに作業ツリー修復ですり抜けた: ${configBlocked.output}`,
    );
    assert.equal(
      sandbox.git("ls-files", "--stage"),
      configStageBefore,
      "設定検査の拒否後も index が変化しないこと",
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8"),
      validConfig,
      "設定検査の拒否後も作業ツリーの設定が保全されること",
    );
    sandbox.git("reset", "HEAD", sandbox.configPath);

    // 3. 用語集: 不正な用語集をステージ後、作業ツリーだけ修復しても拒否され、逆方向は許可されること。
    const glossaryRel = "docs/pharmacy/glossary.md";
    const glossaryPath = path.join(sandbox.root, glossaryRel);
    const brokenGlossary = [
      "---",
      "type: Glossary",
      "title: 共通用語",
      "description: 共通の用語を定義する。",
      "status: stable",
      "---",
      "",
      "# 共通用語",
      "",
      "用語表を削除した不正状態。",
      "",
    ].join("\n");
    const validUpdatedGlossary = [
      "---",
      "type: Glossary",
      "title: 共通用語",
      "description: 更新済みの共通の用語を定義する。",
      "status: stable",
      "---",
      "",
      "# 共通用語",
      "",
      EMPTY_GLOSSARY_TABLE,
      "",
    ].join("\n");

    writeSandboxFile(sandbox.root, glossaryRel, brokenGlossary);
    sandbox.git("add", glossaryRel);
    writeSandboxFile(sandbox.root, glossaryRel, validUpdatedGlossary);
    const glossaryBlocked = sandbox.commit("docs: 不正な用語集をステージする");
    assert.notEqual(
      glossaryBlocked.status,
      0,
      `ステージ済み用語集が不正なのに作業ツリー修復ですり抜けた: ${glossaryBlocked.output}`,
    );

    // 正常な用語集と再生成済み索引をステージし、作業ツリー側だけ用語集を破損させても許可されること。
    sandbox.regenerateDocsIndexes();
    sandbox.git("add", glossaryRel, "docs/pharmacy/index.md");
    writeSandboxFile(sandbox.root, glossaryRel, brokenGlossary);
    const glossaryAllowed = sandbox.commit("docs: 正常な用語集と索引をステージしてコミットする");
    assert.equal(
      glossaryAllowed.status,
      0,
      `ステージ済み用語集が正常なのに作業ツリー破損で拒否された: ${glossaryAllowed.output}`,
    );
    assert.equal(
      readFileSync(glossaryPath, "utf8"),
      brokenGlossary,
      "用語集コミット後も作業ツリーの未ステージ編集が保全されること",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-04/INV-T1: 削除済みファイルを内容検査に渡さず、文書以外の既存の部分ステージ検査も通る", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    // 1. 文書以外の各領域ファイルを削除するだけのコミットが内容検査で失敗しないこと。
    sandbox.git(
      "rm",
      "frontend/src/removable.ts",
      "backend/app/removable.py",
      "backend/tests/test_removable.py",
      "scripts/shared/removable.mts",
    );
    const deleteOnlyCommit = sandbox.commit("chore: 不要なソースとテストを削除する");
    assert.equal(
      deleteOnlyCommit.status,
      0,
      `削除のみのコミットが内容検査で失敗した: ${deleteOnlyCommit.output}`,
    );

    // 2. ファイル削除と同時に文書以外の部分ステージ検査がステージ済み内容で判定されること。
    const keepPyRel = "backend/app/keep.py";
    const keepPyPath = path.join(sandbox.root, keepPyRel);
    sandbox.git("rm", "frontend/src/keep.ts");
    writeSandboxFile(sandbox.root, keepPyRel, "VALUE = 3\n");
    sandbox.git("add", keepPyRel);
    writeSandboxFile(sandbox.root, keepPyRel, "import os\n\nVALUE = 3\n");

    const partialCleanWithDelete = sandbox.commit("chore: 削除と正常なPython変更をコミットする");
    assert.equal(
      partialCleanWithDelete.status,
      0,
      `削除併用かつステージ済み正常のコミットが失敗した: ${partialCleanWithDelete.output}`,
    );
    assert.equal(
      readFileSync(keepPyPath, "utf8"),
      "import os\n\nVALUE = 3\n",
      "コミット後も未ステージの編集が保全されること",
    );

    // 逆方向: 違反をステージし作業ツリーだけ直した場合は拒否されること。
    sandbox.git("add", keepPyRel);
    writeSandboxFile(sandbox.root, keepPyRel, "VALUE = 4\n");
    const partialDirtyBlocked = sandbox.commit("chore: 違反Python変更をステージする");
    assert.notEqual(
      partialDirtyBlocked.status,
      0,
      `ステージ済み Python 違反が作業ツリー修復ですり抜けた: ${partialDirtyBlocked.output}`,
    );
    assert.match(partialDirtyBlocked.output, /F401/);
  } finally {
    sandbox.cleanup();
  }
});

test("AC-03: OKF設定のステージ削除と型変更を作業ツリーの正常ファイルで補って通さない", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    const validConfig = readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8");

    // 1. OKF 設定を index からだけ削除し作業ツリーに正常なファイルを残しても拒否されること。
    sandbox.git("rm", "--cached", sandbox.configPath);
    assert.equal(
      readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8"),
      validConfig,
      "前提: 作業ツリーの設定ファイルが残っていること",
    );
    assert.equal(
      sandbox.git("ls-files", "--cached", sandbox.configPath),
      "",
      "前提: 設定が index から削除されていること",
    );
    const deleteBlocked = sandbox.commit("chore: OKF設定をindexから削除する");
    assert.notEqual(
      deleteBlocked.status,
      0,
      `必須設定の無いコミットが作業ツリーの設定補完ですり抜けた: ${deleteBlocked.output}`,
    );
    assert.match(
      deleteBlocked.output,
      /OKF 設定ファイルが見つかりません/,
      `OKF 設定欠落の診断文言が出力されない: ${deleteBlocked.output}`,
    );
    assert.match(
      deleteBlocked.output,
      /\.agents\/project\/config\/okf\.config\.json/,
      `OKF 設定パスを含む診断が出力されない: ${deleteBlocked.output}`,
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8"),
      validConfig,
      "拒否後も作業ツリーの設定が保全されること",
    );
    assert.equal(
      sandbox.git("ls-files", "--cached", sandbox.configPath),
      "",
      "拒否後も index の削除状態が保全されること",
    );
    sandbox.git("reset", "--hard", "HEAD");

    // 2. OKF 設定の型変更（通常ファイル→シンボリックリンク）単独でも docs 検査で拒否されること。
    const hashed = spawnSync("git", ["-C", sandbox.root, "hash-object", "-w", "--stdin"], {
      input: "package.json\n",
      encoding: "utf8",
    });
    assert.equal(hashed.status, 0, `シンボリックリンク先ブロブの作成に失敗した: ${hashed.stderr}`);
    const blob = hashed.stdout.trim();
    sandbox.git("update-index", "--add", "--cacheinfo", `120000,${blob},${sandbox.configPath}`);
    assert.match(
      sandbox.git("diff", "--cached", "--name-status"),
      /T\s+\.agents\/project\/config\/okf\.config\.json/,
      "前提: 設定の型変更だけがステージされていること",
    );
    const symlinkBlocked = sandbox.commit("chore: OKF設定をシンボリックリンクに置き換える");
    assert.notEqual(
      symlinkBlocked.status,
      0,
      `型変更だけの設定変更が docs 検査を通ってしまった: ${symlinkBlocked.output}`,
    );
    assert.match(
      symlinkBlocked.output,
      /(?:シンボリックリンクは許可されていません|OKF 設定(?:ファイルが(?:見つかりません|通常ファイルではありません)| JSON の解析に失敗しました))(?:: | \()/,
      `型変更の診断が出力されない: ${symlinkBlocked.output}`,
    );
    assert.match(symlinkBlocked.output, /\.agents\/project\/config\/okf\.config\.json/);
    assert.equal(
      readFileSync(path.join(sandbox.root, sandbox.configPath), "utf8"),
      validConfig,
      "拒否後も作業ツリーの設定が保全されること",
    );
    assert.match(
      sandbox.git("ls-files", "--stage", sandbox.configPath),
      /^120000 /,
      "拒否後も index の型変更が保全されること",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("AC-03: Pythonと文書を混在させてもRuff用の補完がdocs検査の判定を変えない", () => {
  const sandbox = createDocsPreCommitSandbox();
  try {
    const keepPyRel = "backend/app/keep.py";
    const consumerRel = "docs/pharmacy/01-core/consumer.md";
    const foundationRel = "backend/app/domain/foundation/entities.py";
    const appendConsumerBody = (line: string) => {
      const consumerPath = path.join(sandbox.root, consumerRel);
      writeSandboxFile(
        sandbox.root,
        consumerRel,
        `${readFileSync(consumerPath, "utf8")}\n${line}\n`,
      );
    };

    // 1. 未追跡のドメイン型が作業ツリーにあっても、ステージ済みのPythonと文書のコミットは通ること。
    const untrackedType = "class UntrackedProbe:\n    pass\n";
    writeSandboxFile(sandbox.root, foundationRel, untrackedType);
    writeSandboxFile(sandbox.root, keepPyRel, "VALUE = 3\n");
    sandbox.git("add", keepPyRel);
    appendConsumerBody("未追跡型がある状態で追記した本文。");
    sandbox.git("add", consumerRel);
    const untrackedAllowed = sandbox.commit("test: 未追跡型がある状態でPythonと文書をコミットする");
    assert.equal(
      untrackedAllowed.status,
      0,
      `未追跡の型が docs 検査に混入して正常なコミットを拒否した: ${untrackedAllowed.output}`,
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, foundationRel), "utf8"),
      untrackedType,
      "コミット後も未追跡ファイルが保全されること",
    );
    rmSync(path.join(sandbox.root, foundationRel), { force: true });

    // 2. 追跡中のドメイン型と用語集の登録行を用意する。
    const trackedType = "class TrackedProbe:\n    pass\n";
    const glossaryRel = "docs/pharmacy/glossary.md";
    const glossaryPath = path.join(sandbox.root, glossaryRel);
    writeSandboxFile(sandbox.root, foundationRel, trackedType);
    writeSandboxFile(
      sandbox.root,
      glossaryRel,
      readFileSync(glossaryPath, "utf8").replace(
        EMPTY_GLOSSARY_TABLE,
        `${EMPTY_GLOSSARY_TABLE}\n| プローブ用語 | TrackedProbe | Entity | foundation/entities.py | プローブ型を定義する。 | テスト用。 |`,
      ),
    );
    sandbox.git("add", foundationRel, glossaryRel);
    sandbox.git("commit", "--no-verify", "-m", "test: 追跡型と用語集登録を用意する");

    // 3. 型のステージ削除に作業ツリー側のコピーがあっても、用語集行が残るコミットは拒否されること。
    sandbox.git("rm", foundationRel);
    writeSandboxFile(sandbox.root, foundationRel, trackedType);
    assert.equal(
      sandbox.git("ls-files", "--cached", foundationRel),
      "",
      "前提: 型ファイルが index から削除されていること",
    );
    writeSandboxFile(sandbox.root, keepPyRel, "VALUE = 5\n");
    sandbox.git("add", keepPyRel);
    appendConsumerBody("ステージ削除した型のコピーがある状態で追記した本文。");
    sandbox.git("add", consumerRel);
    const stagedDeleteBlocked = sandbox.commit(
      "test: ステージ削除した型のコピーがある状態でコミットする",
    );
    assert.notEqual(
      stagedDeleteBlocked.status,
      0,
      `ステージ削除した型の作業ツリー側コピーで docs 検査がすり抜けた: ${stagedDeleteBlocked.output}`,
    );
    assert.match(
      stagedDeleteBlocked.output,
      /docs整合|TrackedProbe|対象実装|用語集|foundation\/entities/,
      `型欠落の診断が出力されない: ${stagedDeleteBlocked.output}`,
    );
    assert.equal(
      readFileSync(path.join(sandbox.root, foundationRel), "utf8"),
      trackedType,
      "拒否後も作業ツリー側のコピーが保全されること",
    );
    assert.equal(
      sandbox.git("ls-files", "--cached", foundationRel),
      "",
      "拒否後も index の削除状態が保全されること",
    );
  } finally {
    sandbox.cleanup();
  }
});

test("リンク済み worktree の split index で実フックが文書を検査できる", () => {
  const sandbox = createDocsPreCommitSandbox();
  const linkedRoot = mkdtempSync(path.join(os.tmpdir(), "git-hook-linked-docs-"));
  const gitArgs = [
    "-C",
    linkedRoot,
    "-c",
    "user.name=Test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "core.hooksPath=.githooks",
  ];
  const git = (...args: string[]): string =>
    execFileSync("git", [...gitArgs, ...args], { encoding: "utf8" }).trim();
  try {
    sandbox.git("config", "core.fsmonitor", "false");
    sandbox.git("config", "index.skipHash", "false");
    sandbox.git("worktree", "add", "--detach", linkedRoot);
    for (const relative of ["backend/.venv", "node_modules/yaml"]) {
      const target = path.join(linkedRoot, relative);
      mkdirSync(path.dirname(target), { recursive: true });
      symlinkSync(
        path.join(sandbox.root, relative),
        target,
        process.platform === "win32" ? "junction" : "dir",
      );
    }
    const doc = "docs/pharmacy/01-core/model.md";
    const original = readFileSync(path.join(linkedRoot, doc), "utf8");
    writeSandboxFile(linkedRoot, doc, `${original}\n<!-- hook regression -->\n`);
    git("add", doc);
    sandbox.git("config", "core.splitIndex", "true");
    git("update-index", "--split-index");
    assert.notEqual(git("rev-parse", "--shared-index-path"), "");

    const committed = spawnSync(
      "git",
      [...gitArgs, "commit", "-m", "docs: モデルの注記を更新する"],
      {
        cwd: linkedRoot,
        encoding: "utf8",
        timeout: 60_000,
      },
    );
    assert.equal(sandbox.git("config", "--bool", "core.bare"), "false");
    assert.equal(committed.status, 0, `${committed.stdout}${committed.stderr}`);
    assert.match(committed.stderr, /docs整合: 成功/);
    assert.equal(sandbox.git("status", "--porcelain"), "");
  } finally {
    rmSync(linkedRoot, { recursive: true, force: true });
    sandbox.cleanup();
  }
});

test("Python 文脈の補完はスナップショットのリンクをたどらない", () => {
  const fixture = mkdtempSync(path.join(os.tmpdir(), "hook-context-links-"));
  try {
    const source = path.join(fixture, "source");
    const snapshot = path.join(fixture, "snapshot");
    const sibling = path.join(fixture, "sibling");
    mkdirSync(sibling);
    mkdirSync(path.join(snapshot, "backend"), { recursive: true });
    writeSandboxFile(source, "backend/app/__init__.py", "# package\n");
    symlinkSync(
      sibling,
      path.join(snapshot, "backend", "app"),
      process.platform === "win32" ? "junction" : "dir",
    );
    const stagedLink = path.join(snapshot, "backend", "linked.py");
    if (process.platform !== "win32") {
      writeSandboxFile(source, "backend/linked.py", "# context\n");
      symlinkSync("missing.py", stagedLink);
    }
    copyBackendPythonContext(source, snapshot, ["backend/tests/test_example.py"]);
    assert.deepEqual(readdirSync(sibling), []);
    if (process.platform !== "win32") {
      assert.equal(lstatSync(stagedLink).isSymbolicLink(), true);
      assert.equal(existsSync(path.join(snapshot, "backend", "missing.py")), false);
    }
  } finally {
    rmSync(fixture, { recursive: true, force: true });
  }
});

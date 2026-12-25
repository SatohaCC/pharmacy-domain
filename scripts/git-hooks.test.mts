import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  chmodSync,
  cpSync,
  existsSync,
  mkdtempSync,
  mkdirSync,
  readFileSync,
  rmdirSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { installGitHooks } from "../.agent-kit/scripts/install-git-hooks.mts";
import {
  copyBackendPythonContext,
  executeAgentKitReadonlyStep,
  getPrePushChangedFiles,
} from "./run-git-hook.mts";

test("コミットを遮断し、正常なコミットと既存pushフックを維持する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "..");
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "core.commentChar", "#");
    git("config", "--local", "commit.cleanup", "default");
    git("config", "--local", "commit.gpgSign", "false");
    git("config", "--local", "merge.ff", "true");
    mkdirSync(path.join(root, "scripts"));
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    for (const name of ["run-git-hook.mts", "check-layers.mts", "tool-runner.mts"])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    for (const name of ["mask-code.mts", "check-local-paths.mts", "check-test-assertions.py"])
      cpSync(
        path.join(sourceRoot, ".agent-kit", "scripts", name),
        path.join(root, ".agent-kit", "scripts", name),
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

    const unrelatedMerge = spawnSync("git", [...commitArgs, "Merge その他の変更"], { encoding: "utf8" });
    assert.notEqual(unrelatedMerge.status, 0);
    assert.match(unrelatedMerge.stderr, /Conventional Commits/);

    const commented = spawnSync("git", [...commitArgs, "# 件名として保存される行", "-m", validHeader], {
      encoding: "utf8",
    });
    assert.notEqual(commented.status, 0);
    assert.match(commented.stderr, /Conventional Commits/);

    const allowed = spawnSync(
      "git",
      [...gitArgs, "-c", "commit.cleanup=strip", "commit", "-m", "# 取り除かれるコメント", "-m", validHeader],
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
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", validHeader);
    git("switch", main);
    const mergeHeader = "Merge https://example.invalid/maintenance";

    git(...gitArgs.slice(2), "merge", "--no-ff", "--no-commit", "maintenance");
    const merge = spawnSync(
      "git",
      [...gitArgs, "commit", "-m", mergeHeader],
      { encoding: "utf8" },
    );
    assert.equal(merge.status, 0, merge.stderr);
    assert.equal(git("log", "-1", "--format=%s"), mergeHeader);
    const amend = spawnSync("git", [...gitArgs, "commit", "--amend", "--no-edit"], { encoding: "utf8" });

    assert.equal(amend.status, 0, amend.stderr);
    assert.equal(git("log", "-1", "--format=%s"), mergeHeader);
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

test("親の Git 設定と引き継ぎ対象外のフックを維持する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-test-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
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
  const sourceRoot = path.resolve(import.meta.dirname, "..");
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
    mkdirSync(path.join(root, "scripts"), { recursive: true });
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    mkdirSync(path.join(root, "backend", "tests"), { recursive: true });
    for (const name of ["run-git-hook.mts", "check-layers.mts", "tool-runner.mts"])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    for (const name of ["mask-code.mts", "check-local-paths.mts", "check-test-assertions.py"])
      cpSync(
        path.join(sourceRoot, ".agent-kit", "scripts", name),
        path.join(root, ".agent-kit", "scripts", name),
      );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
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
    writeFileSync(path.join(root, "frontend", "src", "probe.ts"), "export const probe = 1;\n", "utf8");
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
      [
        path.join(root, ".agent-kit", "scripts", "check-test-assertions.py"),
        "--files",
        "backend/tests/test_probe_violation.py",
      ],
      { cwd: root, encoding: "utf8" },
    );
    assert.notEqual(ciEntry.status, 0);
    assert.match(`${ciEntry.stdout ?? ""}${ciEntry.stderr ?? ""}`, /audit-count-gte/);

    // CI の既定モード（全体走査）でも同じ違反が落ちる。
    const ciDefault = spawnSync(
      python,
      [path.join(root, ".agent-kit", "scripts", "check-test-assertions.py")],
      {
        cwd: root,
        encoding: "utf8",
      },
    );
    assert.notEqual(ciDefault.status, 0);
    assert.match(`${ciDefault.stdout ?? ""}${ciDefault.stderr ?? ""}`, /audit-count-gte/);

    // rename を伴うステージ済み変更も pre-commit の対象から漏れない。
    git("mv", "backend/tests/test_probe_violation.py", "backend/tests/test_probe_renamed.py");
    const renamedBlocked = spawnSync("git", [...gitArgs, "commit", "-m", header], {
      cwd: root,
      encoding: "utf8",
    });
    assert.notEqual(renamedBlocked.status, 0, "rename 変更も pre-commit が止めること");
    assert.match(
      `${renamedBlocked.stdout ?? ""}${renamedBlocked.stderr ?? ""}`,
      /audit-count-gte/,
    );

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
    assert.notEqual(partiallyStagedBlocked.status, 0, "ステージ済みの違反は部分ステージでも止めること");
    assert.match(
      `${partiallyStagedBlocked.stdout ?? ""}${partiallyStagedBlocked.stderr ?? ""}`,
      /audit-count-gte/,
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
  const mergeBase = (_ref: string, sha: string): string | null => (sha === "local2" ? "base" : null);
  const stdinText = [
    "refs/heads/main local1 refs/heads/main remote",
    "refs/heads/new local2 refs/heads/new 0000000000000000000000000000000000000000",
  ].join("\n");
  assert.deepEqual(getPrePushChangedFiles(stdinText, diff, mergeBase)?.sort(), [
    "backend/app/domain/model.py",
    "notes.txt",
  ]);
  assert.equal(getPrePushChangedFiles(stdinText, diff, () => null), null);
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

test("agent-kit編集禁止ステップはステージ済みの汎用層変更を拒否する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-hook-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "..");
  try {
    const git = (...args: string[]) =>
      execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "user.name", "Test");
    git("config", "--local", "user.email", "test@example.invalid");
    git("config", "--local", "commit.gpgsign", "false");
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    // ガード本体を複製し、モジュール不在の終了コードで素通り成功しないようにする。
    cpSync(
      path.join(sourceRoot, ".agent-kit", "scripts", "check-agent-kit-readonly.mts"),
      path.join(root, ".agent-kit", "scripts", "check-agent-kit-readonly.mts"),
    );
    writeFileSync(path.join(root, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", path.join(".agent-kit", "note.txt"));

    const prev = process.env.ALLOW_AGENT_KIT_EDIT;
    delete process.env.ALLOW_AGENT_KIT_EDIT;
    try {
      const blocked = executeAgentKitReadonlyStep(root);
      assert.equal(blocked.status, 1);
      assert.match(blocked.output, /\.agent-kit/);
    } finally {
      if (prev === undefined) {
        delete process.env.ALLOW_AGENT_KIT_EDIT;
      } else {
        process.env.ALLOW_AGENT_KIT_EDIT = prev;
      }
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("pre-commitは.agent-kitの削除のみステージ時もガードで遮断する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-e2e-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "..");
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "commit.gpgsign", "false");
    mkdirSync(path.join(root, "scripts"));
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    mkdirSync(path.join(root, ".agents", "config"), { recursive: true });
    for (const name of ["run-git-hook.mts", "check-layers.mts", "tool-runner.mts"])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    for (const name of ["check-local-paths.mts", "check-agent-kit-readonly.mts"])
      cpSync(
        path.join(sourceRoot, ".agent-kit", "scripts", name),
        path.join(root, ".agent-kit", "scripts", name),
      );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    writeFileSync(path.join(root, ".agents", "config", "agent-kit.json"), "{}\n");
    installGitHooks(root);

    const gitArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];
    writeFileSync(path.join(root, ".agent-kit", "old.txt"), "旧内容\n");
    git("add", ".");
    const prev = process.env.ALLOW_AGENT_KIT_EDIT;
    // 準備コミット自体は明示許可で通す（.agent-kit 追加を含むため）。
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    const setup = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 準備コミット"], {
      encoding: "utf8",
    });
    delete process.env.ALLOW_AGENT_KIT_EDIT;
    assert.equal(setup.status, 0, setup.stderr);

    // 削除のみステージしたコミットはガードで遮断される。
    execFileSync("git", ["-C", root, "rm", "--quiet", ".agent-kit/old.txt"]);
    const blocked = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルを削除"], {
      encoding: "utf8",
    });
    assert.notEqual(blocked.status, 0);
    assert.match(blocked.stderr, /agent-kit編集禁止ガード: 失敗/);

    // 明示許可では同じ削除コミットが通る。
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    try {
      const allowed = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルを削除"], {
        encoding: "utf8",
      });
      assert.equal(allowed.status, 0, allowed.stderr);
    } finally {
      if (prev === undefined) {
        delete process.env.ALLOW_AGENT_KIT_EDIT;
      } else {
        process.env.ALLOW_AGENT_KIT_EDIT = prev;
      }
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("pre-commitは.agent-kit外への改名のみステージ時もガードで遮断する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-rename-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "..");
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "commit.gpgsign", "false");
    mkdirSync(path.join(root, "scripts"));
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    mkdirSync(path.join(root, ".agents", "config"), { recursive: true });
    for (const name of ["run-git-hook.mts", "check-layers.mts", "tool-runner.mts"])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    for (const name of ["check-local-paths.mts", "check-agent-kit-readonly.mts"])
      cpSync(
        path.join(sourceRoot, ".agent-kit", "scripts", name),
        path.join(root, ".agent-kit", "scripts", name),
      );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    writeFileSync(path.join(root, ".agents", "config", "agent-kit.json"), "{}\n");
    installGitHooks(root);

    const gitArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];
    writeFileSync(path.join(root, ".agent-kit", "old.txt"), "旧内容\n");
    git("add", ".");
    const prev = process.env.ALLOW_AGENT_KIT_EDIT;
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    const setup = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 準備コミット"], {
      encoding: "utf8",
    });
    delete process.env.ALLOW_AGENT_KIT_EDIT;
    assert.equal(setup.status, 0, setup.stderr);

    // 改名のみステージしたコミットはガードで遮断される。
    execFileSync("git", ["-C", root, "mv", ".agent-kit/old.txt", "moved-out.txt"]);
    const blocked = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルを移動"], {
      encoding: "utf8",
    });
    assert.notEqual(blocked.status, 0);
    assert.match(blocked.stderr, /agent-kit編集禁止ガード: 失敗/);

    // 明示許可では同じ改名コミットが通る。
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    try {
      const allowed = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルを移動"], {
        encoding: "utf8",
      });
      assert.equal(allowed.status, 0, allowed.stderr);
    } finally {
      if (prev === undefined) {
        delete process.env.ALLOW_AGENT_KIT_EDIT;
      } else {
        process.env.ALLOW_AGENT_KIT_EDIT = prev;
      }
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("pre-commitは.agent-kitの種別変更 (T) のみステージ時もガードで遮断する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-typechange-test-"));
  const sourceRoot = path.resolve(import.meta.dirname, "..");
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "core.hooksPath", ".git/hooks");
    git("config", "--local", "commit.gpgsign", "false");
    mkdirSync(path.join(root, "scripts"));
    mkdirSync(path.join(root, ".agent-kit", "scripts"), { recursive: true });
    mkdirSync(path.join(root, ".agents", "config"), { recursive: true });
    for (const name of ["run-git-hook.mts", "check-layers.mts", "tool-runner.mts"])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
    for (const name of ["check-local-paths.mts", "check-agent-kit-readonly.mts"])
      cpSync(
        path.join(sourceRoot, ".agent-kit", "scripts", name),
        path.join(root, ".agent-kit", "scripts", name),
      );
    cpSync(path.join(sourceRoot, ".githooks"), path.join(root, ".githooks"), { recursive: true });
    writeFileSync(path.join(root, ".agents", "config", "agent-kit.json"), "{}\n");
    installGitHooks(root);

    const gitArgs = ["-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"];
    writeFileSync(path.join(root, ".agent-kit", "old.txt"), "旧内容\n");
    git("add", ".");
    const prev = process.env.ALLOW_AGENT_KIT_EDIT;
    try {
      process.env.ALLOW_AGENT_KIT_EDIT = "1";
      const setup = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 準備コミット"], {
        encoding: "utf8",
      });
      delete process.env.ALLOW_AGENT_KIT_EDIT;
      assert.equal(setup.status, 0, setup.stderr);

      // OS の symlink 権限に依存せず Git インデックス上で種別変更 (T) を作成する
      const sha = execFileSync("git", ["-C", root, "hash-object", "-w", "--stdin"], {
        input: "target.txt",
        encoding: "utf8",
      }).trim();
      git("update-index", "--cacheinfo", `120000,${sha},.agent-kit/old.txt`);
      assert.match(git("diff", "--cached", "--name-status"), /^T\t\.agent-kit\/old\.txt$/m);

      const blocked = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルの種別変更"], {
        encoding: "utf8",
      });
      assert.notEqual(blocked.status, 0);
      assert.match(blocked.stderr, /agent-kit編集禁止ガード: 失敗/);

      process.env.ALLOW_AGENT_KIT_EDIT = "1";
      const allowed = spawnSync("git", [...gitArgs, "commit", "-m", "chore: 汎用層ファイルの種別変更"], {
        encoding: "utf8",
      });
      assert.equal(allowed.status, 0, allowed.stderr);
    } finally {
      if (prev === undefined) {
        delete process.env.ALLOW_AGENT_KIT_EDIT;
      } else {
        process.env.ALLOW_AGENT_KIT_EDIT = prev;
      }
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

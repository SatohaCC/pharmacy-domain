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
import { checkLocalPaths } from "./check-local-paths.mts";
import { stagedReview, topics } from "./implementation-review.mts";
import { installGitHooks } from "./install-git-hooks.mts";
import {
  copyBackendPythonContext,
  createStagedSnapshot,
  getPrePushChangedFiles,
  getPrePushFreezeStatuses,
  getPushedSubjects,
  getStagedEntries,
  isRedPush,
} from "./run-git-hook.mts";

const review = "## 実装者の振り返り\n" + topics.map((topic) => "- " + topic + ": 該当なし（フック検証用のフィクスチャ）").join("\n");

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
    for (const name of [
      "run-git-hook.mts",
      "implementation-review.mts",
      "mask-code.mts",
      "check-layers.mts",
      "check-red-freeze.mts",
      "check-required-red-freeze.mts",
      "verify-red-result.mts",
      "lint-review-hook.mts",
      "check-local-paths.mts",
      "check-test-assertions.py",
    ])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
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
    const missing = spawnSync("git", [...commitArgs, validHeader], { encoding: "utf8" });
    assert.notEqual(missing.status, 0);
    assert.match(missing.stderr, /振り返りを記録/);
    stagedReview(root, review);
    writeFileSync(path.join(root, "sample.txt"), "updated\n");
    git("add", "sample.txt");
    const stale = spawnSync("git", [...commitArgs, validHeader], { encoding: "utf8" });
    assert.notEqual(stale.status, 0);
    assert.match(stale.stderr, /振り返りを記録/);
    stagedReview(root, review);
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
    stagedReview(root, review);
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", validHeader);
    const eventFile = path.join(root, ".git", "pull-request.json");
    const event = { pull_request: { body: review, base: { sha: git("rev-parse", main) }, head: { sha: git("rev-parse", "HEAD") } } };
    const runReviewCi = () => {
      writeFileSync(eventFile, JSON.stringify(event));
      return spawnSync(process.execPath, ["scripts/implementation-review.mts", "ci"], {
        cwd: root, encoding: "utf8", env: { ...process.env, GITHUB_EVENT_PATH: eventFile },
      });
    };
    const validCi = runReviewCi();
    assert.equal(validCi.status, 0, validCi.stderr);
    event.pull_request.body = review.replace("フック検証用のフィクスチャ", "転記後に変更したフィクスチャ");
    const invalidCi = runReviewCi();
    assert.notEqual(invalidCi.status, 0);
    assert.match(invalidCi.stderr, /振り返りと先頭コミットの記録が一致しません/);
    stagedReview(root, event.pull_request.body, main);
    git(...gitArgs.slice(2), "commit", "--allow-empty", "-m", validHeader);
    event.pull_request.head.sha = git("rev-parse", "HEAD");
    const refreshedCi = runReviewCi();
    assert.equal(refreshedCi.status, 0, refreshedCi.stderr);
    git("switch", main);
    const mergeHeader = "Merge https://example.invalid/maintenance";

    git(...gitArgs.slice(2), "merge", "--no-ff", "--no-commit", "maintenance");
    stagedReview(root, review, "maintenance");
    const merge = spawnSync(
      "git",
      [...gitArgs, "commit", "-m", mergeHeader],
      { encoding: "utf8" },
    );
    assert.equal(merge.status, 0, merge.stderr);
    assert.equal(git("log", "-1", "--format=%s"), mergeHeader);
    event.pull_request.body = review;
    event.pull_request.base.sha = git("rev-parse", "maintenance");
    event.pull_request.head.sha = git("rev-parse", "HEAD");
    const mergedCi = runReviewCi();
    assert.equal(mergedCi.status, 0, mergedCi.stderr);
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
    // AC-01: 既存フックがあっても導入を諦めず、絶対パスで配線して既存フックを維持する。
    mkdirSync(path.join(root, ".githooks"), { recursive: true });
    for (const event of ["pre-commit", "commit-msg", "pre-push"])
      writeFileSync(path.join(root, ".githooks", event), "#!/bin/sh\nexit 0\n");
    writeFileSync(path.join(root, ".git", "hooks", "post-commit"), "#!/bin/sh\nexit 23\n");
    chmodSync(path.join(root, ".git", "hooks", "post-commit"), 0o755);
    assert.equal(installGitHooks(root), true);
    // 設定ファイルから直接読む（実行環境によっては git が hooksPath を落とすため）。
    const readHooksPath = () =>
      /^\s*hooksPath\s*=\s*(.+)$/m.exec(readFileSync(path.join(root, ".git", "config"), "utf8"))?.[1]?.trim() ?? "";
    const installedPath = readHooksPath();
    assert.equal(path.isAbsolute(installedPath), true, "core.hooksPath は絶対パスであること");
    // 実行環境が既存フック自体を取り除く場合はラッパー生成を確認できないため除く。
    if (existsSync(path.join(root, ".git", "hooks", "post-commit")))
      assert.match(readFileSync(path.join(installedPath, "post-commit"), "utf8"), /post-commit/);
    // 後から既存フックが増えても導入済みを解除せず、再導入で取り込む。
    writeFileSync(path.join(root, ".git", "hooks", "post-merge"), "#!/bin/sh\nexit 24\n");
    chmodSync(path.join(root, ".git", "hooks", "post-merge"), 0o755);
    assert.equal(installGitHooks(root), true);
    assert.equal(readHooksPath(), installedPath);
    if (existsSync(path.join(root, ".git", "hooks", "post-merge")))
      assert.match(readFileSync(path.join(installedPath, "post-merge"), "utf8"), /post-merge/);
    // 旧形式（相対 .githooks）で導入済みでも解除せず絶対パスへ移行する。
    git("config", "--local", "template.previousHooksPath", ".git/hooks");
    git("config", "--local", "core.hooksPath", ".githooks");
    assert.equal(installGitHooks(root), true);
    assert.equal(path.isAbsolute(readHooksPath()), true);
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
    mkdirSync(path.join(root, "backend", "tests"), { recursive: true });
    for (const name of [
      "run-git-hook.mts",
      "implementation-review.mts",
      "mask-code.mts",
      "check-layers.mts",
      "check-red-freeze.mts",
      "check-required-red-freeze.mts",
      "verify-red-result.mts",
      "lint-review-hook.mts",
      "check-local-paths.mts",
      "check-test-assertions.py",
    ])
      cpSync(path.join(sourceRoot, "scripts", name), path.join(root, "scripts", name));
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
    stagedReview(root, review);
    const cleanFrontendCommit = spawnSync(
      "git",
      [...earlyGitArgs, "commit", "-m", "test: frontendプローブを追加する"],
      { cwd: root, encoding: "utf8" },
    );
    assert.equal(cleanFrontendCommit.status, 0, cleanFrontendCommit.stderr);

    // 空ファイルのコミットがスナップショット検査で誤遮断されないこと。
    writeFileSync(path.join(root, "backend", "tests", "probe_empty.py"), "", "utf8");
    git("add", "backend/tests/probe_empty.py");
    stagedReview(root, review);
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
        path.join(root, "scripts", "check-test-assertions.py"),
        "--files",
        "backend/tests/test_probe_violation.py",
      ],
      { cwd: root, encoding: "utf8" },
    );
    assert.notEqual(ciEntry.status, 0);
    assert.match(`${ciEntry.stdout ?? ""}${ciEntry.stderr ?? ""}`, /audit-count-gte/);

    // CI の既定モード（全体走査）でも同じ違反が落ちる。
    const ciDefault = spawnSync(python, [path.join(root, "scripts", "check-test-assertions.py")], {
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

test("AC-01: push されるコミット件名の一覧を範囲ごとに取得する", () => {
  const logged = (range: string): string[] | null => {
    if (range === "remote..local1") return ["test(red): Red を記録する"];
    if (range === "base..local2") return ["test(red): 2 件目", "docs: 追記"];
    return null;
  };
  const mergeBase = (_ref: string, sha: string): string | null => (sha === "local2" ? "base" : null);
  const stdinText = [
    "refs/heads/main local1 refs/heads/main remote",
    "refs/heads/new local2 refs/heads/new 0000000000000000000000000000000000000000",
  ].join("\n");
  assert.deepEqual(getPushedSubjects(stdinText, logged, mergeBase), [
    "test(red): Red を記録する",
    "test(red): 2 件目",
    "docs: 追記",
  ]);
  assert.equal(getPushedSubjects(stdinText, () => null, mergeBase), null);
  assert.equal(getPushedSubjects("", logged, mergeBase), null);
});

test("AC-01: Red push は全件名が test(red) で差分がテスト関連のみのときに限る", () => {
  const red = ["test(red): Red を記録する"];
  const mixed = ["test(red): Red を記録する", "docs: 追記"];
  const testOnly = [{ path: "backend/tests/unit/test_new.py", status: "A" as const }];
  const withDocs = [
    { path: "backend/tests/unit/test_new.py", status: "A" as const },
    { path: "docs/pharmacy/README.md", status: "M" as const },
  ];
  assert.equal(isRedPush(red, ["backend/tests/unit/test_new.py"], testOnly), true);
  assert.equal(isRedPush(mixed, ["backend/tests/unit/test_new.py"], testOnly), false);
  assert.equal(isRedPush(red, ["docs/pharmacy/README.md"], withDocs), false);
  assert.equal(isRedPush([], ["backend/tests/unit/test_new.py"], testOnly), false);
  assert.equal(isRedPush(null, ["backend/tests/unit/test_new.py"], testOnly), false);
  assert.equal(isRedPush(red, null, testOnly), false);
  assert.equal(isRedPush(red, ["backend/tests/unit/test_new.py"], null), false);
});

test("AC-01: pre-push の差分状態は削除と改名を区別して返す", () => {
  const diff = (range: string): string[] | null => {
    if (range === "remote..local1") return ["D", "backend/tests/unit/test_old.py"];
    if (range === "base..local2") {
      return ["R100", "backend/tests/unit/test_old.py", "backend/tests/unit/test_new.py"];
    }
    return null;
  };
  const mergeBase = (_ref: string, sha: string): string | null => (sha === "local2" ? "base" : null);
  assert.deepEqual(
    getPrePushFreezeStatuses("refs/heads/main local1 refs/heads/main remote", diff, mergeBase),
    [{ path: "backend/tests/unit/test_old.py", status: "D" }],
  );
  assert.deepEqual(
    getPrePushFreezeStatuses(
      "refs/heads/new local2 refs/heads/new 0000000000000000000000000000000000000000",
      diff,
      mergeBase,
    ),
    [
      { path: "backend/tests/unit/test_old.py", status: "R" },
      { path: "backend/tests/unit/test_new.py", status: "R" },
    ],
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

test("AC-01: 削除・型変更・シンボリックリンクも pre-commit 対象に含める", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-staged-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "user.name", "Test");
    git("config", "user.email", "test@example.invalid");
    writeFileSync(path.join(root, "gone.txt"), "gone\n");
    writeFileSync(path.join(root, "typed.txt"), "typed\n");
    git("add", ".");
    git("commit", "--quiet", "-m", "chore: 初期化する");
    git("rm", "--quiet", "gone.txt");
    rmSync(path.join(root, "typed.txt"));
    symlinkSync("gone.txt", path.join(root, "typed.txt"));
    git("add", "typed.txt");
    symlinkSync("/etc/hosts", path.join(root, "link.txt"));
    git("add", "link.txt");
    const entries = getStagedEntries(root);
    assert.ok(entries, "ステージ済み一覧が取得できること");
    const byPath = new Map(entries.map((entry) => [entry.path, entry]));
    assert.equal(byPath.get("gone.txt")?.status, "D");
    assert.equal(byPath.get("typed.txt")?.status, "T");
    assert.equal(byPath.get("link.txt")?.mode, "120000");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("AC-01: スナップショットは作業ツリーではなく index の設定・検査器・文脈を使う", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-snapshot-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  let snapshot: string | undefined;
  try {
    git("init", "--quiet", "--initial-branch=main");
    git("config", "user.name", "Test");
    git("config", "user.email", "test@example.invalid");
    mkdirSync(path.join(root, "frontend", "config"), { recursive: true });
    mkdirSync(path.join(root, "backend", "app"), { recursive: true });
    mkdirSync(path.join(root, "scripts"), { recursive: true });
    writeFileSync(path.join(root, "frontend", "biome.json"), "{\"index\":true}\n");
    writeFileSync(path.join(root, "frontend", "config", "plugin.grit"), "index plugin\n");
    writeFileSync(path.join(root, "backend", "app", "mod.py"), "VALUE = 'index'\n");
    writeFileSync(path.join(root, "scripts", "check-test-assertions.py"), "# index checker\n");
    writeFileSync(path.join(root, "frontend", "src.ts"), "export const value = 1;\n");
    git("add", ".");
    git("commit", "--quiet", "-m", "chore: 初期化する");
    // 未ステージで設定・検査器・文脈を弱体化しても、スナップショットには混入しない。
    writeFileSync(path.join(root, "frontend", "biome.json"), "{\"worktree\":true}\n");
    writeFileSync(path.join(root, "frontend", "config", "plugin.grit"), "worktree plugin\n");
    writeFileSync(path.join(root, "backend", "app", "mod.py"), "VALUE = 'worktree'\n");
    writeFileSync(path.join(root, "scripts", "check-test-assertions.py"), "# worktree checker\n");
    writeFileSync(path.join(root, "backend", "test_probe.py"), "def test_probe() -> None:\n    assert True\n");
    git("add", "backend/test_probe.py", "frontend/src.ts");
    snapshot = createStagedSnapshot(["backend/test_probe.py", "frontend/src.ts"], root);
    assert.ok(snapshot, "スナップショットが作成できること");
    assert.match(readFileSync(path.join(snapshot, "frontend", "biome.json"), "utf8"), /index/);
    assert.match(readFileSync(path.join(snapshot, "frontend", "config", "plugin.grit"), "utf8"), /index plugin/);
    assert.match(readFileSync(path.join(snapshot, "backend", "app", "mod.py"), "utf8"), /index/);
    assert.match(readFileSync(path.join(snapshot, "scripts", "check-test-assertions.py"), "utf8"), /index checker/);
  } finally {
    if (snapshot) rmSync(snapshot, { recursive: true, force: true });
    rmSync(root, { recursive: true, force: true });
  }
});

test("AC-01: .agents/hooks.json 破損は常時走る検査で検出される", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-hooks-json-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet", "--initial-branch=main");
    mkdirSync(path.join(root, ".agents"), { recursive: true });
    writeFileSync(path.join(root, ".agents", "hooks.json"), "{ broken json\n");
    git("add", ".agents/hooks.json");
    const problems = checkLocalPaths({ root, staged: true });
    assert.deepEqual(problems, [{ file: ".agents/hooks.json", line: 1 }]);
    writeFileSync(path.join(root, ".agents", "hooks.json"), "{}\n");
    git("add", ".agents/hooks.json");
    assert.deepEqual(checkLocalPaths({ root, staged: true }), []);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("AC-02: frontend / scripts の Red と helper 変更も Red push として扱う", () => {
  const subjects = ["test(red): Red を記録する"];
  assert.equal(
    isRedPush(subjects, ["frontend/src/features/auth/api.test.ts"], [
      { path: "frontend/src/features/auth/api.test.ts", status: "A" as const },
      { path: "frontend/src/test/helpers.ts", status: "M" as const },
    ]),
    true,
  );
  assert.equal(
    isRedPush(subjects, ["scripts/check-example.test.mts"], [
      { path: "scripts/check-example.test.mts", status: "A" as const },
      { path: "scripts/check-layers.mts", status: "M" as const },
    ]),
    true,
  );
});

test("AC-01: 実行権限のない旧フックは復活させず、core.hooksPath=/dev/null は上書きしない", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-test-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet");
    mkdirSync(path.join(root, ".githooks"), { recursive: true });
    for (const event of ["pre-commit", "commit-msg", "pre-push"])
      writeFileSync(path.join(root, ".githooks", event), "#!/bin/sh\nexit 0\n");
    // 無効化された（実行権限のない）旧フックと、有効な旧フック。
    writeFileSync(path.join(root, ".git", "hooks", "post-commit"), "#!/bin/sh\nexit 23\n");
    chmodSync(path.join(root, ".git", "hooks", "post-commit"), 0o644);
    writeFileSync(path.join(root, ".git", "hooks", "post-merge"), "#!/bin/sh\nexit 24\n");
    chmodSync(path.join(root, ".git", "hooks", "post-merge"), 0o755);
    assert.equal(installGitHooks(root), true);
    const wrapperDir = path.join(root, ".git", "template-hooks");
    // 実行環境が既存フック自体を取り除く場合はラッパー生成を確認できないため除く。
    if (existsSync(path.join(root, ".git", "hooks", "post-commit")))
      assert.equal(existsSync(path.join(wrapperDir, "post-commit")), false, "実行権限のない旧フックをラッパー化しない");
    if (existsSync(path.join(root, ".git", "hooks", "post-merge")))
      assert.equal(existsSync(path.join(wrapperDir, "post-merge")), true, "実行可能な旧フックは引き継ぐ");

    // フック無効化の明示設定は上書きしない。
    const configPath = path.join(root, ".git", "config");
    const config = readFileSync(configPath, "utf8").replace(/^\s*hooksPath\s*=.*$/m, "\thooksPath = /dev/null");
    writeFileSync(configPath, config);
    // 実行環境が hooksPath 設定自体を取り除く場合は確認できないため除く。
    const localHooksPath = spawnSync("git", ["-C", root, "config", "--local", "--get", "core.hooksPath"], { encoding: "utf8" });
    if (localHooksPath.stdout.trim() === "/dev/null") {
      assert.equal(installGitHooks(root), false);
      assert.match(readFileSync(configPath, "utf8"), /hooksPath\s*=\s*\/dev\/null/);
    }
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

test("AC-01: docs 検査の未ステージ混入は未追跡 docs と README も見る", async () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "git-hook-docs-"));
  const git = (...args: string[]) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  try {
    git("init", "--quiet");
    git("config", "user.name", "Test User");
    git("config", "user.email", "test@example.com");
    mkdirSync(path.join(root, "docs"), { recursive: true });
    writeFileSync(path.join(root, "README.md"), "init\n");
    writeFileSync(path.join(root, "docs", "a.md"), "a\n");
    git("add", "README.md", "docs/a.md");
    git("commit", "-m", "chore: initial", "--quiet");
    const mod = await import("./run-git-hook.mts") as Record<string, unknown>;
    const unstagedDocsChanges = mod.unstagedDocsChanges as (rootDir: string) => string[] | null;
    assert.deepEqual(unstagedDocsChanges(root), []);
    writeFileSync(path.join(root, "README.md"), "changed\n");
    writeFileSync(path.join(root, "docs", "b.md"), "untracked\n");
    writeFileSync(path.join(root, "docs", "a.md"), "staged\n");
    git("add", "docs/a.md");
    const changes = unstagedDocsChanges(root) ?? [];
    assert.equal(changes.includes("README.md"), true, "未ステージ README を検出する");
    assert.equal(changes.includes("docs/b.md"), true, "未追跡 docs を検出する");
    assert.equal(changes.includes("docs/a.md"), false, "ステージ済み docs は混入ではない");
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  chmodSync,
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { type TestContext, test } from "node:test";

function fixture(t: TestContext) {
  const temp = mkdtempSync(path.join(os.tmpdir(), "hook-coexist-"));
  t.after(() => rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, "repo");
  const source = path.resolve(import.meta.dirname, "../..");
  const previous = path.join(temp, "existing hooks");
  const remote = path.join(temp, "remote.git");
  mkdirSync(previous);
  mkdirSync(root);
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  const run = (mode: string) =>
    spawnSync(process.execPath, ["scripts/shared/install-git-hooks.mts", mode], {
      cwd: root,
      encoding: "utf8",
      env: { ...process.env, CI: "" },
    });
  git("init", "--quiet", "--initial-branch=main");
  git("config", "core.hooksPath", previous);
  git("config", "user.email", "fixture@example.invalid");
  git("config", "user.name", "Test");
  git("config", "commit.gpgSign", "false");
  cpSync(path.join(source, ".githooks"), path.join(root, ".githooks"), { recursive: true });
  for (const file of [
    "install-git-hooks",
    "run-git-hook",
    "check-layers",
    "check-local-paths",
    "tool-runner",
  ]) {
    const name = "scripts/shared/" + file + ".mts";
    cpSync(path.join(source, name), path.join(root, name));
  }
  writeFileSync(path.join(previous, "config.json"), "{}");
  writeFileSync(
    path.join(previous, "pre-push"),
    [
      "#!/bin/sh",
      'echo "$1|$2" >> args.log',
      "cat >> refs.log",
      "if test -f deny-previous; then exit 27; fi",
      "exit 0",
      "",
    ].join("\n"),
  );
  chmodSync(path.join(previous, "pre-push"), 0o755);
  return { root, previous, remote, run, git };
}

test("診断で接続状態を区別し、補助ファイルとの共存、再設定、復旧を明示的に行う", (t) => {
  const { root, previous, git, run } = fixture(t);
  const config = () => git("config", "--local", "--list");
  const original = config();
  const diagnosis = run("--diagnose");
  assert.notEqual(diagnosis.status, 0);
  for (const event of ["pre-commit", "commit-msg", "pre-push"]) {
    assert.match(diagnosis.stdout, new RegExp(event + ": 未接続"));
  }
  assert.match(diagnosis.stdout, /hooks:coexist/);
  assert.equal(config(), original);
  assert.match(run("").stdout, /未接続/);
  assert.equal(config(), original);
  assert.equal(run("--coexist").status, 0);
  assert.equal(run("--coexist").status, 0);
  assert.equal(git("config", "core.hooksPath"), ".githooks");
  assert.equal(run("--diagnose").status, 0);
  const launcher = path.join(root, ".githooks", "pre-commit");
  writeFileSync(launcher, "#!/bin/sh\nexit 0\n");
  assert.match(run("--diagnose").stdout, /pre-commit: 判定不能/);
  assert.equal(run("--restore").status, 0);
  assert.equal(config(), original);
  assert.equal(readFileSync(path.join(previous, "config.json"), "utf8"), "{}");
  writeFileSync(path.join(previous, "post-commit"), "#!/bin/sh\nexit 0\n");
  assert.notEqual(run("--coexist").status, 0);
  assert.equal(config(), original);
});

test("既存フックとプロジェクトが双方とも push を拒否でき、ref と引数は一度だけ届く", (t) => {
  const { root, remote, git, run } = fixture(t);
  const scripts = {
    typecheck: "node verify.cjs",
    "test:backend": "node -v",
    "test:frontend": "node -v",
    "test:scripts": "node -v",
  };
  writeFileSync(path.join(root, "package.json"), JSON.stringify({ private: true, scripts }));
  writeFileSync(
    path.join(root, "verify.cjs"),
    'if (require("node:fs").existsSync("deny-project")) process.exit(1);',
  );
  git("init", "--bare", "--quiet", remote);
  git("remote", "add", "origin", remote);
  writeFileSync(path.join(root, ".gitattributes"), ".githooks/* text eol=lf\n");
  git("add", ".githooks", "scripts", ".gitattributes");
  git("commit", "-m", "test: 検査用リポジトリを準備する");
  assert.equal(run("--coexist").status, 0);
  assert.equal(run("--coexist").status, 0);
  git("add", ".");
  assert.throws(() => git("commit", "-m", "invalid"), /Conventional Commits/);
  git("commit", "-m", "test: 配線を確認する");
  const sha = git("rev-parse", "HEAD");
  const push = () => spawnSync("git", ["-C", root, "push", "origin", "main"], { encoding: "utf8" });
  for (const deny of ["deny-previous", "deny-project"]) {
    const marker = path.join(root, deny);
    writeFileSync(marker, "");
    assert.notEqual(push().status, 0);
    assert.equal(git("ls-remote", "origin", "refs/heads/main"), "");
    rmSync(marker);
  }
  const success = push();
  assert.equal(success.status, 0, success.stderr);
  assert.equal(git("ls-remote", "origin", "refs/heads/main").split("\t")[0], sha);
  const lines = (file: string) => readFileSync(path.join(root, file), "utf8").trim().split(/\r?\n/);
  assert.deepEqual(
    lines("refs.log"),
    Array(3).fill("refs/heads/main " + sha + " refs/heads/main " + "0".repeat(sha.length)),
  );
  assert.deepEqual(
    lines("args.log").map((line) => line.replaceAll("\\", "/")),
    Array(3).fill("origin|" + remote.replaceAll("\\", "/")),
  );
  const other = path.join(path.dirname(root), "other");
  git("worktree", "add", "--detach", other, "HEAD");
  assert.ok(existsSync(path.join(other, ".githooks", "pre-commit")));
  writeFileSync(path.join(other, "probe.txt"), ["C:", "Users", "example", "secret"].join("/"));
  git("-C", other, "add", "probe.txt");
  assert.throws(
    () => git("-C", other, "commit", "-m", "test: 別の作業場所で検査する"),
    /コミットを中止/,
  );
});

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { test, type TestContext } from "node:test";

const guard = path.join(import.meta.dirname, "check-agent-kit-readonly.mts");

function fixture(t: TestContext) {
  const cwd = mkdtempSync(path.join(tmpdir(), "kit-guard-"));
  t.after(() => {
    // テスト専用の一時 Git リポジトリを削除する。
    rmSync(cwd, { recursive: true, force: true });
  });
  const git = (...args: string[]) => execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
  git("init", "-q", "-b", "main");
  git("config", "user.name", "Test");
  git("config", "user.email", "test@example.invalid");
  git("config", "commit.gpgsign", "false");
  mkdirSync(path.join(cwd, ".git", "test-hooks"));
  git("config", "core.hooksPath", ".git/test-hooks");
  git("commit", "-qm", "initial", "--allow-empty");
  const base = git("rev-parse", "HEAD");
  const stageKit = () => {
    mkdirSync(path.join(cwd, ".agent-kit"), { recursive: true });
    writeFileSync(path.join(cwd, ".agent-kit", "file"), "kit");
    git("add", ".agent-kit/file");
  };
  const run = (args: string[], allow = "0", runFrom = cwd) =>
    spawnSync(process.execPath, [guard, ...args], {
      cwd: runFrom,
      encoding: "utf8",
      env: { ...process.env, ALLOW_AGENT_KIT_EDIT: allow },
    });
  return { cwd, git, base, stageKit, run };
}

test("staged guard covers unrelated paths, override, subtree messages, rename and deletion", (t) => {
  const { cwd, git, stageKit, run } = fixture(t);
  const args = ["--staged"];
  writeFileSync(path.join(cwd, "outside"), "outside");
  git("add", "outside");
  assert.equal(run(args).status, 0);
  stageKit();
  const rejected = run(args);
  assert.equal(rejected.status, 1);
  assert.match(rejected.stderr, /\.agents\//);
  assert.equal(run(args, "1").status, 0);
  const message = path.join(cwd, ".git", "SQUASH_MSG");
  writeFileSync(message, "Squashed '.agent-kit/' content from commit abc\n");
  assert.equal(run(args).status, 0);
  writeFileSync(message, "Merge commit 'abc' as '.agent-kit'\n");
  assert.equal(run(args).status, 0);
  writeFileSync(message, "Squashed '.other/' content from commit abc\n");
  assert.equal(run(args).status, 1);
  const mergeMessage = path.join(cwd, ".git", "MERGE_MSG");
  writeFileSync(mergeMessage, "git-subtree-dir: .other\n");
  assert.equal(run(args).status, 1);
  writeFileSync(mergeMessage, "git-subtree-dir: .agent-kit\n");
  assert.equal(run(args).status, 0);
  rmSync(mergeMessage);
  git("commit", "-qm", "kit");
  git("mv", ".agent-kit/file", "moved");
  assert.equal(run(args).status, 1);
  git("mv", "moved", ".agent-kit/file");
  git("rm", ".agent-kit/file");
  assert.equal(run(args).status, 1);
});

for (const { name, message, config, expected, diagnostic } of [
  { name: "direct", message: "direct", expected: 1 },
  { name: "blank trailer", message: "edit\n\nAllow-Agent-Kit-Edit: ", config: '{"guard":{"allowCommitTrailer":true}}', expected: 1 },
  { name: "missing config", message: "edit\n\nAllow-Agent-Kit-Edit: reason", expected: 1 },
  { name: "disabled trailer", message: "edit\n\nAllow-Agent-Kit-Edit: reason", config: '{"guard":{"allowCommitTrailer":false}}', expected: 1 },
  { name: "allowed trailer", message: "edit\n\nAllow-Agent-Kit-Edit: reason", config: '{"guard":{"allowCommitTrailer":true}}', expected: 0 },
  { name: "subtree trailer", message: "subtree\n\ngit-subtree-dir: .agent-kit", expected: 0 },
  { name: "subtree add", message: "Add 'abc' as '.agent-kit'", expected: 0 },
  { name: "invalid JSON", message: "edit", config: "{", expected: 1, diagnostic: /agent-kit\.json/ },
  { name: "invalid property", message: "edit", config: '{"guard":{"allowCommitTrailer":1}}', expected: 1, diagnostic: /真偽値/ },
]) {
  test(`base guard: ${name}`, (t) => {
    const { cwd, git, base, stageKit, run } = fixture(t);
    stageKit();
    git("commit", "-qm", message);
    if (config !== undefined) {
      mkdirSync(path.join(cwd, ".agents", "config"), { recursive: true });
      writeFileSync(path.join(cwd, ".agents/config/agent-kit.json"), config);
    }
    const result = run(["--base", base], "1");
    assert.equal(result.status, expected, result.stderr);
    if (diagnostic) assert.match(result.stderr, diagnostic);
  });
}

test("base guard skips merge commits and examines every non-merge change", (t) => {
  const { git, base, stageKit, run } = fixture(t);
  git("switch", "-qc", "sync");
  stageKit();
  git("commit", "-qm", "Squashed '.agent-kit/' content from commit abc");
  git("switch", "-q", "main");
  git("merge", "--no-ff", "-qm", "merge sync", "sync");
  assert.equal(run(["--base", base]).status, 0);
  git("rm", ".agent-kit/file");
  git("commit", "-qm", "direct deletion");
  stageKit();
  git("commit", "-qm", "subtree\n\ngit-subtree-dir: .agent-kit");
  assert.equal(run(["--base", base]).status, 1);
});

test("guard resolves staged changes, Git messages and config from a subdirectory", (t) => {
  const { cwd, git, base, stageKit, run } = fixture(t);
  const nested = path.join(cwd, "nested");
  mkdirSync(nested);
  stageKit();
  assert.equal(run(["--staged"], "0", nested).status, 1);
  const message = path.join(cwd, ".git", "MERGE_MSG");
  writeFileSync(message, "git-subtree-dir: .agent-kit\n");
  assert.equal(run(["--staged"], "0", nested).status, 0);
  rmSync(message);
  git("commit", "-qm", "edit\n\nAllow-Agent-Kit-Edit: reason");
  assert.equal(run(["--base", base], "0", nested).status, 1);
  mkdirSync(path.join(cwd, ".agents/config"), { recursive: true });
  writeFileSync(path.join(cwd, ".agents/config/agent-kit.json"), '{"guard":{"allowCommitTrailer":true}}');
  const allowed = run(["--base", base], "0", nested);
  assert.equal(allowed.status, 0, allowed.stderr);
});

test("base guard passes unrelated committed changes", (t) => {
  const { cwd, git, base, run } = fixture(t);
  writeFileSync(path.join(cwd, "outside"), "outside");
  git("add", "outside");
  git("commit", "-qm", "outside");
  assert.equal(run(["--base", base]).status, 0);
});

test("base guard passes changes confined to a merge commit", (t) => {
  const { git, base, stageKit, run } = fixture(t);
  git("commit", "-qm", "base", "--allow-empty");
  const baseCommit = git("rev-parse", "HEAD");
  stageKit();
  const merge = git("commit-tree", git("write-tree"), "-p", baseCommit, "-p", base, "-m", "merge");
  git("update-ref", "HEAD", merge);
  assert.equal(git("diff", "--name-only", `${baseCommit}...HEAD`, "--", ".agent-kit/"), ".agent-kit/file");
  assert.equal(git("rev-list", "--no-merges", `${baseCommit}..HEAD`), "");
  const result = run(["--base", baseCommit]);
  assert.equal(result.status, 0, result.stderr);
});

test("guard rejects invalid CLI arguments with usage", (t) => {
  const { run } = fixture(t);
  for (const args of [[], ["--unknown"], ["--staged", "extra"], ["--base"], ["--base", "HEAD", "extra"]]) {
    const result = run(args);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /Usage:/);
  }
});

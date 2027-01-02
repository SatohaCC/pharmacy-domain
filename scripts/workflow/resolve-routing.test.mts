import assert from "node:assert/strict";
import { execFileSync, type SpawnSyncReturns, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { type TestContext, test } from "node:test";

const cli = join(import.meta.dirname, "resolve-routing.mts");
const devWorkflow = ".agents/skills/dev-workflow/SKILL.md";
const issueRouter = ".agents/skills/issue-router/SKILL.md";
const projectContext = ".agents/project-context.md";
const routing = ".agents/skills/issue-router/routing.json";
const mid = "complexity:mid";
const main = "origin/main";

function config() {
  return JSON.parse(
    readFileSync(
      join(import.meta.dirname, "../../.agents/skills/issue-router/routing.json"),
      "utf8",
    ),
  );
}

function repository(t: TestContext) {
  const cwd = mkdtempSync(join(tmpdir(), "resolve-routing-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  // フックから実行した場合も親のリポジトリや index に触れない。
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)),
  );
  const options = { cwd, env, encoding: "utf8" as const };
  const git = (...args: string[]) =>
    execFileSync(
      "git",
      [
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.org",
        "-c",
        "commit.gpgSign=false",
        "-c",
        "core.hooksPath=.git/hooks",
        ...args,
      ],
      options,
    ).trim();
  git("init", "-q", "-b", "parent");

  function write(file: string, content: string) {
    const path = join(cwd, file);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, content);
  }

  function commit(ref: string, overrides: Record<string, string | null> = {}) {
    const files = {
      [devWorkflow]: "# dev-workflow",
      [issueRouter]: "# issue-router",
      [projectContext]: "# 運用規約",
      [routing]: JSON.stringify(config()),
      ...overrides,
    };
    for (const [file, content] of Object.entries(files)) {
      if (content === null) rmSync(join(cwd, file), { force: true });
      else write(file, content);
    }
    git("add", "-A");
    git("commit", "-q", "-m", ref);
    const sha = git("rev-parse", "HEAD");
    git("update-ref", `refs/remotes/${ref}`, sha);
    return sha;
  }

  function resolve(ref: string, sha: string, complexity = mid) {
    const result = spawnSync(process.execPath, [cli, ref, complexity, sha], options);
    assert.ifError(result.error);
    assert.equal(result.signal, null);
    return result;
  }

  return { git, write, commit, resolve };
}

function plan(result: SpawnSyncReturns<string>) {
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout);
}

function assertStopped(result: SpawnSyncReturns<string>, ...details: string[]) {
  assert.notEqual(result.status, 0);
  assert.equal(result.stdout, "");
  for (const detail of details) {
    assert.ok(result.stderr.includes(detail), `診断に ${detail} が必要: ${result.stderr}`);
  }
}

test("AC-01 親に red がない場合も新版の場合も同じ基準で design と red を別々に返す", (t) => {
  const repo = repository(t);
  const old = config();
  delete old.routes[mid].red;
  const parent = repo.commit("origin/old", { [routing]: JSON.stringify(old) });
  const sha = repo.commit(main);

  const current = repo.resolve(main, sha);
  repo.git("switch", "-q", "--detach", parent);
  const previous = repo.resolve(main, sha);

  const expected = plan(current);
  assert.deepEqual(plan(previous), expected);
  const design = {
    driverKind: "antigravity",
    model: "gemini-4-neon",
    options: { thought_level: "medium" },
  };
  assert.deepEqual(expected.targets.design, design);
  assert.deepEqual(expected.targets.red, design);
});

test("AC-02 依存 PR の同一 SHA から手順と工程別の委譲先を解決する", (t) => {
  const repo = repository(t);
  const parent = repo.commit(main);
  const baseRef = "origin/feature/dependency";
  const dependency = config();
  dependency.routes[mid].red = ["gpt-6.2-sol", "xhigh"];
  dependency.reviewMaxRounds = 3;
  const sha = repo.commit(baseRef, { [routing]: JSON.stringify(dependency) });
  repo.git("switch", "-q", "--detach", parent);

  const result = repo.resolve(baseRef, sha);

  assert.deepEqual(plan(result), {
    baseRef,
    sha,
    complexity: mid,
    sources: {
      devWorkflow: `${sha}:${devWorkflow}`,
      issueRouter: `${sha}:${issueRouter}`,
      projectContext: `${sha}:${projectContext}`,
      routing: `${sha}:${routing}`,
    },
    targets: {
      prePlan: {
        driverKind: "muse",
        model: "muse-ember-1.1",
        options: { reasoningEffort: "high" },
      },
      design: {
        driverKind: "antigravity",
        model: "gemini-4-neon",
        options: { thought_level: "medium" },
      },
      red: { driverKind: "codex", model: "gpt-6.2-sol", options: { reasoningEffort: "xhigh" } },
      review: [
        { driverKind: "codex", model: "gpt-6.2-sol", options: { reasoningEffort: "low" } },
        { driverKind: "muse", model: "muse-wonder-1.0", options: { reasoningEffort: "high" } },
      ],
      implementation: {
        driverKind: "muse",
        model: "muse-ember-1.1",
        options: { reasoningEffort: "max" },
      },
      escalation: {
        driverKind: "muse",
        model: "muse-spark-1.3",
        options: { reasoningEffort: "max" },
      },
      finalize: {
        driverKind: "muse",
        model: "muse-ember-1.1",
        options: { reasoningEffort: "max" },
      },
    },
    reviewMaxRounds: 3,
    checkCommand: "pnpm check",
  });
});

test("AC-02 再開時は両 SHA と変更された手順を示して止まり、再判定後の SHA で再開できる", (t) => {
  const repo = repository(t);
  const previous = repo.commit(main);
  const sha = repo.commit(main, { [issueRouter]: "# 更新後の手順" });

  const stale = repo.resolve(main, previous);

  assertStopped(stale, previous, sha, issueRouter);
  assert.equal(plan(repo.resolve(main, sha)).sha, sha);
});

test("AC-03 取得不能でも成功時でも親の HEAD・index・作業中の変更を保つ", (t) => {
  const repo = repository(t);
  const sha = repo.commit(main);
  repo.write(routing, "ステージ済み");
  repo.git("add", routing);
  repo.write(routing, "作業中");
  const snapshot = () => [
    repo.git("rev-parse", "HEAD"),
    repo.git("diff", "--cached"),
    repo.git("diff"),
  ];
  const before = snapshot();

  const missing = repo.resolve("origin/missing", sha);
  assert.deepEqual(snapshot(), before);
  const current = repo.resolve(main, sha);

  assert.deepEqual(snapshot(), before);
  assertStopped(missing, "origin/missing");
  assert.equal(plan(current).sha, sha);
});

for (const file of [devWorkflow, issueRouter, projectContext, routing]) {
  test(`AC-03 基準に ${file} がなければ親のファイルで補わず停止する`, (t) => {
    const repo = repository(t);
    const parent = repo.commit("origin/parent");
    const sha = repo.commit(main, { [file]: null });
    repo.git("switch", "-q", "--detach", parent);

    assertStopped(repo.resolve(main, sha), file);
  });
}

for (const [detail, change] of [
  [
    "red",
    (data: Record<string, any>) => {
      delete data.routes[mid].red;
    },
  ],
  [
    "review",
    (data: Record<string, any>) => {
      data.routes[mid].review = [];
    },
  ],
  [
    "implementation",
    (data: Record<string, any>) => {
      data.implementation = ["undefined-model", "low"];
    },
  ],
  [
    "design",
    (data: Record<string, any>) => {
      data.routes[mid].design[1] = "invalid-effort";
    },
  ],
  [
    "effortOption",
    (data: Record<string, any>) => {
      delete data.models["gemini-4-neon"].effortOption;
    },
  ],
] as const) {
  test(`AC-03 ${detail} の欠落・不正を特定して委譲前に停止する`, (t) => {
    const repo = repository(t);
    const invalid = config();
    change(invalid);
    const sha = repo.commit(main, { [routing]: JSON.stringify(invalid) });
    repo.write(routing, JSON.stringify(config()));

    assertStopped(repo.resolve(main, sha), detail);
  });
}

test("AC-03 基準の routing.json が壊れていればそのパスを示して停止する", (t) => {
  const repo = repository(t);
  const sha = repo.commit(main, { [routing]: "{" });

  assertStopped(repo.resolve(main, sha), routing);
});

test("AC-01 旧版の親に CLI がなくても基準コミットから手順と CLI を取得して実行できる", (t) => {
  const repo = repository(t);
  const script = ".agents/skills/issue-router/scripts/resolve-routing.mjs";
  const old = config();
  delete old.routes[mid].red;
  const parent = repo.commit("origin/old", { [routing]: JSON.stringify(old) });
  const sha = repo.commit(main, {
    [devWorkflow]: "# 新版の開発手順",
    [issueRouter]: "# 新版の委譲手順",
    [script]: readFileSync(cli, "utf8"),
  });
  repo.git("switch", "-q", "--detach", parent);
  assert.equal(repo.git("ls-files", script), "");
  const ref = "refs/remotes/origin/main";
  const pinned = repo.git("rev-parse", "--verify", `${ref}^{commit}`);
  const result = spawnSync(
    process.execPath,
    ["--input-type=module-typescript", "-", ref, mid, pinned],
    {
      cwd: repo.git("rev-parse", "--show-toplevel"),
      env: Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key))),
      encoding: "utf8",
      input: repo.git("cat-file", "blob", `${pinned}:${script}`),
    },
  );

  const { sources, targets } = plan(result);
  assert.equal(pinned, sha);
  assert.equal(repo.git("cat-file", "blob", sources.devWorkflow), "# 新版の開発手順");
  assert.equal(repo.git("cat-file", "blob", sources.issueRouter), "# 新版の委譲手順");
  assert.equal(repo.git("cat-file", "blob", sources.projectContext), "# 運用規約");
  assert.equal(targets.design.model, "gemini-4-neon");
  assert.equal(targets.red.model, "gemini-4-neon");
  assert.equal(repo.git("rev-parse", "HEAD"), parent);
});

test("AC-02 運用規約だけの変更も再開時の関連差分に含める", (t) => {
  const repo = repository(t);
  const previous = repo.commit(main);
  const sha = repo.commit(main, { [projectContext]: "# 変更後の運用規約" });

  assertStopped(repo.resolve(main, previous), previous, sha, projectContext);
});

test("AC-02 依存先の履歴変更後は追跡先だけを更新し、再判定まで委譲を止める", (t) => {
  const repo = repository(t);
  const root = repo.commit(main);
  const previous = repo.commit("origin/dep", { [issueRouter]: "# 旧手順" });
  repo.git("switch", "-q", "--detach", root);
  const rewritten = repo.commit("origin/rewritten", { [issueRouter]: "# 新手順" });
  repo.git("branch", "dep", rewritten);
  repo.git("switch", "-q", "--detach", previous);
  repo.git("remote", "add", "origin", ".");

  // 一時リポジトリ内で手順書の明示 refspec を実際に使う。
  const skill = readFileSync(
    join(import.meta.dirname, "../../.agents/skills/issue-router/SKILL.md"),
    "utf8",
  );
  const spec = skill.match(
    /git fetch origin (\+?refs\/heads\/<base>:refs\/remotes\/origin\/<base>)/,
  );
  assert.ok(spec?.[1]);
  repo.git("fetch", "-q", "origin", spec[1].replaceAll("<base>", "dep"));

  assert.equal(repo.git("rev-parse", "HEAD"), previous);
  assertStopped(repo.resolve("origin/dep", previous), previous, rewritten, issueRouter);
  assert.equal(plan(repo.resolve("origin/dep", rewritten)).sha, rewritten);
});

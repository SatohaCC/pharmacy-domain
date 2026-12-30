import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const policy = JSON.parse(readFileSync(new URL("../routing.json", import.meta.url)));
const source = readFileSync(new URL("workflow.mjs", import.meta.url), "utf8")
  .replace(/^import .*;$/gm, "")
  .replace("/* SETTINGS */ null", "config")
  .replace("export default workflow", "workflow");

// T3 の逐次実行と外部コマンドをメモリ内で代替する。
function simulate(level, { tasks = [], failPost = false, occupied = false, escalateAt, blocked = false, retry = false,
  closed = false, local = false, mismatch = false, dependency = false, children = false, moved = false } = {}) {
  const events = [];
  const repository = "example/repo";
  const pass = function* (value) { return value; };
  const config = { policy, repository, project: "project", root: ".", base: "main" };
  const T3 = {
    workflow: (name, options, run) => run,
    subject: pass, title: pass,
    step: (name, options, value) => pass(value),
    stop: reason => { events.push(["stop", reason]); throw Error(reason); },
    agent(name, { model }) {
      events.push([name, model.model, model.options[0].value]);
      return pass({ value: {
        design: "方針", redCases: "AC-01", tasks, completed: true, summary: "結果",
        sameErrorTwice: name === escalateAt,
        blockingFindings: blocked ? ["未解消"] : [],
      } });
    },
  };
  const run = runInNewContext(source, {
    config, T3, Schema: { Struct: Object, Array: Array },
    Effect: { fn: fn => fn, sync: fn => fn() },
    resolve: () => "tree",
    mkdirSync() { if (occupied) throw Object.assign(Error("EEXIST"), { code: "EEXIST" }); },
    execFileSync(program, args) {
      events.push([program, ...args]);
      if (program === "git") {
        if (args.includes("rev-parse")) return "abc";
        return local && args.includes("--list") ? "t3/issue-1" : "";
      }
      if (args[0] === "pr") return JSON.stringify({
        url: "pr", state: "OPEN", headRefOid: mismatch ? "other" : "abc", headRefName: "t3/issue-1",
        baseRefName: "main", statusCheckRollup: [{ name: "Check", status: "IN_PROGRESS" }],
      });
      if (args[1].endsWith("/issues/1")) return JSON.stringify({
        html_url: "https://github.com/" + (moved ? "other/repo" : repository) + "/issues/1",
        state: closed ? "closed" : "open", labels: [{ name: "ready" }, { name: "complexity:" + level }],
      });
      if (args[1].endsWith("/sub_issues")) return children ? "[{}]" : "[]";
      if (args[1].endsWith("/blocked_by")) return dependency ? '[[{"state":"open"}]]' : "[]";
      if (args.includes("--slurp")) return retry ? JSON.stringify([[{
        user: { login: "author" }, html_url: "comment",
        body: "<!-- issue-router:design:t3/issue-1 -->\n\n## 最小設計\n\n方針\n\n## Red テスト設計\n\nAC-01\n\n## 実装の分担\n\n一括実装",
      }]]) : "[]";
      if (args.includes("POST")) {
        if (failPost) throw Error("投稿失敗");
        return JSON.stringify({ html_url: "comment" });
      }
      return "author";
    },
  });
  const result = run({
    key: "1", projectId: config.project, url: "https://github.com/example/repo/issues/1",
    state: { category: "open" }, labels: [{ name: "ready" }, { name: "complexity:" + level }],
  });
  try { events.push(["result", result.next().value]); } catch (error) { events.push([error.message]); }
  return events;
}

test("難易度ごとの設計、記録、Red、実装、独立レビュー", () => {
  for (const level of ["trivial", "low", "mid", "high"]) {
    const events = simulate(level);
    const names = events.map(event => event[0]);
    const post = events.findIndex(event => event.includes("POST"));
    assert.ok(names.indexOf("design-tests") >= 0 && post > names.indexOf("design-tests"));
    assert.ok(names.indexOf("write-red") > post);
    assert.equal(names.includes("subtask-1"), false);
    assert.equal(events.find(e => e[0] === "design-tests")[1], level === "low" ? "gpt-6.3-astra" : "gemini-4-neon");
    assert.match(events.at(-1)[1], /CI Check IN_PROGRESS/);
    assert.deepEqual(events.filter(e => !["gh", "git", "result"].includes(e[0])).slice(-3), [
      ["work-on-issue", "muse-ember-1.1", "max"],
      ["independent-review", "gpt-6.2-sol", level === "high" ? "medium" : "low"],
      ["finalize-pr", "muse-ember-1.1", "max"],
    ]);
  }
});

test("分担と移譲で差分を保持し、最終指摘が残れば停止", () => {
  const events = simulate("high", { tasks: ["A", "B"], escalateAt: "work-on-issue", blocked: true });
  assert.ok(events.some(e => e[0] === "subtask-2"));
  assert.equal(events.find(e => e[0] === "work-on-issue-escalated")[1], "muse-spark-1.3");
  assert.equal(events.some(e => e.includes("reset") || e.includes("clean")), false);
  assert.equal(events.at(-1)[0], "未解消");
  assert.equal(events.some(e => e[0] === "finalize-pr"), false);
});

test("分担・修正で同じ失敗が続けば次の担当は Spark", () => {
  for (const escalateAt of ["subtask-1", "fix-blocking-findings-1"]) {
    const events = simulate("high", { tasks: ["A"], escalateAt, blocked: true });
    const index = events.findIndex(e => e[0] === escalateAt);
    assert.ok(index > 0);
    assert.equal(events[index + 1][1], "muse-spark-1.3");
  }
});

test("再試行で既存の設計記録を再利用する", () => {
  const events = simulate("low", { retry: true });
  assert.equal(events.some(e => e.includes("POST")), false);
  assert.ok(events.some(e => e[0] === "write-red"));
});

test("作業場所の競合や設計投稿失敗時は Red に進まない", () => {
  for (const options of [{ occupied: true }, { failPost: true }]) {
    const events = simulate("mid", options);
    assert.equal(events.some(e => e[0] === "write-red"), false);
    if (options.occupied) assert.equal(events.at(-2)[0], "stop");
    else assert.equal(events.at(-1)[0], "投稿失敗");
  }
});

test("最新の Issue・依存・既存ブランチが不適格なら設計前に停止する", () => {
  for (const options of [{ closed: true }, { local: true }, { dependency: true }, { children: true }, { moved: true }]) {
    const events = simulate("mid", options);
    assert.equal(events.at(-2)[0], "stop");
    assert.equal(events.some(e => e.includes("worktree") || e.includes("design-tests")), false);
  }
});

test("提出報告が成功でも head が違えば停止する", () => {
  const events = simulate("mid", { mismatch: true });
  assert.equal(events.at(-2)[0], "stop");
  assert.match(events.at(-1)[0], /head SHA/);
});

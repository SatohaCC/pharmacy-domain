import { execFileSync } from "node:child_process";
import { mkdirSync, rmdirSync } from "node:fs";
import { resolve } from "node:path";

// 導入時に設定を固定し、作業中の編集が実行中のルートに影響しないようにする。
const settings = /* SETTINGS */ null;
const { project, repository, root, policy } = settings;
const { workflow, agent, step, stop, subject, title, Issue } = T3;
const text = Schema.String;
const planSchema = Schema.Struct({
  design: text,
  redCases: text,
  tasks: Schema.Array(text),
});
const workSchema = Schema.Struct({
  completed: Schema.Boolean,
  sameErrorTwice: Schema.Boolean,
  summary: text,
});
const reviewSchema = Schema.Struct({
  blockingFindings: Schema.Array(text),
  summary: text,
});

function command(program, args, input) {
  return execFileSync(program, args, {
    cwd: root, encoding: "utf8", input, windowsHide: true, timeout: 120000,
  }).trim();
}

function prepare(tree, branch, base, number, level) {
  const endpoint = "repos/" + repository + "/issues/" + number;
  const current = JSON.parse(command("gh", ["api", endpoint]));
  const labels = current.labels.map(label => label.name);
  if (current.html_url !== "https://github.com/" + repository + "/issues/" + number ||
      current.state !== "open" || current.pull_request || !labels.includes("ready") ||
      labels.includes("refining") || !labels.includes(level) ||
      labels.filter(name => name.startsWith("complexity:")).length !== 1) {
    return "GitHub の状態または難易度が変わりました";
  }
  const children = JSON.parse(command("gh", ["api", endpoint + "/sub_issues"]));
  const blockers = JSON.parse(command("gh", ["api", endpoint + "/dependencies/blocked_by", "--paginate", "--slurp"]));
  if (children.length || blockers.flat().some(item => item.state !== "closed")) {
    return "分割済みの親または未解決の依存があります";
  }
  // 同名ディレクトリを排他的に確保する。中断時も他の実行から再利用させない。
  command("git", ["fetch", "origin", "refs/heads/" + base + ":refs/remotes/origin/" + base]);
  const remote = command("git", ["ls-remote", "--heads", "origin", "refs/heads/" + branch]);
  const local = command("git", ["branch", "--list", branch]);
  if (remote || local) return "既存ブランチを確認してください " + branch;
  try {
    mkdirSync(tree);
  } catch (error) {
    if (error.code === "EEXIST") return "作業場所が使用中です " + tree;
    throw error;
  }
  try {
    command("git", ["worktree", "add", "-b", branch, tree, "origin/" + base]);
  } catch (error) {
    // この実行で確保した空ディレクトリだけを解放する。
    try { rmdirSync(tree); } catch { /* 作業ファイルが残る場合は保持する。 */ }
    return "worktree 作成失敗 " + error.message;
  }
  return "";
}

function inspectPullRequest(tree, branch, base) {
  const head = command("git", ["-C", tree, "rev-parse", "HEAD"]);
  const fields = "url,state,headRefOid,headRefName,baseRefName,statusCheckRollup";
  const pr = JSON.parse(command("gh", ["pr", "view", branch, "--repo", repository, "--json", fields]));
  if (!pr.url || pr.state !== "OPEN" || pr.headRefName !== branch ||
      pr.baseRefName !== base || pr.headRefOid !== head) {
    return { ok: false, detail: "対象 PR の状態・ブランチ・head SHA が一致しません" };
  }
  const checks = pr.statusCheckRollup.map(check =>
    (check.name || check.context) + " " + (check.conclusion || check.status || check.state));
  return { ok: true, detail: [pr.url, head, "CI " + (checks.join(", ") || "未登録")].join("\n") };
}

function recordDesign(number, plan, branch) {
  const target = "repos/" + repository + "/issues/" + number + "/comments";
  const marker = "<!-- issue-router:design:" + branch + " -->";
  const body = [
    marker, "## 最小設計", plan.design, "## Red テスト設計", plan.redCases,
    "## 実装の分担", plan.tasks.length ? plan.tasks.map(task => "- " + task).join("\n") : "一括実装",
  ].join("\n\n");
  const login = command("gh", ["api", "user", "--jq", ".login"]);
  const pages = JSON.parse(command("gh", ["api", target, "--paginate", "--slurp"]));
  const found = pages.flat().find(c => c.user.login === login && c.body.startsWith(marker));
  if (found) {
    if (found.body.replaceAll("\r\n", "\n").trim() !== body.replaceAll("\r\n", "\n").trim()) {
      throw new Error("既存の設計コメントと内容が異なります " + found.html_url);
    }
    return found.html_url;
  }
  const result = JSON.parse(command("gh", ["api", target, "--method", "POST", "--input", "-"],
    JSON.stringify({ body })));
  if (!result.html_url) throw new Error("設計コメントの URL を取得できません");
  return result.html_url;
}

export default workflow("issue-router", {
  version: settings.version,
  payload: Issue,
  triggers: [],
}, Effect.fn(function* (issue) {
  const number = String(issue.key);
  if (!/^[1-9]\d*$/.test(number) || issue.projectId !== project ||
      issue.url !== "https://github.com/" + repository + "/issues/" + number) {
    return yield* stop("対象プロジェクトと Issue を確認してください");
  }
  yield* subject(issue);
  const labels = issue.labels.map(label => label.name);
  const levels = labels.filter(name => name.startsWith("complexity:"));
  const route = policy.routes[levels[0]];
  if (issue.state.category !== "open" || !labels.includes("ready") ||
      labels.includes("refining") || levels.length !== 1 || !route) {
    return yield* stop("OPEN、ready、難易度ラベル1件が必要です");
  }

  const tree = resolve(root, "..", repository.split("/")[1] + "-issue-" + number);
  const branch = "t3/issue-" + number;
  const base = settings.base;
  const run = Effect.fn(function* (name, choice, returns, instruction) {
    const [model, effort] = choice;
    const spec = policy.models[model];
    yield* title("#" + number + " [" + name + ": " + spec.label + "] " + issue.title);
    const result = yield* agent(name, {
      project, issue, workspace: { type: "root" },
      model: { instanceId: spec.provider, model, options: [{ id: spec.effortOption, value: effort }] },
      returns,
      brief: [
        "T3 の担当工程のみ実行。再委譲や Router の再起動は禁止。",
        "作業場所 " + tree + "、ブランチ " + branch + "、ベース origin/" + base,
        "必ずこの場所に移動し、ブランチと git status、差分を確認する。既存差分を保持する。",
        "対象 " + issue.url + "。AGENTS.md、.agents/skills/dev-workflow/SKILL.md と工程・領域別 Skill に従う。",
        "Issue 編集・投稿、マージは禁止。結果は t3_submit_output に提出する。",
        instruction,
      ].join("\n"),
    });
    return result.value;
  });

  const reason = yield* step("prepare-worktree", { returns: text },
    Effect.sync(() => prepare(tree, branch, base, number, levels[0])));
  if (reason) return yield* stop(reason);
  const plan = yield* run("design-tests", route.design, planSchema, [
    "読み取り専用。requirements-management と test-design に従い、Issue と実コードを確認。",
    "design に変更境界と方針、redCases に AC ごとの条件・操作・期待結果と失敗理由を書く。Red 適用外なら理由と代替検証を書く。",
    "公開可能な設計だけを記載。未決があれば design を空にする。",
    route.prePlan ? "独立に分担できるか検討し、有益な場合だけ tasks に列挙。一括実装なら空配列。" : "tasks は空配列。",
  ].join("\n"));
  if (!plan.design.trim() || !plan.redCases.trim() || (!route.prePlan && plan.tasks.length)) {
    return yield* stop("設計・Red ケースまたは分担の確認が必要です");
  }
  const url = yield* step("record-design", { returns: text },
    Effect.sync(() => recordDesign(number, plan, branch)));
  const red = yield* run("write-red", route.design, workSchema,
    "設計メモ " + url + " を読み、test-design に従い Red 作成、失敗確認、ローカルコミットまで。適用外は理由を報告。");
  if (!red.completed) return yield* stop(red.summary);

  const green = "設計 " + url + "。tdd-green-impl に従い Red を保持。差分・検証結果・失敗理由を summary に記録。同じエラーが2回なら sameErrorTwice を true にする。";
  const handoff = [red.summary];
  let implementer = policy.implementation;
  for (const [index, task] of plan.tasks.entries()) {
    const part = yield* run("subtask-" + (index + 1), policy.implementation, workSchema,
      green + "\n担当範囲のみ実装。未コミットで渡す。\n" + task);
    handoff.push(part.summary);
    if (!part.completed || part.sameErrorTwice) {
      if (part.sameErrorTwice) implementer = policy.escalation;
      handoff.push("残りも含めて統合担当が引き継ぐ。");
      break;
    }
  }
  const verify = "\n全 AC を満たし " + policy.checkCommand +
    " と対象検証を行い、PR テンプレートの振り返りを記録。対象差分をステージして渡す。";
  let work = yield* run(implementer === policy.escalation ? "work-on-issue-escalated" : "work-on-issue", implementer, workSchema,
    green + verify + "\n" + handoff.join("\n"));
  if (work.sameErrorTwice && implementer !== policy.escalation) {
    implementer = policy.escalation;
    work = yield* run("work-on-issue-escalated", implementer, workSchema,
      green + verify + "\n現在の差分から引き継ぐ。\n" + work.summary);
  }
  if (!work.completed || work.sameErrorTwice) return yield* stop(work.summary);

  const families = [policy.implementation, implementer].map(([id]) => policy.models[id].family);
  const reviewer = route.review.find(([id]) => !families.includes(policy.models[id].family));
  if (!reviewer) return yield* stop("別系列のレビュー担当が必要です");
  const review = "読み取り専用。code-review に従い、設計 " + url +
    " と Issue、ベースからの Red を含む累計差分・ステージ済み差分・検証を照合。Blocking のみ blockingFindings に列挙。";
  let report = yield* run("independent-review", reviewer, reviewSchema, review + "\n" + work.summary);
  const evidence = [work.summary];
  for (let round = 1; report.blockingFindings.length; round++) {
    let final = round > policy.reviewMaxRounds;
    const fixes = report.blockingFindings.join("\n");
    let fix = yield* run(final ? "fix-blocking-findings-escalated" : "fix-blocking-findings-" + round,
      final ? policy.escalation : implementer, workSchema, green + verify + "\n修正対象\n" + fixes);
    if (fix.sameErrorTwice && !final && implementer !== policy.escalation) {
      final = true;
      fix = yield* run("fix-blocking-findings-escalated", policy.escalation, workSchema,
        green + verify + "\n現在の差分と失敗報告から引き継ぐ。\n" + fixes + "\n" + fix.summary);
    }
    if (!fix.completed || fix.sameErrorTwice) return yield* stop(fix.summary);
    evidence.push(fix.summary);
    report = yield* run(final ? "recheck-review-final" : "recheck-review-" + round,
      reviewer, reviewSchema, review + "\n再確認対象\n" + fixes + "\n" + fix.summary);
    if (final && report.blockingFindings.length) return yield* stop(report.blockingFindings.join("\n"));
  }
  const pr = yield* run("finalize-pr", policy.finalize, workSchema, [
    "独立レビュー済み。git-commit と .agents/project-context.md に従い対象差分をコミット、push、PR 作成または更新。",
    "設計コメント " + url + " と検証・レビュー結果を PR に記録。summary に PR URL、head SHA、CI 状況を含める。",
    ...evidence, report.summary,
  ].join("\n"));
  if (!pr.completed) return yield* stop(pr.summary);
  const verified = yield* step("verify-pr", {
    returns: Schema.Struct({ ok: Schema.Boolean, detail: text }),
  }, Effect.sync(() => inspectPullRequest(tree, branch, base)));
  if (!verified.ok) return yield* stop(verified.detail);
  yield* title("#" + number + " [PR 提出済み] " + issue.title);
  return verified.detail;
}));

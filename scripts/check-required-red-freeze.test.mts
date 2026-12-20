import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "node:test";
import { confirmFreshApproval, exemption, selectUpperApproval, verifyApprovedTrees } from "./check-required-red-freeze.mts";
import { affectedPullRequests, routeNumbers } from "./route-red-freeze.mts";

const target = { repository: "Org/Project", branch: "feature", baseBranch: "main", baseCommit: "a".repeat(40) };

function record(redSha: string, baseCommit = target.baseCommit) {
  return {
    body: [
      "Red承認記録",
      "Issue: #606",
      "対象リポジトリ: Org/Project",
      "対象ブランチ: feature",
      "ベースブランチ: main",
      `ベース SHA: ${baseCommit}`,
      `Red SHA: ${redSha}`,
      "承認者: upper-review[bot]",
      "実行コマンド: pnpm -C backend exec python -B -m pytest tests/unit/test_behavior.py::test_expected -n 0",
      "テスト名: tests/unit/test_behavior.py::test_expected",
      "想定した失敗結果: AssertionError: Expected behavior is missing",
    ].join("\n"),
    created_at: "2026-12-20T00:00:00Z",
    updated_at: "2026-12-20T00:00:00Z",
    user: { login: "upper-review[bot]", type: "Bot" },
    performed_via_github_app: { id: 601, slug: "upper-review" },
  };
}

test("免除記録と変更が一致しなければ失敗する", () => {
  assert.equal(exemption("Red-freeze-exempt: docs", [{ path: "docs/INDEX.md", status: "M" }]), "docs");
  assert.equal(exemption("Red-freeze-exempt: dependencies", [{ path: "pnpm-lock.yaml", status: "M" }], "dependabot[bot]"), "dependencies");
  assert.equal(exemption("<!-- Red-freeze-exempt: docs -->", [{ path: "README.md", status: "M" }]), null);
  assert.equal(exemption("```md\nRed-freeze-exempt: docs\n```", [{ path: "README.md", status: "M" }]), null);
  assert.throws(() => exemption("Red-freeze-exempt: docs", [
    { path: "README.md", status: "M" }, { path: "backend/app.py", status: "A" },
  ]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: dependencies", [{ path: "package.json", status: "M" }], "dependabot[bot]"), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: dependencies", [{ path: "pnpm-lock.yaml", status: "M" }]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: dependencies", [{ path: "pnpm-lock.yaml", status: "M" }], "human"), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: docs", []), /一致しません/);
});

test("AC-02: 正当な免除と承認の経路は従来どおり通る", () => {
  assert.equal(exemption("Red-freeze-exempt: docs", [{ path: "docs/INDEX.md", status: "M" }]), "docs");
  assert.equal(exemption("Red-freeze-exempt: docs", [{ path: "README.md", status: "M" }]), "docs");
  assert.equal(exemption("Red-freeze-exempt: dependencies", [{ path: "pnpm-lock.yaml", status: "M" }], "dependabot[bot]"), "dependencies");
  assert.equal(exemption("Red-freeze-exempt: dependencies", [{ path: "backend/pylock.toml", status: "M" }], "dependabot[bot]"), "dependencies");
  assert.equal(selectUpperApproval([record("b".repeat(40))], "601", "606", target).redSha, "b".repeat(40));
});

test("AC-01: 指示系ファイルは docs 免除の対象外にする", () => {
  assert.throws(() => exemption("Red-freeze-exempt: docs", [{ path: "INSTRUCTIONS.md", status: "A" }]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: docs", [{ path: "CLAUDE.md", status: "A" }]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: docs", [{ path: "AGENTS.md", status: "M" }]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: docs", [{ path: ".agents/skills/dev-workflow/SKILL.md", status: "M" }]), /一致しません/);
  assert.throws(() => exemption("Red-freeze-exempt: docs", [{ path: ".agents/hooks.json", status: "M" }]), /一致しません/);
});

test("AC-01: Issue コメントの変更を関連するすべての PR に振り分ける", () => {
  assert.deepEqual(affectedPullRequests("Org/Project", "606", [
    { number: 630, body: "Closes #606" },
    { number: 631, body: "Closes Org/Project#606" },
    { number: 632, body: "Closes Other/Project#606" },
    { number: 633, body: null },
  ]), [630, 631]);
  // 承認記録の変更で対応 PR が特定できない場合は素通りさせず失敗させる。
  assert.throws(() => routeNumbers("Org/Project", "606", true, true, [
    { number: 633, body: null },
  ]), /特定できません/);
  assert.deepEqual(routeNumbers("Org/Project", "606", true, false, []), []);
  assert.deepEqual(routeNumbers("Org/Project", "631", false, false, []), [631]);
});

test("AC-01: 承認削除を記録した後は古い承認を拒否し、新しい承認を受理する", () => {
  const initial = record("b".repeat(40));
  const revokedThrough = "2026-12-20T01:00:00Z";
  const replacement = {
    ...record("d".repeat(40)),
    created_at: "2026-12-20T02:00:00Z",
    updated_at: "2026-12-20T02:00:00Z",
  };
  assert.throws(() => selectUpperApproval([initial], "601", "606", target, revokedThrough), /新しい Red 承認/);
  assert.equal(selectUpperApproval([initial, replacement], "601", "606", target, revokedThrough).redSha, "d".repeat(40));
});

test("GitHub が識別した独立承認 App だけが承認を更新できる", () => {
  const initial = record("b".repeat(40));
  const revised = record("c".repeat(40));
  const green = { ...revised, user: { login: "green", type: "User" }, performed_via_github_app: null };
  const userViaApp = { ...revised, user: { login: "green", type: "User" } };
  const otherApp = { ...revised, performed_via_github_app: { id: 602, slug: "upper-review" } };
  assert.throws(() => selectUpperApproval([], "601", "606", target), /承認記録がありません/);
  const edited = { ...revised, updated_at: "2026-12-20T01:00:00Z" };
  for (const comment of [green, userViaApp, otherApp]) {
    assert.throws(() => selectUpperApproval([comment], "601", "606", target), /承認記録がありません/);
  }
  assert.throws(() => selectUpperApproval([edited], "601", "606", target), /編集済み/);
  assert.equal(selectUpperApproval([initial, revised, green], "601", "606", target).redSha, "c".repeat(40));
  // 編集済みの承認記録があれば初回へのフォールバックではなく失敗させる。
  assert.throws(() => selectUpperApproval([initial, edited], "601", "606", target), /編集済み/);
  assert.throws(() => selectUpperApproval([initial], "", "606", target), /App ID/);
  assert.throws(() => selectUpperApproval([initial], "601", "606", { ...target, baseBranch: "stack" }), /承認記録がありません/);
  assert.throws(() => selectUpperApproval([initial], "601", "606", { ...target, baseCommit: "d".repeat(40) }), /承認記録がありません/);
});

test("同一 head の凍結違反を拒み、独立承認の再記録後に通す", () => {
  const previousDirectory = process.cwd();
  const directory = mkdtempSync(join(tmpdir(), "required-red-freeze-"));
  const git = (...args: string[]) => execFileSync("git", args, { encoding: "utf8" }).trim();
  const commit = (message: string) => {
    git("add", ".");
    git("commit", "-qm", message);
    return git("rev-parse", "HEAD");
  };
  try {
    process.chdir(directory);
    git("init", "-q");
    git("config", "user.name", "Test");
    git("config", "user.email", "test@example.invalid");
    git("config", "core.hooksPath", ".");
    writeFileSync("app.py", "initial");
    mkdirSync("backend/tests/unit", { recursive: true });
    const baseTestPath = "backend/tests/unit/test_existing.py";
    writeFileSync(baseTestPath, "existing test");
    const base = commit("base");
    const testPath = "backend/tests/unit/test_behavior.py";
    writeFileSync(testPath, "initial test");
    const first = commit("red");
    writeFileSync(testPath, "revised test");
    const second = commit("revised red");
    writeFileSync("app.py", "implementation");
    const head = commit("green");
    const scope = { ...target, baseCommit: base };
    const firstApproval = selectUpperApproval([record(first, base)], "601", "606", scope);
    assert.throws(() => verifyApprovedTrees(base, head, head, firstApproval), /凍結対象の変更/);
    const secondApproval = selectUpperApproval([record(first, base), record(second, base)], "601", "606", scope);
    assert.doesNotThrow(() => verifyApprovedTrees(base, head, head, secondApproval));
    assert.throws(() => verifyApprovedTrees(second, head, head, secondApproval), /履歴/);
    git("switch", "--detach", base);
    writeFileSync(baseTestPath, "updated on base");
    const updatedBase = commit("update frozen file on base");
    git("switch", "--detach", head);
    git("merge", "--no-ff", "-qm", "merge updated base", updatedBase);
    const merge = git("rev-parse", "HEAD");
    assert.throws(() => verifyApprovedTrees(base, head, merge, secondApproval), /凍結対象が更新/);
  } finally {
    process.chdir(previousDirectory);
    rmSync(directory, { recursive: true, force: true });
  }
});

test("pytest 以外の承認は対象テストファイルと実行証跡を要求する", () => {
  const comment = record("b".repeat(40));
  const body = comment.body
    .replace("pnpm -C backend exec python -B -m pytest tests/unit/test_behavior.py::test_expected -n 0", "pnpm test:scripts")
    .replace("tests/unit/test_behavior.py::test_expected", "新しい検査で失敗する");
  assert.throws(() => selectUpperApproval([{ ...comment, body }], "601", "606", target), /承認記録がありません/);
  const explicit = `${body}\n失敗テストファイル: scripts/check-example.test.mts`;
  assert.equal(selectUpperApproval([{ ...comment, body: explicit }], "601", "606", target).testPath, "scripts/check-example.test.mts");
});

test("AC-01: success 投稿直前の再照合は最新の承認を取り直す", () => {
  const previousDirectory = process.cwd();
  const directory = mkdtempSync(join(tmpdir(), "required-red-fresh-"));
  const git = (...args: string[]) => execFileSync("git", args, { encoding: "utf8" }).trim();
  const commit = (message: string) => {
    git("add", ".");
    git("commit", "-qm", message);
    return git("rev-parse", "HEAD");
  };
  try {
    process.chdir(directory);
    git("init", "-q");
    git("config", "user.name", "Test");
    git("config", "user.email", "test@example.invalid");
    git("config", "core.hooksPath", ".");
    writeFileSync("app.py", "initial");
    mkdirSync("backend/tests/unit", { recursive: true });
    writeFileSync("backend/tests/unit/test_existing.py", "existing test");
    const base = commit("base");
    const testPath = "backend/tests/unit/test_behavior.py";
    writeFileSync(testPath, "initial test");
    const first = commit("red");
    git("switch", "--detach", base);
    writeFileSync(testPath, "other red");
    const other = commit("other red");
    git("switch", "--detach", first);
    writeFileSync("app.py", "implementation");
    const head = commit("green");
    const scope = { ...target, baseCommit: base };
    let comments = [record(first, base)];
    const reload = () => selectUpperApproval(comments, "601", "606", scope);
    assert.doesNotThrow(() => confirmFreshApproval(reload, base, head, head));
    // 取り直し後に承認が差し替わると、最新の承認で再検証して失敗する。
    comments = [record(other, base)];
    assert.throws(() => confirmFreshApproval(reload, base, head, head), /履歴/);
  } finally {
    process.chdir(previousDirectory);
    rmSync(directory, { recursive: true, force: true });
  }
});

test("AC-01: 承認の撤回・編集・削除が再検証を発火し Action を固定する", () => {
  const root = resolve(import.meta.dirname, "..");
  const workflow = readFileSync(join(root, ".github/workflows/red-freeze.yml"), "utf8");
  assert.match(workflow, /issue_comment/);
  assert.match(workflow, /concurrency:\s*\n\s*group: red-freeze-\$\{\{ matrix\.pr \}\}/);
  for (const sha of ["3d3c42e5aac5ba805825da76410c181273ba90b1", "8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce", "acaece7d8da19e4b5d04e168913c70a76932682e"]) {
    assert.match(workflow, new RegExp(sha));
  }
  assert.doesNotMatch(workflow, /uses:\s*actions\/[^@\s]*@v\d/);
});

test("AC-01: CIゲートがbase版で実行され自己合格できない", () => {
  const root = resolve(import.meta.dirname, "..");
  const ci = readFileSync(join(root, ".github/workflows/ci.yml"), "utf8");
  // ゲート検査はベース版スクリプト（.gate）で実行する
  assert.match(ci, /path: \.gate/);
  assert.match(ci, /node \.gate\/scripts\/check-ac-coverage\.mts ci/);
  assert.match(ci, /node \.gate\/scripts\/implementation-review\.mts ci/);
  assert.doesNotMatch(ci, /run: node scripts\/check-ac-coverage\.mts ci/);
  assert.doesNotMatch(ci, /run: node scripts\/implementation-review\.mts ci/);
  // 全checkoutで資格情報を保持しない
  const checkouts = ci.match(/actions\/checkout@/g)?.length ?? 0;
  const noPersist = ci.match(/persist-credentials: false/g)?.length ?? 0;
  assert.equal(noPersist, checkouts);
  // Dependabot免除は作者だけでなくファイル範囲で分類し、旧来の作者のみ判定を残さない
  assert.match(ci, /pnpm-lock\\.yaml\|package\\.json/);
  assert.doesNotMatch(ci, /user\.login != ['"]dependabot\[bot\]['"]/);
  // ci.yml内のgrep条件を取り出して振る舞いで固定する（ゲート定義ワークフロー自体は免除しない）
  const classifySection = ci.slice(ci.indexOf("Classify Dependabot exemption"));
  const patterns = [...classifySection.matchAll(/grep -(?:vE|E) '(\^[^']+)'/g)].map((match) => new RegExp(match[1]!));
  assert.equal(patterns.length, 3);
  const [lockPattern, workflowPattern, gateWorkflowPattern] = patterns as [RegExp, RegExp, RegExp];
  const exempt = (files: string[]) =>
    files.length > 0 && files.every((file) => lockPattern.test(file) || (workflowPattern.test(file) && !gateWorkflowPattern.test(file)));
  assert.equal(exempt(["pnpm-lock.yaml"]), true);
  assert.equal(exempt(["package.json", "pnpm-lock.yaml"]), true);
  assert.equal(exempt(["pnpm-lock.yaml", "scripts/check-ac-coverage.mts"]), false);
  assert.equal(exempt([".github/workflows/ci.yml"]), false);
  assert.equal(exempt([".github/workflows/red-freeze.yml"]), false);
  // 本番ビルドはPRでも実行する（正の条件を固定し、PR除外を残さない）
  assert.match(ci, /name: Next\.js Build[\s\S]*?if: needs\.changes\.outputs\.run_storybook == 'true'/);
  assert.doesNotMatch(ci, /github\.event_name != 'pull_request'/);
  // CODEOWNERSがゲート定義のレビューをオーナーに割り当てる
  const codeowners = readFileSync(join(root, "CODEOWNERS"), "utf8");
  for (const line of [
    ".github/workflows/ @SatohaCC",
    "package.json @SatohaCC",
    "scripts/check-*.mts @SatohaCC",
    "scripts/implementation-review.mts @SatohaCC",
  ]) {
    assert.ok(codeowners.split(/\r?\n/).includes(line), line);
  }
});

test("AC-02: CIの必須ジョブ集約と通常のDependabot経路が保たれる", () => {
  const root = resolve(import.meta.dirname, "..");
  const ci = readFileSync(join(root, ".github/workflows/ci.yml"), "utf8");
  assert.match(ci, /name: Required/);
  assert.match(ci, /needs: \[changes, gates, check, test, postgres-integration, build, e2e, storybook\]/);
  // 集約ジョブは失敗・キャンセル時も実行され、失敗を検出してexit 1する
  assert.match(ci, /if: \$\{\{ !cancelled\(\) \}\}/);
  assert.match(ci, /grep -qE '"\(failure\|cancelled\)"'[\s\S]*?exit 1/);
  // lockfileのみのDependabot免除（Red凍結側）は従来どおり通る
  assert.equal(exemption("Red-freeze-exempt: dependencies", [{ path: "pnpm-lock.yaml", status: "M" }], "dependabot[bot]"), "dependencies");
});

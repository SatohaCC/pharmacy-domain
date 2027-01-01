import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { decideReviewEvidence } from "./review-evidence.mts";

const cli = join(import.meta.dirname, "review-evidence.mts");

const contributors = [
  { actorId: "designer-1", role: "design" },
  { actorId: "implementer-1", role: "implementation" },
  { actorId: "fixer-1", role: "fix" },
];

const fullReview = (overrides = {}) => ({
  reviewerId: "reviewer-1",
  recordRef: "thread:review-1",
  readOnly: true,
  independentContext: true,
  baseSha: "base-1",
  treeId: "tree-1",
  scope: "full",
  includesRed: true,
  result: "passed",
  blocking: [],
  ...overrides,
});

const incrementalReview = (overrides = {}) => ({
  reviewerId: "reviewer-2",
  recordRef: "thread:review-2",
  readOnly: true,
  independentContext: true,
  baseSha: "base-1",
  treeId: "tree-2",
  scope: "incremental",
  linkedPreviousTreeId: "tree-1",
  coversImpact: true,
  result: "passed",
  blocking: [],
  ...overrides,
});

const input = (overrides = {}) => ({
  reviewRequired: true,
  exemptionReason: null,
  current: { baseSha: "base-1", treeId: "tree-1" },
  contributors,
  reviews: [fullReview()],
  ...overrides,
});

// --- AC-01: 最終修正者と独立した担当の確認が最終内容に対応する ---

test("AC-01 通常修正者本人の自己承認は拒否する", () => {
  const d = decideReviewEvidence(input({ reviews: [fullReview({ reviewerId: "fixer-1" })] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "self-approval");
});

test("AC-01 上位担当による修正でも本人の自己承認は拒否する", () => {
  const d = decideReviewEvidence(
    input({
      contributors: [...contributors, { actorId: "senior-1", role: "escalation-fix" }],
      reviews: [fullReview({ reviewerId: "senior-1" })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "self-approval");
});

test("AC-01 モデル名が同じでも別担当の独立再確認なら通過する", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [fullReview({ model: "same-model" }), incrementalReview({ model: "same-model" })],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-2");
});

test("AC-01 モデル名が違っても修正者本人なら自己承認として拒否する", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [fullReview({ reviewerId: "implementer-1", model: "another-model" })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "self-approval");
});

test("AC-01 担当ID・確認者IDに前後空白があっても同一人物なら自己承認として拒否する", () => {
  const d = decideReviewEvidence(
    input({
      contributors: [{ actorId: "impl", role: "implementation" }],
      reviews: [fullReview({ reviewerId: " impl " })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "self-approval");
});

test("AC-02 分岐点SHA・ツリーID・連結ツリーIDの前後空白は正規化して照合する", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: " base-1 ", treeId: " tree-2 " },
      reviews: [
        fullReview({ baseSha: "base-1", treeId: " tree-1 " }),
        incrementalReview({
          baseSha: "base-1 ",
          treeId: "tree-2",
          linkedPreviousTreeId: " tree-1",
        }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-2");
});

test("AC-01 読み取り専用でも独立コンテキストでなければ確認として数えない", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [fullReview({ independentContext: false })],
    }),
  );
  assert.equal(d.action, "stop");
});

// --- AC-02: 累計差分と同一性の扱い ---

test("AC-02 Red を含まない初回確認は不足として停止する", () => {
  const d = decideReviewEvidence(input({ reviews: [fullReview({ includesRed: false })] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "red-scope-missing");
});

test("AC-02 同じツリーならコミット前後の確認を再利用し二重レビューを求めない", () => {
  const d = decideReviewEvidence(input());
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-1");
});

test("AC-02 追加変更があれば変更前の合格を流用しない", () => {
  const d = decideReviewEvidence(input({ current: { baseSha: "base-1", treeId: "tree-2" } }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-02 修正部分の再確認が前回対象と連結していなければ旧合格を流用しない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [fullReview(), incrementalReview({ linkedPreviousTreeId: "tree-unknown" })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-02 分岐点が変われば以前の合格を流用しない", () => {
  const d = decideReviewEvidence(input({ current: { baseSha: "base-2", treeId: "tree-1" } }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-02 一時Gitでステージ済みとコミット後のツリーが同じなら確認を再利用できる", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "review-evidence-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)),
  );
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
      { cwd, env, encoding: "utf8" },
    ).trim();
  git("init", "-q", "-b", "main");
  const file = join(cwd, "a.txt");
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, "内容\n");
  git("add", "a.txt");
  const stagedTree = git("write-tree");
  const baseSha = "base-1";
  // 初回コミット前の分岐点は固定文字列で模擬し、ツリー同一性だけを Git で確認する。
  git("commit", "-q", "-m", "初回");
  const committedTree = git("rev-parse", "HEAD^{tree}");
  assert.equal(stagedTree, committedTree);

  const reused = decideReviewEvidence(
    input({
      current: { baseSha, treeId: committedTree },
      reviews: [fullReview({ baseSha, treeId: stagedTree })],
    }),
  );
  assert.equal(reused.action, "allow");

  writeFileSync(file, "追加変更\n");
  git("add", "a.txt");
  const changedTree = git("write-tree");
  assert.notEqual(changedTree, committedTree);
  const stale = decideReviewEvidence(
    input({
      current: { baseSha, treeId: changedTree },
      reviews: [fullReview({ baseSha, treeId: stagedTree })],
    }),
  );
  assert.equal(stale.action, "stop");
  assert.equal(stale.reasonCode, "stale-approval");
});

// --- AC-03: 欠落・未解消では提出を止め、適用外は根拠がある場合だけ省略する ---

test("AC-03 対象差分が欠落していれば停止する", () => {
  const d = decideReviewEvidence(input({ current: null }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "diff-identity-missing");
});

test("AC-03 担当・判定が欠落した確認記録は停止する", () => {
  const noReviewer: Record<string, unknown> = fullReview();
  delete noReviewer.reviewerId;
  assert.equal(decideReviewEvidence(input({ reviews: [noReviewer] })).action, "stop");

  const noResult: Record<string, unknown> = fullReview();
  delete noResult.result;
  const d = decideReviewEvidence(input({ reviews: [noResult] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "review-evidence-missing");
});

test("AC-03 担当履歴がなければ独立性を判定できず停止する", () => {
  const d = decideReviewEvidence(input({ contributors: [] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "actor-history-missing");
});

test("AC-03 未解消 Blocking では提出を止める", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [fullReview({ result: "blocking", blocking: ["未解消の指摘"] })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
  assert.deepEqual(d.blocking, ["未解消の指摘"]);
});

test("AC-03 確認記録がなければ停止する", () => {
  const d = decideReviewEvidence(input({ reviews: [] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "review-missing");
});

test("AC-03 根拠のある適用外は独立確認だけを省略できる", () => {
  const d = decideReviewEvidence({
    reviewRequired: false,
    exemptionReason: "complexity:low の局所修正で軽量レーン対象",
    current: { baseSha: "base-1", treeId: "tree-1" },
    contributors,
    reviews: [],
  });
  assert.equal(d.action, "allow");
  assert.equal(d.reasonCode, "not-required");
});

test("AC-03 適用外でも未解消 Blocking があれば停止する", () => {
  const d = decideReviewEvidence({
    reviewRequired: false,
    exemptionReason: "complexity:low の局所修正で軽量レーン対象",
    current: { baseSha: "base-1", treeId: "tree-1" },
    contributors,
    reviews: [fullReview({ result: "blocking", blocking: ["見つけたバグ"] })],
  });
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
  assert.deepEqual(d.blocking, ["見つけたバグ"]);
});

test("AC-03 適用外で Blocking 後に適格な full 合格があれば省略判定へ進める", () => {
  const d = decideReviewEvidence({
    reviewRequired: false,
    exemptionReason: "complexity:low の局所修正で軽量レーン対象",
    current: { baseSha: "base-1", treeId: "tree-1" },
    contributors,
    reviews: [
      fullReview({ result: "blocking", blocking: ["見つけたバグ"] }),
      fullReview({ reviewerId: "reviewer-2", recordRef: "thread:review-2" }),
    ],
  });
  assert.equal(d.action, "allow");
  assert.equal(d.reasonCode, "not-required");
});

test("AC-03 適格な合格の後に修正者本人や非読み取り専用の Blocking があれば停止する", () => {
  for (const overrides of [
    { reviewerId: "fixer-1", blocking: ["本人が見つけた不具合"] },
    { reviewerId: "reviewer-2", readOnly: false, blocking: ["非readOnlyで見つけた不具合"] },
    { reviewerId: "reviewer-2", independentContext: false, blocking: ["非独立で見つけた不具合"] },
  ]) {
    const d = decideReviewEvidence(
      input({
        reviews: [
          fullReview(),
          fullReview({ recordRef: "thread:review-2", result: "blocking", ...overrides }),
        ],
      }),
    );
    assert.equal(d.action, "stop", JSON.stringify(overrides));
    assert.equal(d.reasonCode, "unresolved-blocking", JSON.stringify(overrides));
    assert.deepEqual(d.blocking, overrides.blocking);
  }
});

test("AC-03 非適格な Blocking も後続の適格な full 合格なら解消できる", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [
        fullReview(),
        fullReview({
          reviewerId: "fixer-1",
          recordRef: "thread:review-2",
          result: "blocking",
          blocking: ["本人が見つけた不具合"],
        }),
        fullReview({ reviewerId: "reviewer-2", recordRef: "thread:review-3" }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-1");
});

test("AC-03 複数の Blocking があるときは残件を落とさずすべて返す", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘1"] }),
        fullReview({
          reviewerId: "reviewer-2",
          recordRef: "thread:review-2",
          treeId: "tree-2",
          result: "blocking",
          blocking: ["指摘2"],
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
  assert.deepEqual(d.blocking, ["指摘1", "指摘2"]);
});

test("AC-03 影響範囲未確認の Blocking 連鎖では先の Blocking を解消せず残件を返す", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘1"] }),
        incrementalReview({
          treeId: "tree-2",
          linkedPreviousTreeId: "tree-1",
          coversImpact: false,
          result: "blocking",
          blocking: ["指摘2"],
        }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
  assert.deepEqual(d.blocking, ["指摘1"]);
});

test("AC-03 複数 Blocking をまたぐ適格な増分連結チェーンなら両方を解消できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘1"] }),
        incrementalReview({
          treeId: "tree-2",
          linkedPreviousTreeId: "tree-1",
          coversImpact: true,
          result: "blocking",
          blocking: ["指摘2"],
        }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-3");
});

test("AC-03 coversImpact:false の増分を挟んでも後続の適格な full 合格で解消できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘1"] }),
        incrementalReview({
          treeId: "tree-2",
          linkedPreviousTreeId: "tree-1",
          coversImpact: false,
        }),
        fullReview({ reviewerId: "reviewer-3", recordRef: "thread:review-3", treeId: "tree-3" }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-3");
});

test("AC-03 適用外の根拠がなければ省略できない", () => {
  const d = decideReviewEvidence({
    reviewRequired: false,
    exemptionReason: null,
    current: { baseSha: "base-1", treeId: "tree-1" },
    contributors,
    reviews: [],
  });
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "exemption-missing");
});

test("AC-03 合格の後に同じツリーへの Blocking があれば未解消として止める", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [
        fullReview(),
        fullReview({
          reviewerId: "reviewer-2",
          recordRef: "thread:review-2",
          result: "blocking",
          blocking: ["後から見つかった指摘"],
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
  assert.deepEqual(d.blocking, ["後から見つかった指摘"]);
});

test("AC-02 初回 Blocking 後の修正は前回確認ツリーに連結した増分再確認で通過できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [fullReview({ result: "blocking", blocking: ["指摘"] }), incrementalReview()],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-2");
});

test("AC-02 分岐点変更後も前回確認ツリーに連結した増分再確認で通過できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-2", treeId: "tree-2" },
      reviews: [fullReview(), incrementalReview({ baseSha: "base-2" })],
    }),
  );
  assert.equal(d.action, "allow");
});

test("AC-01 読み取り専用でなければ確認として数えない", () => {
  const d = decideReviewEvidence(input({ reviews: [fullReview({ readOnly: false })] }));
  assert.equal(d.action, "stop");
});

test("AC-02 影響範囲を覆わない増分再確認は通過させない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [fullReview(), incrementalReview({ coversImpact: false })],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-03 確認記録の記録先が欠落していれば停止する", () => {
  const noRef: Record<string, unknown> = fullReview();
  delete noRef.recordRef;
  const d = decideReviewEvidence(input({ reviews: [noRef] }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "review-evidence-missing");
});

test("AC-01 適格でない初回確認は増分再確認の起点にしない", () => {
  for (const overrides of [
    { reviewerId: "fixer-1" },
    { readOnly: false },
    { independentContext: false },
  ]) {
    const d = decideReviewEvidence(
      input({
        current: { baseSha: "base-1", treeId: "tree-2" },
        reviews: [fullReview(overrides), incrementalReview()],
      }),
    );
    assert.equal(d.action, "stop", JSON.stringify(overrides));
  }
});

test("AC-03 Blocking の後に同じツリーを適格な full 合格で確認すれば解消できる", () => {
  const d = decideReviewEvidence(
    input({
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘"] }),
        fullReview({ reviewerId: "reviewer-2", recordRef: "thread:review-2" }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-1");
});

test("AC-03 Blocking 後の修正ツリーを適格な full 累計合格で確認すれば解消できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘"] }),
        fullReview({ reviewerId: "reviewer-2", recordRef: "thread:review-2", treeId: "tree-2" }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-2");
});

test("AC-03 Blocking 後の修正ツリーで Red を含まない full 合格では解消しない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-2" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘"] }),
        fullReview({
          reviewerId: "reviewer-2",
          recordRef: "thread:review-2",
          treeId: "tree-2",
          includesRed: false,
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
});

test("AC-02 連結切れの増分再確認は後続の増分確認の起点にしない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview(),
        incrementalReview({ treeId: "tree-2", linkedPreviousTreeId: "tree-unknown" }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-02 影響範囲未確認の増分再確認は後続の増分確認の起点にしない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview(),
        incrementalReview({
          treeId: "tree-2",
          linkedPreviousTreeId: "tree-1",
          coversImpact: false,
        }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "stale-approval");
});

test("AC-03 連結切れの増分再確認を挟んでも未解消 Blocking は解除しない", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-1", treeId: "tree-3" },
      reviews: [
        fullReview({ result: "blocking", blocking: ["指摘"] }),
        incrementalReview({ treeId: "tree-2", linkedPreviousTreeId: "tree-unknown" }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "unresolved-blocking");
});

test("AC-02 適格な増分再確認の連鎖のあとに分岐点が変わっても再確認で通過できる", () => {
  const d = decideReviewEvidence(
    input({
      current: { baseSha: "base-2", treeId: "tree-3" },
      reviews: [
        fullReview(),
        incrementalReview({ treeId: "tree-2", linkedPreviousTreeId: "tree-1" }),
        incrementalReview({
          reviewerId: "reviewer-3",
          recordRef: "thread:review-3",
          baseSha: "base-2",
          treeId: "tree-3",
          linkedPreviousTreeId: "tree-2",
        }),
      ],
    }),
  );
  assert.equal(d.action, "allow");
  assert.equal(d.approvedTreeId, "tree-3");
});

test("AC-03 レビュー要否が不明なら通さない", () => {
  const d = decideReviewEvidence(input({ reviewRequired: null }));
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "requirement-unknown");
});

// --- CLI ---

function runCli(inputText: string) {
  return spawnSync(process.execPath, [cli], { encoding: "utf8", input: inputText });
}

test("CLI は標準入力の照合情報を判定 JSON で返す", () => {
  const result = runCli(JSON.stringify(input()));
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).action, "allow");
});

test("CLI は空入力でも要否不明として停止判定を返す", () => {
  const result = runCli("{}");
  assert.equal(result.status, 0, result.stderr);
  const d = JSON.parse(result.stdout);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "requirement-unknown");
});

test("CLI は不正な JSON では非ゼロで終了する", () => {
  assert.notEqual(runCli("{").status, 0);
});

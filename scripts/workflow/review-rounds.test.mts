import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { test } from "node:test";
import { decideReviewRound } from "./review-rounds.mts";

const cli = join(import.meta.dirname, "review-rounds.mts");

const init = (result: unknown, blocking: string[] = []) => ({
  id: "review-0",
  kind: "initial-review",
  status: "completed",
  result,
  blocking,
});
const fix = (n: number, status = "completed") => ({ id: `fix-${n}`, kind: "fix", status });
const reReview = (n: number, result: unknown, blocking: string[] = []) => ({
  id: `review-${n}`,
  kind: "re-review",
  status: "completed",
  result,
  blocking,
});
const started = (id: string, kind: string) => ({ id, kind, status: "started" });
const escalation = (status = "completed") => ({ id: "escalation-1", kind: "escalation", status });
const escalationReview = (result: unknown, blocking: string[] = []) => ({
  id: "escalation-review-1",
  kind: "escalation-review",
  status: "completed",
  result,
  blocking,
});

// --- AC-01: 合格したらそこで終了し、不要な委譲を起こさない ---

test("AC-01 履歴が空なら初回レビューを開始し、消費は0組である", () => {
  const d = decideReviewRound(2, []);
  assert.equal(d.action, "start-initial-review");
  assert.equal(d.consumedRounds, 0);
});

test("AC-01 初回で合格なら修正0回で進む", () => {
  const d = decideReviewRound(2, [init("passed")]);
  assert.equal(d.action, "proceed");
  assert.equal(d.consumedRounds, 0);
});

test("AC-01 1組目で合格なら修正1回で進み、追加委譲しない", () => {
  const d = decideReviewRound(2, [init("blocking", ["a"]), fix(1), reReview(1, "passed")]);
  assert.equal(d.action, "proceed");
  assert.equal(d.consumedRounds, 1);
});

test("AC-01 2組目で合格なら修正2回で進む", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "passed"),
  ]);
  assert.equal(d.action, "proceed");
  assert.equal(d.consumedRounds, 2);
});

test("AC-01 初回が Blocking なら1組目の修正を開始できる", () => {
  const d = decideReviewRound(2, [init("blocking", ["a"])]);
  assert.equal(d.action, "start-fix");
  assert.equal(d.consumedRounds, 0);
  assert.deepEqual(d.blocking, ["a"]);
});

// --- AC-02: 上限に達したら通常修正ではなくエスカレーションを1回だけ選ぶ ---

test("AC-02 上限2で2組後も Blocking なら3組目ではなくエスカレーションを選ぶ", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["b"]),
  ]);
  assert.equal(d.action, "escalate");
  assert.equal(d.consumedRounds, 2);
  assert.deepEqual(d.blocking, ["b"]);
});

test("AC-02 設定値を1に替えたケースでも上限に従う", () => {
  const d = decideReviewRound(1, [init("blocking", ["a"]), fix(1), reReview(1, "blocking", ["a"])]);
  assert.equal(d.action, "escalate");
  assert.equal(d.consumedRounds, 1);
});

test("AC-02 上限0なら初回不合格から直ちにエスカレーションを選ぶ", () => {
  const d = decideReviewRound(0, [init("blocking", ["a"])]);
  assert.equal(d.action, "escalate");
  assert.equal(d.consumedRounds, 0);
});

test("AC-02 上限到達後の最後の修正も再確認までは同じ組として扱う", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
  ]);
  assert.equal(d.action, "start-re-review");
  assert.equal(d.consumedRounds, 2);
});

// --- AC-03: 再開・重複・新規指摘でも回数を復元でき、初期化しない ---

test("AC-03 2組目の修正直後に再開しても再確認を新たに数えない", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
  ]);
  assert.equal(d.action, "start-re-review");
  assert.equal(d.consumedRounds, 2);
});

test("AC-03 同じ通知の重複は消費組数に二重計上しない", () => {
  const history = [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["a"]),
  ];
  const d = decideReviewRound(2, [...history, ...history]);
  assert.equal(d.action, "escalate");
  assert.equal(d.consumedRounds, 2);
});

test("AC-03 新規指摘が増えても回数は初期化されずエスカレーションは1回だけである", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["新規"]),
    fix(2),
    reReview(2, "blocking", ["新規", "別件"]),
    escalation(),
  ]);
  // エスカレーション済みなら再び escalate ではなく、その後の独立再確認へ進む。
  assert.equal(d.action, "start-escalation-review");
  assert.equal(d.consumedRounds, 2);
});

test("AC-03 修正が実行中なら待機し、新しい委譲を開始しない", () => {
  const d = decideReviewRound(2, [init("blocking", ["a"]), fix(1, "started")]);
  assert.equal(d.action, "wait");
  assert.equal(d.consumedRounds, 1);
});

test("AC-03 再確認が実行中なら待機する", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    started("review-1", "re-review"),
  ]);
  assert.equal(d.action, "wait");
  assert.equal(d.consumedRounds, 1);
});

test("AC-03 履歴不明なら残件を示して停止し、ready 化へ進まない", () => {
  const d = decideReviewRound(2, null);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-unknown");
  assert.ok(d.blocking.length > 0);
});

test("AC-03 履歴が矛盾する場合は停止する", () => {
  const d = decideReviewRound(2, [fix(1)]);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-inconsistent");
});

test("AC-03 同じ委譲IDで内容が食い違う履歴は矛盾として停止する", () => {
  const d = decideReviewRound(2, [init("passed"), { ...init("blocking", ["a"]) }]);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-inconsistent");
});

test("AC-03 上位担当の対応後は独立再確認へ進み、未解消なら停止する", () => {
  const base = [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["a"]),
    escalation(),
  ];
  assert.equal(decideReviewRound(2, base).action, "start-escalation-review");

  const still = decideReviewRound(2, [...base, escalationReview("blocking", ["a"])]);
  assert.equal(still.action, "stop");
  assert.equal(still.reasonCode, "escalated-still-blocking");
  assert.deepEqual(still.blocking, ["a"]);

  const passed = decideReviewRound(2, [...base, escalationReview("passed")]);
  assert.equal(passed.action, "proceed");
});

test("AC-03 エスカレーションが実行中なら待機し、二度目のエスカレーションを選ばない", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["a"]),
    escalation("started"),
  ]);
  assert.equal(d.action, "wait");
});

test("AC-03 同じ委譲IDの開始から完了への進展は1件として扱う", () => {
  const fixed = decideReviewRound(2, [
    init("blocking", ["a"]),
    { id: "fix-1", kind: "fix", status: "started" },
    fix(1),
    { id: "review-1", kind: "re-review", status: "started" },
    reReview(1, "passed"),
  ]);
  assert.equal(fixed.action, "proceed");
  assert.equal(fixed.consumedRounds, 1);
});

test("AC-03 レビュー結果の欠落・残件の不整合は履歴矛盾として停止する", () => {
  const missingResult = decideReviewRound(2, [
    { id: "review-0", kind: "initial-review", status: "completed" },
  ]);
  assert.equal(missingResult.action, "stop");
  assert.equal(missingResult.reasonCode, "history-inconsistent");

  const missingBlocking = decideReviewRound(2, [
    { id: "review-0", kind: "initial-review", status: "completed", result: "blocking" },
  ]);
  assert.equal(missingBlocking.action, "stop");

  const passedWithBlocking = decideReviewRound(2, [
    {
      id: "review-0",
      kind: "initial-review",
      status: "completed",
      result: "passed",
      blocking: ["a"],
    },
  ]);
  assert.equal(passedWithBlocking.action, "stop");

  const passedWithTextBlocking = decideReviewRound(2, [
    {
      id: "review-0",
      kind: "initial-review",
      status: "completed",
      result: "passed",
      blocking: "a",
    },
  ]);
  assert.equal(passedWithTextBlocking.action, "stop");
});

test("AC-03 合格後や上位対応後の未解消後に追加工程があれば停止する", () => {
  const afterPass = decideReviewRound(2, [init("passed"), fix(1)]);
  assert.equal(afterPass.action, "stop");
  assert.equal(afterPass.reasonCode, "history-inconsistent");

  const afterEscalatedFail = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["a"]),
    escalation(),
    escalationReview("blocking", ["a"]),
    { id: "escalation-2", kind: "escalation", status: "completed" },
  ]);
  assert.equal(afterEscalatedFail.action, "stop");
});

test("AC-03 初回と上位対応後の再確認が実行中なら待機する", () => {
  assert.equal(decideReviewRound(2, [started("review-0", "initial-review")]).action, "wait");
  const waiting = decideReviewRound(2, [
    init("blocking", ["a"]),
    fix(1),
    reReview(1, "blocking", ["a"]),
    fix(2),
    reReview(2, "blocking", ["a"]),
    escalation(),
    started("escalation-review-1", "escalation-review"),
  ]);
  assert.equal(waiting.action, "wait");
});

test("AC-03 履歴が配列でなければ停止判定を返す", () => {
  const d = decideReviewRound(2, { events: [] });
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-inconsistent");
});

test("AC-03 修正完了前に再確認が終わった履歴は時系列の矛盾として停止する", () => {
  const d = decideReviewRound(2, [
    init("blocking", ["a"]),
    { id: "fix-1", kind: "fix", status: "started" },
    { id: "review-1", kind: "re-review", status: "started" },
    reReview(1, "passed"),
    fix(1),
  ]);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-inconsistent");
});

test("AC-03 開始と完了を含む履歴をそのまま再生しても二重計上しない", () => {
  const history = [
    init("blocking", ["a"]),
    { id: "fix-1", kind: "fix", status: "started" },
    fix(1),
    { id: "review-1", kind: "re-review", status: "started" },
    reReview(1, "passed"),
  ];
  const single = decideReviewRound(2, history);
  const replayed = decideReviewRound(2, [...history, ...history]);
  assert.deepEqual(replayed, single);
  assert.equal(replayed.action, "proceed");
  assert.equal(replayed.consumedRounds, 1);
});

test("reviewMaxRounds が不正なら例外で停止する", () => {
  assert.throws(() => decideReviewRound(-1, []), /reviewMaxRounds/);
  assert.throws(() => decideReviewRound(1.5, []), /reviewMaxRounds/);
  assert.throws(() => decideReviewRound("2", []), /reviewMaxRounds/);
});

// --- CLI ---

function runCli(args: string[], input: string) {
  return spawnSync(process.execPath, [cli, ...args], { encoding: "utf8", input });
}

test("CLI は上限と標準入力の履歴から判定を JSON で返す", () => {
  const history = JSON.stringify([init("blocking", ["a"]), fix(1), reReview(1, "blocking", ["a"])]);
  const result = runCli(["2"], history);
  assert.equal(result.status, 0, result.stderr);
  const d = JSON.parse(result.stdout);
  assert.equal(d.action, "start-fix");
  assert.equal(d.consumedRounds, 1);
  assert.equal(d.reviewMaxRounds, 2);
});

test("CLI は履歴 null を停止判定として返し、成功終了しない合格扱いにしない", () => {
  const result = runCli(["2"], "null");
  assert.equal(result.status, 0, result.stderr);
  const d = JSON.parse(result.stdout);
  assert.equal(d.action, "stop");
  assert.equal(d.reasonCode, "history-unknown");
});

test("CLI は引数不足や不正な JSON では非ゼロで終了する", () => {
  assert.notEqual(runCli([], "[]").status, 0);
  assert.notEqual(runCli(["x"], "[]").status, 0);
  assert.notEqual(runCli(["2"], "{").status, 0);
});

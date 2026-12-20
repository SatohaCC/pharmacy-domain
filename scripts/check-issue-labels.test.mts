import assert from "node:assert/strict";
import { test } from "node:test";
import { validateIssueLabels } from "./check-issue-labels.mts";

const readyBody = [
  "### アクターと目的（解決したい業務課題・背景）",
  "担当者が確認できる。",
  "### 受入条件（AC）",
  "- [ ] AC-01: 結果が表示される。",
  "### INV 発動判定（記入欄）",
  "- INV-E1: 対象外（理由: evidence を受け取らない）",
  "- INV-E2: 対象外（理由: evidence を受け取らない）",
  "- INV-E3: 対象外（理由: 日時を扱わない）",
  "- INV-E4: 対象外（理由: 状態遷移がない）",
  "- INV-E5: 対象外（理由: 一覧を扱わない）",
  "- INV-E6: 対象外（理由: 監査ログがない）",
  "- INV-T1: 発動（AC-01）",
  "- INV-A1: 対象外（理由: 認可変更がない）",
  "- INV-C1: 対象外（理由: 契約変更がない）",
  "- INV-S1: 対象外（理由: 並行更新がない）",
  "- INV-D1: 対象外（理由: 日付境界がない）",
  "- INV-X1: 対象外（理由: 拒否応答がない）",
  "### 未決事項",
  "なし",
  "### 範囲外",
  "- 別画面の変更",
  "### 技術方針・変更範囲・成果物",
  "- `changed_files_estimate`: `scripts/example.mts`",
  "- `complexity_rationale`: `complexity:mid`。複数ファイルにまたがるため。",
].join("\n");

const featureBody = [
  "### 背景・業務課題",
  "確認に時間がかかる。",
  "### 実現したいこと（利用者・業務視点）",
  "一覧で確認したい。",
  "### 受入条件",
  "- [ ] 一覧が表示される。",
  "### 未決事項",
  "表示順は未決。",
].join("\n");

test("AC-03: ready の実装 Issue はラベルと終了条件が揃えば通る", () => {
  assert.deepEqual(
    validateIssueLabels({ labels: ["enhancement", "ready", "complexity:mid"], body: readyBody }),
    [],
  );
});

test("AC-03: complexity は実装 Issue にちょうど1件で、既知の値だけを許す", () => {
  for (const labels of [
    ["ready"],
    ["ready", "complexity:low", "complexity:mid"],
    ["ready", "complexity:unknown"],
  ]) {
    assert.ok(validateIssueLabels({ labels, body: readyBody }).length > 0, labels.join(","));
  }
});

test("AC-03: 親 Issue は complexity 0件で、ready にはしない", () => {
  const parentBody = `種別: 親Issue\n\n${readyBody}`;
  assert.deepEqual(
    validateIssueLabels({ labels: ["enhancement", "refining"], body: parentBody }),
    [],
  );
  assert.ok(
    validateIssueLabels({ labels: ["enhancement", "refining", "complexity:mid"], body: parentBody }).length > 0,
  );
  assert.ok(
    validateIssueLabels({ labels: ["enhancement", "ready"], body: parentBody }).length > 0,
  );
  // Sub-issues の実在で親と判定された場合も同じ。
  assert.deepEqual(
    validateIssueLabels({ labels: ["enhancement"], body: readyBody, isParent: true }),
    [],
  );
});

test("AC-03: refining と ready は同時につかない", () => {
  assert.ok(
    validateIssueLabels({
      labels: ["refining", "ready", "complexity:mid"],
      body: readyBody,
    }).length > 0,
  );
});

test("AC-02: ready でも未決事項が残る・難易度根拠がない Issue は失敗する", () => {
  const undecided = readyBody.replace("### 未決事項\nなし", "### 未決事項\n- 表示順を決める");
  assert.ok(
    validateIssueLabels({ labels: ["ready", "complexity:mid"], body: undecided }).some((e) =>
      e.includes("未決事項"),
    ),
  );
  const noRationale = readyBody.replace(/^- `complexity_rationale`.*$/m, "");
  assert.ok(
    validateIssueLabels({ labels: ["ready", "complexity:mid"], body: noRationale }).some((e) =>
      e.includes("complexity_rationale"),
    ),
  );
  const noEstimate = readyBody.replace(/^- `changed_files_estimate`.*$/m, "");
  assert.ok(
    validateIssueLabels({ labels: ["ready", "complexity:mid"], body: noEstimate }).some((e) =>
      e.includes("changed_files_estimate"),
    ),
  );
});

test("AC-02: ready のプレースホルダ記載は記載ありとして通さない", () => {
  const labels = ["ready", "complexity:mid"];
  const placeholderEstimate = readyBody.replace(
    "- `changed_files_estimate`: `scripts/example.mts`",
    "- `changed_files_estimate`: `...`",
  );
  assert.ok(
    validateIssueLabels({ labels, body: placeholderEstimate }).some((e) =>
      e.includes("changed_files_estimate"),
    ),
  );
  const placeholderRationale = readyBody.replace(
    /^- `complexity_rationale`.*$/m,
    "- `complexity_rationale`: …",
  );
  assert.ok(
    validateIssueLabels({ labels, body: placeholderRationale }).some((e) =>
      e.includes("complexity_rationale"),
    ),
  );
  const placeholderInv = readyBody.replace("- INV-T1: 発動（AC-01）", "- INV-T1: ...");
  assert.ok(
    validateIssueLabels({ labels, body: placeholderInv }).some((e) => e.includes("INV-T1")),
  );
});

test("AC-02: ready の未決事項は欄全体が「なし」の場合だけ通る", () => {
  const labels = ["ready", "complexity:mid"];
  const trailing = readyBody.replace(
    "### 未決事項\nなし",
    "### 未決事項\nなし\n- 表示順を決める",
  );
  assert.ok(
    validateIssueLabels({ labels, body: trailing }).some((e) => e.includes("未決事項")),
  );
  const bulletOnly = readyBody.replace("### 未決事項\nなし", "### 未決事項\n- なし");
  assert.deepEqual(validateIssueLabels({ labels, body: bulletOnly }), []);
  const period = readyBody.replace("### 未決事項\nなし", "### 未決事項\nなし。");
  assert.deepEqual(validateIssueLabels({ labels, body: period }), []);
});

test("AC-03: Sub-issues 実在だけでは ready・complexity 付き Issue を親として通さない", () => {
  const errors = validateIssueLabels({
    labels: ["ready", "complexity:mid"],
    body: readyBody,
    isParent: true,
  });
  assert.ok(errors.some((e) => e.includes("種別: 親Issue")));
});

test("AC-02: ready の作業タスクは INV 全項目の判定がなければ失敗する", () => {
  const missingInv = readyBody.replace(/^- INV-X1:.*$/m, "");
  assert.ok(
    validateIssueLabels({ labels: ["ready", "complexity:mid"], body: missingInv }).some((e) =>
      e.includes("INV-X1"),
    ),
  );
});

test("AC-01: 要望段階の Issue に ready・refining・complexity を付けると失敗する", () => {
  assert.deepEqual(validateIssueLabels({ labels: ["enhancement"], body: featureBody }), []);
  for (const labels of [
    ["enhancement", "ready", "complexity:mid"],
    ["enhancement", "refining"],
    ["enhancement", "complexity:mid"],
  ]) {
    assert.ok(validateIssueLabels({ labels, body: featureBody }).length > 0, labels.join(","));
  }
});

test("AC-03: 閉じた Issue は検査対象外にする", () => {
  assert.deepEqual(
    validateIssueLabels({ labels: ["ready", "refining"], body: "", state: "closed" }),
    [],
  );
});

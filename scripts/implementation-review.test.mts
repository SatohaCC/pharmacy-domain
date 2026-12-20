import assert from "node:assert/strict";
import { test } from "node:test";
import { reviewSection, topics, validateReview } from "./implementation-review.mts";

const entries = topics.map((topic) => `- ${topic}: 確認結果`);

test("AC-04: 6観点を記入すれば差分やトレーラーがなくても通る", () => {
  assert.doesNotThrow(() => validateReview(reviewSection(`## 実装者の振り返り\n${entries.join("\n")}`)));
});

test("AC-04: 欠落、重複、未記入の観点を拒否する", () => {
  for (const invalid of [
    entries.slice(1),
    [...entries, entries[0]],
    [`- ${topics[0]}: <記入>`, ...entries.slice(1)],
  ]) {
    assert.throws(() => validateReview(invalid.join("\n")), /呼び出し元・横断影響/);
  }
});

test("AC-04: プレースホルダを記入済みとして扱わない", () => {
  for (const placeholder of ["...", "…", "<...>", "<記入例>", "TODO", "TODO: 後で記入", "TBD", "FIXME"]) {
    const section = [`- ${topics[0]}: ${placeholder}`, ...entries.slice(1)].join("\n");
    assert.throws(() => validateReview(section), /呼び出し元・横断影響/, placeholder);
  }
});

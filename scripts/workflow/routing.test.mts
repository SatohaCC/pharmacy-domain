import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const skillDir = path.resolve(import.meta.dirname, "../../.agents/skills/issue-router");
const routingPath = path.join(skillDir, "routing.json");
type ModelRef = [string, string];
type ModelSpec = { provider: string; effortOption: string; allowedEfforts: string[] };
type RouteSpec = {
  prePlan: ModelRef | false;
  design: ModelRef;
  red: ModelRef;
  review: ModelRef[];
};
type RoutingConfig = {
  models: Record<string, ModelSpec>;
  routes: Record<string, RouteSpec>;
  implementation: ModelRef;
  escalation: ModelRef;
  finalize: ModelRef;
};

const routing = JSON.parse(readFileSync(routingPath, "utf8")) as RoutingConfig;

function assertValidModelRef(ref: unknown, label: string) {
  assert.ok(Array.isArray(ref) && ref.length === 2, `${label} は [modelId, effort] 形式であること`);
  const [modelId, effort] = ref;
  const spec = routing.models[modelId];
  assert.ok(spec, `${label} のモデル ${modelId} が models に定義されていること`);
  assert.ok(
    spec.allowedEfforts.includes(effort),
    `${label} の effort ${effort} が ${modelId} の allowedEfforts に含まれること`,
  );
}

test("routing.json の全モデル参照が有効で allowedEfforts を満たす", () => {
  assertValidModelRef(routing.implementation, "implementation");
  assertValidModelRef(routing.escalation, "escalation");
  assertValidModelRef(routing.finalize, "finalize");
  for (const [complexity, route] of Object.entries(routing.routes)) {
    if (route.prePlan !== false) {
      assertValidModelRef(route.prePlan, `${complexity}.prePlan`);
    }
    assertValidModelRef(route.design, `${complexity}.design`);
    assertValidModelRef(route.red, `${complexity}.red`);
    assert.ok(
      Array.isArray(route.review) && route.review.length >= 2,
      `${complexity}.review はフォールバック候補を含むこと`,
    );
    for (const [index, candidate] of route.review.entries()) {
      assertValidModelRef(candidate, `${complexity}.review[${index}]`);
    }
  }
});

test("complexity:high のみ prePlan が muse-spark-1.3/high で、他は false である", () => {
  assert.deepEqual(routing.routes["complexity:high"]?.prePlan, ["muse-spark-1.3", "high"]);
  for (const complexity of ["complexity:trivial", "complexity:low", "complexity:mid"]) {
    assert.equal(
      routing.routes[complexity]?.prePlan,
      false,
      `${complexity}.prePlan は false であること`,
    );
  }
});

test("muse-wonder-1.0 が定義され、全難易度の review で gpt-6.2-sol の後ろに high で置かれている", () => {
  const wonder = routing.models["muse-wonder-1.0"];
  assert.ok(wonder, "muse-wonder-1.0 が models に定義されていること");
  assert.equal(wonder.provider, "muse");
  assert.equal(wonder.effortOption, "reasoningEffort");
  assert.ok(wonder.allowedEfforts.includes("high"));

  for (const [complexity, route] of Object.entries(routing.routes)) {
    assert.deepEqual(
      route.review[0]?.[0],
      "gpt-6.2-sol",
      `${complexity}.review[0] は gpt-6.2-sol であること`,
    );
    assert.deepEqual(
      route.review[1],
      ["muse-wonder-1.0", "high"],
      `${complexity}.review[1] は ["muse-wonder-1.0", "high"] であること`,
    );
  }
});

test("旧 t3 workflow 用スクリプトが削除されている", () => {
  const scriptsDir = path.join(skillDir, "scripts");
  for (const removed of ["workflow.mjs", "workflow.test.mjs", "install.mjs", "install.test.mjs"]) {
    assert.equal(
      existsSync(path.join(scriptsDir, removed)),
      false,
      `${removed} が削除されていること`,
    );
  }
});

test("SKILL.md が delegate_task を使用し、旧 t3 workflow 実行コマンドを含まない", () => {
  const skillMd = readFileSync(path.join(skillDir, "SKILL.md"), "utf8");
  assert.match(skillMd, /delegate_task/);
  assert.match(skillMd, /prePlan/, "SKILL.md に prePlan 工程の記載があること");
  assert.match(skillMd, /split:checked/, "SKILL.md に split:checked 運用の記載があること");
  for (const legacy of [
    "t3 workflow start",
    "t3 workflow list",
    "t3 workflow show",
    "t3 workflow resume",
  ]) {
    assert.equal(
      skillMd.includes(legacy),
      false,
      `SKILL.md に旧コマンド ${legacy} が含まれていないこと`,
    );
  }
});

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const skillDir = path.resolve(import.meta.dirname, "../../.agents/skills/issue-router");
const routingPath = path.join(skillDir, "routing.json");

type ModelRef = [string, string];
type StageTarget = ModelRef | ModelRef[];
type ModelSpec = { provider: string; effortOption: string; allowedEfforts: string[] };
type RouteSpec = {
  prePlan: StageTarget | false;
  design: StageTarget;
  red: StageTarget;
  review: ModelRef[];
};
type RoutingConfig = {
  models: Record<string, ModelSpec>;
  routes: Record<string, RouteSpec>;
  implementation: StageTarget;
  escalation: StageTarget;
  finalize: StageTarget;
  reviewMaxRounds: number;
  checkCommand: string;
};

const routing = JSON.parse(readFileSync(routingPath, "utf8")) as RoutingConfig;

function assertValidModelRef(ref: unknown, label: string) {
  assert.ok(Array.isArray(ref) && ref.length === 2, `${label} は [modelId, effort] 形式であること`);
  const [modelId, effort] = ref;
  assert.equal(typeof modelId, "string", `${label} のモデル ID が文字列であること`);
  const spec = routing.models[modelId];
  assert.ok(spec, `${label} のモデル ${modelId} が models に定義されていること`);
  assert.ok(
    typeof effort === "string" && spec.allowedEfforts.includes(effort),
    `${label} の effort ${String(effort)} が ${modelId} の allowedEfforts に含まれること`,
  );
}

function assertValidStageTarget(ref: unknown, label: string) {
  if (Array.isArray(ref) && ref.length > 0 && Array.isArray(ref[0])) {
    for (const [index, candidate] of ref.entries()) {
      assertValidModelRef(candidate, `${label}[${index}]`);
    }
    return;
  }
  assertValidModelRef(ref, label);
}

test("routing.json の全モデル参照が有効で allowedEfforts を満たす", () => {
  assert.ok(
    Number.isSafeInteger(routing.reviewMaxRounds) && routing.reviewMaxRounds >= 0,
    "reviewMaxRounds は 0 以上の整数であること",
  );
  assert.ok(
    typeof routing.checkCommand === "string" && routing.checkCommand.trim().length > 0,
    "checkCommand が空でない文字列であること",
  );

  assertValidStageTarget(routing.implementation, "implementation");
  assertValidStageTarget(routing.escalation, "escalation");
  assertValidStageTarget(routing.finalize, "finalize");

  for (const complexity of [
    "complexity:trivial",
    "complexity:low",
    "complexity:mid",
    "complexity:high",
  ]) {
    const route = routing.routes[complexity];
    assert.ok(route, `routes.${complexity} が定義されていること`);
    if (route.prePlan !== false) {
      assertValidStageTarget(route.prePlan, `${complexity}.prePlan`);
    }
    assertValidStageTarget(route.design, `${complexity}.design`);
    assertValidStageTarget(route.red, `${complexity}.red`);
    assert.ok(
      Array.isArray(route.review) && route.review.length >= 2,
      `${complexity}.review はフォールバック候補を含め 2 件以上あること`,
    );
    for (const [index, candidate] of route.review.entries()) {
      assertValidModelRef(candidate, `${complexity}.review[${index}]`);
    }
  }
});

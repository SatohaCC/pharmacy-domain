import { execFileSync } from "node:child_process";

const files = {
  devWorkflow: ".agents/skills/dev-workflow/SKILL.md",
  issueRouter: ".agents/skills/issue-router/SKILL.md",
  projectContext: ".agents/project-context.md",
  routing: ".agents/skills/issue-router/routing.json",
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function git(...args: string[]): string {
  return execFileSync("git", ["--no-replace-objects", ...args], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  }).trim();
}

function resolveBase(baseRef: string, expectedSha: string): string {
  const sha = git("rev-parse", "--verify", "--end-of-options", `${baseRef}^{commit}`);
  if (sha === expectedSha) return sha;
  const mismatch = `基準が一致しません: 期待値 ${expectedSha} / ${baseRef} ${sha}`;
  if (!/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(expectedSha)) {
    throw new Error(`${mismatch}。完全なコミット SHA を指定してください`);
  }
  let changes: string;
  try {
    changes = git(
      "diff",
      "--name-status",
      expectedSha,
      sha,
      "--",
      ...Object.values(files),
      ".agents/skills/issue-router/scripts/resolve-routing.mts",
    );
  } catch (error) {
    throw new Error(`${mismatch}。差分を取得できません: ${errorMessage(error)}`);
  }
  throw new Error(`${mismatch}。再判定が必要です。関連差分: ${changes || "なし"}`);
}

function readBlob(source: string): string {
  const text = git("cat-file", "blob", source);
  if (!text) throw new Error(`${source} が空です`);
  return text;
}

function requireSetting(valid: unknown, name: string): asserts valid {
  if (!valid) throw new Error(`${name} が未定義または不正です`);
}

type RoutingConfig = {
  models?: Record<string, Record<string, unknown>>;
  routes?: Record<string, Record<string, unknown>>;
  reviewMaxRounds?: unknown;
  checkCommand?: unknown;
  implementation?: unknown;
  escalation?: unknown;
  finalize?: unknown;
};

function selectRoute(config: RoutingConfig, complexity: string) {
  const route = config?.routes?.[complexity];
  requireSetting(
    route && /^complexity:(trivial|low|mid|high)$/.test(complexity),
    `routes.${complexity}`,
  );

  function target(ref: unknown, stage: string) {
    requireSetting(Array.isArray(ref) && ref.length === 2, stage);
    const [model, effort] = ref as [unknown, unknown];
    requireSetting(typeof model === "string" && model.trim(), `${stage}.model (${String(model)})`);
    const spec = config.models?.[model];
    requireSetting(spec, `${stage}.model (${model})`);
    for (const key of ["provider", "effortOption"] as const) {
      requireSetting(typeof spec[key] === "string" && spec[key].trim(), `${stage}.${model}.${key}`);
    }
    requireSetting(
      typeof effort === "string" &&
        effort.trim() &&
        Array.isArray(spec.allowedEfforts) &&
        spec.allowedEfforts.includes(effort),
      `${stage}.${model}.allowedEfforts (${String(effort)})`,
    );
    return {
      driverKind: spec.provider as string,
      model,
      options: { [spec.effortOption as string]: effort },
    };
  }

  function targetOrCandidates(ref: unknown, stage: string) {
    if (Array.isArray(ref) && ref.length > 0 && Array.isArray(ref[0])) {
      return (ref as unknown[]).map((candidate, i) => target(candidate, `${stage}[${i}]`));
    }
    return target(ref, stage);
  }

  const { reviewMaxRounds, checkCommand } = config;
  requireSetting(
    Number.isSafeInteger(reviewMaxRounds) && (reviewMaxRounds as number) >= 0,
    "reviewMaxRounds",
  );
  requireSetting(typeof checkCommand === "string" && checkCommand.trim(), "checkCommand");
  requireSetting(Array.isArray(route.review) && route.review.length >= 2, "review");

  // 同じモデル・推論レベルでも設計と Red は独立した工程として渡す。
  const targets = {
    prePlan: route.prePlan === false ? false : targetOrCandidates(route.prePlan, "prePlan"),
    design: targetOrCandidates(route.design, "design"),
    red: targetOrCandidates(route.red, "red"),
    review: (route.review as unknown[]).map((ref, i) => target(ref, `review[${i}]`)),
    implementation: targetOrCandidates(config.implementation, "implementation"),
    escalation: targetOrCandidates(config.escalation, "escalation"),
    finalize: targetOrCandidates(config.finalize, "finalize"),
  };
  return {
    targets,
    reviewMaxRounds: reviewMaxRounds as number,
    checkCommand: checkCommand as string,
  };
}

function resolveRouting(args: string[]) {
  if (args.length !== 3 || args.some((arg) => !arg.trim())) {
    throw new Error("使い方: resolve-routing.mts <base-ref> <complexity:...> <expected-sha>");
  }
  const [baseRef, complexity, expectedSha] = args as [string, string, string];
  const sha = resolveBase(baseRef, expectedSha);
  const sources = Object.fromEntries(
    Object.entries(files).map(([key, file]) => [key, `${sha}:${file}`]),
  ) as Record<keyof typeof files, string>;
  readBlob(sources.devWorkflow);
  readBlob(sources.issueRouter);
  readBlob(sources.projectContext);
  const json = readBlob(sources.routing);
  try {
    return {
      baseRef,
      sha,
      complexity,
      sources,
      ...selectRoute(JSON.parse(json) as RoutingConfig, complexity),
    };
  } catch (error) {
    throw new Error(`${sources.routing}: ${errorMessage(error)}`);
  }
}

try {
  console.log(JSON.stringify(resolveRouting(process.argv.slice(2)), null, 2));
} catch (error) {
  console.error(errorMessage(error));
  process.exitCode = 1;
}

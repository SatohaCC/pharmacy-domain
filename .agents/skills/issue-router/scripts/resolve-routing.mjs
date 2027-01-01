import { execFileSync } from "node:child_process";

const files = {
  devWorkflow: ".agents/skills/dev-workflow/SKILL.md",
  issueRouter: ".agents/skills/issue-router/SKILL.md",
  projectContext: ".agents/project-context.md",
  routing: ".agents/skills/issue-router/routing.json",
};

function git(...args) {
  return execFileSync("git", ["--no-replace-objects", ...args], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  }).trim();
}

function resolveBase(baseRef, expectedSha) {
  const sha = git("rev-parse", "--verify", "--end-of-options", `${baseRef}^{commit}`);
  if (sha === expectedSha) return sha;
  const mismatch = `基準が一致しません: 期待値 ${expectedSha} / ${baseRef} ${sha}`;
  if (!/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(expectedSha)) {
    throw new Error(`${mismatch}。完全なコミット SHA を指定してください`);
  }
  let changes;
  try {
    changes = git(
      "diff",
      "--name-status",
      expectedSha,
      sha,
      "--",
      ...Object.values(files),
      ".agents/skills/issue-router/scripts/resolve-routing.mjs",
    );
  } catch (error) {
    throw new Error(`${mismatch}。差分を取得できません: ${error.message}`);
  }
  throw new Error(`${mismatch}。再判定が必要です。関連差分: ${changes || "なし"}`);
}

function readBlob(source) {
  const text = git("cat-file", "blob", source);
  if (!text) throw new Error(`${source} が空です`);
  return text;
}

function requireSetting(valid, name) {
  if (!valid) throw new Error(`${name} が未定義または不正です`);
}

function selectRoute(config, complexity) {
  const route = config?.routes?.[complexity];
  requireSetting(
    route && /^complexity:(trivial|low|mid|high)$/.test(complexity),
    `routes.${complexity}`,
  );

  function target(ref, stage) {
    requireSetting(Array.isArray(ref) && ref.length === 2, stage);
    const [model, effort] = ref;
    const spec = config.models?.[model];
    requireSetting(typeof model === "string" && model.trim() && spec, `${stage}.model (${model})`);
    for (const key of ["provider", "effortOption"]) {
      requireSetting(typeof spec[key] === "string" && spec[key].trim(), `${stage}.${model}.${key}`);
    }
    requireSetting(
      typeof effort === "string" &&
        effort.trim() &&
        Array.isArray(spec.allowedEfforts) &&
        spec.allowedEfforts.includes(effort),
      `${stage}.${model}.allowedEfforts (${effort})`,
    );
    return { driverKind: spec.provider, model, options: { [spec.effortOption]: effort } };
  }

  const { reviewMaxRounds, checkCommand } = config;
  requireSetting(Number.isSafeInteger(reviewMaxRounds) && reviewMaxRounds >= 0, "reviewMaxRounds");
  requireSetting(typeof checkCommand === "string" && checkCommand.trim(), "checkCommand");
  requireSetting(Array.isArray(route.review) && route.review.length >= 2, "review");

  // 同じモデル・推論レベルでも設計と Red は独立した工程として渡す。
  const targets = {
    prePlan: route.prePlan === false ? false : target(route.prePlan, "prePlan"),
    design: target(route.design, "design"),
    red: target(route.red, "red"),
    review: route.review.map((ref, i) => target(ref, `review[${i}]`)),
    implementation: target(config.implementation, "implementation"),
    escalation: target(config.escalation, "escalation"),
    finalize: target(config.finalize, "finalize"),
  };
  return { targets, reviewMaxRounds, checkCommand };
}

function resolveRouting(args) {
  if (args.length !== 3 || args.some((arg) => !arg.trim())) {
    throw new Error("使い方: resolve-routing.mjs <base-ref> <complexity:...> <expected-sha>");
  }
  const [baseRef, complexity, expectedSha] = args;
  const sha = resolveBase(baseRef, expectedSha);
  const sources = Object.fromEntries(
    Object.entries(files).map(([key, file]) => [key, `${sha}:${file}`]),
  );
  readBlob(sources.devWorkflow);
  readBlob(sources.issueRouter);
  readBlob(sources.projectContext);
  const json = readBlob(sources.routing);
  try {
    return { baseRef, sha, complexity, sources, ...selectRoute(JSON.parse(json), complexity) };
  } catch (error) {
    throw new Error(`${sources.routing}: ${error.message}`);
  }
}

try {
  console.log(JSON.stringify(resolveRouting(process.argv.slice(2)), null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}

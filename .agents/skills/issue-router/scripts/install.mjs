import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, renameSync, mkdirSync, existsSync, unlinkSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

const [project, versionText, base = "main"] = process.argv.slice(2);
const version = Number(versionText);
if (!project || !Number.isSafeInteger(version) || version < 37) {
  throw new Error("T3 のプロジェクト ID と新しいバージョン番号（37 以上）を指定してください");
}
function git(...args) {
  return execFileSync("git", args, { encoding: "utf8" }).trim();
}
const root = git("rev-parse", "--show-toplevel");
if (git("rev-parse", "--absolute-git-dir") !== git("rev-parse", "--path-format=absolute", "--git-common-dir")) {
  throw new Error("主 checkout で導入してください");
}
git("check-ref-format", "--branch", base);
const remote = git("remote", "get-url", "origin");
const repository = remote.match(/^(?:https:\/\/github\.com\/|git@github\.com:)([\w.-]+\/[\w.-]+?)(?:\.git)?$/)?.[1];
if (!repository) throw new Error("GitHub の origin を確認してください");
const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const policy = JSON.parse(read("../routing.json"));
function validate([id, effort]) {
  const model = policy.models[id];
  if (!model?.provider || !model.family || !model.label || !model.effortOption ||
      !model.allowedEfforts.includes(effort)) throw new Error("モデルと推論設定を確認してください " + id);
  return model.family;
}
const writers = [validate(policy.implementation), validate(policy.escalation)];
validate(policy.finalize);
if (!Number.isSafeInteger(policy.reviewMaxRounds) || policy.reviewMaxRounds < 0 || !policy.checkCommand) {
  throw new Error("修正回数と検証コマンドを確認してください");
}
for (const level of ["trivial", "low", "mid", "high"]) {
  const route = policy.routes["complexity:" + level];
  validate(route.design);
  if (typeof route.prePlan !== "boolean" || !route.review.map(validate).some(family => !writers.includes(family))) {
    throw new Error("分割設定と別系列のレビュー担当を確認してください " + level);
  }
}
const settings = { project, version, base, root, repository, policy };
const output = read("./workflow.mjs").replace("/* SETTINGS */ null", () => JSON.stringify(settings, null, 2));
const directory = resolve(process.env.T3CODE_WORKFLOWS ||
  join(process.env.T3CODE_HOME || join(homedir(), ".t3"), "workflows"));
mkdirSync(directory, { recursive: true });
const destination = join(directory, "issue-router.ts");
const temporary = destination + ".tmp";
writeFileSync(temporary, output, { flag: "wx" });
try {
  if (existsSync(destination)) {
    const previous = readFileSync(destination, "utf8");
    const installed = Number(previous.match(/^\s*"?version"?\s*:\s*(\d+)\s*,/m)?.[1]);
    if (!Number.isSafeInteger(installed) || installed >= version) {
      throw new Error("導入済みの版を確認し、より新しい版を指定してください");
    }
    for (const status of ["running", "waiting", "paused"]) {
      let before;
      do {
        const args = ["workflow", "list", "--json", "--status", status, "--limit", "500"];
        if (before) args.push("--before", before);
        const runs = JSON.parse(execFileSync("t3", args, {
          encoding: "utf8", shell: process.platform === "win32", windowsHide: true,
          maxBuffer: 32 * 1024 * 1024,
        }));
        if (runs.some(run => run.workflow === "issue-router" && Number(run.version) === installed)) {
          throw new Error("導入済みの版に未終了の実行があります " + status);
        }
        before = runs.length === 500 ? runs.at(-1).runId : undefined;
        if (before && !/^[a-f0-9]+$/i.test(before)) throw new Error("実行 ID を確認してください");
      } while (before);
    }
    const backup = destination + ".v" + installed + ".bak";
    if (!existsSync(backup)) writeFileSync(backup, previous, { flag: "wx" });
    if (readFileSync(backup, "utf8") !== previous) throw new Error("既存の退避内容が異なります");
  }
  renameSync(temporary, destination);
} catch (error) {
  if (existsSync(temporary)) unlinkSync(temporary);
  throw error;
}
console.log(destination);

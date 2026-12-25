import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";

const kit = path.resolve(import.meta.dirname, "..");
const templates = [
  "AGENTS.snippet.md",
  "CLAUDE.md",
  ".agents/project-context.md",
  ".agents/verification.md",
  ".agents/config/agent-kit.json",
  ".github/ISSUE_TEMPLATE/work_item.yml",
];

test("portable templates and README contain no project-specific references", () => {
  for (const file of ["README.md", ...templates.map((name) => `templates/${name}`)]) {
    assert.doesNotMatch(readFileSync(path.join(kit, file), "utf8"), /pharmacy-domain|SatohaCC|薬局|薬剤師|tenant-access/i, file);
  }
});

test("a bare Node and Git project can install templates, sync wrappers and guard staged edits", (t) => {
  const cwd = mkdtempSync(path.join(tmpdir(), "kit-install-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const git = (...args: string[]) => execFileSync("git", args, { cwd });
  const node = (script: string, flags: string[], allow = "0") =>
    spawnSync(process.execPath, [`.agent-kit/scripts/${script}.mts`, ...flags], {
      cwd,
      encoding: "utf8",
      env: { ...process.env, ALLOW_AGENT_KIT_EDIT: allow },
    });

  git("init", "-q");
  cpSync(kit, path.join(cwd, ".agent-kit"), { recursive: true });
  cpSync(path.join(kit, "templates"), cwd, { recursive: true });
  assert.equal(existsSync(path.join(cwd, "package.json")), false);
  assert.equal(existsSync(path.join(cwd, "node_modules")), false);
  const sync = (...flags: string[]) => node("sync-skill-wrappers", flags);
  const generated = sync();
  assert.equal(generated.status, 0, generated.stderr);
  const fresh = sync("--check");
  assert.equal(fresh.status, 0, fresh.stderr);
  const wrapper = path.join(cwd, ".agents/skills/dev-workflow/SKILL.md");
  writeFileSync(wrapper, readFileSync(wrapper, "utf8") + "\nchanged\n");
  assert.equal(sync("--check").status, 1);
  git("add", ".agent-kit/README.md");
  const rejected = node("check-agent-kit-readonly", ["--staged"]);
  assert.equal(rejected.status, 1);
  assert.match(rejected.stderr, /直接編集は禁止/);
  assert.equal(node("check-agent-kit-readonly", ["--staged"], "1").status, 0);
});

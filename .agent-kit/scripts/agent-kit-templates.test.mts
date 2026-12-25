import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { main as guardMain } from "./check-agent-kit-readonly.mts";

const agentKitDir = path.resolve(import.meta.dirname, "..");
const templatesDir = path.join(agentKitDir, "templates");

/** 導入テンプレートの配置（コピー先の相対階層そのまま）。 */
const TEMPLATE_FILES = [
  "AGENTS.snippet.md",
  "CLAUDE.md",
  path.join(".agents", "project-context.md"),
  path.join(".agents", "verification.md"),
  path.join(".agents", "config", "agent-kit.json"),
  path.join(".github", "ISSUE_TEMPLATE", "work_item.yml"),
];

const README_FILE = "README.md";

/** テンプレート類に混入してはならないプロジェクト固有語。 */
const FORBIDDEN_WORDS = [
  "pharmacy-domain",
  "pharmacy",
  "satoha",
  "薬局",
  "調剤",
  "処方",
  "患者",
  "服薬",
  "レセプト",
  "薬歴",
  "医薬品",
  "病院",
  "診療",
  "医師",
];

test("導入テンプレート一式と README が配置されている（TC-04）", () => {
  assert.ok(existsSync(path.join(agentKitDir, README_FILE)), "README.md が存在すること");
  for (const rel of TEMPLATE_FILES) {
    assert.ok(existsSync(path.join(templatesDir, rel)), `${rel} が存在すること`);
  }
});

test("テンプレート類にプロジェクト固有語を含まない（TC-04）", () => {
  const targets = [README_FILE, ...TEMPLATE_FILES.map((rel) => path.join("templates", rel))];
  for (const rel of targets) {
    const full = path.join(agentKitDir, rel);
    assert.ok(existsSync(full), `${rel} が存在すること`);
    const lowered = readFileSync(full, "utf8").toLowerCase();
    for (const word of FORBIDDEN_WORDS) {
      assert.equal(
        lowered.includes(word.toLowerCase()),
        false,
        `${rel} に固有語 ${word} を含まないこと`,
      );
    }
  }
});

test("最小ダミープロジェクトで導入手順が外部依存なしで完走する（TC-05）", () => {
  assert.ok(existsSync(templatesDir), "templates が存在すること");
  const dummy = mkdtempSync(path.join(os.tmpdir(), "agent-kit-dummy-"));
  const prevAllow = process.env.ALLOW_AGENT_KIT_EDIT;
  delete process.env.ALLOW_AGENT_KIT_EDIT;
  try {
    const git = (...args: string[]) =>
      execFileSync("git", ["-C", dummy, ...args], { encoding: "utf8" }).trim();
    git("init", "--quiet", "--initial-branch=main");
    git("config", "--local", "user.name", "Test");
    git("config", "--local", "user.email", "test@example.invalid");
    git("config", "--local", "commit.gpgsign", "false");

    // .agent-kit とテンプレートを配置する（外部 npm 依存・package.json なし）。
    cpSync(agentKitDir, path.join(dummy, ".agent-kit"), {
      recursive: true,
      filter: (src) => !src.includes("__pycache__"),
    });
    for (const rel of TEMPLATE_FILES) {
      const dest = path.join(dummy, rel);
      mkdirSync(path.dirname(dest), { recursive: true });
      cpSync(path.join(templatesDir, rel), dest);
    }

    // 素の node でラッパー生成と --check が成功する。
    const node = process.execPath;
    const syncScript = path.join(dummy, ".agent-kit", "scripts", "sync-skill-wrappers.mts");
    const configRel = ".agents/config/agent-kit.json";
    const syncArgs = [syncScript, "--config", configRel];
    assert.equal(spawnSync(node, syncArgs, { cwd: dummy, encoding: "utf8" }).status, 0);
    assert.equal(spawnSync(node, [...syncArgs, "--check"], { cwd: dummy, encoding: "utf8" }).status, 0);

    // ラッパー改変を --check が検出する。
    const wrapper = path.join(dummy, ".agents", "skills", "dev-workflow", "SKILL.md");
    assert.ok(existsSync(wrapper), "dev-workflow のラッパーが生成されること");
    writeFileSync(wrapper, `${readFileSync(wrapper, "utf8")}\n改変\n`);
    assert.notEqual(spawnSync(node, [...syncArgs, "--check"], { cwd: dummy, encoding: "utf8" }).status, 0);

    // ガードが直接編集を拒否し、明示許可で通過する。
    writeFileSync(path.join(dummy, ".agent-kit", "note.txt"), "直接編集\n");
    git("add", path.join(".agent-kit", "note.txt"));
    assert.equal(guardMain(["--staged"], dummy), 1);
    process.env.ALLOW_AGENT_KIT_EDIT = "1";
    assert.equal(guardMain(["--staged"], dummy), 0);
  } finally {
    if (prevAllow === undefined) {
      delete process.env.ALLOW_AGENT_KIT_EDIT;
    } else {
      process.env.ALLOW_AGENT_KIT_EDIT = prevAllow;
    }
    rmSync(dummy, { recursive: true, force: true });
  }
});

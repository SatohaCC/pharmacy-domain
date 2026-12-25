import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";
import {
  GENERATED_MARKER,
  main,
  parseFrontmatter,
  syncSkillWrappers,
} from "./sync-skill-wrappers.mts";

const SCRIPT_PATH = fileURLToPath(new URL("./sync-skill-wrappers.mts", import.meta.url));
const CONFIG_REL = ".agents/config/agent-kit.json";

function writeText(root: string, relPath: string, content: string): void {
  const fullPath = path.join(root, relPath);
  mkdirSync(path.dirname(fullPath), { recursive: true });
  writeFileSync(fullPath, content, "utf8");
}

function readText(root: string, relPath: string): string {
  return readFileSync(path.join(root, relPath), "utf8");
}

function withTempWorkspace(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "agent-kit-wrappers-"));
  try {
    run(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

function runCli(args: readonly string[]): { status: number | null; stdout: string; stderr: string } {
  const result = spawnSync(process.execPath, [SCRIPT_PATH, ...args], {
    encoding: "utf8",
  });
  return {
    status: result.status,
    stdout: result.stdout ?? "",
    stderr: result.stderr ?? "",
  };
}

function setupTwoSkills(root: string): void {
  writeText(
    root,
    ".agent-kit/skills/code-review/SKILL.md",
    [
      "---",
      "name: code-review",
      "description: 差分を独立視点でコードレビューする。",
      "---",
      "",
      "# コードレビュー",
      "",
    ].join("\n"),
  );
  writeText(
    root,
    ".agent-kit/skills/gh-stack/SKILL.md",
    [
      "---",
      "description: |",
      "    Manages stacked PRs and splits multi-part work",
      "    into reviewable branches with gh-stack.",
      "metadata:",
      "    author: github",
      "    version: 0.2.0",
      "name: gh-stack",
      "---",
      "",
      "# gh-stack",
      "",
    ].join("\n"),
  );
  writeText(
    root,
    CONFIG_REL,
    JSON.stringify(
      {
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills", ".claude/skills"],
        skills: ["code-review", "gh-stack"],
      },
      null,
      2,
    ),
  );
}

test("TC-01: 単一行と複数行ブロックスカラーのスキルを両出力先に生成し--checkが0で通る", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);

    const syncResult = syncSkillWrappers({ root, configPath: CONFIG_REL });
    const checkResult = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    const cliCheck = runCli(["--root", root, "--config", CONFIG_REL, "--check"]);

    assert.equal(syncResult.ok, true);
    assert.equal(syncResult.written.length, 4);
    assert.deepEqual(syncResult.errors, []);
    assert.equal(checkResult.ok, true);
    assert.deepEqual(checkResult.missing, []);
    assert.deepEqual(checkResult.mismatches, []);
    assert.deepEqual(checkResult.unexpected, []);
    assert.equal(cliCheck.status, 0);

    for (const target of [".agents/skills", ".claude/skills"]) {
      const codeReview = readText(root, `${target}/code-review/SKILL.md`);
      const parsedReview = parseFrontmatter(codeReview);
      assert.equal(parsedReview.name, "code-review");
      assert.equal(parsedReview.description, "差分を独立視点でコードレビューする。");
      assert.ok(codeReview.includes(GENERATED_MARKER));
      assert.ok(
        codeReview.includes("[.agent-kit/skills/code-review/SKILL.md](../../../.agent-kit/skills/code-review/SKILL.md)"),
      );
      assert.ok(codeReview.includes(".agent-kit/skills/code-review/"));
      assert.ok(codeReview.includes(".agents/project-context.md"));

      const ghStack = readText(root, `${target}/gh-stack/SKILL.md`);
      const parsedStack = parseFrontmatter(ghStack);
      assert.equal(parsedStack.name, "gh-stack");
      assert.equal(
        parsedStack.description,
        "Manages stacked PRs and splits multi-part work\ninto reviewable branches with gh-stack.",
      );
      assert.ok(ghStack.includes(GENERATED_MARKER));
      assert.ok(
        ghStack.includes("[.agent-kit/skills/gh-stack/SKILL.md](../../../.agent-kit/skills/gh-stack/SKILL.md)"),
      );
      assert.ok(ghStack.includes(".agent-kit/skills/gh-stack/"));
      assert.ok(ghStack.includes(".agents/project-context.md"));
    }
  });
});

test("TC-02: 本体description変更・ラッパー改変・ラッパー削除を--checkで検出し非ゼロ終了する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);

    // 本体 description 変更
    writeText(
      root,
      ".agent-kit/skills/code-review/SKILL.md",
      [
        "---",
        "name: code-review",
        "description: 更新後の説明文。",
        "---",
        "",
        "# コードレビュー",
        "",
      ].join("\n"),
    );
    const afterSourceChange = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    const cliSourceChange = runCli(["--root", root, "--config", CONFIG_REL, "--check"]);
    assert.equal(afterSourceChange.ok, false);
    assert.ok(afterSourceChange.mismatches.includes(".agents/skills/code-review/SKILL.md"));
    assert.ok(afterSourceChange.mismatches.includes(".claude/skills/code-review/SKILL.md"));
    assert.equal(cliSourceChange.status, 1);

    // 同期後にラッパーを改変
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);
    writeText(
      root,
      ".agents/skills/gh-stack/SKILL.md",
      `${readText(root, ".agents/skills/gh-stack/SKILL.md")}\n手編集\n`,
    );
    const afterTamper = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(afterTamper.ok, false);
    assert.ok(afterTamper.mismatches.includes(".agents/skills/gh-stack/SKILL.md"));

    // 同期後にラッパーを削除
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);
    rmSync(path.join(root, ".claude/skills/code-review/SKILL.md"));
    const afterDelete = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(afterDelete.ok, false);
    assert.ok(afterDelete.missing.includes(".claude/skills/code-review/SKILL.md"));
  });
});

test("TC-03: 設定から除外した生成済みラッパーを検出し同期時にSKILL.mdと空ディレクトリを削除する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);

    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills", ".claude/skills"],
        skills: ["code-review"],
      }),
    );

    const checkBefore = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(checkBefore.ok, false);
    assert.deepEqual(checkBefore.unexpected.sort(), [
      ".agents/skills/gh-stack/SKILL.md",
      ".claude/skills/gh-stack/SKILL.md",
    ]);

    const syncResult = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(syncResult.ok, true);
    assert.deepEqual(syncResult.removed.sort(), [
      ".agents/skills/gh-stack/SKILL.md",
      ".claude/skills/gh-stack/SKILL.md",
    ]);
    assert.equal(existsSync(path.join(root, ".agents/skills/gh-stack")), false);
    assert.equal(existsSync(path.join(root, ".claude/skills/gh-stack")), false);

    const checkAfter = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(checkAfter.ok, true);
  });
});

test("TC-04: 生成マーカーのない固有スキルを保護し同名衝突時は上書きを拒否する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    const customContent = [
      "---",
      "name: graphify",
      "description: 手書きの固有スキル。",
      "---",
      "",
      "# 固有スキル",
      "",
    ].join("\n");
    writeText(root, ".agents/skills/graphify/SKILL.md", customContent);

    // (a) 設定外のまま同期・--check しても保持される
    const syncUnlisted = syncSkillWrappers({ root, configPath: CONFIG_REL });
    const checkUnlisted = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(syncUnlisted.ok, true);
    assert.equal(checkUnlisted.ok, true);
    assert.equal(readText(root, ".agents/skills/graphify/SKILL.md"), customContent);

    // (b) 同名を設定に含めると上書き拒否して非ゼロ終了し、他ファイルも変更しない
    writeText(
      root,
      ".agent-kit/skills/graphify/SKILL.md",
      "---\nname: graphify\ndescription: 汎用側同名スキル。\n---\n",
    );
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills", ".claude/skills"],
        skills: ["code-review", "graphify"],
      }),
    );

    const syncConflict = syncSkillWrappers({ root, configPath: CONFIG_REL });
    const checkConflict = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(syncConflict.ok, false);
    assert.equal(checkConflict.ok, false);
    assert.ok(syncConflict.errors.some((msg) => msg.includes("graphify")));
    assert.equal(readText(root, ".agents/skills/graphify/SKILL.md"), customContent);
    assert.equal(existsSync(path.join(root, ".claude/skills/graphify/SKILL.md")), false);
  });
});

test("TC-05: スキルディレクトリ配下の補助ファイルは同期・除外クリーンアップ時に保持される", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    writeText(
      root,
      ".agent-kit/skills/docs-maintenance/SKILL.md",
      "---\nname: docs-maintenance\ndescription: 文書保守スキル。\n---\n",
    );
    const helperContent = "export const helper = 1;\n";
    writeText(root, ".agents/skills/docs-maintenance/scripts/helper.mts", helperContent);
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills", ".claude/skills"],
        skills: ["docs-maintenance"],
      }),
    );

    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);
    assert.equal(readText(root, ".agents/skills/docs-maintenance/scripts/helper.mts"), helperContent);

    // 設定から除外しても補助ファイルと親ディレクトリを残す
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills", ".claude/skills"],
        skills: [],
      }),
    );

    const cleanup = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(cleanup.ok, true);
    assert.equal(existsSync(path.join(root, ".agents/skills/docs-maintenance/SKILL.md")), false);
    assert.equal(readText(root, ".agents/skills/docs-maintenance/scripts/helper.mts"), helperContent);
    assert.equal(existsSync(path.join(root, ".claude/skills/docs-maintenance")), false);
  });
});

test("TC-06: 設定欠落・不正JSON・未存在スキル・パストラバーサル・frontmatter不備を拒否する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);

    // 設定ファイル欠落
    const missingCfg = runCli(["--root", root, "--config", ".agents/config/missing.json"]);
    assert.equal(missingCfg.status, 1);
    assert.ok(missingCfg.stderr.length > 0);

    // 不正 JSON
    writeText(root, ".agents/config/invalid.json", "{ broken");
    const invalidJson = runCli(["--root", root, "--config", ".agents/config/invalid.json"]);
    assert.equal(invalidJson.status, 1);
    assert.ok(invalidJson.stderr.length > 0);

    // 未存在スキル
    writeText(
      root,
      ".agents/config/unknown-skill.json",
      JSON.stringify({
        targets: [".agents/skills"],
        skills: ["does-not-exist"],
      }),
    );
    const unknownSkill = runCli(["--root", root, "--config", ".agents/config/unknown-skill.json"]);
    assert.equal(unknownSkill.status, 1);
    assert.ok(unknownSkill.stderr.length > 0);

    // スキル名のパストラバーサル
    writeText(
      root,
      ".agents/config/bad-skill-name.json",
      JSON.stringify({
        targets: [".agents/skills"],
        skills: ["../escape"],
      }),
    );
    assert.equal(runCli(["--root", root, "--config", ".agents/config/bad-skill-name.json"]).status, 1);

    // targets のパストラバーサルと絶対パス
    const escapedTarget = path.resolve(root, "escape");
    for (const badTarget of ["../escape", escapedTarget, "/tmp/escape"]) {
      writeText(
        root,
        ".agents/config/bad-target.json",
        JSON.stringify({
          targets: [badTarget],
          skills: ["code-review"],
        }),
      );
      const res = runCli(["--root", root, "--config", ".agents/config/bad-target.json"]);
      assert.equal(res.status, 1);
      assert.ok(res.stderr.length > 0);
    }

    // sourceDir のパストラバーサル
    writeText(
      root,
      ".agents/config/bad-source.json",
      JSON.stringify({
        sourceDir: "../escape",
        targets: [".agents/skills"],
        skills: ["code-review"],
      }),
    );
    assert.equal(runCli(["--root", root, "--config", ".agents/config/bad-source.json"]).status, 1);

    // description 欠落
    writeText(root, ".agent-kit/skills/no-desc/SKILL.md", "---\nname: no-desc\n---\n");
    writeText(
      root,
      ".agents/config/no-desc.json",
      JSON.stringify({
        targets: [".agents/skills"],
        skills: ["no-desc"],
      }),
    );
    assert.equal(runCli(["--root", root, "--config", ".agents/config/no-desc.json"]).status, 1);

    // name とディレクトリ名の不一致
    writeText(
      root,
      ".agent-kit/skills/mismatch/SKILL.md",
      "---\nname: other-name\ndescription: 不一致テスト。\n---\n",
    );
    writeText(
      root,
      ".agents/config/mismatch.json",
      JSON.stringify({
        targets: [".agents/skills"],
        skills: ["mismatch"],
      }),
    );
    assert.equal(main(["--root", root, "--config", ".agents/config/mismatch.json"]), 1);
  });
});

test("TC-07: Windows CRLF 改行で展開された正常ラッパーは --check で一致と判定される", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);

    const wrapperRel = ".agents/skills/code-review/SKILL.md";
    const crlfContent = readText(root, wrapperRel).replaceAll("\n", "\r\n");
    writeText(root, wrapperRel, crlfContent);

    const checkResult = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    assert.equal(checkResult.ok, true);
    assert.deepEqual(checkResult.mismatches, []);
  });
});

test("TC-08: SKILL.md がディレクトリ等の非通常ファイルなら書き込み前に拒否する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    mkdirSync(path.join(root, ".agents/skills/gh-stack/SKILL.md"), { recursive: true });

    const result = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(result.ok, false);
    assert.ok(result.errors.some((msg) => msg.includes("通常ファイル")));
    // 原子性確認: 先行スキルも書き込まれていないこと
    assert.equal(existsSync(path.join(root, ".agents/skills/code-review/SKILL.md")), false);
    assert.equal(existsSync(path.join(root, ".claude/skills/code-review/SKILL.md")), false);
  });
});

test("TC-09: 本文中に生成マーカーを引用する手書き固有スキルを誤削除・上書きしない", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    assert.equal(syncSkillWrappers({ root, configPath: CONFIG_REL }).ok, true);
    const customDoc = [
      "---",
      "name: custom-doc",
      "description: マーカー仕様を説明する手書きスキル。",
      "---",
      "",
      `生成ファイルには \`${GENERATED_MARKER}\` が入ります。`,
      "",
    ].join("\n");
    writeText(root, ".agents/skills/custom-doc/SKILL.md", customDoc);

    // 設定外のまま --check・同期しても誤検出・削除されない
    const checkUnlisted = syncSkillWrappers({ root, configPath: CONFIG_REL, check: true });
    const syncUnlisted = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(checkUnlisted.ok, true);
    assert.deepEqual(checkUnlisted.unexpected, []);
    assert.equal(syncUnlisted.ok, true);
    assert.equal(readText(root, ".agents/skills/custom-doc/SKILL.md"), customDoc);

    // 同名を設定に含めても衝突拒否し、内容を変えない
    writeText(
      root,
      ".agent-kit/skills/custom-doc/SKILL.md",
      "---\nname: custom-doc\ndescription: 汎用側。\n---\n",
    );
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills"],
        skills: ["custom-doc"],
      }),
    );
    const syncConflict = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(syncConflict.ok, false);
    assert.equal(readText(root, ".agents/skills/custom-doc/SKILL.md"), customDoc);
  });
});

test("TC-10: sourceDir と targets が同一または親子包含にある設定を拒否する", () => {
  withTempWorkspace((root) => {
    setupTwoSkills(root);
    for (const badTarget of [".agent-kit/skills", ".agent-kit", ".agent-kit/skills/nested"]) {
      writeText(
        root,
        ".agents/config/overlap.json",
        JSON.stringify({
          sourceDir: ".agent-kit/skills",
          targets: [badTarget],
          skills: ["code-review"],
        }),
      );
      const res = syncSkillWrappers({ root, configPath: ".agents/config/overlap.json" });
      assert.equal(res.ok, false);
      assert.ok(res.errors.some((msg) => msg.includes("重複・包含関係")));
    }
  });
});

test("TC-11: skills が空でも出力先 target が通常ファイルなら拒否する", () => {
  withTempWorkspace((root) => {
    writeText(root, ".agents/skills", "これはディレクトリではなくファイルです。\n");
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills"],
        skills: [],
      }),
    );
    const res = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(res.ok, false);
    assert.ok(res.errors.some((msg) => msg.includes("ディレクトリではありません")));
  });
});

test("TC-12: UTF-8 BOM・ブロックスカラー修飾子 (|2 / >- # note)・重複キーを正しく扱う", () => {
  withTempWorkspace((root) => {
    writeText(
      root,
      ".agent-kit/skills/block-a/SKILL.md",
      [
        "\uFEFF---",
        "name: block-a",
        "description: |2",
        "    1行目",
        "    2行目",
        "---",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agent-kit/skills/block-b/SKILL.md",
      [
        "\uFEFF---",
        "name: block-b",
        "description: >- # 注釈コメント",
        "  折り返し",
        "  説明文",
        "---",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills"],
        skills: ["block-a", "block-b"],
      }),
    );
    const synced = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(synced.ok, true, synced.errors.join("\n"));
    const wrapperA = readText(root, ".agents/skills/block-a/SKILL.md");
    assert.match(wrapperA, /description: \|2-/);
    assert.match(wrapperA, /    1行目/);
    assert.match(wrapperA, /    2行目/);
    assert.equal(parseFrontmatter(wrapperA).description, "  1行目\n  2行目");
    const wrapperB = readText(root, ".agents/skills/block-b/SKILL.md");
    assert.match(wrapperB, /description: 折り返し 説明文/);

    // 明示インデント未満の行は拒否する
    writeText(
      root,
      ".agent-kit/skills/block-bad/SKILL.md",
      ["---", "name: block-bad", "description: |4", "  不足", "---", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/config/bad-indent.json",
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        targets: [".agents/skills"],
        skills: ["block-bad"],
      }),
    );
    const badIndent = syncSkillWrappers({ root, configPath: ".agents/config/bad-indent.json" });
    assert.equal(badIndent.ok, false);
    assert.ok(badIndent.errors.some((msg) => msg.includes("インデント")));

    // トップレベル重複キーは拒否する
    writeText(
      root,
      ".agent-kit/skills/dup-key/SKILL.md",
      ["---", "name: dup-key", "description: 1回目", "description: 2回目", "---", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/config/dup-key.json",
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        targets: [".agents/skills"],
        skills: ["dup-key"],
      }),
    );
    const dupRes = syncSkillWrappers({ root, configPath: ".agents/config/dup-key.json" });
    assert.equal(dupRes.ok, false);
    assert.ok(dupRes.errors.some((msg) => msg.includes("重複キー")));
  });
});

test("TC-13: 先頭空白を含む単一行・複数行 description を |2- で出力し、YAML パーサと parseFrontmatter で往復一致する", () => {
  withTempWorkspace((root) => {
    const cases = [
      {
        name: "leading-multi",
        rawYaml: '"  first\\nsecond"',
        expected: "  first\nsecond",
      },
      {
        name: "leading-single",
        rawYaml: '"  leading"',
        expected: "  leading",
      },
    ];
    for (const item of cases) {
      writeText(
        root,
        `.agent-kit/skills/${item.name}/SKILL.md`,
        ["---", `name: ${item.name}`, `description: ${item.rawYaml}`, "---", ""].join("\n"),
      );
    }
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        sourceDir: ".agent-kit/skills",
        projectContextPath: ".agents/project-context.md",
        targets: [".agents/skills"],
        skills: cases.map((item) => item.name),
      }),
    );

    const synced = syncSkillWrappers({ root, configPath: CONFIG_REL });
    assert.equal(synced.ok, true, synced.errors.join("\n"));

    for (const item of cases) {
      const wrapper = readText(root, `.agents/skills/${item.name}/SKILL.md`);
      assert.match(wrapper, /description: \|2-/);
      assert.equal(parseFrontmatter(wrapper).description, item.expected);
      const fm = wrapper.split("---\n")[1] ?? "";
      const parsed = parseYaml(fm) as { name?: string; description?: string };
      assert.equal(parsed.name, item.name);
      assert.equal(parsed.description, item.expected);
    }
  });
});

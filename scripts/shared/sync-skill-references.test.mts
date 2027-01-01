import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { syncSkillReferences } from "./sync-skill-references.mts";

test("syncSkillReferences は正本を生成ヘッダ付きで対象 Skill の references/ へ冪等に同期する", () => {
  const workDir = mkdtempSync(path.join(tmpdir(), "sync-skill-refs-"));
  try {
    const sharedDir = path.join(workDir, ".agents", "references", "shared");
    const skillsDir = path.join(workDir, ".agents", "skills");
    mkdirSync(sharedDir, { recursive: true });
    mkdirSync(path.join(skillsDir, "code-review"), { recursive: true });
    mkdirSync(path.join(skillsDir, "dev-workflow"), { recursive: true });
    writeFileSync(
      path.join(skillsDir, "code-review", "SKILL.md"),
      "---\nname: code-review\n---\n",
      "utf8",
    );
    writeFileSync(
      path.join(skillsDir, "dev-workflow", "SKILL.md"),
      "---\nname: dev-workflow\n---\n",
      "utf8",
    );

    const sourceBody = "# 共通規則\n\nテスト用の正本です。\n";
    writeFileSync(path.join(sharedDir, "sample-rule.md"), sourceBody, "utf8");

    const mapping = {
      "sample-rule.md": ["code-review", "dev-workflow"],
    };

    const first = syncSkillReferences({ rootDir: workDir, mapping });
    assert.equal(first.updated.length, 2);

    const expectedHeader =
      "<!-- GENERATED FROM .agents/references/shared/sample-rule.md — DO NOT EDIT DIRECTLY -->\n\n";
    const syncedCodeReview = readFileSync(
      path.join(skillsDir, "code-review", "references", "sample-rule.md"),
      "utf8",
    );
    assert.equal(syncedCodeReview, `${expectedHeader}${sourceBody}`);

    const second = syncSkillReferences({ rootDir: workDir, mapping });
    assert.equal(second.updated.length, 0);
    assert.equal(second.unchanged.length, 2);

    writeFileSync(
      path.join(skillsDir, "code-review", "references", "sample-rule.md"),
      "modified",
      "utf8",
    );
    const checkResult = syncSkillReferences({ rootDir: workDir, mapping, check: true });
    assert.equal(checkResult.drifted.length, 1);
    assert.equal(checkResult.unchanged.length, 1);

    assert.throws(() => {
      syncSkillReferences({
        rootDir: workDir,
        mapping: { "missing-rule.md": ["code-review"] },
      });
    }, /Shared reference not found/);
  } finally {
    rmSync(workDir, { recursive: true, force: true });
  }
});

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";

/**
 * 最小設計メモ（Issue #936 / AC-01〜AC-04）:
 * - 公開入口: `node scripts/shared/check-skills.mts [--root <dir>]`（`package.json` の `check:skills`）。
 * - 検査対象: `.agents/skills/` 配下の `SKILL.md`（frontmatter 定義・重複・不一致）と全 `.md`（相対リンク・見出しアンカー・`scripts/` 参照・`pnpm` スクリプト参照）。
 * - 到達性: `AGENTS.md` を起点に相対リンクを辿れない Skill はファイルパス付きで警告し、警告単独では終了コード 0 を返す。
 *   frontmatter に `standalone: true` を持つ明示的な単独利用は警告対象外とし、自己参照だけでは到達可能とみなさない。
 * - CI 経路: `package.json` に `check:skills` を定義し、`.github/workflows/ci.yml` の常時実行 `check` ジョブで実行する。
 */

const REPO_ROOT = path.resolve(import.meta.dirname, "../..");
const SCRIPT_PATH = fileURLToPath(new URL("./check-skills.mts", import.meta.url));

function withTempRoot(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "skills-check-"));
  try {
    run(root);
  } finally {
    // 作成した専用の一時ディレクトリだけを削除する。
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
}

function writeText(root: string, relPath: string, content: string): void {
  const fullPath = path.join(root, relPath);
  mkdirSync(path.dirname(fullPath), { recursive: true });
  writeFileSync(fullPath, content, "utf8");
}

function writePackageJson(root: string, scripts: Record<string, string> = {}): void {
  writeText(
    root,
    "package.json",
    `${JSON.stringify({ name: "fixture-repo", private: true, scripts }, null, 2)}\n`,
  );
}

function runCli(args: readonly string[]) {
  return spawnSync(process.execPath, [SCRIPT_PATH, ...args], { encoding: "utf8" });
}

test("TC-01 (AC-01): frontmatter の欠落・不正 YAML を該当ファイルと原因付きで検出し、修正後に通る", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(
      root,
      "AGENTS.md",
      [
        "# 入口",
        "- [missing-fm](.agents/skills/missing-fm/SKILL.md)",
        "- [invalid-yaml](.agents/skills/invalid-yaml/SKILL.md)",
        "",
      ].join("\n"),
    );
    writeText(root, ".agents/skills/missing-fm/SKILL.md", "# frontmatter なしの Skill\n");
    writeText(
      root,
      ".agents/skills/invalid-yaml/SKILL.md",
      ["---", "name: [unclosed", "description: 不正な YAML", "---", "", "# 不正 YAML", ""].join(
        "\n",
      ),
    );

    const broken = runCli(["--root", root]);

    assert.equal(broken.status, 1);
    assert.match(broken.stderr, /\.agents\/skills\/missing-fm\/SKILL\.md/);
    assert.match(broken.stderr, /frontmatter/i);
    assert.match(broken.stderr, /\.agents\/skills\/invalid-yaml\/SKILL\.md/);
    assert.match(broken.stderr, /frontmatter|yaml/i);

    writeText(
      root,
      ".agents/skills/missing-fm/SKILL.md",
      ["---", "name: missing-fm", "description: 正常な説明", "---", "", "# 修正後", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/invalid-yaml/SKILL.md",
      ["---", "name: invalid-yaml", "description: 正常な説明", "---", "", "# 修正後", ""].join(
        "\n",
      ),
    );

    const fixed = runCli(["--root", root]);

    assert.equal(fixed.status, 0, fixed.stderr);
  });
});

test("TC-02 (AC-01): name とディレクトリの不一致、重複名、空の description を検出し、修正後に通る", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(
      root,
      "AGENTS.md",
      [
        "# 入口",
        "- [alpha](.agents/skills/alpha/SKILL.md)",
        "- [beta](.agents/skills/beta/SKILL.md)",
        "- [mismatch-dir](.agents/skills/mismatch-dir/SKILL.md)",
        "- [empty-desc](.agents/skills/empty-desc/SKILL.md)",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/alpha/SKILL.md",
      ["---", "name: alpha", "description: アルファ", "---", "", "# alpha", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/beta/SKILL.md",
      ["---", "name: alpha", "description: 重複する名前", "---", "", "# beta", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/mismatch-dir/SKILL.md",
      [
        "---",
        "name: other-name",
        "description: ディレクトリ不一致",
        "---",
        "",
        "# mismatch",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/empty-desc/SKILL.md",
      ["---", "name: empty-desc", 'description: "   "', "---", "", "# empty-desc", ""].join("\n"),
    );

    const broken = runCli(["--root", root]);

    assert.equal(broken.status, 1);
    assert.match(broken.stderr, /\.agents\/skills\/beta\/SKILL\.md/);
    assert.match(broken.stderr, /重複|duplicate/i);
    assert.match(broken.stderr, /\.agents\/skills\/mismatch-dir\/SKILL\.md/);
    assert.match(broken.stderr, /不一致|一致|ディレクトリ|directory|name/i);
    assert.match(broken.stderr, /\.agents\/skills\/empty-desc\/SKILL\.md/);
    assert.match(broken.stderr, /description/i);

    writeText(
      root,
      ".agents/skills/beta/SKILL.md",
      ["---", "name: beta", "description: ベータ", "---", "", "# beta", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/mismatch-dir/SKILL.md",
      ["---", "name: mismatch-dir", "description: 修正済み", "---", "", "# mismatch", ""].join(
        "\n",
      ),
    );
    writeText(
      root,
      ".agents/skills/empty-desc/SKILL.md",
      ["---", "name: empty-desc", "description: 説明を補完", "---", "", "# empty-desc", ""].join(
        "\n",
      ),
    );

    const fixed = runCli(["--root", root]);

    assert.equal(fixed.status, 0, fixed.stderr);
  });
});

test("TC-02 (AC-01): 直下の Skill に大文字の実ファイル SKILL.md を要求する", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(root, "AGENTS.md", "# 入口\n");
    writeText(root, ".agents/skills/lowercase/skill.md", "# lowercase\n");
    writeText(root, ".agents/skills/missing/README.md", "# missing\n");
    writeText(root, "outside/SKILL.md", "# outside\n");
    symlinkSync(path.join(root, "outside"), path.join(root, ".agents/skills/alias"), "junction");
    mkdirSync(path.join(root, ".agents/skills/directory-entry/SKILL.md"), { recursive: true });

    const result = runCli(["--root", root]);
    assert.equal(result.status, 1);
    for (const name of ["lowercase", "missing", "alias", "directory-entry"]) {
      assert.ok(result.stderr.includes(`.agents/skills/${name}`), result.stderr);
    }
  });
});

test("TC-03 (AC-02): 相対リンクのファイル・見出しアンカー切れを検出し、外部 URL と説明用の例は誤検出しない", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(root, "AGENTS.md", "# 入口\n- [link-skill](.agents/skills/link-skill/SKILL.md)\n");
    writeText(
      root,
      ".agents/skills/link-skill/references/guide.md",
      ["# ガイド", "", "## 検証手順（確認）", "", "## Run `check:skills`", "", "本文", ""].join(
        "\n",
      ),
    );
    writeText(root, ".agents/skills/link-skill/references/guide(v(1)).md", "# ガイド\n");
    writeText(
      root,
      ".agents/skills/link-skill/references/identifiers.md",
      "## store_id\n\n## `staff_id`\n",
    );
    const validBody = [
      "---",
      "name: link-skill",
      "description: リンク検査用 Skill",
      "---",
      "",
      "# link-skill",
      "",
      "- 識別子: [store](references/identifiers.md#store_id) と [staff](references/identifiers.md#staff_id)",
      "- 入れ子の括弧を含む宛先: [ガイド](references/guide(v(1)).md)",
      "- 正常な見出し参照: [ガイド](references/guide.md#検証手順確認)",
      "- インラインコードを含む見出し参照: [実行手順](references/guide.md#run-checkskills)",
      "- 参照形式の正常なリンク: [ガイド][guide]",
      "- 短縮参照の正常なリンク: [guide]",
      "- コロン付き本文の短縮参照: [guide]: 詳細",
      "",
      "[guide]: references/guide.md#検証手順確認",
      "- 外部 URL: [外部仕様](https://example.invalid/not-found#missing)",
      "- インラインコード内の例: `[例](./inline-missing.md)`",
      "",
      "```markdown",
      "[説明用の例](./fenced-missing.md#nope)",
      "```",
      "",
    ];
    writeText(
      root,
      ".agents/skills/link-skill/SKILL.md",
      [
        ...validBody,
        "- 欠落ファイル: [欠落](references/missing.md)",
        "- アンダースコアの欠落: [store](references/identifiers.md#storeid)",
        "- 入れ子のラベルと欠落先: [ガイド [補足]](references/nested-missing.md)",
        "- 見出し切れ: [アンカー切れ](references/guide.md#存在しない見出し)",
        "- 参照形式の欠落: [欠落ガイド][missing-ref]",
        "- 短縮参照の欠落: [missing-shortcut]",
        "- 短縮参照（コロン付き本文）の欠落: [colon-missing]: 詳細",
        "",
        "[missing-ref]: references/missing-ref.md",
        "[missing-shortcut]: references/missing-shortcut.md",
        "[colon-missing]: references/colon-missing.md",
        "",
        "[paragraph-missing]: 詳細 を読む",
        "",
        "[paragraph-missing]: references/paragraph-missing.md",
        "",
      ].join("\n"),
    );

    const broken = runCli(["--root", root]);

    assert.equal(broken.status, 1);
    assert.match(broken.stderr, /\.agents\/skills\/link-skill\/SKILL\.md/);
    assert.match(broken.stderr, /references\/missing\.md/);
    assert.match(broken.stderr, /references\/identifiers\.md#storeid/);
    assert.match(broken.stderr, /references\/nested-missing\.md/);
    assert.match(broken.stderr, /references\/missing-ref\.md/);
    assert.match(broken.stderr, /references\/missing-shortcut\.md/);
    assert.match(broken.stderr, /references\/colon-missing\.md/);
    assert.match(broken.stderr, /references\/paragraph-missing\.md/);
    assert.match(broken.stderr, /存在しない見出し/);
    assert.doesNotMatch(broken.stderr, /run-checkskills/);
    assert.doesNotMatch(broken.stderr, /example\.invalid/);
    assert.doesNotMatch(broken.stderr, /inline-missing\.md/);
    assert.doesNotMatch(broken.stderr, /fenced-missing\.md/);
    assert.doesNotMatch(broken.stderr, /検証手順確認/);

    writeText(root, ".agents/skills/link-skill/SKILL.md", validBody.join("\n"));

    const fixed = runCli(["--root", root]);

    assert.equal(fixed.status, 0, fixed.stderr);
  });
});

test("TC-04 (AC-02): 廃止した Script 参照と未定義の pnpm スクリプトを検出し、組み込みコマンドや説明例は誤検出しない", () => {
  withTempRoot((root) => {
    writePackageJson(root, {
      check: "node -v",
      "test:scripts": "node -v",
    });
    writeText(root, "scripts/shared/existing.mts", "export const ok = true;\n");
    writeText(root, "pnpm-workspace.yaml", "packages:\n  - frontend\n");
    writeText(
      root,
      "frontend/package.json",
      '{"name":"frontend","scripts":{"check:dead-code":"node -v"}}',
    );
    writeText(root, "AGENTS.md", "# 入口\n- [cmd-skill](.agents/skills/cmd-skill/SKILL.md)\n");
    const validBody = [
      "---",
      "name: cmd-skill",
      "description: コマンドとスクリプト参照の検査用 Skill",
      "---",
      "",
      "# cmd-skill",
      "",
      "- 実在スクリプト: `scripts/shared/existing.mts`",
      "- 相対参照: `../../../scripts/shared/existing.mts`",
      "- ワークスペース: `pnpm --filter frontend check:dead-code`、`pnpm run --filter=frontend check:dead-code`、`pnpm -C frontend check:dead-code`",
      "- 組み込みと別名: `pnpm i`、`pnpm config get registry`、`pnpm sbom`、`pnpm patch-remove foo`、`pnpm uninstall foo`",
      "- 外部 URL 内の scripts/: [仕様](https://example.invalid/scripts/guide.mts)",
      "- 外部 URL のクエリ内の scripts/: [仕様2](https://example.invalid/guide?p=scripts/guide.mts)",
      "- 外部 URL（角括弧の宛先）のクエリ内 scripts/: [仕様3](<https://example.invalid/v(1)?p=scripts/guide.mts>)",
      "- 外部 URL（丸括弧を含む宛先）のクエリ内 scripts/: [仕様4](https://example.invalid/v(1)?p=scripts/guide.mts)",
      "- 外部 URL（アポストロフィを含む宛先）のクエリ内 scripts/: [仕様5](https://example.invalid/it's?p=scripts/guide.mts)",
      "- 入れ子のラベル: [a [b]](https://example.invalid/it's?p=scripts/nested-label.mts)",
      "- 入れ子の丸括弧: [a](https://example.invalid/it's(v(1))?p=scripts/nested-parens.mts)",
      "- 隣り合うリンク: [a](https://example.invalid/it's?p=scripts/first.mts)[b](https://example.invalid/it's?p=scripts/second.mts)",
      "- 外部 URL（参照定義のアポストロフィ宛先）のクエリ内 scripts/: [仕様6][ext-apos]",
      "",
      "[ext-apos]: https://example.invalid/it's?p=scripts/guide.mts",
      "- 定義済み pnpm スクリプト: `pnpm check` と `pnpm test:scripts`",
      "- 組み込みコマンド: `pnpm install --frozen-lockfile`, `pnpm exec vitest`, `pnpm run check`, `pnpm dlx biome`, `pnpm test`, `pnpm -C backend exec pytest`",
      "- 説明用のプレースホルダ: `pnpm <command>`, `pnpm test:*`, `scripts/<layer>/<name>.mts`",
      "",
      "```sh",
      "pnpm nonexistent:in-fence",
      "node scripts/shared/fenced-example.mts",
      "```",
      "",
    ];
    writeText(
      root,
      ".agents/skills/cmd-skill/SKILL.md",
      [
        ...validBody,
        "- 廃止スクリプト参照: `scripts/shared/removed-checker.mts`",
        "- 相対参照先の欠落: `../../../scripts/shared/removed-relative.mts`",
        "- 選択パッケージで未定義: `pnpm --filter frontend run test:scripts`",
        "- 未定義 pnpm スクリプト: `pnpm check:removed`",
        "- 明示実行の未定義 pnpm スクリプト: `pnpm run removed:via-run`",
        "",
      ].join("\n"),
    );

    const broken = runCli(["--root", root]);

    assert.equal(broken.status, 1);
    assert.match(broken.stderr, /\.agents\/skills\/cmd-skill\/SKILL\.md/);
    assert.match(broken.stderr, /scripts\/shared\/removed-checker\.mts/);
    assert.match(broken.stderr, /\.\.\/\.\.\/\.\.\/scripts\/shared\/removed-relative\.mts/);
    assert.match(broken.stderr, /未定義の pnpm スクリプトです: pnpm test:scripts/);
    assert.doesNotMatch(broken.stderr, /check:dead-code/);
    assert.match(broken.stderr, /check:removed/);
    assert.match(broken.stderr, /removed:via-run/);
    assert.doesNotMatch(broken.stderr, /example\.invalid/);
    assert.doesNotMatch(broken.stderr, /scripts\/guide\.mts/);
    assert.doesNotMatch(broken.stderr, /existing\.mts/);
    assert.doesNotMatch(broken.stderr, /nonexistent:in-fence/);
    assert.doesNotMatch(broken.stderr, /fenced-example\.mts/);
    assert.doesNotMatch(broken.stderr, /<command>/);
    assert.doesNotMatch(broken.stderr, /test:\*/);
    assert.doesNotMatch(broken.stderr, /<layer>/);
    assert.doesNotMatch(broken.stderr, /\b(install|exec|dlx)\b/);

    writeText(root, ".agents/skills/cmd-skill/SKILL.md", validBody.join("\n"));

    const fixed = runCli(["--root", root]);

    assert.equal(fixed.status, 0, fixed.stderr);
  });
});

test("TC-05 (AC-03): 入口から辿れない Skill はファイルを示して警告するが終了コード 0 を返し、自己参照を到達扱いせず単独利用は対象外とする", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(
      root,
      "AGENTS.md",
      [
        "# 入口",
        "- [dev-workflow](.agents/skills/dev-workflow/SKILL.md)",
        "- [child](.agents/skills/child/SKILL.md)",
        "- [ref-reached][ref-link]",
        "- [shortcut-reached]",
        "- [colon-reached]: 詳細",
        "",
        "[paragraph-reached]: 詳細 を読む",
        "",
        "[paragraph-reached]: .agents/skills/paragraph-reached/SKILL.md",
        "",
        "[ref-link]: .agents/skills/ref-reached/SKILL.md",
        "[shortcut-reached]: .agents/skills/shortcut-reached/SKILL.md",
        "[colon-reached]: .agents/skills/colon-reached/SKILL.md",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/ref-reached/SKILL.md",
      [
        "---",
        "name: ref-reached",
        "description: 参照形式リンクから到達可能な Skill",
        "---",
        "",
        "# ref-reached",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/shortcut-reached/SKILL.md",
      [
        "---",
        "name: shortcut-reached",
        "description: 短縮参照リンクから到達可能な Skill",
        "---",
        "",
        "# shortcut-reached",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/colon-reached/SKILL.md",
      [
        "---",
        "name: colon-reached",
        "description: コロン付き本文の短縮参照から到達可能な Skill",
        "---",
        "",
        "# colon-reached",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/dev-workflow/SKILL.md",
      [
        "---",
        "name: dev-workflow",
        "description: 開発フローの入口",
        "---",
        "",
        "# dev-workflow",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/child/SKILL.md",
      [
        "---",
        "name: child",
        "description: 入口から到達可能な Skill",
        "---",
        "",
        "# child",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/orphan/SKILL.md",
      ["---", "name: orphan", "description: 孤立した Skill", "---", "", "# orphan", ""].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/self-ref/SKILL.md",
      [
        "---",
        "name: self-ref",
        "description: 自己参照のみの Skill",
        "---",
        "",
        "- [自己参照](./SKILL.md)",
        "- [自己参照2](../self-ref/SKILL.md)",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/skills/standalone-tool/SKILL.md",
      [
        "---",
        "name: standalone-tool",
        "description: 明示的な単独利用 Skill",
        "standalone: true",
        "---",
        "",
        "# standalone-tool",
        "",
      ].join("\n"),
    );

    writeText(
      root,
      ".agents/skills/paragraph-reached/SKILL.md",
      "---\nname: paragraph-reached\ndescription: 段落内の短縮参照先\n---\n",
    );
    const warned = runCli(["--root", root]);
    const warnedOutput = `${warned.stdout}\n${warned.stderr}`;

    assert.equal(warned.status, 0, warned.stderr);
    assert.match(warnedOutput, /\.agents\/skills\/orphan\/SKILL\.md/);
    assert.match(warnedOutput, /\.agents\/skills\/self-ref\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/dev-workflow\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/ref-reached\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/shortcut-reached\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/colon-reached\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/paragraph-reached\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/child\/SKILL\.md/);
    assert.doesNotMatch(warnedOutput, /\.agents\/skills\/standalone-tool\/SKILL\.md/);

    // 入口から orphan へ導線を追加すると、orphan の警告が解消される。
    writeText(
      root,
      "AGENTS.md",
      [
        "# 入口",
        "- [dev-workflow](.agents/skills/dev-workflow/SKILL.md)",
        "- [child](.agents/skills/child/SKILL.md)",
        "- [orphan](.agents/skills/orphan/SKILL.md)",
        "",
      ].join("\n"),
    );

    const linked = runCli(["--root", root]);
    const linkedOutput = `${linked.stdout}\n${linked.stderr}`;

    assert.equal(linked.status, 0, linked.stderr);
    assert.doesNotMatch(linkedOutput, /\.agents\/skills\/orphan\/SKILL\.md/);
    assert.match(linkedOutput, /\.agents\/skills\/self-ref\/SKILL\.md/);
  });
});

test("TC-06 (AC-04): 現行リポジトリの Skill 一式に対してエラー 0 件で通る", () => {
  const result = runCli(["--root", REPO_ROOT]);

  assert.equal(result.status, 0, result.stderr);
});

test("TC-07 (AC-04): package.json に check:skills が定義され、CI の常時実行チェックが Skill 本文だけの変更でも検査を実行する", () => {
  const pkg = JSON.parse(readFileSync(path.join(REPO_ROOT, "package.json"), "utf8")) as {
    scripts?: Record<string, string>;
  };
  const scripts = pkg.scripts ?? {};
  const ci = parseYaml(readFileSync(path.join(REPO_ROOT, ".github/workflows/ci.yml"), "utf8")) as {
    jobs?: {
      check?: {
        if?: string;
        steps?: Array<{ run?: string }>;
      };
    };
  };

  const checkSkillsCmd = scripts["check:skills"];
  assert.equal(typeof checkSkillsCmd, "string", "package.json に check:skills が必要です");
  assert.match(checkSkillsCmd ?? "", /scripts\/shared\/check-skills\.mts/);

  const checkJob = ci.jobs?.check;
  assert.ok(checkJob, ".github/workflows/ci.yml に check ジョブが必要です");
  // AC-01 の選別では needs: changes と if: always() の組み合わせで常時実行を保証する。
  // if なしの旧契約は廃止。Skill 本文だけの変更は light 経路で skills 検査が実行される。
  assert.equal(
    checkJob.if,
    "always()",
    "check ジョブは changes の成否にかかわらず常時実行される必要があります",
  );

  const checkSteps = (checkJob.steps ?? []).map((step) => step.run ?? "");
  const runsCheckSkillsDirectly = checkSteps.some((run) => /\bpnpm\s+check:skills\b/.test(run));
  const runsPnpmCheck = checkSteps.some((run) => /^\s*pnpm\s+check\s*$/.test(run));
  const pnpmCheckIncludesSkills = /\bpnpm\s+check:skills\b/.test(scripts.check ?? "");
  const runsCheckLight = checkSteps.some((run) => /\bpnpm\s+check:light\b/.test(run));
  const pnpmCheckLightIncludesSkills = /\bpnpm\s+check:skills\b/.test(scripts["check:light"] ?? "");

  // full 経路の必須性（full/light 両分岐の存在）は TC-12（select-ci-jobs.test.mts）が担保する。
  assert.ok(
    runsCheckSkillsDirectly ||
      (runsPnpmCheck && pnpmCheckIncludesSkills) ||
      (runsCheckLight && pnpmCheckLightIncludesSkills),
    "CI の check ジョブが pnpm check:skills（直接・pnpm check 経由・pnpm check:light 経由のいずれか）を実行する必要があります",
  );
});

test("TC-08 (AC-02): リポジトリ外を指すリンクは親参照・リンク経由でも出典付きでエラーにし、外部を到達扱いしない", () => {
  const outsideRoot = mkdtempSync(path.join(os.tmpdir(), "skills-check-outside-"));
  try {
    withTempRoot((root) => {
      writePackageJson(root);
      writeText(outsideRoot, "secret.md", "# 外部文書\n");
      writeText(
        outsideRoot,
        "linked-skill/SKILL.md",
        [
          "---",
          "name: linked-skill",
          "description: リポジトリ外の Skill",
          "---",
          "",
          "# 外部 Skill",
          "",
          "## 外部の見出し",
          "",
        ].join("\n"),
      );

      const skillDir = path.join(root, ".agents/skills/escape-skill");
      mkdirSync(skillDir, { recursive: true });
      const junctionPath = path.join(skillDir, "outside-link");
      let junctionCreated = false;
      try {
        symlinkSync(path.join(outsideRoot, "linked-skill"), junctionPath, "junction");
        junctionCreated = true;
      } catch {
        junctionCreated = false;
      }
      const brokenLinkPath = path.join(skillDir, "broken-link");
      let brokenCreated = false;
      try {
        symlinkSync(path.join(outsideRoot, "no-such-skill"), brokenLinkPath, "junction");
        brokenCreated = true;
      } catch {
        brokenCreated = false;
      }

      try {
        const secretRel = path
          .relative(skillDir, path.join(outsideRoot, "secret.md"))
          .split(path.sep)
          .join("/");
        const body = [
          "---",
          "name: escape-skill",
          "description: リポジトリ境界の検査用 Skill",
          "---",
          "",
          "# escape-skill",
          "",
          `- 親ディレクトリ参照で外部: [外部文書](${secretRel})`,
        ];
        if (junctionCreated) {
          body.push("- リンク経由で外部: [外部 Skill](outside-link/SKILL.md#外部の見出し)");
        }
        if (brokenCreated) {
          body.push("- 壊れたリンク経由で外部: [壊れた外部 Skill](broken-link/SKILL.md)");
        }
        body.push("");
        writeText(root, ".agents/skills/escape-skill/SKILL.md", body.join("\n"));
        writeText(
          root,
          "AGENTS.md",
          "# 入口\n- [escape-skill](.agents/skills/escape-skill/SKILL.md)\n",
        );

        const result = runCli(["--root", root]);

        assert.equal(result.status, 1, result.stderr);
        assert.match(
          result.stderr,
          /\.agents\/skills\/escape-skill\/SKILL\.md: リンク先がリポジトリ外を指しています: .*secret\.md/,
        );
        if (junctionCreated) {
          assert.match(
            result.stderr,
            /\.agents\/skills\/escape-skill\/SKILL\.md: リンク先がリポジトリ外を指しています: .*outside-link\/SKILL\.md/,
          );
        }
        if (brokenCreated) {
          assert.match(
            result.stderr,
            /\.agents\/skills\/escape-skill\/SKILL\.md: リンク先がリポジトリ外を指しています: .*broken-link\/SKILL\.md/,
          );
        }
      } finally {
        if (junctionCreated) {
          rmSync(junctionPath, { recursive: true, force: true });
        }
        if (brokenCreated) {
          rmSync(brokenLinkPath, { recursive: true, force: true });
        }
      }
    });
  } finally {
    rmSync(outsideRoot, { recursive: true, force: true });
  }
});

test("TC-12 (#1039 AC-03): Skill 間リンク・パス参照禁止（issue-router -> dev-workflow のみ例外）と有向グラフ循環禁止", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(
      root,
      "AGENTS.md",
      "- [skill-a](.agents/skills/skill-a/SKILL.md)\n- [issue-router](.agents/skills/issue-router/SKILL.md)\n",
    );
    writeText(
      root,
      ".agents/skills/skill-a/SKILL.md",
      "---\nname: skill-a\ndescription: Skill A\n---\n\n[Skill B](../skill-b/SKILL.md)\n`.agents/skills/skill-b/SKILL.md`\n",
    );
    writeText(
      root,
      ".agents/skills/skill-b/SKILL.md",
      "---\nname: skill-b\ndescription: Skill B\n---\n\n# B\n",
    );
    writeText(
      root,
      ".agents/skills/issue-router/SKILL.md",
      "---\nname: issue-router\ndescription: dev-workflow を使う\n---\n\n[dev-workflow](../dev-workflow/SKILL.md)\n",
    );
    writeText(
      root,
      ".agents/skills/dev-workflow/SKILL.md",
      "---\nname: dev-workflow\ndescription: 開発入口\n---\n\n# dev-workflow\n",
    );

    const res = runCli(["--root", root]);
    assert.equal(res.status, 1);
    assert.match(res.stderr, /skill-a/);
    assert.doesNotMatch(res.stderr, /issue-router.*dev-workflow/);
  });

  withTempRoot((root) => {
    writePackageJson(root);
    writeText(root, "AGENTS.md", "- [skill-a](.agents/skills/skill-a/SKILL.md)\n");
    writeText(
      root,
      ".agents/skills/skill-a/SKILL.md",
      "---\nname: skill-a\ndescription: Skill A\n---\n\n[B](../skill-b/SKILL.md)\n",
    );
    writeText(
      root,
      ".agents/skills/skill-b/SKILL.md",
      "---\nname: skill-b\ndescription: Skill B\n---\n\n[A](../skill-a/SKILL.md)\n",
    );

    const cycleRes = runCli(["--root", root]);
    assert.equal(cycleRes.status, 1);
    assert.match(cycleRes.stderr, /循環/);
  });
});

test("TC-13 (#1039 AC-03): .agents/skills/*/scripts/ 新規追加および逆依存をエラーにする", () => {
  withTempRoot((root) => {
    writePackageJson(root, { foo: "node .agents/skills/skill-a/scripts/run.mjs" });
    writeText(root, "AGENTS.md", "- [skill-a](.agents/skills/skill-a/SKILL.md)\n");
    writeText(
      root,
      ".agents/skills/skill-a/SKILL.md",
      "---\nname: skill-a\ndescription: Skill A\n---\n\n# A\n",
    );
    writeText(root, ".agents/skills/skill-a/scripts/run.mjs", "console.log(1);\n");
    writeText(root, "scripts/foo.mts", "const p = path.join(root, '.agents', 'skills');\n");

    const res = runCli(["--root", root]);
    assert.equal(res.status, 1);
    assert.match(res.stderr, /\.agents\/skills\/skill-a\/scripts\//);
    assert.match(res.stderr, /package\.json/);
    assert.match(res.stderr, /scripts\/foo\.mts/);
  });
});

test("TC-14 (#1039 AC-03): 生成ヘッダ付き references/ 同梱物と .agents/references/shared/ 正本のバイト一致検証", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(root, "AGENTS.md", "- [skill-a](.agents/skills/skill-a/SKILL.md)\n");
    writeText(
      root,
      ".agents/skills/skill-a/SKILL.md",
      "---\nname: skill-a\ndescription: Skill A\n---\n\n[ref](references/shared-rule.md)\n",
    );
    writeText(root, ".agents/references/shared/shared-rule.md", "# 正本\n\n内容A\n");
    writeText(
      root,
      ".agents/skills/skill-a/references/shared-rule.md",
      "<!-- GENERATED FROM .agents/references/shared/shared-rule.md — DO NOT EDIT DIRECTLY -->\n\n# 正本\n\n内容B\n",
    );

    const res = runCli(["--root", root]);
    assert.equal(res.status, 1);
    assert.match(res.stderr, /shared-rule\.md/);
  });
});

test("TC-15 (#1039 AC-03): description 内の他 Skill 名言及禁止、サイズ超過警告、1行長警告、孤立 references/ 検出", () => {
  withTempRoot((root) => {
    writePackageJson(root);
    writeText(
      root,
      "AGENTS.md",
      "- [skill-a](.agents/skills/skill-a/SKILL.md)\n- [dev-workflow](.agents/skills/dev-workflow/SKILL.md)\n" +
        "x".repeat(8200) +
        "\n",
    );
    writeText(root, ".agents/project-context.md", `# project-context\n${"y".repeat(8200)}\n`);
    writeText(
      root,
      ".agents/skills/skill-a/SKILL.md",
      "---\nname: skill-a\ndescription: skill-b を使う\n---\n\n# A\n",
    );
    writeText(
      root,
      ".agents/skills/skill-b/SKILL.md",
      "---\nname: skill-b\ndescription: Skill B\n---\n\n# B\n",
    );
    writeText(
      root,
      ".agents/skills/dev-workflow/SKILL.md",
      `---\nname: dev-workflow\ndescription: 入口\n---\n\n${"z".repeat(10300)}\n`,
    );
    writeText(root, ".agents/skills/skill-b/references/orphan.md", "# orphan\n");

    const res = runCli(["--root", root]);
    assert.equal(res.status, 1);
    assert.match(res.stderr, /skill-a.*skill-b|description/);
    const combined = `${res.stdout}\n${res.stderr}`;
    assert.match(combined, /AGENTS\.md.*8KB|8,192/);
    assert.match(combined, /project-context\.md.*8KB|8,192/);
    assert.match(combined, /dev-workflow\/SKILL\.md.*10KB|10,240/);
    assert.match(combined, /1 行が 400 文字を超過/);
    assert.match(combined, /orphan\.md/);
  });
});

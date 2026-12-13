import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { checkDocsOkf, isValidRfc3339DateTime, validateTargetDocs } from "./docs-okf.mts";

const REPO_ROOT = path.resolve(import.meta.dirname, "..");
const CHECK_SCRIPT = path.join(REPO_ROOT, "scripts", "check-docs-okf.mts");
const STORE_REL = "docs/pharmacy/01-organization/store.md";

function writeFixtureFile(root: string, rel: string, content: string): void {
  const absolute = path.join(root, rel);
  mkdirSync(path.dirname(absolute), { recursive: true });
  writeFileSync(absolute, content, "utf8");
}

function conceptDoc(title: string, type: string, extra = ""): string {
  return [
    "---",
    `type: ${type}`,
    `title: ${title}`,
    `description: ${title}の概要を定義する。`,
    "status: stable",
    ...(extra === "" ? [] : extra.split("\n")),
    "---",
    "",
    `# ${title}`,
    "",
    "本文。",
    "",
  ].join("\n");
}

function sourcesBlock(resources: string[]): string {
  const lines = ["sources:"];
  for (const resource of resources) {
    lines.push(`  - resource: ${resource}`);
  }
  return lines.join("\n");
}

function storeDoc(extra = ""): string {
  return conceptDoc("店舗", "DomainModel", sourcesBlock(["organization-contracts.md"]) + (extra === "" ? "" : `\n${extra}`));
}

/** 有効な移行対象文書一式を持つフィクスチャを作成する。 */
function makeFixture(t: { after: (fn: () => void) => void }): string {
  const root = mkdtempSync(path.join(os.tmpdir(), "docs-okf-check-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));

  writeFixtureFile(root, "docs/pharmacy/workflow.md", conceptDoc("全体業務フロー", "Workflow"));
  writeFixtureFile(root, "docs/pharmacy/glossary.md", conceptDoc("共通用語集", "Glossary"));
  writeFixtureFile(root, "docs/pharmacy/01-organization/glossary.md", conceptDoc("組織用語集", "Glossary"));
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/organization-contracts.md",
    conceptDoc("用語・履歴", "DomainContract"),
  );
  writeFixtureFile(root, STORE_REL, storeDoc());
  for (const name of ["corporate", "staff", "vendor-auth", "tenant-access", "facility-compliance"]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/01-organization/${name}.md`,
      conceptDoc(name, "DomainModel"),
    );
  }
  writeFixtureFile(
    root,
    "docs/pharmacy/index.md",
    [
      "---",
      'okf_version: "0.3"',
      "title: 試験用バンドル索引",
      "x-custom: keep-me",
      "---",
      "",
      "# 古い見出し",
      "",
      "古い本文。",
      "",
    ].join("\n"),
  );
  writeFixtureFile(root, "docs/INDEX.md", "# 手書きルーティング\n\n本文。\n");
  writeFixtureFile(root, "docs/pharmacy/02-reference/README.md", "# 02 参照\n");
  writeFixtureFile(root, "backend/app/domain/store/entities.py", "# fixture\n");
  return root;
}

function rewriteStore(root: string, extra: string): void {
  writeFixtureFile(root, STORE_REL, conceptDoc("店舗", "DomainModel", extra));
}

function runCheckCli(args: string[]): { status: number; output: string } {
  try {
    const output = execFileSync(process.execPath, [CHECK_SCRIPT, ...args], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    return { status: 0, output };
  } catch (error) {
    const execError = error as { status?: number; stdout?: string; stderr?: string };
    return {
      status: execError.status ?? -1,
      output: `${execError.stdout ?? ""}${execError.stderr ?? ""}`,
    };
  }
}

test("TC-01（AC-01）有効な移行対象文書は問題なしとなる", (t) => {
  const root = makeFixture(t);

  const problems = checkDocsOkf({ root });

  assert.deepEqual(problems, []);
});

test("TC-01（AC-01）フロントマター欠落・不正 YAML・未知 type・空必須値を拒否する", (t) => {
  const root = makeFixture(t);

  writeFixtureFile(root, STORE_REL, "# 店舗\n\n本文。\n");
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes(STORE_REL) && p.includes("フロントマター")),
    "フロントマター欠落を検出する",
  );

  writeFixtureFile(root, STORE_REL, "---\ntype: [DomainModel\n---\n\n# 店舗\n");
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("YAML を解析できません")),
    "不正 YAML を検出する",
  );

  writeFixtureFile(root, STORE_REL, conceptDoc("店舗", "Bogus"));
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("固定5種")),
    "未知 type を検出する",
  );

  writeFixtureFile(
    root,
    STORE_REL,
    "---\ntype: DomainModel\ntitle: \"\"\ndescription: 店舗の概要を定義する。\nstatus: stable\n---\n\n# 店舗\n",
  );
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("title は必須")),
    "空の title を検出する",
  );

  writeFixtureFile(
    root,
    STORE_REL,
    "---\ntype: DomainModel\ntitle: 店舗\ndescription: 一文目である。二文目である。\nstatus: stable\n---\n\n# 店舗\n",
  );
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("description は1文")),
    "複数文の description を検出する",
  );

  writeFixtureFile(
    root,
    STORE_REL,
    "---\ntype: DomainModel\ntitle: 店舗\ndescription: 店舗の概要を定義する。\nstatus: \"\"\n---\n\n# 店舗\n",
  );
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("status は必須")),
    "空の status を検出する",
  );

  writeFixtureFile(
    root,
    STORE_REL,
    '---\ntype: DomainModel\ntitle: "店舗\\n改行"\ndescription: 店舗の概要を定義する。\nstatus: stable\n---\n\n# 店舗\n',
  );
  assert.ok(
    validateTargetDocs(root).some((p) => p.includes("title は1行")),
    "複数行の title を検出する",
  );
});

test("TC-01（AC-01）移行対象外と予約ファイルは検査から除外する", (t) => {
  const root = makeFixture(t);

  // 予約ファイル（子索引）と移行対象外ファイルに不正な type 付きフロントマターを置いても問題にしない。
  writeFixtureFile(root, "docs/pharmacy/01-organization/index.md", conceptDoc("索引", "Bogus"));
  writeFixtureFile(root, "docs/pharmacy/README.md", conceptDoc("案内", "Bogus"));
  writeFixtureFile(root, "docs/pharmacy/discussion-log.md", conceptDoc("決定記録", "Bogus"));
  writeFixtureFile(root, "docs/pharmacy/02-reference/spec.md", conceptDoc("02 仕様", "DomainModel"));
  writeFixtureFile(root, "docs/pharmacy/organization-notes.md", "# 未移行メモ\n\nフロントマターなし。\n");

  const problems = checkDocsOkf({ root });

  assert.deepEqual(problems, []);
});

test("TC-01（AC-01）type を持つ未登録文書を検出し、ルート索引の okf_version 不一致を拒否する", (t) => {
  const root = makeFixture(t);

  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/extra.md",
    conceptDoc("追加文書", "DomainModel"),
  );
  assert.ok(
    checkDocsOkf({ root }).some((p) => p.includes("extra.md") && p.includes("未登録")),
    "未登録文書を検出する",
  );

  rmSync(path.join(root, "docs/pharmacy/01-organization/extra.md"));
  writeFixtureFile(
    root,
    "docs/pharmacy/index.md",
    '---\nokf_version: "0.2"\n---\n\n# 古い索引\n',
  );
  assert.ok(
    checkDocsOkf({ root }).some((p) => p.includes("docs/pharmacy/index.md") && p.includes("okf_version")),
    "okf_version の不一致を検出する",
  );
});

test("TC-02（AC-05）sources 参照の欠落・ディレクトリ・大小文字違い・範囲外を拒否する", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(root, "docs/pharmacy/01-organization/fixtures/README.md", "# 資料\n");

  const cases: Array<{ resource: string; expected: string }> = [
    { resource: "missing.md", expected: "実在しません" },
    { resource: "missing-catalog.md", expected: "実在しません" },
    { resource: "no-such-dir/spec", expected: "実在しません" },
    { resource: ".", expected: "ファイルではありません" },
    { resource: "Organization-Contracts.md", expected: "大小文字" },
    { resource: "../../INDEX.md", expected: "範囲外" },
    { resource: "/../INDEX.md", expected: "範囲外" },
    { resource: "missing-dir/../store.md", expected: "実在しません" },
    { resource: "store.md/", expected: "ファイルではありません" },
    { resource: "fixtures", expected: "ファイルではありません" },
    { resource: "Fixtures", expected: "大小文字" },
    { resource: "https://", expected: "有効な外部 URL" },
    { resource: ["C:", "/outside/doc.md"].join(""), expected: "ドライブ指定" },
    { resource: "C:relative.md", expected: "ドライブ指定" },
  ];
  for (const { resource, expected } of cases) {
    rewriteStore(root, sourcesBlock([resource]));
    const problems = validateTargetDocs(root);
    assert.ok(
      problems.some((p) => p.includes("sources[0].resource") && p.includes(expected)),
      `${resource} を拒否する（期待: ${expected}）`,
    );
  }
});

test("TC-02（AC-05）正当なローカル参照と外部資料を受け入れる", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(root, "LICENSE", "License\n");
  writeFixtureFile(root, "docs/pharmacy/01-organization/policy#draft.md", "# 資料\n");

  rewriteStore(
    root,
    [
      sourcesBlock([
        "organization-contracts.md",
        "/01-organization/organization-contracts.md",
        "../workflow.md",
        "./policy%23draft.md#本文",
        "https://example.com/spec",
        "外部カタログ全体",
      ]),
      "x-pharmacy-code-refs:",
      "  - backend/app/domain/store/entities.py",
      "  - /backend/app/domain/store/entities.py",
      "  - LICENSE",
    ].join("\n"),
  );

  assert.deepEqual(validateTargetDocs(root), []);
});

test("TC-02（AC-05）x-pharmacy-code-refs はリポジトリルート起点のローカルファイルのみ許可する", (t) => {
  const root = makeFixture(t);

  const cases: Array<{ ref: string; expected: string }> = [
    { ref: "backend/app/domain/store/missing.py", expected: "実在しません" },
    { ref: "../outside.py", expected: "範囲外" },
    { ref: "organization-contracts.md", expected: "実在しません" },
    { ref: "https://example.com/entities.py", expected: "ローカルファイルのみ" },
  ];
  for (const { ref, expected } of cases) {
    rewriteStore(
      root,
      [sourcesBlock(["organization-contracts.md"]), "x-pharmacy-code-refs:", `  - ${ref}`].join("\n"),
    );
    const problems = validateTargetDocs(root);
    assert.ok(
      problems.some((p) => p.includes("x-pharmacy-code-refs[0]") && p.includes(expected)),
      `${ref} を拒否する（期待: ${expected}）`,
    );
  }
});

test("TC-02（AC-05）symlink 経由でバンドル外を指す参照を拒否する", (t) => {
  const root = makeFixture(t);

  writeFixtureFile(root, "outside-secret.md", "秘密。\n");
  try {
    symlinkSync(
      path.join(root, "outside-secret.md"),
      path.join(root, "docs/pharmacy/01-organization/linked-secret.md"),
    );
  } catch {
    t.skip("この環境では symlink を作成できない");
    return;
  }
  rewriteStore(root, sourcesBlock(["linked-secret.md"]));

  const problems = validateTargetDocs(root);

  assert.ok(
    problems.some((p) => p.includes("sources[0].resource") && p.includes("範囲外")),
    "symlink 経由のバンドル外参照を拒否する",
  );
});

test("TC-03（AC-05）verified の単一／配列と時差付き日時を受け入れ、不正な日付を拒否する", (t) => {
  const root = makeFixture(t);

  rewriteStore(
    root,
    [
      sourcesBlock(["organization-contracts.md"]),
      "verified: { by: human:reviewer, at: \"2026-06-30T14:00:00+09:00\" }",
    ].join("\n"),
  );
  assert.deepEqual(validateTargetDocs(root), [], "単一の verified を受け入れる");

  rewriteStore(
    root,
    [
      sourcesBlock(["organization-contracts.md"]),
      "verified:",
      "  - by: human:reviewer",
      "    at: \"2026-06-30T14:00:00Z\"",
      "  - by: team:ci",
      "    at: \"2026-07-01T00:00:00.123+09:00\"",
      "generated: { by: human:author, at: \"2026-06-29T09:00:00+09:00\" }",
      "stale_after: \"2027-06-30T00:00:00Z\"",
    ].join("\n"),
  );
  assert.deepEqual(validateTargetDocs(root), [], "配列の verified と各日時を受け入れる");

  const invalidExtras = [
    "verified: { by: human:reviewer, at: \"2026-06-30\" }",
    "verified: { by: human:reviewer, at: \"2026-06-30T14:00:00\" }",
    "verified: { by: human:reviewer, at: \"2026-02-30T00:00:00Z\" }",
    "generated: { by: human:author, at: \"2026-06-30\" }",
    "stale_after: \"2026-06-30T00:00:00\"",
  ];
  for (const extra of invalidExtras) {
    rewriteStore(root, [sourcesBlock(["organization-contracts.md"]), extra].join("\n"));
    const problems = validateTargetDocs(root);
    assert.ok(
      problems.some((p) => p.includes("RFC 3339")),
      `${extra} を拒否する`,
    );
  }
});

test("RFC 3339 日時判定は存在しない日付・うるう年・時差の範囲を区別する", () => {
  assert.equal(isValidRfc3339DateTime("2024-02-29T00:00:00Z"), true);
  assert.equal(isValidRfc3339DateTime("2023-02-29T00:00:00Z"), false);
  assert.equal(isValidRfc3339DateTime("2026-06-30T24:00:00Z"), false);
  assert.equal(isValidRfc3339DateTime("2026-06-30T00:00:00+24:00"), false);
  assert.equal(isValidRfc3339DateTime("2026-06-30"), false);
  assert.equal(isValidRfc3339DateTime("2026-06-30T00:00:00"), false);
  assert.equal(isValidRfc3339DateTime(20260630), false);
});

test("検査 CLI は問題なしで終了し、不正な文書で非ゼロ終了する", (t) => {
  const root = makeFixture(t);

  const ok = runCheckCli(["--root", root]);
  assert.equal(ok.status, 0, ok.output);

  writeFixtureFile(root, STORE_REL, "# 店舗\n");
  const bad = runCheckCli(["--root", root]);
  assert.equal(bad.status, 1);
  assert.match(bad.output, /フロントマター/);
  assert.equal(readFileSync(path.join(root, STORE_REL), "utf8"), "# 店舗\n", "検査で書き換えない");
});

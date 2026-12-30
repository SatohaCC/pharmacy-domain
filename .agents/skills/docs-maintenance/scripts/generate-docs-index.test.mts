import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  findStaleIndexes,
  generateDocsIndex,
  loadOkfConfig,
  renderDocsIndexes,
} from "./docs-okf.mts";

const REPO_ROOT = path.resolve(import.meta.dirname, "../../../../");
const TARGET_DOCS = loadOkfConfig(REPO_ROOT).targetDocs;
const GENERATE_SCRIPT = path.join(import.meta.dirname, "generate-docs-index.mts");

function writeFixtureFile(root: string, rel: string, content: string): void {
  const absolute = path.join(root, rel);
  mkdirSync(path.dirname(absolute), { recursive: true });
  writeFileSync(absolute, content, "utf8");
}

function conceptDoc(title: string, type: string): string {
  return [
    "---",
    `type: ${type}`,
    `title: ${title}`,
    `description: ${title}の概要を定義する。`,
    "status: stable",
    "---",
    "",
    `# ${title}`,
    "",
    "本文。",
    "",
  ].join("\n");
}

/** バンドル（docs/pharmacy）配下に対象文書一式を持つフィクスチャを作成する。 */
function makeFixture(t: { after: (fn: () => void) => void }): string {
  const root = mkdtempSync(path.join(os.tmpdir(), "docs-okf-generate-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));

  writeFixtureFile(root, "docs/pharmacy/workflow.md", conceptDoc("全体業務フロー", "Workflow"));
  writeFixtureFile(root, "docs/pharmacy/glossary.md", conceptDoc("共通用語集", "Glossary"));
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/glossary.md",
    conceptDoc("組織用語集", "Glossary"),
  );
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/organization-contracts.md",
    conceptDoc("用語・履歴", "DomainContract"),
  );
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/store.md",
    conceptDoc("店舗", "DomainModel"),
  );
  for (const rel of TARGET_DOCS.filter((target) => target.includes("/use-cases/"))) {
    writeFixtureFile(root, rel, conceptDoc(path.basename(rel, ".md"), "UseCase"));
  }
  for (const name of [
    "corporate",
    "staff",
    "vendor-auth",
    "tenant-access",
    "facility-compliance",
  ]) {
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
  writeFixtureFile(root, "docs/INDEX.md", "# 手書きルーティング\n\n生成器が書き換えないこと。\n");
  for (const area of [
    "02-reference",
    "03-patient-coverage",
    "04-prescription-dispensing",
    "05-pharmaceutical-care",
    "06-home-care",
    "07-reimbursement-billing",
    "08-inventory-retail",
  ]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/${area}/glossary.md`,
      conceptDoc(`${area} 用語集`, "Glossary"),
    );
  }
  writeFixtureFile(root, "docs/pharmacy/02-reference/README.md", "# 02 参照\n");
  for (const name of ["external-parties", "medicine-catalog"]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/02-reference/${name}.md`,
      conceptDoc(name, "DomainModel"),
    );
  }
  writeFixtureFile(root, "docs/pharmacy/99-unregistered/README.md", "# 未登録領域\n");
  for (const name of ["coverage", "patient"]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/03-patient-coverage/${name}.md`,
      conceptDoc(name, "DomainModel"),
    );
  }
  writeFixtureFile(
    root,
    ".agents/project/config/okf.config.json",
    readFileSync(path.join(REPO_ROOT, ".agents/project/config/okf.config.json"), "utf8"),
  );
  for (const name of [
    "care-event",
    "follow-up",
    "medication-counseling",
    "medication-history",
    "quality",
  ]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/05-pharmaceutical-care/${name}.md`,
      conceptDoc(name, "DomainModel"),
    );
  }
  return root;
}

function runGenerateCli(args: string[]): { status: number; output: string } {
  try {
    const output = execFileSync(process.execPath, [GENERATE_SCRIPT, ...args], {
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

test("TC-04（AC-04）2回生成した出力が一致し、子索引へのリンクと対象範囲を満たす", (t) => {
  const root = makeFixture(t);

  const firstRender = renderDocsIndexes(root);
  const secondRender = renderDocsIndexes(root);
  assert.deepEqual(
    [...secondRender.entries()],
    [...firstRender.entries()],
    "レンダリングが決定論的である",
  );

  const written = generateDocsIndex({ root });
  assert.deepEqual(written, [
    "docs/pharmacy/01-organization/index.md",
    "docs/pharmacy/01-organization/use-cases/01-corporation/index.md",
    "docs/pharmacy/01-organization/use-cases/02-store/index.md",
    "docs/pharmacy/01-organization/use-cases/03-staff/index.md",
    "docs/pharmacy/01-organization/use-cases/index.md",
    "docs/pharmacy/02-reference/index.md",
    "docs/pharmacy/03-patient-coverage/index.md",
    "docs/pharmacy/04-prescription-dispensing/index.md",
    "docs/pharmacy/05-pharmaceutical-care/index.md",
    "docs/pharmacy/05-pharmaceutical-care/use-cases/index.md",
    "docs/pharmacy/06-home-care/index.md",
    "docs/pharmacy/07-reimbursement-billing/index.md",
    "docs/pharmacy/08-inventory-retail/index.md",
    "docs/pharmacy/index.md",
  ]);
  assert.equal(
    readdirSync(path.join(root, "docs/pharmacy/99-unregistered")).includes("index.md"),
    false,
    "対象外ディレクトリの索引を生成しない",
  );
  assert.equal(
    readdirSync(path.join(root, "docs")).includes("index.md"),
    false,
    "バンドル外の索引を生成しない",
  );

  const firstBytes = new Map(
    written.map((rel) => [rel, readFileSync(path.join(root, rel), "utf8")]),
  );
  generateDocsIndex({ root });
  for (const [rel, content] of firstBytes) {
    assert.equal(
      readFileSync(path.join(root, rel), "utf8"),
      content,
      `${rel} の2回目生成が一致する`,
    );
  }

  const bundleIndex = firstBytes.get("docs/pharmacy/index.md") ?? "";
  assert.match(bundleIndex, /\(workflow\.md\)/);
  assert.match(bundleIndex, /\(01-organization\/index\.md\)/, "子索引へ到達できる");
  for (const [area, title] of [
    ["02-reference", "マスタ・外部参照"],
    ["03-patient-coverage", "患者・受給資格"],
    ["04-prescription-dispensing", "処方・調剤"],
    ["05-pharmaceutical-care", "服薬指導・薬歴・継続ケア"],
    ["06-home-care", "在宅医療・訪問契約"],
    ["07-reimbursement-billing", "算定・会計・請求"],
    ["08-inventory-retail", "在庫・物販"],
  ] as const) {
    assert.ok(
      bundleIndex.includes(`[${title}](${area}/index.md)`),
      `${area} の子索引リンクと日本語見出しがルート索引にある`,
    );
    const areaIndex = firstBytes.get(`docs/pharmacy/${area}/index.md`) ?? "";
    assert.match(areaIndex, /\(glossary\.md\)/, `${area}/index.md から glossary.md へ到達できる`);
  }
  const referenceIndex = firstBytes.get("docs/pharmacy/02-reference/index.md") ?? "";
  assert.equal(referenceIndex.includes("README.md"), false, "README.md は索引に含めない");
  const organizationIndex = firstBytes.get("docs/pharmacy/01-organization/index.md") ?? "";
  for (const name of [
    "corporate",
    "facility-compliance",
    "organization-contracts",
    "staff",
    "store",
    "tenant-access",
    "vendor-auth",
  ]) {
    assert.match(
      organizationIndex,
      new RegExp(`\\(${name}\\.md\\)`),
      `${name}.md へのリンクがある`,
    );
  }
  assert.match(
    organizationIndex,
    /\(use-cases\/index\.md\)/,
    "組織・基盤のユースケースの子索引へ到達できる",
  );
  const useCaseIndex = firstBytes.get("docs/pharmacy/01-organization/use-cases/index.md") ?? "";
  assert.deepEqual(
    [...useCaseIndex.matchAll(/\(([^/]+)\/index\.md\)/g)].map((match) => match[1]),
    ["01-corporation", "02-store", "03-staff"],
    "法人・店舗・スタッフの順で子索引を表示する",
  );
});

test("TC-14（AC-04）親索引から組織・基盤のユースケース索引へ到達できる", (t) => {
  const root = makeFixture(t);

  generateDocsIndex({ root });

  const bundleIndex = readFileSync(path.join(root, "docs/pharmacy/index.md"), "utf8");
  assert.match(
    bundleIndex,
    /\(01-organization\/index\.md\)/,
    "ルート索引から組織の索引へ到達できる",
  );
  const organizationIndex = readFileSync(
    path.join(root, "docs/pharmacy/01-organization/index.md"),
    "utf8",
  );
  assert.match(
    organizationIndex,
    /\(use-cases\/index\.md\)/,
    "組織の索引から組織・基盤のユースケース索引へ到達できる",
  );
  const useCaseIndex = readFileSync(
    path.join(root, "docs/pharmacy/01-organization/use-cases/index.md"),
    "utf8",
  );
  assert.match(
    useCaseIndex,
    /組織・基盤のユースケース/,
    "組織・基盤のユースケース索引の見出しがある",
  );
  const examples = {
    "01-corporation": "register-corporation.md",
    "02-store": "register-store.md",
    "03-staff": "register-staff.md",
  };
  for (const [section, document] of Object.entries(examples)) {
    assert.ok(useCaseIndex.includes(`(${section}/index.md)`));
    const sectionIndex = readFileSync(
      path.join(root, "docs/pharmacy/01-organization/use-cases", section, "index.md"),
      "utf8",
    );
    assert.ok(sectionIndex.includes(`(${document})`), `${document} へ到達できる`);
  }
});

test("TC-04（AC-04）ルート索引のフロントマターを保持し、手書きの docs/INDEX.md を書き換えない", (t) => {
  const root = makeFixture(t);

  generateDocsIndex({ root });

  const bundleIndex = readFileSync(path.join(root, "docs/pharmacy/index.md"), "utf8");
  assert.match(
    bundleIndex,
    /^---\nokf_version: "0\.3"\ntitle: 試験用バンドル索引\nx-custom: keep-me\n---\n/,
    "既存フロントマターを保持する",
  );
  assert.equal(
    readFileSync(path.join(root, "docs/INDEX.md"), "utf8"),
    "# 手書きルーティング\n\n生成器が書き換えないこと。\n",
    "手書きの上位ルーティング表を書き換えない",
  );
});

test("TC-04（AC-04）title の Markdown 記号をエスケープして索引構造を壊さない", (t) => {
  const root = makeFixture(t);

  writeFileSync(
    path.join(root, "docs/pharmacy/01-organization/store.md"),
    conceptDoc("店舗 [β] \\ テスト", "DomainModel"),
    "utf8",
  );
  generateDocsIndex({ root });

  const organizationIndex = readFileSync(
    path.join(root, "docs/pharmacy/01-organization/index.md"),
    "utf8",
  );
  assert.ok(
    organizationIndex.includes("[店舗 \\[β\\] \\\\ テスト](store.md)"),
    "リンクテキストの括弧とバックスラッシュをエスケープする",
  );
});

test("TC-04（AC-04）古い索引を --check が非ゼロ終了で検出し、内容を書き換えない", (t) => {
  const root = makeFixture(t);
  generateDocsIndex({ root });

  const organizationIndexPath = path.join(root, "docs/pharmacy/01-organization/index.md");
  const fresh = runGenerateCli(["--check", "--root", root]);
  assert.equal(fresh.status, 0, fresh.output);

  const tampered = `${readFileSync(organizationIndexPath, "utf8")}改ざん。\n`;
  writeFileSync(organizationIndexPath, tampered, "utf8");
  assert.ok(
    findStaleIndexes(root).some((p) => p.includes("01-organization/index.md")),
    "古い索引を検出する",
  );

  const stale = runGenerateCli(["--check", "--root", root]);
  assert.equal(stale.status, 1);
  assert.equal(readFileSync(organizationIndexPath, "utf8"), tampered, "--check は書き換えない");

  const regenerated = runGenerateCli(["--root", root]);
  assert.equal(regenerated.status, 0, regenerated.output);
  const after = runGenerateCli(["--check", "--root", root]);
  assert.equal(after.status, 0, after.output);
});

test("ルート索引の既存メタデータを保ち、壊れた YAML は上書きしない", (t) => {
  const root = makeFixture(t);
  const index = path.join(root, "docs/pharmacy/index.md");
  const original = "---\nlicense: MIT\n---\n\n# 既存索引\n";
  writeFileSync(index, original, "utf8");
  const first = runGenerateCli(["--root", root]);
  assert.equal(first.status, 0, first.output);
  assert.match(readFileSync(index, "utf8"), /okf_version: "0\.3"\nlicense: MIT/);

  const malformed = "---\nlicense: [\n---\n\n# 既存索引\n";
  writeFileSync(index, malformed, "utf8");
  const second = runGenerateCli(["--root", root]);
  assert.equal(second.status, 1, second.output);
  assert.equal(readFileSync(index, "utf8"), malformed);
});

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  checkDocsOkf,
  findUnregisteredConcepts,
  isValidRfc3339DateTime,
  loadOkfConfig,
  validateBodyLinks,
  validateSourceDirections,
  validateTargetDocs,
  validateUseCaseDocs,
  validateUseCaseDocument,
} from "./docs-okf.mts";

const REPO_ROOT = path.resolve(import.meta.dirname, "../../../../");
const REPO_OKF_CONFIG = loadOkfConfig(REPO_ROOT);
const TARGET_DOCS = REPO_OKF_CONFIG.targetDocs;
const CHECK_SCRIPT = path.join(import.meta.dirname, "check-docs-okf.mts");
const STORE_REL = "docs/pharmacy/01-organization/store.md";
const USECASE_REL = "docs/pharmacy/01-organization/use-cases/02-store/register-store.md";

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
  return conceptDoc(
    "店舗",
    "DomainModel",
    sourcesBlock(["organization-contracts.md"]) + (extra === "" ? "" : `\n${extra}`),
  );
}

interface UseCaseDocOptions {
  status?: string;
  includeTermsSection?: boolean;
  sections?: readonly string[];
  acceptanceLines?: readonly string[];
  sources?: readonly string[];
}

/** 必須セクションと箇条書きの期待結果を持つ有効な UseCase 文書を組み立てる。 */
function useCaseDoc(options: UseCaseDocOptions = {}): string {
  const status = options.status ?? "stable";
  const sections = options.sections ?? [
    "事前条件・認可境界",
    "基本フロー",
    "例外・拒否フロー",
    "受入条件",
  ];
  const acceptanceLines = options.acceptanceLines ?? [
    "- 条件1のとき、結果1である。",
    "- 条件2のとき、結果2である。",
  ];
  const sectionBodies: Record<string, string[]> = {
    "事前条件・認可境界": ["## 事前条件・認可境界", "", "- ベンダー管理者でログインする。", ""],
    基本フロー: ["## 基本フロー", "", "1. 店舗を登録する。", ""],
    "例外・拒否フロー": ["## 例外・拒否フロー", "", "- 許可されない遷移は拒否される。", ""],
  };
  const lines: string[] = [
    "---",
    "type: UseCase",
    "title: 店舗ライフサイクル",
    "description: 店舗登録の操作手順と受入条件を示す。",
    `status: ${status}`,
    ...sourcesBlock([...(options.sources ?? ["/01-organization/store.md"])]).split("\n"),
  ];
  lines.push("---", "", "# 新しい店舗を登録する", "");
  if (options.includeTermsSection) lines.push("## 用語", "", "- `店舗`", "");
  for (const section of sections) {
    if (section === "受入条件") {
      lines.push("## 受入条件", "", ...acceptanceLines, "");
    } else {
      lines.push(...(sectionBodies[section] ?? []));
    }
  }
  return `${lines.join("\n")}\n`;
}

/** 有効な移行対象文書一式を持つフィクスチャを作成する。 */
function makeFixture(t: { after: (fn: () => void) => void }): string {
  const root = mkdtempSync(path.join(os.tmpdir(), "docs-okf-check-"));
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
  writeFixtureFile(root, STORE_REL, storeDoc());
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
  for (const rel of TARGET_DOCS.filter((target) => target.includes("/use-cases/"))) {
    writeFixtureFile(root, rel, useCaseDoc());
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
      conceptDoc(`${area} 用語集`, "Glossary", sourcesBlock(["/glossary.md"])),
    );
  }
  writeFixtureFile(root, "docs/pharmacy/02-reference/README.md", "# 02 参照\n");
  writeFixtureFile(
    root,
    "docs/pharmacy/02-reference/external-parties.md",
    conceptDoc("外部関係者", "DomainModel", sourcesBlock(["glossary.md"])),
  );
  writeFixtureFile(
    root,
    "docs/pharmacy/02-reference/medicine-catalog.md",
    conceptDoc("医薬品情報マスタ", "DomainModel", sourcesBlock(["glossary.md"])),
  );
  writeFixtureFile(
    root,
    ".agents/project/config/okf.config.json",
    readFileSync(path.join(REPO_ROOT, ".agents/project/config/okf.config.json"), "utf8"),
  );
  for (const name of ["coverage", "patient"]) {
    writeFixtureFile(
      root,
      `docs/pharmacy/03-patient-coverage/${name}.md`,
      conceptDoc(name, "DomainModel", sourcesBlock(["glossary.md"])),
    );
  }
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
      conceptDoc(name, "DomainModel", sourcesBlock(["glossary.md"])),
    );
  }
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
    '---\ntype: DomainModel\ntitle: ""\ndescription: 店舗の概要を定義する。\nstatus: stable\n---\n\n# 店舗\n',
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
    '---\ntype: DomainModel\ntitle: 店舗\ndescription: 店舗の概要を定義する。\nstatus: ""\n---\n\n# 店舗\n',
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
  // 未移行の 04-prescription-dispensing を例にする。
  writeFixtureFile(root, "docs/pharmacy/01-organization/index.md", conceptDoc("索引", "Bogus"));
  writeFixtureFile(root, "docs/pharmacy/README.md", conceptDoc("案内", "Bogus"));
  writeFixtureFile(root, "docs/pharmacy/discussion-log.md", conceptDoc("決定記録", "Bogus"));
  writeFixtureFile(
    root,
    "docs/pharmacy/04-prescription-dispensing/spec.md",
    conceptDoc("04 仕様", "DomainModel"),
  );
  writeFixtureFile(
    root,
    "docs/pharmacy/organization-notes.md",
    "# 未移行メモ\n\nフロントマターなし。\n",
  );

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
  // 02-reference は移行済みのため、type 付き未登録文書は検出対象になる。
  writeFixtureFile(
    root,
    "docs/pharmacy/02-reference/spec.md",
    conceptDoc("02 追加仕様", "DomainModel"),
  );
  assert.ok(
    checkDocsOkf({ root }).some((p) => p.includes("spec.md") && p.includes("未登録")),
    "移行済み 02-reference の未登録文書を検出する",
  );
  rmSync(path.join(root, "docs/pharmacy/02-reference/spec.md"));

  const patientCoverageSpec = "docs/pharmacy/03-patient-coverage/spec.md";
  writeFixtureFile(root, patientCoverageSpec, conceptDoc("03 追加仕様", "DomainModel"));
  assert.ok(
    checkDocsOkf({ root }).some((p) => p.includes(patientCoverageSpec) && p.includes("未登録")),
    "移行済み 03-patient-coverage の未登録文書を検出する",
  );
  rmSync(path.join(root, patientCoverageSpec));

  writeFixtureFile(root, "docs/pharmacy/index.md", '---\nokf_version: "0.2"\n---\n\n# 古い索引\n');
  assert.ok(
    checkDocsOkf({ root }).some(
      (p) => p.includes("docs/pharmacy/index.md") && p.includes("okf_version"),
    ),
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
    ].join("\n"),
  );

  assert.deepEqual(validateTargetDocs(root), []);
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
      'verified: { by: human:reviewer, at: "2026-06-30T14:00:00+09:00" }',
    ].join("\n"),
  );
  assert.deepEqual(validateTargetDocs(root), [], "単一の verified を受け入れる");

  rewriteStore(
    root,
    [
      sourcesBlock(["organization-contracts.md"]),
      "verified:",
      "  - by: human:reviewer",
      '    at: "2026-06-30T14:00:00Z"',
      "  - by: team:ci",
      '    at: "2026-07-01T00:00:00.123+09:00"',
      'generated: { by: human:author, at: "2026-06-29T09:00:00+09:00" }',
      'stale_after: "2027-06-30T00:00:00Z"',
    ].join("\n"),
  );
  assert.deepEqual(validateTargetDocs(root), [], "配列の verified と各日時を受け入れる");

  const invalidExtras = [
    'verified: { by: human:reviewer, at: "2026-06-30" }',
    'verified: { by: human:reviewer, at: "2026-06-30T14:00:00" }',
    'verified: { by: human:reviewer, at: "2026-02-30T00:00:00Z" }',
    'generated: { by: human:author, at: "2026-06-30" }',
    'stale_after: "2026-06-30T00:00:00"',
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

test("用語セクションがなくても安定版ユースケースを受け入れる", (t) => {
  const root = makeFixture(t);
  const rel = "docs/pharmacy/01-organization/use-cases/01-corporation/register-corporation.md";

  writeFixtureFile(root, rel, useCaseDoc());
  assert.deepEqual(validateUseCaseDocument(root, rel), [], "用語セクションなしを受け入れる");

  writeFixtureFile(root, rel, useCaseDoc({ includeTermsSection: true }));
  assert.deepEqual(validateUseCaseDocument(root, rel), [], "用語セクションがあっても検査しない");

  writeFixtureFile(root, rel, useCaseDoc({ status: "draft" }));
  assert.deepEqual(validateUseCaseDocument(root, rel), [], "draft を受け入れる");
});

test("期待結果は自然文・箇条書き・表で記載でき、欠ければ失敗する", (t) => {
  const root = makeFixture(t);

  writeFixtureFile(root, USECASE_REL, useCaseDoc());
  assert.deepEqual(validateUseCaseDocs(root), [], "箇条書きの期待結果を受け入れる");

  writeFixtureFile(root, USECASE_REL, useCaseDoc({ status: "draft" }));
  assert.deepEqual(validateUseCaseDocs(root), [], "draft の期待結果を受け入れる");

  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ acceptanceLines: ["店舗を登録すると、店舗IDが返る。"] }),
  );
  assert.deepEqual(validateUseCaseDocs(root), [], "自然文の期待結果を受け入れる");

  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({
      acceptanceLines: ["| 条件 | 結果 |", "| --- | --- |", "| 店舗を登録する | 店舗IDが返る |"],
    }),
  );
  assert.deepEqual(validateUseCaseDocs(root), [], "表の期待結果を受け入れる");

  writeFixtureFile(root, USECASE_REL, useCaseDoc({ acceptanceLines: [] }));
  assert.ok(
    validateUseCaseDocs(root).some((p) => p.includes("期待結果")),
    "期待結果の欠落を検出する",
  );

  // 表の見出しと区切り行だけでは期待結果として扱わない
  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ acceptanceLines: ["| 条件 | 結果 |", "| --- | --- |"] }),
  );
  assert.ok(
    validateUseCaseDocs(root).some((p) => p.includes("期待結果")),
    "見出しのみの表を検出する",
  );

  // 水平線だけでは期待結果として扱わない
  writeFixtureFile(root, USECASE_REL, useCaseDoc({ acceptanceLines: ["---"] }));
  assert.ok(
    validateUseCaseDocs(root).some((p) => p.includes("期待結果")),
    "水平線のみを検出する",
  );

  // 空の箇条書きだけでは期待結果として扱わない
  writeFixtureFile(root, USECASE_REL, useCaseDoc({ acceptanceLines: ["-", "- [ ]"] }));
  assert.ok(
    validateUseCaseDocs(root).some((p) => p.includes("期待結果")),
    "空の箇条書きを検出する",
  );
});

test("UseCase の必須セクションと期待結果の記載を検査する", (t) => {
  const root = makeFixture(t);

  assert.deepEqual(validateUseCaseDocs(root), [], "有効な UseCase を受け入れる");

  writeFixtureFile(root, USECASE_REL, "# 新しい店舗を登録する\n\n本文。\n");
  assert.ok(
    checkDocsOkf({ root }).some((p) => p.includes(USECASE_REL) && p.includes("フロントマター")),
    "メタデータ消失を検出する",
  );

  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ sections: ["事前条件・認可境界", "基本フロー", "受入条件"] }),
  );
  assert.ok(
    validateUseCaseDocs(root).some(
      (p) => p.includes(USECASE_REL) && p.includes("必須セクション「例外・拒否フロー」"),
    ),
    "必須セクションの欠落を検出する",
  );

  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ acceptanceLines: ["```md", "- 条件1のとき、結果1である。", "```"] }),
  );
  assert.ok(
    validateUseCaseDocs(root).some((p) => p.includes("期待結果")),
    "コードフェンス内の期待結果を通さない",
  );
});

test("use-cases 配下の再帰スキャンで未登録文書を必須登録として検出する", (t) => {
  const root = makeFixture(t);

  writeFixtureFile(root, "docs/pharmacy/01-organization/use-cases/nested/extra.md", "# 追加メモ\n");
  assert.ok(
    validateUseCaseDocs(root).some(
      (p) => p.includes("use-cases/nested/extra.md") && p.includes("必須登録"),
    ),
    "フロントマターのない未登録文書を検出する",
  );

  writeFixtureFile(root, "docs/pharmacy/01-organization/use-cases/nested/extra.md", useCaseDoc());
  assert.ok(
    validateUseCaseDocs(root).some(
      (p) => p.includes("use-cases/nested/extra.md") && p.includes("必須登録"),
    ),
    "type を持つ未登録文書を検出する",
  );
});

test("波線フェンス内の期待結果は受理しない", (t) => {
  const root = makeFixture(t);
  const exampleOnly = useCaseDoc({
    acceptanceLines: ["~~~md", "- 条件1のとき、結果1である。", "~~~"],
  });
  writeFixtureFile(root, USECASE_REL, exampleOnly);
  assert.ok(validateUseCaseDocs(root).some((problem) => problem.includes("期待結果")));
});

test("インデントしたコードブロック内の期待結果は受理しない", (t) => {
  const root = makeFixture(t);
  const example = useCaseDoc({ acceptanceLines: ["    - 条件1のとき、結果1である。"] });
  writeFixtureFile(root, USECASE_REL, example);
  assert.ok(validateUseCaseDocs(root).some((problem) => problem.includes("期待結果")));
});

test("sources の許可する依存方向は通る（TC-01）", (t) => {
  const root = makeFixture(t);

  // 領域用語集 → 共通用語集、モデル → 契約・別モデル、UseCase → モデル・契約は許可する。
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/glossary.md",
    conceptDoc("組織用語集", "Glossary", sourcesBlock(["/glossary.md"])),
  );
  writeFixtureFile(
    root,
    "docs/pharmacy/01-organization/organization-contracts.md",
    conceptDoc("用語・履歴", "DomainContract", sourcesBlock(["/glossary.md"])),
  );
  writeFixtureFile(
    root,
    STORE_REL,
    conceptDoc(
      "店舗",
      "DomainModel",
      sourcesBlock([
        "organization-contracts.md",
        "/01-organization/vendor-auth.md",
        "https://example.com/law",
      ]),
    ),
  );
  // 本文からの用語集リンクは方向検査の対象外であり、相対パス表記のモデル参照も解決する。
  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ sources: ["../../store.md", "../../organization-contracts.md"] }),
  );
  assert.deepEqual(validateSourceDirections(root), [], "許可する方向の参照を受け入れる");
});

test("sources の許可しない依存方向を検出する（TC-02）", (t) => {
  const root = makeFixture(t);
  const orgGlossary = "docs/pharmacy/01-organization/glossary.md";
  const contracts = "docs/pharmacy/01-organization/organization-contracts.md";

  // 共通用語集 → 領域用語集は内部参照を持てない。
  writeFixtureFile(
    root,
    "docs/pharmacy/glossary.md",
    conceptDoc("共通用語集", "Glossary", sourcesBlock(["/01-organization/glossary.md"])),
  );
  assert.ok(
    validateSourceDirections(root).some(
      (p) => p.includes("docs/pharmacy/glossary.md") && p.includes("01-organization/glossary.md"),
    ),
    "共通用語集から領域用語集への参照を検出する",
  );
  writeFixtureFile(root, "docs/pharmacy/glossary.md", conceptDoc("共通用語集", "Glossary"));

  // 領域用語集 → DomainContract は逆向き。
  writeFixtureFile(
    root,
    orgGlossary,
    conceptDoc(
      "組織用語集",
      "Glossary",
      sourcesBlock(["/01-organization/organization-contracts.md"]),
    ),
  );
  assert.ok(
    validateSourceDirections(root).some(
      (p) => p.includes(orgGlossary) && p.includes("organization-contracts.md"),
    ),
    "領域用語集から契約への参照を検出する",
  );
  writeFixtureFile(root, orgGlossary, conceptDoc("組織用語集", "Glossary"));

  // DomainContract → DomainModel は逆向き。
  writeFixtureFile(
    root,
    contracts,
    conceptDoc("用語・履歴", "DomainContract", sourcesBlock(["/01-organization/store.md"])),
  );
  assert.ok(
    validateSourceDirections(root).some((p) => p.includes(contracts) && p.includes(STORE_REL)),
    "契約からモデルへの参照を検出する",
  );
  writeFixtureFile(root, contracts, conceptDoc("用語・履歴", "DomainContract"));

  // DomainModel → UseCase は逆向き。
  writeFixtureFile(
    root,
    STORE_REL,
    conceptDoc(
      "店舗",
      "DomainModel",
      sourcesBlock(["/01-organization/use-cases/02-store/register-store.md"]),
    ),
  );
  assert.ok(
    validateSourceDirections(root).some((p) => p.includes(STORE_REL) && p.includes(USECASE_REL)),
    "モデルからユースケースへの参照を検出する",
  );
  writeFixtureFile(root, STORE_REL, storeDoc());

  // UseCase → Glossary は許可しない。
  writeFixtureFile(root, USECASE_REL, useCaseDoc({ sources: ["/glossary.md"] }));
  assert.ok(
    validateSourceDirections(root).some(
      (p) => p.includes(USECASE_REL) && p.includes("許可されていません"),
    ),
    "ユースケースから用語集への参照を検出する",
  );
});

test("sources の循環と自己参照を検出する（TC-02）", (t) => {
  const root = makeFixture(t);
  const tenantAccess = "docs/pharmacy/01-organization/tenant-access.md";
  const vendorAuth = "docs/pharmacy/01-organization/vendor-auth.md";

  // 同層の相互参照は、相対パスと絶対パスの表記が混ざっても循環として検出する。
  writeFixtureFile(
    root,
    tenantAccess,
    conceptDoc("テナント・アクセス", "DomainModel", sourcesBlock(["vendor-auth.md"])),
  );
  writeFixtureFile(
    root,
    vendorAuth,
    conceptDoc("ベンダー認証", "DomainModel", sourcesBlock(["/01-organization/tenant-access.md"])),
  );
  const cycleProblems = validateSourceDirections(root).filter((p) => p.includes("循環しています"));
  assert.ok(
    cycleProblems.some((p) => p.includes(tenantAccess) && p.includes(vendorAuth)),
    "モデル間の循環を検出する",
  );

  // 自己参照は相対表記でも検出する。
  writeFixtureFile(
    root,
    STORE_REL,
    conceptDoc("店舗", "DomainModel", sourcesBlock(["./store.md"])),
  );
  assert.ok(
    validateSourceDirections(root).some((p) => p.includes(STORE_REL) && p.includes("自己参照")),
    "自己参照を検出する",
  );
});

test("安定版 UseCase のモデル参照を必須とし、draft の不正参照は失敗させる（TC-03）", (t) => {
  const root = makeFixture(t);

  // DomainModel への参照がない安定版は失敗する。
  writeFixtureFile(root, USECASE_REL, useCaseDoc({ sources: ["../../organization-contracts.md"] }));
  assert.ok(
    validateSourceDirections(root).some(
      (p) => p.includes(USECASE_REL) && p.includes("DomainModel"),
    ),
    "モデル参照のない安定版ユースケースを検出する",
  );

  // モデル参照がない draft は許容する。
  writeFixtureFile(
    root,
    USECASE_REL,
    useCaseDoc({ status: "draft", sources: ["../../organization-contracts.md"] }),
  );
  assert.deepEqual(validateSourceDirections(root), [], "モデル参照のない draft は許容する");

  // 不正な内部参照を記載した draft は失敗する。
  writeFixtureFile(root, USECASE_REL, useCaseDoc({ status: "draft", sources: ["/glossary.md"] }));
  assert.ok(
    validateSourceDirections(root).some(
      (p) => p.includes(USECASE_REL) && p.includes("許可されていません"),
    ),
    "不正な参照を持つ draft を検出する",
  );
});

test("01-organization から他領域（02〜08）への sources 参照を禁止する", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(root, "docs/pharmacy/04-prescription-dispensing/dispensing.md", "# 調剤\n");
  writeFixtureFile(
    root,
    STORE_REL,
    conceptDoc(
      "店舗",
      "DomainModel",
      sourcesBlock(["../04-prescription-dispensing/dispensing.md"]),
    ),
  );
  assert.ok(
    validateSourceDirections(root).some(
      (p) =>
        p.includes(STORE_REL) &&
        p.includes("領域 04-prescription-dispensing") &&
        p.includes("許可されていません"),
    ),
    "01-organization から 04-prescription-dispensing への sources 参照を検出する",
  );
});

test("02-reference から他領域への sources 参照を禁止する", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(
    root,
    "docs/pharmacy/02-reference/medicine-catalog.md",
    conceptDoc(
      "医薬品情報マスタ",
      "DomainModel",
      sourcesBlock(["../03-patient-coverage/patient.md"]),
    ),
  );
  assert.ok(
    validateSourceDirections(root).some(
      (p) =>
        p.includes("docs/pharmacy/02-reference/medicine-catalog.md") &&
        p.includes("領域 03-patient-coverage") &&
        p.includes("許可されていません"),
    ),
    "02-reference から 03-patient-coverage への sources 参照を検出する",
  );
});

test("03-patient-coverage は 02-reference を sources 参照でき、04 以降は参照できない", (t) => {
  const root = makeFixture(t);
  const patient = "docs/pharmacy/03-patient-coverage/patient.md";
  const upstream = "../02-reference/medicine-catalog.md";
  writeFixtureFile(root, patient, conceptDoc("患者", "DomainModel", sourcesBlock([upstream])));

  assert.deepEqual(validateSourceDirections(root), []);

  for (const area of [
    "04-prescription-dispensing",
    "05-pharmaceutical-care",
    "06-home-care",
    "07-reimbursement-billing",
    "08-inventory-retail",
  ]) {
    const downstream = `../${area}/glossary.md`;
    writeFixtureFile(
      root,
      patient,
      conceptDoc("患者", "DomainModel", sourcesBlock([upstream, downstream])),
    );

    const problems = validateSourceDirections(root);

    assert.equal(problems.length, 1);
    assert.ok(
      problems.some(
        (problem) =>
          problem.includes(patient) &&
          problem.includes(`docs/pharmacy/${area}/glossary.md`) &&
          problem.includes("許可されていません"),
      ),
      `03-patient-coverage から ${area} への sources 参照を拒否する`,
    );
  }
});

test("05-pharmaceutical-care は 01・03・04 を sources 参照でき、02・06〜08 は参照できない", (t) => {
  const root = makeFixture(t);
  const history = "docs/pharmacy/05-pharmaceutical-care/medication-history.md";
  const upstream = [
    "../01-organization/glossary.md",
    "../03-patient-coverage/patient.md",
    "../04-prescription-dispensing/glossary.md",
  ];
  writeFixtureFile(root, history, conceptDoc("薬歴記載", "DomainModel", sourcesBlock(upstream)));
  assert.deepEqual(validateSourceDirections(root), []);

  for (const area of [
    "02-reference",
    "06-home-care",
    "07-reimbursement-billing",
    "08-inventory-retail",
  ]) {
    writeFixtureFile(
      root,
      history,
      conceptDoc("薬歴記載", "DomainModel", sourcesBlock([...upstream, `../${area}/glossary.md`])),
    );
    const problems = validateSourceDirections(root);
    assert.equal(problems.length, 1);
    assert.ok(problems[0]?.includes(`docs/pharmacy/${area}/glossary.md`));
    assert.ok(problems[0]?.includes("許可されていません"));
  }
});

test("02〜08 の領域用語集が共通用語集以外の内部文書を sources 参照した場合は拒否する", (t) => {
  const root = makeFixture(t);

  assert.deepEqual(validateSourceDirections(root), [], "共通用語集のみの参照は許容する");

  // 02〜08 の全領域用語集で、他領域用語集への参照を拒否する。
  for (const area of [
    "02-reference",
    "03-patient-coverage",
    "04-prescription-dispensing",
    "05-pharmaceutical-care",
    "06-home-care",
    "07-reimbursement-billing",
    "08-inventory-retail",
  ]) {
    const areaGlossary = `docs/pharmacy/${area}/glossary.md`;
    const forbidden =
      area === "02-reference" || area === "05-pharmaceutical-care"
        ? "/03-patient-coverage/glossary.md"
        : "/02-reference/glossary.md";
    const expectedTarget = `docs/pharmacy${forbidden}`;
    // 02-reference は allowedContextDependencies に空リストで登録されているため、
    // 他領域への参照は領域間の方向検査で先に拒否される。
    const expectedDetail =
      area === "02-reference"
        ? `領域 ${forbidden.split("/")[1]}`
        : "Glossary から許可されていません";
    writeFixtureFile(
      root,
      areaGlossary,
      conceptDoc(`${area} 用語集`, "Glossary", sourcesBlock([forbidden])),
    );
    assert.ok(
      validateSourceDirections(root).some(
        (p) => p.includes(areaGlossary) && p.includes(expectedTarget) && p.includes(expectedDetail),
      ),
      `${areaGlossary} から ${forbidden} への参照を拒否する`,
    );
    // 後続のループへ影響させないよう正常状態へ戻す。
    writeFixtureFile(
      root,
      areaGlossary,
      conceptDoc(`${area} 用語集`, "Glossary", sourcesBlock(["/glossary.md"])),
    );
  }

  // 未登録の同一領域仕様文書への参照も拒否する。
  const refGlossary = "docs/pharmacy/02-reference/glossary.md";
  writeFixtureFile(root, "docs/pharmacy/02-reference/medicine-catalog.md", "# 医薬品\n");
  writeFixtureFile(
    root,
    refGlossary,
    conceptDoc("02-reference 用語集", "Glossary", sourcesBlock(["medicine-catalog.md"])),
  );
  assert.ok(
    validateSourceDirections(root).some(
      (p) =>
        p.includes(refGlossary) &&
        p.includes("medicine-catalog.md") &&
        p.includes("許可されていません"),
    ),
    "未登録の同一領域仕様への参照を拒否する",
  );
});

test("UseCase 本文の DomainModel/DomainContract リンクが sources から漏れている場合とリンク切れを検出する", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(
    root,
    USECASE_REL,
    [
      "---",
      "type: UseCase",
      "title: 店舗を登録する",
      "description: 店舗を新規登録する。",
      "status: stable",
      "sources:",
      "  - resource: ../../store.md",
      "---",
      "",
      "# 店舗を登録する",
      "",
      "## 事前条件・認可境界",
      "- [用語・履歴](../../organization-contracts.md) に従う。",
      "- [不在ファイル](../../not-found.md) を参照する。",
      "",
      "## 基本フロー",
      "- 登録する。",
      "",
      "## 例外・拒否フロー",
      "- 拒否する。",
      "",
      "## 受入条件",
      "- 店舗が登録される。",
      "",
    ].join("\n"),
  );
  const problems = validateBodyLinks(root);
  assert.ok(
    problems.some(
      (p) => p.includes("organization-contracts.md") && p.includes("sources に記載されていません"),
    ),
    "UseCase 本文の DomainContract 参照が sources に未記載であることを検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("not-found.md") && p.includes("存在しません")),
    "本文リンク切れを検出する",
  );
});

test("01-organization 配下の未登録文書はフロントマターがなくても検出する", (t) => {
  const root = makeFixture(t);
  // 明示対象外（organization.md 等）は許容する。
  writeFixtureFile(root, "docs/pharmacy/01-organization/organization.md", "# 組織概要\n");
  assert.deepEqual(findUnregisteredConcepts(root), []);

  // 明示対象外リストにない新規 .md はフロントマターなしでも検出する。
  writeFixtureFile(root, "docs/pharmacy/01-organization/unregistered-spec.md", "# 未登録仕様\n");
  assert.ok(
    findUnregisteredConcepts(root).some(
      (p) => p.includes("unregistered-spec.md") && p.includes("未登録文書"),
    ),
    "01-organization 配下のフロントマターなし未登録文書を検出する",
  );
});

test("本文リンク検査は参照リンク・山括弧・タイトル・複数バッククォート・リポジトリ外・拡張子なし不在リンクを正しく扱う", (t) => {
  const root = makeFixture(t);
  writeFixtureFile(
    root,
    USECASE_REL,
    [
      "---",
      "type: UseCase",
      "title: 店舗を登録する",
      "description: 店舗を新規登録する。",
      "status: stable",
      "sources:",
      "  - resource: ../../store.md",
      "---",
      "",
      "# 店舗を登録する",
      "",
      "## 事前条件・認可境界",
      "- 正常リンク: [店舗](../../store.md) / [外部](https://example.com) / [アンカー](#基本フロー)",
      "- コードスパン除外: `[単一](../../ignored-1.md)` と ``[二重](../../ignored-2.md)``",
      "- 参照リンク: [契約参照][contracts-ref]",
      "- 山括弧リンク切れ: [空白ファイル](<../../missing file.md>)",
      "- 単一引用符タイトルリンク切れ: [単一引用](../../missing-single.md 'title')",
      "- 括弧タイトルリンク切れ: [括弧タイトル](../../missing-paren.md (title))",
      "- リポジトリ外リンク: [外](../../../../../../outside.md)",
      "- 拡張子スラッシュなし不在リンク: [不在](missing)",
      "",
      "[contracts-ref]: ../../organization-contracts.md '契約'",
      "",
      "## 基本フロー",
      "- 登録する。",
      "",
      "## 例外・拒否フロー",
      "- 拒否する。",
      "",
      "## 受入条件",
      "- 店舗が登録される。",
      "",
    ].join("\n"),
  );

  const problems = validateBodyLinks(root);
  assert.ok(
    problems.some(
      (p) => p.includes("organization-contracts.md") && p.includes("sources に記載されていません"),
    ),
    "参照リンク経由の DomainContract 参照漏れを検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("missing file.md") && p.includes("存在しません")),
    "山括弧宛先のリンク切れを検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("missing-single.md") && p.includes("存在しません")),
    "単一引用符タイトル付きリンクのリンク切れを検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("missing-paren.md") && p.includes("存在しません")),
    "括弧タイトル付きリンクのリンク切れを検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("outside.md") && p.includes("解決不能")),
    "リポジトリ外リンクをエラーとして検出する",
  );
  assert.ok(
    problems.some((p) => p.includes("missing") && p.includes("存在しません")),
    "拡張子・スラッシュなしの不在リンクを検出する",
  );
  assert.ok(
    !problems.some((p) => p.includes("ignored-1.md") || p.includes("ignored-2.md")),
    "単一・二重バッククォートのコードスパン内リンクは誤検出しない",
  );
  assert.ok(
    !problems.some((p) => p.includes("example.com") || p.includes("#基本フロー")),
    "外部URLとアンカーは誤検出しない",
  );

  // checkDocsOkf 経由の統合配線でも本文リンクエラーが返ること。
  const integrated = checkDocsOkf({ root });
  assert.ok(
    integrated.some((p) => p.includes("missing-single.md")),
    "checkDocsOkf 経由で本文リンクエラーが返る",
  );
});

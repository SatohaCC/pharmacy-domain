import assert from "node:assert/strict";
import { test } from "node:test";
import {
  checkLocalPdfHashes,
  extractDocRefs,
  extractReferenceNames,
  findTrackedPdfs,
  findUnknownRefs,
  findUnregisteredPdfs,
  type ManifestEntry,
  parseManifestYaml,
  validateManifestSources,
} from "./check-reference-manifest.mts";

const entry = (overrides: Partial<ManifestEntry> = {}): ManifestEntry => ({
  name: "chouhou-R8",
  file: "docs/reference/調剤報酬点数表R8.pdf",
  issuer: "厚生労働省",
  title: "調剤報酬点数表（令和8年度）",
  edition: "令和8年度版",
  acquired: "2026-12-01",
  sha256: "a".repeat(64),
  url: "https://example.example/mhlw/chouhou-r8",
  ...overrides,
});

const toYaml = (item: ManifestEntry & { note?: string }): string => {
  const lines = ["sources:"];
  for (const [key, value] of Object.entries(item)) {
    lines.push(`  ${key === "name" ? "- name" : `  ${key}`}: ${String(value)}`);
  }
  return `${lines.join("\n")}\n`;
};

test("AC-01: 有効なmanifest.yamlを読み込み、クォートなし日付も文字列として扱う", () => {
  const yaml = toYaml({
    ...entry(),
    note: "重複メモ",
  });
  const parsed = parseManifestYaml(yaml);
  assert.deepEqual(parsed.errors, []);
  assert.equal(parsed.sources.length, 1);
  assert.equal(parsed.sources[0]?.acquired, "2026-12-01");
  assert.equal(parsed.sources[0]?.note, "重複メモ");
});

test("AC-01: YAML構文エラー・空ファイル・sources非配列を拒否する", () => {
  assert.ok(parseManifestYaml("sources: [\n").errors.some((error) => error.includes("YAML構文")));
  assert.ok(parseManifestYaml("").errors.some((error) => error.includes("マッピング")));
  assert.ok(
    parseManifestYaml("sources: not-an-array\n").errors.some((error) => error.includes("配列")),
  );
  assert.ok(parseManifestYaml("- name: a\n").errors.some((error) => error.includes("マッピング")));
});

test("AC-01: 重複キーを含むYAMLを拒否する", () => {
  const yaml = `${toYaml(entry())}    url: https://example.example/dup\n`;
  assert.ok(parseManifestYaml(yaml).errors.some((error) => error.includes("unique")));
});

test("AC-01: ルートとエントリの未知キーを拒否する", () => {
  const withUnknownRoot = `${toYaml(entry())}extra: true\n`;
  assert.ok(parseManifestYaml(withUnknownRoot).errors.some((error) => error.includes("extra")));
  const withUnknownEntry = validateManifestSources([{ ...entry(), notes: "typo" }]);
  assert.ok(withUnknownEntry.errors.some((error) => error.includes("notes")));
});

test("AC-02: 必須項目の欠落を1件ずつ検出する", () => {
  for (const field of [
    "name",
    "file",
    "issuer",
    "title",
    "edition",
    "acquired",
    "sha256",
    "url",
  ] as const) {
    const { errors } = validateManifestSources([{ ...entry(), [field]: "" }]);
    assert.equal(errors.length, 1, field);
    assert.ok(errors[0]?.includes(field), field);
  }
});

test("AC-02: 任意項目noteは空でない文字列を許容し、空文字や非文字列を拒否する", () => {
  assert.deepEqual(validateManifestSources([entry({ note: "補足メモ" })]).errors, []);
  assert.ok(
    validateManifestSources([entry({ note: "   " })]).errors.some((error) =>
      error.includes("note"),
    ),
  );
  assert.ok(
    validateManifestSources([{ ...entry(), note: 123 }]).errors.some((error) =>
      error.includes("note"),
    ),
  );
});

test("AC-02: ハッシュ形式不正・URL不正・登録名不正・重複登録名を検出する", () => {
  const badHash = validateManifestSources([{ ...entry(), sha256: "xyz" }]);
  assert.ok(badHash.errors.some((error) => error.includes("sha256")));
  const badUrl = validateManifestSources([{ ...entry(), url: "ftp://example.example/x" }]);
  assert.ok(badUrl.errors.some((error) => error.includes("url")));
  const badName = validateManifestSources([{ ...entry(), name: "bad name" }]);
  assert.ok(badName.errors.some((error) => error.includes("name")));
  const dup = validateManifestSources([entry(), entry()]);
  assert.ok(dup.errors.some((error) => error.includes("重複")));
});

test("AC-02: 存在しない日付の取得日を拒否する", () => {
  const { errors } = validateManifestSources([{ ...entry(), acquired: "2026-02-30" }]);
  assert.ok(errors.some((error) => error.includes("acquired")));
  assert.deepEqual(validateManifestSources([entry()]).errors, []);
});

test("AC-02: docs/reference 配下のPDF以外と同一ファイルの重複登録を拒否する", () => {
  for (const file of [
    "docs/INDEX.md",
    "docs/調剤報酬点数表R8.pdf",
    "docs/reference/../INDEX.md",
    "other/調剤報酬点数表R8.pdf",
  ]) {
    const { errors } = validateManifestSources([{ ...entry(), file }]);
    assert.ok(
      errors.some((error) => error.includes("file")),
      file,
    );
  }
  assert.deepEqual(validateManifestSources([entry()]).errors, []);
  const dupFile = validateManifestSources([entry(), entry({ name: "別名" })]);
  assert.ok(dupFile.errors.some((error) => error.includes("重複")));
});

test("AC-02: ローカルPDFがない場合は通過し、ハッシュ不一致は改版として検出する", () => {
  assert.deepEqual(
    checkLocalPdfHashes([entry()], () => undefined),
    [],
  );
  assert.deepEqual(
    checkLocalPdfHashes([entry()], () => "a".repeat(64)),
    [],
  );
  const changed = checkLocalPdfHashes([entry()], () => "b".repeat(64));
  assert.equal(changed.length, 1);
  assert.ok(changed[0]?.includes("一致しません"));
  assert.ok(changed[0]?.includes("docs/reference/manifest.yaml"));
});

test("AC-01: 未登録のPDFは棚卸し漏れとして検出する", () => {
  assert.deepEqual(
    findUnregisteredPdfs(
      ["docs/reference/a.pdf", "docs/reference/b.pdf"],
      [entry({ file: "docs/reference/a.pdf" })],
    ),
    ["docs/reference/b.pdf"],
  );
  assert.deepEqual(findUnregisteredPdfs([], [entry()]), []);
});

test("AC-03: 未登録名への参照を検出し、登録済みは通す", () => {
  const body = "根拠は[点数表](reference:chouhou-R8)と[不明](reference:unknown-name)です。";
  assert.deepEqual(extractReferenceNames(body), ["chouhou-R8", "unknown-name"]);
  assert.deepEqual(findUnknownRefs(extractReferenceNames(body), new Set(["chouhou-R8"])), [
    "unknown-name",
  ]);
  assert.deepEqual(findUnknownRefs(["chouhou-R8"], new Set(["chouhou-R8"])), []);
});

test("AC-03: タイトル付きの参照形式を読む", () => {
  assert.deepEqual(extractReferenceNames('[点数表](reference:chouhou-R8 "令和8年度版")'), [
    "chouhou-R8",
  ]);
});

test("AC-03: 文書走査ではURLの後の参照も検出し、コード内は無視する", () => {
  const body = "[外部](https://example.com) と [不明](reference:missing) です。";
  assert.deepEqual(extractDocRefs(body), ["missing"]);
  const fenced =
    "本文 [実](reference:kept) です。\n```md\n[偽](reference:fake)\n```\n`[偽2](reference:fake2)`";
  assert.deepEqual(extractDocRefs(fenced), ["kept"]);
});

test("AC-03: 長いフェンスや複数連のインラインコードの中身を参照として数えない", () => {
  assert.deepEqual(extractDocRefs("````md\ncode\n```\n[偽](reference:fake)\n````\n本文"), []);
  assert.deepEqual(extractDocRefs("```md\ncode\n```bad\n[偽](reference:fake)\n```\n本文"), []);
  assert.deepEqual(extractDocRefs("``例 ` [偽](reference:fake)`` と本文"), []);
});

test("AC-03: CRLF改行のコードフェンス後の参照も検出する", () => {
  const md =
    "本文 [実](reference:kept) です。\r\n```md\r\n[偽](reference:fake)\r\n```\r\n[実2](reference:kept2)\r\n";
  assert.deepEqual(extractDocRefs(md), ["kept", "kept2"]);
});

test("AC-01: Git管理下のPDFを検出する", () => {
  assert.deepEqual(
    findTrackedPdfs(["docs/reference/a.pdf", "docs/reference/manifest.yaml", "docs/INDEX.md"]),
    ["docs/reference/a.pdf"],
  );
  assert.deepEqual(findTrackedPdfs(["docs/INDEX.md"]), []);
});

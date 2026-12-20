import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildManifest,
  extractDocRefs,
  extractReferenceNames,
  findTrackedPdfs,
  findUnknownRefs,
  findUnregisteredPdfs,
  renderManifest,
  validateManifestEntries,
  validateSources,
  type ManifestEntry,
} from "./generate-reference-manifest.mts";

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

const optionsOf = (hashOf: (file: string) => string | undefined, refreshHashes = false) => ({
  hashOf,
  pdfFiles: ["docs/reference/調剤報酬点数表R8.pdf"],
  refreshHashes,
});

test("AC-02: 必須項目の欠落を1件ずつ検出する", () => {
  for (const field of ["name", "file", "issuer", "title", "edition", "acquired", "sha256", "url"] as const) {
    const { errors } = validateSources([{ ...entry(), [field]: "" }]);
    assert.equal(errors.length, 1, field);
    assert.ok(errors[0]?.includes(field), field);
  }
});

test("AC-02: ハッシュ形式不正と重複登録名を検出する", () => {
  const badEntry = validateSources([{ ...entry(), sha256: "xyz" }]);
  assert.ok(badEntry.errors.some((error) => error.includes("sha256")));
  const badUrl = validateSources([{ ...entry(), url: "ftp://example.example/x" }]);
  assert.ok(badUrl.errors.some((error) => error.includes("url")));
  const badManifest = validateManifestEntries([{ ...entry(), sha256: "xyz" }]);
  assert.ok(badManifest.some((error) => error.includes("sha256")));
  const dup = validateSources([entry(), entry()]);
  assert.ok(dup.errors.some((error) => error.includes("重複")));
});

test("AC-02: 存在しない日付の取得日を拒否する", () => {
  const { errors } = validateSources([{ ...entry(), acquired: "2026-02-30" }]);
  assert.ok(errors.some((error) => error.includes("acquired")));
  assert.deepEqual(validateSources([entry()]).errors, []);
});

test("AC-02: docs/reference 配下のPDF以外と同一ファイルの重複登録を拒否する", () => {
  for (const file of ["docs/INDEX.md", "docs/調剤報酬点数表R8.pdf", "docs/reference/../INDEX.md", "other/調剤報酬点数表R8.pdf"]) {
    const { errors } = validateSources([{ ...entry(), file }]);
    assert.ok(errors.some((error) => error.includes("file")), file);
  }
  assert.deepEqual(validateSources([entry()]).errors, []);
  const dupFile = validateSources([entry(), entry({ name: "別名" })]);
  assert.ok(dupFile.errors.some((error) => error.includes("重複")));
});

test("AC-02: ハッシュ不一致は改版として検出し、refresh で受理できる", () => {
  const changed = buildManifest([entry()], optionsOf(() => "b".repeat(64)));
  assert.ok(changed.errors.some((error) => error.includes("改版") || error.includes("一致しません")));
  const refreshed = buildManifest([entry()], optionsOf(() => "b".repeat(64), true));
  assert.deepEqual(refreshed.errors, []);
  assert.ok(refreshed.text.includes("b".repeat(64)));
  assert.equal(refreshed.sources[0]?.sha256, "b".repeat(64));
});

test("AC-01: PDFがない環境では入力のハッシュで生成し、手編集は再生成比較で検出できる", () => {
  const built = buildManifest([entry()], optionsOf(() => undefined));
  assert.deepEqual(built.errors, []);
  assert.ok(built.text.includes("a".repeat(64)));
  const tampered = buildManifest([entry({ sha256: "0".repeat(64) })], optionsOf(() => undefined));
  assert.deepEqual(tampered.errors, []);
  assert.notEqual(tampered.text, built.text);
});

test("AC-01: 2回生成して出力が一致し、登録名順になる", () => {
  const second = entry({ name: "a-first", file: "docs/reference/a.pdf" });
  const first = renderManifest([entry(), second]);
  assert.ok(first.indexOf("a-first") < first.indexOf("chouhou-R8"));
  assert.equal(renderManifest([second, entry()]), first);
});

test("AC-01: 未登録のPDFは棚卸し漏れとして検出する", () => {
  assert.deepEqual(
    findUnregisteredPdfs(["docs/reference/a.pdf", "docs/reference/b.pdf"], [entry({ file: "docs/reference/a.pdf" })]),
    ["docs/reference/b.pdf"],
  );
  assert.deepEqual(findUnregisteredPdfs([], [entry()]), []);
});

test("AC-03: 未登録名への参照を検出し、登録済みは通す", () => {
  const body = "根拠は[点数表](reference:chouhou-R8)と[不明](reference:unknown-name)です。";
  assert.deepEqual(extractReferenceNames(body), ["chouhou-R8", "unknown-name"]);
  assert.deepEqual(findUnknownRefs(extractReferenceNames(body), new Set(["chouhou-R8"])), ["unknown-name"]);
  assert.deepEqual(findUnknownRefs(["chouhou-R8"], new Set(["chouhou-R8"])), []);
});

test("AC-03: タイトル付きの参照形式を読む", () => {
  assert.deepEqual(extractReferenceNames('[点数表](reference:chouhou-R8 "令和8年度版")'), ["chouhou-R8"]);
});

test("AC-03: 文書走査ではURLの後の参照も検出し、コード内は無視する", () => {
  const body = "[外部](https://example.com) と [不明](reference:missing) です。";
  assert.deepEqual(extractDocRefs(body), ["missing"]);
  const fenced = "本文 [実](reference:kept) です。\n```md\n[偽](reference:fake)\n```\n`[偽2](reference:fake2)`";
  assert.deepEqual(extractDocRefs(fenced), ["kept"]);
});

test("AC-03: 長いフェンスや複数連のインラインコードの中身を参照として数えない", () => {
  assert.deepEqual(extractDocRefs("````md\ncode\n```\n[偽](reference:fake)\n````\n本文"), []);
  assert.deepEqual(extractDocRefs("```md\ncode\n```bad\n[偽](reference:fake)\n```\n本文"), []);
  assert.deepEqual(extractDocRefs("``例 ` [偽](reference:fake)`` と本文"), []);
});

test("AC-01: Git管理下のPDFを検出する", () => {
  assert.deepEqual(
    findTrackedPdfs(["docs/reference/a.pdf", "docs/reference/manifest.yaml", "docs/INDEX.md"]),
    ["docs/reference/a.pdf"],
  );
  assert.deepEqual(findTrackedPdfs(["docs/INDEX.md"]), []);
});

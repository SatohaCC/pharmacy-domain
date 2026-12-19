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

const sourceOf = ({ sha256: _sha, ...rest }: ManifestEntry) => rest;

test("AC-02: 必須項目の欠落を1件ずつ検出する", () => {
  for (const field of ["name", "file", "issuer", "title", "edition", "acquired", "url"] as const) {
    const { errors } = validateSources([{ ...sourceOf(entry()), [field]: "" }]);
    assert.equal(errors.length, 1, field);
    assert.ok(errors[0].includes(field), field);
  }
});

test("AC-02: ハッシュ形式不正と重複登録名を検出する", () => {
  const badHash = validateManifestEntries([{ ...entry(), sha256: "xyz" }]);
  assert.ok(badHash.some((error) => error.includes("sha256")));
  const dup = validateSources([sourceOf(entry()), sourceOf(entry())]);
  assert.ok(dup.errors.some((error) => error.includes("重複")));
});

test("AC-02: ハッシュ不一致は改版として検出し、refresh で受理できる", () => {
  const oldText = renderManifest([entry()]);
  const changed = buildManifest([sourceOf(entry())], {
    oldManifestText: oldText,
    hashOf: () => "b".repeat(64),
    pdfFiles: ["docs/reference/調剤報酬点数表R8.pdf"],
    refreshHashes: false,
  });
  assert.ok(changed.errors.some((error) => error.includes("改版") || error.includes("一致しません")));
  const refreshed = buildManifest([sourceOf(entry())], {
    oldManifestText: oldText,
    hashOf: () => "b".repeat(64),
    pdfFiles: ["docs/reference/調剤報酬点数表R8.pdf"],
    refreshHashes: true,
  });
  assert.deepEqual(refreshed.errors, []);
  assert.ok(refreshed.text.includes("b".repeat(64)));
});

test("AC-01: 2回生成して出力が一致し、登録名順になる", () => {
  const second = entry({ name: "a-first", file: "docs/reference/a.pdf" });
  const first = renderManifest([entry(), second]);
  assert.ok(first.indexOf("a-first") < first.indexOf("chouhou-R8"));
  assert.equal(renderManifest([second, entry()]), first);
});

test("AC-01: 未登録のPDFは棚卸し漏れとして検出する", () => {
  assert.deepEqual(
    findUnregisteredPdfs(["docs/reference/a.pdf", "docs/reference/b.pdf"], [sourceOf(entry({ file: "docs/reference/a.pdf" }))]),
    ["docs/reference/b.pdf"],
  );
  assert.deepEqual(findUnregisteredPdfs([], [sourceOf(entry())]), []);
});

test("AC-03: 未登録名への参照を検出し、登録済みは通す", () => {
  const body = "根拠は[点数表](reference:chouhou-R8)と[不明](reference:unknown-name)です。";
  assert.deepEqual(extractReferenceNames(body), ["chouhou-R8", "unknown-name"]);
  assert.deepEqual(findUnknownRefs(extractReferenceNames(body), new Set(["chouhou-R8"])), ["unknown-name"]);
  assert.deepEqual(findUnknownRefs(["chouhou-R8"], new Set(["chouhou-R8"])), []);
});

test("AC-01: 壊れた一覧は作り直せるが検査では失敗する", () => {
  const sources = [sourceOf(entry())];
  const pdfFiles = ["docs/reference/調剤報酬点数表R8.pdf"];
  const hashOf = () => "a".repeat(64);
  const strict = buildManifest(sources, { oldManifestText: "壊れた: [", hashOf, pdfFiles, refreshHashes: false });
  assert.ok(strict.errors.length > 0 && strict.text === "");
  const rebuilt = buildManifest(sources, {
    oldManifestText: "壊れた: [",
    hashOf,
    pdfFiles,
    refreshHashes: false,
    strictOldManifest: false,
  });
  assert.deepEqual(rebuilt.errors, []);
  assert.ok(rebuilt.text.includes("a".repeat(64)));
});

test("AC-03: 文書走査ではURLの後の参照も検出し、コード内は無視する", () => {
  const body = "[外部](https://example.com) と [不明](reference:missing) です。";
  assert.deepEqual(extractDocRefs(body), ["missing"]);
  const fenced = "本文 [実](reference:kept) です。\n```md\n[偽](reference:fake)\n```\n`[偽2](reference:fake2)`";
  assert.deepEqual(extractDocRefs(fenced), ["kept"]);
});

test("AC-01: Git管理下のPDFを検出する", () => {
  assert.deepEqual(
    findTrackedPdfs(["docs/reference/a.pdf", "docs/reference/manifest.yaml", "docs/INDEX.md"]),
    ["docs/reference/a.pdf"],
  );
  assert.deepEqual(findTrackedPdfs(["docs/INDEX.md"]), []);
});

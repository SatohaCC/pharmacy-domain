import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { runDocsChecks } from "./check-docs.mts";
import { loadOkfConfig } from "./docs-okf.mts";
import { computeProgressFrom, renderProgress } from "./generate-okf-migration-progress.mts";
import { renderUsecaseCatalog } from "./generate-usecase-catalog.mts";
import { generateDocsIndex } from "./okf-index.mts";

function writeText(root: string, rel: string, content: string): void {
  const full = path.join(root, rel);
  mkdirSync(path.dirname(full), { recursive: true });
  writeFileSync(full, content, "utf8");
}

function withMinimalDocsRepo(run: (root: string, configPath: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "check-docs-test-"));
  const configPath = ".agents/project/config/okf.config.json";
  try {
    execFileSync("git", ["-C", root, "init", "--quiet"]);
    writeText(
      root,
      "docs/sample/glossary.md",
      [
        "---",
        "type: Glossary",
        "title: 共通用語",
        "description: 共通の用語を定義する。",
        "status: stable",
        "---",
        "",
        "# 共通用語",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      "docs/sample/01-core/model.md",
      [
        "---",
        "type: DomainModel",
        "title: サンプルモデル",
        "description: サンプルのモデルを定義する。",
        "status: stable",
        "sources:",
        "  - resource: /glossary.md",
        "---",
        "",
        "# サンプルモデル",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      "docs/sample/01-core/use-cases/sample-case.md",
      [
        "---",
        "type: UseCase",
        "title: サンプル操作",
        "description: サンプルの操作を定義する。",
        "status: stable",
        "sources:",
        "  - resource: ../model.md",
        "---",
        "",
        "# サンプル操作",
        "",
        "## 事前条件・認可境界",
        "- ログイン済み。",
        "",
        "## 基本フロー",
        "1. 操作する。",
        "",
        "## 例外・拒否フロー",
        "- 不正入力は拒否する。",
        "",
        "## 受入条件",
        "- 成功すること。",
        "",
      ].join("\n"),
    );
    writeText(root, "docs/sample-ref/manifest.yaml", "sources: []\n");
    writeText(
      root,
      "tests/e2e/sample.spec.ts",
      [
        "/** 対応ユースケース: docs/sample/01-core/use-cases/sample-case.md */",
        'test("サンプル操作が成功する", async () => {});',
        "",
      ].join("\n"),
    );
    writeText(root, ".agents/project/config/sample-targets.json", JSON.stringify({ areas: [] }));
    writeText(
      root,
      configPath,
      JSON.stringify({
        bundleDir: "docs/sample",
        rootIndexPath: "docs/sample/index.md",
        commonGlossaryPath: "docs/sample/glossary.md",
        targetDocs: [
          "docs/sample/glossary.md",
          "docs/sample/01-core/model.md",
          "docs/sample/01-core/use-cases/sample-case.md",
        ],
        strictScopeDir: "docs/sample/01-core",
        excludedDocs: [],
        nonMigratedDirs: [],
        allowedContextDependencies: { "01-core": [] },
        directionScopePrefix: "docs/sample/01-core",
        dirTitles: { "docs/sample": "サンプル領域" },
        defaultRootFrontmatter: {
          okfVersion: "0.3",
          title: "サンプル索引",
          description: "サンプルの索引を示す。",
        },
        referenceManifestPath: "docs/sample-ref/manifest.yaml",
        referenceDir: "docs/sample-ref",
        e2eDir: "tests/e2e",
        e2eExcludedSpecs: [],
        usecaseCatalogPath: "docs/sample-catalog.md",
        usecaseCatalogIntro: "入力源はサンプル E2E です。",
        migrationTargetsPath: ".agents/project/config/sample-targets.json",
        migrationProgressPath: "docs/sample-progress.md",
      }),
    );

    const cfg = loadOkfConfig(root, configPath);
    generateDocsIndex({ root, config: cfg });
    writeText(root, "docs/sample-catalog.md", renderUsecaseCatalog(root, cfg));
    writeText(
      root,
      "docs/sample-progress.md",
      renderProgress(
        computeProgressFrom(
          { areas: [] },
          new Map(),
          { covered: new Set(), referencedOnly: new Set() },
          () => null,
        ),
      ),
    );
    run(root, configPath);
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
}

test("runDocsChecks は 7 項目すべてが整合している場合にエラー 0 で完了する", () => {
  withMinimalDocsRepo((root, configPath) => {
    const results = runDocsChecks({
      root,
      configPath,
      runGlossary: () => ({ status: 0, output: "ok\n" }),
    });
    assert.deepEqual(
      results.map((r) => r.id),
      [
        "docs-okf",
        "docs-glossary",
        "docs-index",
        "usecase-e2e",
        "usecase-catalog",
        "okf-migration-progress",
        "reference-manifest",
      ],
    );
    assert.deepEqual(
      results.filter((r) => r.problems.length > 0),
      [],
    );
  });
});

test("runDocsChecks は用語集失敗・一覧ドリフト・マニフェスト異常をまとめて報告する", () => {
  withMinimalDocsRepo((root, configPath) => {
    writeText(root, "docs/sample-catalog.md", "# stale\n");
    writeText(root, "docs/sample-ref/manifest.yaml", "sources: invalid\n");

    const results = runDocsChecks({
      root,
      configPath,
      runGlossary: () => ({ status: 1, output: "glossary mismatch" }),
    });
    const byId = new Map(results.map((r) => [r.id, r.problems]));
    assert.deepEqual(byId.get("docs-okf"), []);
    assert.deepEqual(byId.get("docs-glossary"), ["glossary mismatch"]);
    assert.equal((byId.get("usecase-catalog") ?? []).length > 0, true);
    assert.equal((byId.get("reference-manifest") ?? []).length > 0, true);
  });
});

test("runDocsChecks は runGlossary が例外を投げても後続検査を継続して結果を返す", () => {
  withMinimalDocsRepo((root, configPath) => {
    const results = runDocsChecks({
      root,
      configPath,
      runGlossary: () => {
        throw new Error("glossary boom");
      },
    });
    const byId = new Map(results.map((r) => [r.id, r.problems]));
    assert.deepEqual(byId.get("docs-okf"), []);
    assert.deepEqual(byId.get("docs-glossary"), ["glossary boom"]);
    assert.deepEqual(byId.get("reference-manifest"), []);
  });
});

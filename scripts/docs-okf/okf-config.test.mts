import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const DIR = path.dirname(fileURLToPath(import.meta.url));
const CONFIG_REL = ".agents/config/okf.config.json";

function writeText(root: string, relPath: string, content: string): void {
  const fullPath = path.join(root, relPath);
  mkdirSync(path.dirname(fullPath), { recursive: true });
  writeFileSync(fullPath, content, "utf8");
}

function withTempRepo(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "okf-config-"));
  try {
    run(root);
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
}

function runScript(scriptName: string, args: readonly string[]) {
  return spawnSync(process.execPath, [path.join(DIR, scriptName), ...args], {
    encoding: "utf8",
  });
}

test("TC-01: 独自の bundleDir (docs/sample) で OKF 6 スクリプトすべてが動作する", () => {
  withTempRepo((root) => {
    execFileSync("git", ["-C", root, "init", "--quiet"]);

    const targetDocs = [
      "docs/sample/glossary.md",
      "docs/sample/01-core/model.md",
      "docs/sample/01-core/use-cases/sample-case.md",
    ];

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
        "根拠: [公式](reference:sample-ref)",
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
    writeText(
      root,
      "docs/sample/index.md",
      ["---", 'okf_version: "0.3"', "title: サンプル索引", "---", "", "# サンプル", ""].join("\n"),
    );
    writeText(
      root,
      "docs/sample-ref/manifest.yaml",
      [
        "sources:",
        "  - name: sample-ref",
        "    file: docs/sample-ref/sample.pdf",
        "    issuer: 検証団体",
        "    title: サンプル資料",
        "    edition: 初版",
        "    acquired: 2026-12-01",
        `    sha256: ${"a".repeat(64)}`,
        "    url: https://example.invalid/sample.pdf",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      "tests/e2e/sample.spec.ts",
      [
        "/** 対応ユースケース: docs/sample/01-core/use-cases/sample-case.md */",
        'test("サンプル操作が成功する", async () => {});',
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/config/sample-targets.json",
      JSON.stringify({
        areas: [
          {
            area: "01-core",
            status: "確定",
            docs: ["docs/sample/01-core/model.md", "docs/sample/01-core/use-cases/sample-case.md"],
          },
        ],
      }),
    );
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        bundleDir: "docs/sample",
        rootIndexPath: "docs/sample/index.md",
        commonGlossaryPath: "docs/sample/glossary.md",
        targetDocs,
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
        migrationTargetsPath: ".agents/config/sample-targets.json",
        migrationProgressPath: "docs/sample-progress.md",
      }),
    );

    const commonArgs = ["--root", root, "--config", CONFIG_REL];
    const checkOkf = runScript("check-docs-okf.mts", commonArgs);
    assert.equal(checkOkf.status, 0, checkOkf.stderr);

    const genIdx = runScript("generate-docs-index.mts", commonArgs);
    assert.equal(genIdx.status, 0, genIdx.stderr);
    assert.equal(runScript("generate-docs-index.mts", [...commonArgs, "--check"]).status, 0);

    const checkManifest = runScript("check-reference-manifest.mts", commonArgs);
    assert.equal(checkManifest.status, 0, checkManifest.stderr);

    const checkE2e = runScript("check-usecase-e2e-coverage.mts", commonArgs);
    assert.equal(checkE2e.status, 0, checkE2e.stderr);

    const genCatalog = runScript("generate-usecase-catalog.mts", commonArgs);
    assert.equal(genCatalog.status, 0, genCatalog.stderr);
    assert.match(readFileSync(path.join(root, "docs/sample-catalog.md"), "utf8"), /sample-case/);
    assert.equal(runScript("generate-usecase-catalog.mts", [...commonArgs, "--check"]).status, 0);

    const genProgress = runScript("generate-okf-migration-progress.mts", [
      ...commonArgs,
      "--write",
    ]);
    assert.equal(genProgress.status, 0, genProgress.stderr);
    assert.match(readFileSync(path.join(root, "docs/sample-progress.md"), "utf8"), /合計: 2 \/ 2/);
    assert.equal(
      runScript("generate-okf-migration-progress.mts", [...commonArgs, "--check"]).status,
      0,
    );
  });
});

test("TC-02: okf.config.json の欠落・不正JSON・パストラバーサルを非ゼロ終了で拒否する", () => {
  withTempRepo((root) => {
    const scripts = [
      "check-docs-okf.mts",
      "generate-docs-index.mts",
      "check-reference-manifest.mts",
      "check-usecase-e2e-coverage.mts",
      "generate-usecase-catalog.mts",
      "generate-okf-migration-progress.mts",
    ];

    // 欠落
    for (const script of scripts) {
      const res = runScript(script, ["--root", root, "--config", ".agents/config/missing.json"]);
      assert.equal(res.status, 1, script);
      assert.ok(res.stderr.length > 0, script);
    }

    // 不正 JSON
    writeText(root, ".agents/config/broken.json", "{ broken");
    for (const script of scripts) {
      const res = runScript(script, ["--root", root, "--config", ".agents/config/broken.json"]);
      assert.equal(res.status, 1, script);
      assert.ok(res.stderr.length > 0, script);
    }

    // bundleDir / rootIndexPath / targetDocs のパストラバーサル
    const badConfigs = [
      { bundleDir: "../escape", rootIndexPath: "docs/index.md", targetDocs: [] },
      { bundleDir: "docs/sample", rootIndexPath: "../index.md", targetDocs: [] },
      {
        bundleDir: "docs/sample",
        rootIndexPath: "docs/sample/index.md",
        targetDocs: ["../secret.md"],
      },
    ];
    for (const [idx, cfg] of badConfigs.entries()) {
      const rel = `.agents/config/bad-${idx}.json`;
      writeText(root, rel, JSON.stringify(cfg));
      const res = runScript("check-docs-okf.mts", ["--root", root, "--config", rel]);
      assert.equal(res.status, 1, rel);
      assert.ok(res.stderr.length > 0, rel);
    }

    // 設定内パス・走査配下のシンボリックリンク経由ルート外参照を拒否する
    const outsideDir = mkdtempSync(path.join(os.tmpdir(), "okf-outside-"));
    try {
      const linkType = process.platform === "win32" ? "junction" : "dir";
      symlinkSync(outsideDir, path.join(root, "ext-docs"), linkType);
      const symConfigs = [
        {
          script: "check-docs-okf.mts",
          args: [] as string[],
          cfg: { bundleDir: "ext-docs", rootIndexPath: "ext-docs/index.md", targetDocs: [] },
        },
        {
          script: "generate-okf-migration-progress.mts",
          args: ["--write"],
          cfg: {
            bundleDir: "docs/sample",
            rootIndexPath: "docs/sample/index.md",
            targetDocs: [],
            migrationProgressPath: "ext-docs/progress.md",
          },
        },
      ];
      for (const [idx, item] of symConfigs.entries()) {
        const rel = `.agents/config/sym-${idx}.json`;
        writeText(root, rel, JSON.stringify(item.cfg));
        const res = runScript(item.script, ["--root", root, "--config", rel, ...item.args]);
        assert.equal(res.status, 1, item.script);
        assert.ok(res.stderr.length > 0, item.script);
      }

      mkdirSync(path.join(root, "docs/sample-ref"), { recursive: true });
      symlinkSync(outsideDir, path.join(root, "docs/sample-ref/ext"), linkType);
      writeText(root, "docs/sample-ref/manifest.yaml", "sources: []\n");
      mkdirSync(path.join(root, "tests/e2e"), { recursive: true });
      symlinkSync(outsideDir, path.join(root, "tests/e2e/ext"), linkType);
      writeText(
        root,
        ".agents/config/sym-walk.json",
        JSON.stringify({
          bundleDir: "docs/sample",
          rootIndexPath: "docs/sample/index.md",
          targetDocs: [],
          referenceManifestPath: "docs/sample-ref/manifest.yaml",
          referenceDir: "docs/sample-ref",
          e2eDir: "tests/e2e",
        }),
      );
      const manifestRes = runScript("check-reference-manifest.mts", [
        "--root",
        root,
        "--config",
        ".agents/config/sym-walk.json",
      ]);
      assert.equal(manifestRes.status, 1);
      assert.ok(manifestRes.stderr.length > 0);
      const e2eRes = runScript("check-usecase-e2e-coverage.mts", [
        "--root",
        root,
        "--config",
        ".agents/config/sym-walk.json",
      ]);
      assert.equal(e2eRes.status, 1);
      assert.ok(e2eRes.stderr.length > 0);
    } finally {
      assert.equal(path.dirname(outsideDir), os.tmpdir());
      rmSync(outsideDir, { recursive: true, force: true });
    }
  });
});

test("TC-03: docs/ 以外の bundleDir (handbook/domain) で OKF 6 スクリプトすべてが動作する", () => {
  withTempRepo((root) => {
    execFileSync("git", ["-C", root, "init", "--quiet"]);

    const targetDocs = [
      "handbook/domain/glossary.md",
      "handbook/domain/01-core/model.md",
      "handbook/domain/01-core/use-cases/example.md",
    ];

    writeText(
      root,
      "handbook/domain/glossary.md",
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
      "handbook/domain/01-core/model.md",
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
        "根拠: [公式](reference:handbook-ref)",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      "handbook/domain/01-core/use-cases/example.md",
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
    writeText(
      root,
      "handbook/domain/index.md",
      ["---", 'okf_version: "0.3"', "title: ハンドブック索引", "---", "", "# 索引", ""].join("\n"),
    );
    writeText(
      root,
      "handbook/reference/manifest.yaml",
      [
        "sources:",
        "  - name: handbook-ref",
        "    file: handbook/reference/sample.pdf",
        "    issuer: 検証団体",
        "    title: ハンドブック資料",
        "    edition: 初版",
        "    acquired: 2026-12-01",
        `    sha256: ${"b".repeat(64)}`,
        "    url: https://example.invalid/handbook.pdf",
        "",
      ].join("\n"),
    );
    writeText(
      root,
      "tests/e2e/example.spec.ts",
      [
        "/** 対応ユースケース: handbook/domain/01-core/use-cases/example.md */",
        'test("ハンドブック操作が成功する", async () => {});',
        "",
      ].join("\n"),
    );
    writeText(
      root,
      ".agents/config/handbook-targets.json",
      JSON.stringify({
        areas: [
          {
            area: "01-core",
            status: "確定",
            docs: [
              "handbook/domain/01-core/model.md",
              "handbook/domain/01-core/use-cases/example.md",
            ],
          },
        ],
      }),
    );
    writeText(
      root,
      CONFIG_REL,
      JSON.stringify({
        bundleDir: "handbook/domain",
        rootIndexPath: "handbook/domain/index.md",
        commonGlossaryPath: "handbook/domain/glossary.md",
        targetDocs,
        strictScopeDir: "handbook/domain/01-core",
        excludedDocs: [],
        nonMigratedDirs: [],
        allowedContextDependencies: { "01-core": [] },
        directionScopePrefix: "handbook/domain/01-core",
        dirTitles: { "handbook/domain": "ハンドブック領域" },
        defaultRootFrontmatter: {
          okfVersion: "0.3",
          title: "ハンドブック索引",
          description: "ハンドブックの索引を示す。",
        },
        referenceManifestPath: "handbook/reference/manifest.yaml",
        referenceDir: "handbook/reference",
        e2eDir: "tests/e2e",
        e2eExcludedSpecs: [],
        usecaseCatalogPath: "handbook/usecase-catalog.md",
        usecaseCatalogIntro: "入力源はハンドブック E2E です。",
        migrationTargetsPath: ".agents/config/handbook-targets.json",
        migrationProgressPath: "handbook/okf-migration-progress.md",
      }),
    );

    const commonArgs = ["--root", root, "--config", CONFIG_REL];
    const checkOkf = runScript("check-docs-okf.mts", commonArgs);
    assert.equal(checkOkf.status, 0, checkOkf.stderr);

    const genIdx = runScript("generate-docs-index.mts", commonArgs);
    assert.equal(genIdx.status, 0, genIdx.stderr);
    assert.equal(runScript("generate-docs-index.mts", [...commonArgs, "--check"]).status, 0);

    const checkManifest = runScript("check-reference-manifest.mts", commonArgs);
    assert.equal(checkManifest.status, 0, checkManifest.stderr);

    const checkE2e = runScript("check-usecase-e2e-coverage.mts", commonArgs);
    assert.equal(checkE2e.status, 0, checkE2e.stderr);

    const genCatalog = runScript("generate-usecase-catalog.mts", commonArgs);
    assert.equal(genCatalog.status, 0, genCatalog.stderr);
    const catalog = readFileSync(path.join(root, "handbook/usecase-catalog.md"), "utf8");
    assert.match(catalog, /example/);
    assert.match(catalog, /ハンドブック操作が成功する/);
    assert.doesNotMatch(catalog, /E2E 未対応のユースケース/);
    assert.equal(runScript("generate-usecase-catalog.mts", [...commonArgs, "--check"]).status, 0);

    const genProgress = runScript("generate-okf-migration-progress.mts", [
      ...commonArgs,
      "--write",
    ]);
    assert.equal(genProgress.status, 0, genProgress.stderr);
    assert.match(
      readFileSync(path.join(root, "handbook/okf-migration-progress.md"), "utf8"),
      /合計: 2 \/ 2/,
    );
    assert.equal(
      runScript("generate-okf-migration-progress.mts", [...commonArgs, "--check"]).status,
      0,
    );
  });
});

test("TC-04: OKF CLI 6 スクリプトの厳格引数検証・厳格設定検証・referenceScanDir・node_modules 除外・例外整形を確認する", () => {
  withTempRepo((root) => {
    execFileSync("git", ["-C", root, "init", "--quiet"]);
    const scripts = [
      "check-docs-okf.mts",
      "generate-docs-index.mts",
      "check-reference-manifest.mts",
      "check-usecase-e2e-coverage.mts",
      "generate-usecase-catalog.mts",
      "generate-okf-migration-progress.mts",
    ];
    for (const script of scripts) {
      for (const badArgs of [
        ["--confg", "x"],
        ["--root"],
        ["--root="],
        ["--config"],
        ["--config="],
        ["extra"],
        ["--config", "--check"],
      ]) {
        const res = runScript(script, badArgs);
        assert.equal(res.status, 1, `${script} ${badArgs.join(" ")}`);
        assert.ok(res.stderr.length > 0, `${script} ${badArgs.join(" ")}`);
      }
    }

    // ディレクトリ --config、非オブジェクト JSON、途中 ".."、不正 defaultRootFrontmatter / usecaseCatalogIntro を拒否
    mkdirSync(path.join(root, ".agents/config/dir-cfg"), { recursive: true });
    const dirRes = runScript("check-docs-okf.mts", [
      "--root",
      root,
      "--config",
      ".agents/config/dir-cfg",
    ]);
    assert.equal(dirRes.status, 1);
    assert.ok(dirRes.stderr.length > 0);

    const invalidConfigs: unknown[] = [
      [],
      { bundleDir: "foo/../bar", rootIndexPath: "docs/index.md", targetDocs: [] },
      {
        bundleDir: "docs/sample",
        rootIndexPath: "docs/sample/index.md",
        targetDocs: [],
        defaultRootFrontmatter: { okfVersion: "" },
      },
      {
        bundleDir: "docs/sample",
        rootIndexPath: "docs/sample/index.md",
        targetDocs: [],
        usecaseCatalogIntro: "   ",
      },
    ];
    for (const [idx, badCfg] of invalidConfigs.entries()) {
      const rel = `.agents/config/strict-${idx}.json`;
      writeText(root, rel, JSON.stringify(badCfg));
      const res = runScript("check-docs-okf.mts", ["--root", root, "--config", rel]);
      assert.equal(res.status, 1, rel);
      assert.ok(res.stderr.length > 0, rel);
    }

    // referenceScanDir 分離（other/ は走査外）と配下の .git / node_modules 除外をそれぞれ独立に検証する
    writeText(root, "packages/app/docs/ref/manifest.yaml", "sources: []\n");
    writeText(root, "packages/app/other/README.md", "[bad](reference:nonexistent)\n");
    writeText(
      root,
      "packages/app/docs/node_modules/pkg/README.md",
      "[bad](reference:nonexistent)\n",
    );
    writeText(root, "packages/app/docs/.git/README.md", "[bad](reference:nonexistent)\n");
    writeText(root, "packages/app/docs/ok.md", "# 問題なし\n");
    writeText(
      root,
      ".agents/config/scan-dir.json",
      JSON.stringify({
        bundleDir: "packages/app/docs",
        rootIndexPath: "packages/app/docs/index.md",
        targetDocs: [],
        referenceManifestPath: "packages/app/docs/ref/manifest.yaml",
        referenceDir: "packages/app/docs/ref",
        referenceScanDir: "packages/app/docs",
      }),
    );
    const scanOk = runScript("check-reference-manifest.mts", [
      "--root",
      root,
      "--config",
      ".agents/config/scan-dir.json",
    ]);
    assert.equal(scanOk.status, 0, scanOk.stderr);

    // generate-okf-migration-progress.mts が e2eDir 配下の symlink をスタックトレースなしで拒否する
    const outsideDir = mkdtempSync(path.join(os.tmpdir(), "okf-progress-outside-"));
    try {
      const linkType = process.platform === "win32" ? "junction" : "dir";
      mkdirSync(path.join(root, "e2e-sym"), { recursive: true });
      symlinkSync(outsideDir, path.join(root, "e2e-sym/ext"), linkType);
      writeText(root, ".agents/config/targets-sym.json", JSON.stringify({ areas: [] }));
      writeText(
        root,
        ".agents/config/progress-sym.json",
        JSON.stringify({
          bundleDir: "docs/sample",
          rootIndexPath: "docs/sample/index.md",
          targetDocs: [],
          e2eDir: "e2e-sym",
          migrationTargetsPath: ".agents/config/targets-sym.json",
          migrationProgressPath: "docs/progress.md",
        }),
      );
      const progressRes = runScript("generate-okf-migration-progress.mts", [
        "--root",
        root,
        "--config",
        ".agents/config/progress-sym.json",
        "--write",
      ]);
      assert.equal(progressRes.status, 1);
      assert.match(progressRes.stderr, /シンボリックリンク/);
      assert.doesNotMatch(progressRes.stderr, /\n\s+at /);
    } finally {
      assert.equal(path.dirname(outsideDir), os.tmpdir());
      rmSync(outsideDir, { recursive: true, force: true });
    }
  });
});

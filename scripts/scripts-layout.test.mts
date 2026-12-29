/**
 * Issue #897 最小設計メモ（TDD Red → Green 引き継ぎ用）
 *
 * - 対象範囲: `scripts/` 直下の `.mts` / `.py` および対応する `*.test.mts` を用途別サブディレクトリ
 *   （例: `backend/`・`frontend/`・`shared/` 等）へ移動する。`scripts/docs-okf/` は維持する。
 * - 禁止・制約: 各スクリプトの振る舞い・入出力は変更しない。CI 構成の変更は範囲外。
 * - 横断追随（INV-C1）: `package.json`・`scripts/tsconfig.json`・`.github/workflows/ci.yml`・
 *   `frontend/playwright.config.ts`・`backend/tests/**`・`.agents/references/scripts-catalog.md`・
 *   `.agents/**`・`docs/**`・スクリプト間相対 import を移動後パスへ更新する。
 * - AC 対応:
 *   - TC-01（AC-01）: `scripts/` 直下に設定ファイル・直下カタログ/配置テスト以外が残らないこと、
 *     `docs-okf/` 維持と複数の用途別サブディレクトリ配置を検証する。
 *   - TC-02（AC-01 / INV-C1）: `package.json` の `scripts` 参照がすべて実在し、
 *     実行スクリプト（`.mts` / `.py`）がすべてサブディレクトリ配下を指すことを検証する。
 *   - TC-03（AC-02 / INV-C1）: `package.json` の `test:scripts` と `scripts/tsconfig.json` の
 *     `include` が用途別サブディレクトリ配下の全テスト・全 `.mts` を網羅することを検証する。
 *   - TC-04（INV-C1）: `.github/workflows/ci.yml`・`frontend/playwright.config.ts`・
 *     `.agents/`・`docs/`・`backend/tests/` の横断参照がすべて移動後の実在パスと整合することを検証する。
 */

import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const repoRoot = path.resolve(import.meta.dirname, "..");
const scriptsDir = path.join(repoRoot, "scripts");

/** `scripts/` 直下に残留を許可する設定ファイルおよびルート配置テスト。 */
const ALLOWED_ROOT_FILES = new Set([
  "biome.json",
  "tsconfig.json",
  "scripts-catalog.test.mts",
  "scripts-layout.test.mts",
]);

/** `scripts/` 配下の全ファイルを POSIX 相対パス（`scripts/` 基準）で再帰収集する。 */
function collectScriptFiles(dir: string, prefix = ""): string[] {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    if (entry.name === "__pycache__") {
      continue;
    }
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) {
      files.push(...collectScriptFiles(path.join(dir, entry.name), rel));
    } else if (entry.isFile()) {
      files.push(rel);
    }
  }
  return files.sort();
}

/** 簡易 glob パターン（`*` / `**`）を POSIX パス向け正規表現へ変換する。 */
function globToRegExp(pattern: string): RegExp {
  const normalized = pattern.replaceAll("\\", "/");
  let regex = "^";
  for (let i = 0; i < normalized.length; i += 1) {
    const ch = normalized[i]!;
    if (ch === "*") {
      if (normalized[i + 1] === "*") {
        if (normalized[i + 2] === "/") {
          regex += "(?:.*/)?";
          i += 2;
        } else {
          regex += ".*";
          i += 1;
        }
      } else {
        regex += "[^/]*";
      }
    } else if (/[.+?^${}()|[\]\\]/.test(ch)) {
      regex += `\\${ch}`;
    } else {
      regex += ch;
    }
  }
  regex += "$";
  return new RegExp(regex);
}

/** ファイル名から `scripts/` 配下の実在相対パス（`scripts/...`）をすべて検索する。 */
function findScriptPathsByBasename(allRelFiles: string[], basename: string): string[] {
  return allRelFiles
    .filter((rel) => path.posix.basename(rel) === basename)
    .map((rel) => `scripts/${rel}`);
}

/** `.github/workflows/ci.yml` から指定出力フラグを判定する `grep -qE` 正規表現を取り出す。 */
function extractCiOutputRegex(ciContent: string, outputFlag: string): RegExp {
  const pattern = new RegExp(
    `if grep -qE '([^']+)' <<< "\\$CHANGED"; then\\r?\\n\\s*echo "${outputFlag}=true"`,
  );
  const match = ciContent.match(pattern);
  assert.ok(
    match?.[1],
    `.github/workflows/ci.yml から ${outputFlag} の変更検知正規表現を取得できません`,
  );
  return new RegExp(match[1]);
}

test("TC-01 (AC-01): scripts/ 直下には設定とルート配置テストのみが残り、スクリプトは用途別サブディレクトリに配置される", () => {
  const rootEntries = readdirSync(scriptsDir, { withFileTypes: true });
  const unexpectedRootFiles = rootEntries
    .filter((entry) => entry.isFile() && !ALLOWED_ROOT_FILES.has(entry.name))
    .map((entry) => entry.name)
    .sort();
  const subdirs = rootEntries
    .filter((entry) => entry.isDirectory() && entry.name !== "__pycache__")
    .map((entry) => entry.name)
    .sort();
  const purposeSubdirs = subdirs.filter((name) => name !== "docs-okf");

  assert.deepEqual(
    unexpectedRootFiles,
    [],
    `scripts/ 直下に用途別サブディレクトリ未整理のファイルが残っています: ${unexpectedRootFiles.join(", ")}`,
  );
  assert.equal(
    subdirs.includes("docs-okf"),
    true,
    "scripts/docs-okf/ ディレクトリが維持されている必要があります",
  );
  assert.equal(
    existsSync(path.join(scriptsDir, "docs-okf", "check-docs.mts")),
    true,
    "scripts/docs-okf/check-docs.mts が維持されている必要があります",
  );
  assert.ok(
    purposeSubdirs.length >= 2,
    `docs-okf 以外に複数の用途別サブディレクトリが必要です（現在: ${purposeSubdirs.join(", ") || "なし"}）`,
  );

  for (const subdir of purposeSubdirs) {
    const filesInSubdir = collectScriptFiles(path.join(scriptsDir, subdir));
    assert.ok(
      filesInSubdir.length > 0,
      `用途別サブディレクトリ scripts/${subdir}/ にスクリプトが存在しません`,
    );
  }
});

test("TC-02 (AC-01 / INV-C1): package.json の scripts 参照はすべて実在し、実行スクリプトは用途別サブディレクトリ配下を指す", () => {
  const pkg = JSON.parse(readFileSync(path.join(repoRoot, "package.json"), "utf8")) as {
    scripts: Record<string, string>;
  };

  const missingRefs: string[] = [];
  const rootLevelScriptRefs: string[] = [];
  const refPattern = /(?:\.\.\/)?scripts\/([A-Za-z0-9_./-]+\.(?:mts|py|json))/g;

  for (const [scriptName, command] of Object.entries(pkg.scripts)) {
    for (const match of command.matchAll(refPattern)) {
      const relPath = match[1]!;
      if (!existsSync(path.join(scriptsDir, relPath))) {
        missingRefs.push(`${scriptName}: scripts/${relPath}`);
      }
      if ((relPath.endsWith(".mts") || relPath.endsWith(".py")) && !relPath.includes("/")) {
        rootLevelScriptRefs.push(`${scriptName}: scripts/${relPath}`);
      }
    }
  }

  assert.deepEqual(
    missingRefs,
    [],
    `package.json に実在しない scripts/ 参照があります: ${missingRefs.join(", ")}`,
  );
  assert.deepEqual(
    rootLevelScriptRefs,
    [],
    `package.json に scripts/ 直下を指す実行スクリプト参照が残っています: ${rootLevelScriptRefs.join(", ")}`,
  );
});

test("TC-03 (AC-02 / INV-C1): test:scripts と scripts/tsconfig.json は用途別サブディレクトリ配下の全テスト・全 .mts を網羅する", () => {
  const pkg = JSON.parse(readFileSync(path.join(repoRoot, "package.json"), "utf8")) as {
    scripts: Record<string, string>;
  };
  const tsconfig = JSON.parse(readFileSync(path.join(scriptsDir, "tsconfig.json"), "utf8")) as {
    include?: string[];
  };
  const allScriptFiles = collectScriptFiles(scriptsDir);
  const purposeSubdirs = readdirSync(scriptsDir, { withFileTypes: true })
    .filter(
      (entry) => entry.isDirectory() && entry.name !== "__pycache__" && entry.name !== "docs-okf",
    )
    .map((entry) => entry.name)
    .sort();
  const allTestFiles = allScriptFiles
    .filter((rel) => rel.endsWith(".test.mts"))
    .map((rel) => `scripts/${rel}`);
  const allMtsFiles = allScriptFiles.filter((rel) => rel.endsWith(".mts"));

  const testScriptsCmd = pkg.scripts["test:scripts"] ?? "";
  const testPatterns = testScriptsCmd
    .replace(/^node\s+--test\s+/, "")
    .split(/\s+/)
    .map((token) => token.replace(/^["']|["']$/g, ""))
    .filter((token) => token.startsWith("scripts/"));
  const testRegexes = testPatterns.map(globToRegExp);

  assert.ok(
    purposeSubdirs.length >= 1,
    "docs-okf 以外の用途別サブディレクトリが存在しないため test:scripts / tsconfig.json の網羅性を満たせません",
  );

  const uncoveredTests = allTestFiles.filter(
    (testFile) => !testRegexes.some((re) => re.test(testFile)),
  );

  assert.deepEqual(
    uncoveredTests,
    [],
    `package.json の test:scripts で実行対象外のテストがあります: ${uncoveredTests.join(", ")}`,
  );

  const includePatterns = tsconfig.include ?? [];
  const includeRegexes = includePatterns.map(globToRegExp);
  const uncoveredMts = allMtsFiles.filter(
    (mtsFile) => !includeRegexes.some((re) => re.test(mtsFile)),
  );

  assert.deepEqual(
    uncoveredMts,
    [],
    `scripts/tsconfig.json の include で型検査対象外の .mts があります: ${uncoveredMts.join(", ")}`,
  );
});

test("TC-04 (INV-C1): CI・Playwright・docs・.agents・backend テストの scripts/ 横断参照が移動後パスと整合する", () => {
  const allScriptFiles = collectScriptFiles(scriptsDir);

  // 1. .github/workflows/ci.yml の E2E / Storybook 変更検知正規表現が移動後パスに一致すること
  const ciContent = readFileSync(path.join(repoRoot, ".github", "workflows", "ci.yml"), "utf8");
  const e2eRegex = extractCiOutputRegex(ciContent, "run_e2e");
  const storybookRegex = extractCiOutputRegex(ciContent, "run_storybook");

  for (const basename of [
    "e2e-db.mts",
    "start-e2e-backend.mts",
    "generate-api-types.mts",
    "tool-runner.mts",
  ]) {
    const matches = findScriptPathsByBasename(allScriptFiles, basename);
    assert.equal(
      matches.length,
      1,
      `${basename} が scripts/ 配下に一意に存在しません（検出: ${matches.join(", ") || "なし"}）`,
    );
    const actualPath = matches[0]!;
    assert.ok(
      actualPath.split("/").length >= 3,
      `${basename} が用途別サブディレクトリへ移動されていません: ${actualPath}`,
    );
    assert.equal(
      e2eRegex.test(actualPath),
      true,
      `.github/workflows/ci.yml の run_e2e 正規表現が移動後パスに一致しません: ${actualPath}`,
    );
  }

  for (const basename of ["generate-api-types.mts", "tool-runner.mts"]) {
    const actualPath = findScriptPathsByBasename(allScriptFiles, basename)[0]!;
    assert.equal(
      storybookRegex.test(actualPath),
      true,
      `.github/workflows/ci.yml の run_storybook 正規表現が移動後パスに一致しません: ${actualPath}`,
    );
  }

  // 2. frontend/playwright.config.ts の start-e2e-backend.mts 参照が移動後の実在パスを指すこと
  const playwrightConfig = readFileSync(
    path.join(repoRoot, "frontend", "playwright.config.ts"),
    "utf8",
  );
  const pwMatches = [...playwrightConfig.matchAll(/\.\.\/scripts\/([A-Za-z0-9_./-]+\.mts)/g)].map(
    (m) => m[1]!,
  );
  assert.ok(
    pwMatches.length >= 1,
    "frontend/playwright.config.ts に scripts/ 参照が見つかりません",
  );
  for (const relPath of pwMatches) {
    assert.equal(
      existsSync(path.join(scriptsDir, relPath)),
      true,
      `frontend/playwright.config.ts の参照先が実在しません: scripts/${relPath}`,
    );
    assert.equal(
      relPath.includes("/"),
      true,
      `frontend/playwright.config.ts が scripts/ 直下を参照しています: scripts/${relPath}`,
    );
  }

  // 3. .agents/・docs/ の現行参照ドキュメント内の scripts/ パスが実在しサブディレクトリ配下であること
  const trackedDocFiles = [
    ".agents/references/scripts-catalog.md",
    ".agents/skills/docs-maintenance/SKILL.md",
    ".agents/skills/frontend-development/references/frontend-shared-ui.md",
    "docs/process/review-feedback-metrics.md",
  ];
  const brokenDocRefs: string[] = [];
  const rootLevelDocRefs: string[] = [];
  const docRefPattern = /scripts\/([A-Za-z0-9_./-]+\.(?:mts|py))/g;

  for (const docRelPath of trackedDocFiles) {
    const content = readFileSync(path.join(repoRoot, docRelPath), "utf8");
    for (const match of content.matchAll(docRefPattern)) {
      const relPath = match[1]!;
      if (ALLOWED_ROOT_FILES.has(relPath)) {
        continue;
      }
      if (!existsSync(path.join(scriptsDir, relPath))) {
        brokenDocRefs.push(`${docRelPath}: scripts/${relPath}`);
      }
      if (!relPath.includes("/")) {
        rootLevelDocRefs.push(`${docRelPath}: scripts/${relPath}`);
      }
    }
  }

  assert.deepEqual(
    brokenDocRefs,
    [],
    `ドキュメント・スキルに実在しない scripts/ 参照があります: ${brokenDocRefs.join(", ")}`,
  );
  assert.deepEqual(
    rootLevelDocRefs,
    [],
    `ドキュメント・スキルに scripts/ 直下を指す参照が残っています: ${rootLevelDocRefs.join(", ")}`,
  );

  // 4. backend/tests/ から動的ロードされる scripts/ 配下 Python スクリプトの参照が直下ハードコードのまま残っていないこと
  const backendTestFiles = [
    "backend/tests/infrastructure/test_application_import_contracts_checker.py",
    "backend/tests/infrastructure/test_dead_code_checker.py",
    "backend/tests/infrastructure/test_mutation_runner.py",
    "backend/tests/infrastructure/test_test_assertions_checker.py",
    "backend/tests/integration/test_application_cross_context_architecture.py",
    "backend/tests/test_check_glossary_sync.py",
  ];
  const staleBackendTestRefs: string[] = [];
  const pyDirectRefPattern = /\/\s*"scripts"\s*\/\s*"([^"/\\]+\.py)"/g;

  for (const testRelPath of backendTestFiles) {
    const content = readFileSync(path.join(repoRoot, testRelPath), "utf8");
    for (const match of content.matchAll(pyDirectRefPattern)) {
      staleBackendTestRefs.push(`${testRelPath}: scripts/${match[1]!}`);
    }
  }

  assert.deepEqual(
    staleBackendTestRefs,
    [],
    `backend/tests/ に scripts/ 直下を参照する Python スクリプトパスが残っています: ${staleBackendTestRefs.join(", ")}`,
  );
});

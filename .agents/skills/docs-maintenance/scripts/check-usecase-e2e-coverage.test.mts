import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { checkUsecaseE2eCoverage, isTargetSpecFile } from "./check-usecase-e2e-coverage.mts";

const DOC_A = "docs/pharmacy/01-organization/use-cases/02-store/fixture-a.md";
const DOC_B = "docs/pharmacy/01-organization/use-cases/02-store/fixture-b.md";

function writeFixture(root: string, rel: string, content: string): void {
  const absolute = path.join(root, rel);
  mkdirSync(path.dirname(absolute), { recursive: true });
  writeFileSync(absolute, content, "utf8");
}

function useCaseDoc(status: string): string {
  return [
    "---",
    "type: UseCase",
    "title: 検証用ユースケース",
    "description: 検証用ユースケースの説明",
    `status: ${status}`,
    "---",
    "",
    "# 検証用ユースケース",
    "",
  ].join("\n");
}

function specWithRefs(
  title: string,
  refs: string[],
  declaration = `test("${title}", async () => {});`,
): string {
  const bullets = refs.map((ref) => ` * - ${ref}`).join("\n");
  return [`/**`, ` * 対応ユースケース:`, bullets, ` */`, declaration, ""].join("\n");
}

function withRoot(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "usecase-e2e-coverage-"));
  try {
    writeFixture(
      root,
      ".agents/project/config/okf.config.json",
      JSON.stringify({
        bundleDir: "docs/pharmacy",
        rootIndexPath: "docs/pharmacy/index.md",
        targetDocs: [DOC_A, DOC_B],
        e2eDir: "frontend/e2e",
        e2eExcludedSpecs: ["health.spec.ts", "corporation-filters.spec.ts"],
      }),
    );
    run(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test("TC-01: 安定文書に対応する実行可能なE2Eがあれば通る", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, "frontend/e2e/example.spec.ts", specWithRefs("検証ケースA", [DOC_A]));
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

test("TC-01: 1つのE2Eから複数の文書を参照できる", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, DOC_B, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースAB", [DOC_A, DOC_B]),
    );
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

test("TC-02: 対応E2Eがない安定文書を示して失敗する", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const errors = checkUsecaseE2eCoverage({ root });
    assert.equal(errors.length, 1);
    assert.match(errors[0] ?? "", /対応するE2Eがありません/);
    assert.ok(errors[0]?.includes(DOC_A));
  });
});

test("TC-02: 存在しない参照先は参照元ケースとパスを示して失敗する", () => {
  withRoot((root) => {
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("壊れた参照ケース", ["docs/pharmacy/missing.md"]),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(
      errors.some((e) => e.includes("壊れた参照ケース") && e.includes("docs/pharmacy/missing.md")),
    );
  });
});

test("TC-02: スキップされたテストの参照は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test.skip("検証ケースA", async () => {});`),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("TC-02: スキップされたスイート内のテストは数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = [
      `test.describe.skip("検証スイート", () => {`,
      specWithRefs("検証ケースA", [DOC_A]),
      "});",
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("TC-03: draft文書はE2Eがなくても通る", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("draft"));
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

test("TC-03: 対象外ファイルの参照は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, "frontend/e2e/health.spec.ts", specWithRefs("検証ケースA", [DOC_A]));
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
    const excluded = ["health.spec.ts", "corporation-filters.spec.ts"];
    assert.equal(isTargetSpecFile("frontend/e2e/health.spec.ts", excluded), false);
    assert.equal(isTargetSpecFile("frontend/e2e/corporation-filters.spec.ts", excluded), false);
    assert.equal(isTargetSpecFile("frontend/e2e/example.spec.ts", excluded), true);
    assert.equal(isTargetSpecFile("frontend/e2e/auth-bootstrap.spec.ts", excluded), true);
  });
});

test("TC-03: 同名テストを取り違えず両方の文書を数える", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, DOC_B, useCaseDoc("stable"));
    writeFixture(root, "frontend/e2e/one.spec.ts", specWithRefs("同名ケース", [DOC_A]));
    writeFixture(root, "frontend/e2e/two.spec.ts", specWithRefs("同名ケース", [DOC_B]));
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

test("注記とテストの間にコードがある場合は結びつかない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = [
      `/**`,
      ` * 対応ユースケース:`,
      ` * - ${DOC_A}`,
      ` */`,
      `const helper = 1;`,
      `test("検証ケースA", async () => {});`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes("結びつかない")));
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("コメントアウトされた宣言を数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = [
      `/**`,
      ` * 対応ユースケース:`,
      ` * - ${DOC_A}`,
      ` */`,
      `// test("コメント済み", async () => {});`,
      `test.skip("検証ケースA", async () => {});`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("test.onlyの参照は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test.only("検証ケースA", async () => {});`),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("連鎖したスキップスイートを数えず、後続の有効テストは数える", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, DOC_B, useCaseDoc("stable"));
    const body = [
      `test.describe.serial.skip("検証スイート", () => {`,
      specWithRefs("検証ケースA", [DOC_A]),
      "});",
      specWithRefs("検証ケースB", [DOC_B], `test("検証ケースB", async ({ page }) => {});`),
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
    assert.ok(!errors.some((e) => e.includes(DOC_B)));
  });
});

test("バッククォート付きの参照パスを数える", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = [
      `/**`,
      ` * 対応ユースケース:`,
      ` * - \`${DOC_A}\``,
      ` */`,
      `test("検証ケースA", async () => {});`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

test("テストに結びつかない注記は失敗する", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = specWithRefs("検証ケースA", [DOC_A]).replace(
      `test("検証ケースA", async () => {});`,
      "",
    );
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes("結びつかない")));
  });
});

test("docs/ 以外の bundleDir でも通常・バッククォート付き参照を抽出し、URL 内パスは誤認しない", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "usecase-e2e-custom-bundle-"));
  try {
    const docPlain = "handbook/domain/01-core/use-cases/example.md";
    const docQuoted = "handbook/domain/01-core/use-cases/quoted.md";
    const docMissing = "handbook/domain/01-core/use-cases/missing.md";
    writeFixture(
      root,
      ".agents/project/config/okf.config.json",
      JSON.stringify({
        bundleDir: "handbook/domain",
        rootIndexPath: "handbook/domain/index.md",
        targetDocs: [docPlain, docQuoted, docMissing],
        e2eDir: "tests/e2e",
        e2eExcludedSpecs: [],
      }),
    );
    writeFixture(root, docPlain, useCaseDoc("stable"));
    writeFixture(root, docQuoted, useCaseDoc("stable"));
    writeFixture(root, docMissing, useCaseDoc("stable"));
    writeFixture(
      root,
      "tests/e2e/example.spec.ts",
      [
        "/**",
        " * 対応ユースケース:",
        ` * - ${docPlain}`,
        ` * - \`${docQuoted}\``,
        " * - https://example.com/handbook/domain/fake.md",
        " */",
        `test("独自bundleDir検証", async () => {});`,
        "",
      ].join("\n"),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.deepEqual(errors, [`安定版ユースケースに対応するE2Eがありません: ${docMissing}`]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("メタ文字入り・正規化前 bundleDir と URL 変種・バックスラッシュを正しく判定する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "usecase-e2e-regex-edge-"));
  try {
    const docMeta = "docs.v2/a+b/use-cases/case.md";
    const docMissing = "docs.v2/a+b/use-cases/missing.md";
    writeFixture(
      root,
      ".agents/project/config/okf.config.json",
      JSON.stringify({
        bundleDir: "./docs.v2/a+b/",
        rootIndexPath: "docs.v2/a+b/index.md",
        targetDocs: [docMeta, docMissing],
        e2eDir: "tests/e2e",
        e2eExcludedSpecs: [],
      }),
    );
    writeFixture(root, docMeta, useCaseDoc("stable"));
    writeFixture(root, docMissing, useCaseDoc("stable"));
    writeFixture(
      root,
      "tests/e2e/edge.spec.ts",
      [
        "/**",
        ` * 対応ユースケース:${docMeta}`,
        " * - https://example.com?ref=docs.v2/a+b/use-cases/fake-q.md",
        " * - https://example.com#docs.v2/a+b/use-cases/fake-h.md",
        " * - https://example.com/`docs.v2/a+b/use-cases/fake-b.md`",
        " * - " + "C" + ":\\repo\\docs.v2/a+b/use-cases/fake-w.md",
        " */",
        `test("メタ文字境界検証", async () => {});`,
        "",
      ].join("\n"),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.deepEqual(errors, [`安定版ユースケースに対応するE2Eがありません: ${docMissing}`]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

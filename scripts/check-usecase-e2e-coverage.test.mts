import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { checkUsecaseE2eCoverage, isTargetSpecFile, parseSpecTestRefs } from "./check-usecase-e2e-coverage.mts";

const DOC_A =
  "docs/pharmacy/01-organization/use-cases/02-store/fixture-a.md";
const DOC_B =
  "docs/pharmacy/01-organization/use-cases/02-store/fixture-b.md";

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
  declaration = `test("${title}", async ({ page }) => { await page.goto("/"); });`,
): string {
  const bullets = refs.map((ref) => ` * - ${ref}`).join("\n");
  return [`/**`, ` * 対応ユースケース:`, bullets, ` */`, declaration, ""].join("\n");
}

function withRoot(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "usecase-e2e-coverage-"));
  try {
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
    assert.ok(errors.some((e) => e.includes("壊れた参照ケース") && e.includes("docs/pharmacy/missing.md")));
  });
});

test("TC-02: スキップされたテストの参照は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test.skip("検証ケースA", async ({ page }) => { await page.goto("/"); });`),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
  });
});

test("TC-02: 空のE2Eテストの参照は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test("検証ケースA", async () => {});`),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes(DOC_A) && e.includes("対応するE2Eがありません")));
    assert.ok(errors.some((e) => e.includes("参照はありますが実行対象外です")));
  });
});

test("TC-02: 式本体のE2Eテストを数え、宣言外の関数本体は数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test("検証ケースA", () => expect(true).toBe(true));`),
    );
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });

  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(
      root,
      "frontend/e2e/example.spec.ts",
      specWithRefs(
        "検証ケースA",
        [DOC_A],
        `test("検証ケースA", callback);\nconst later = () => { expect(true).toBe(true); };`,
      ),
    );
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((error) => error.includes(DOC_A) && error.includes("対応するE2Eがありません")));
  });
});

test("正規表現のtest呼び出しはE2E宣言として数えない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    const body = [
      `/**`,
      ` * 対応ユースケース:`,
      ` * - ${DOC_A}`,
      ` */`,
      `const matched = /example/.test("example");`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes("テストに結びつかない")));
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
    assert.equal(isTargetSpecFile("frontend/e2e/health.spec.ts"), false);
    assert.equal(isTargetSpecFile("frontend/e2e/corporation-filters.spec.ts"), false);
    assert.equal(isTargetSpecFile("frontend/e2e/example.spec.ts"), true);
    assert.equal(isTargetSpecFile("frontend/e2e/auth-bootstrap.spec.ts"), true);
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
      `test("検証ケースA", async ({ page }) => { await page.goto("/"); });`,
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
      `// test("コメント済み", async ({ page }) => { await page.goto("/"); });`,
      `test.skip("検証ケースA", async ({ page }) => { await page.goto("/"); });`,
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
      specWithRefs("検証ケースA", [DOC_A], `test.only("検証ケースA", async ({ page }) => { await page.goto("/"); });`),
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
      specWithRefs("検証ケースB", [DOC_B], `test("検証ケースB", async ({ page }) => { await page.goto("/"); });`),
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
      " * - `" + DOC_A + "`",
      ` */`,
      `test("検証ケースA", async ({ page }) => { await page.goto("/"); });`,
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
      `test("検証ケースA", async ({ page }) => { await page.goto("/"); });`,
      "",
    );
    writeFixture(root, "frontend/e2e/example.spec.ts", body);
    const errors = checkUsecaseE2eCoverage({ root });
    assert.ok(errors.some((e) => e.includes("結びつかない")));
  });
});

test("AC-01: コメントアウト注記・空テスト・正規表現の.test(をカバー扱いにしない", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    // 注記自体が // でコメントアウトされ、続くテストも空
    const commented = [
      `// /**`,
      `//  * 対応ユースケース:`,
      `//  * - ${DOC_A}`,
      `//  */`,
      `test("検証ケースA", async () => {});`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", commented);
    assert.ok(checkUsecaseE2eCoverage({ root }).some((e) => e.includes(DOC_A)));
  });
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    // 正規表現の .test( をテスト宣言と取り違えない
    const regexOnly = [
      `/**`,
      ` * 対応ユースケース:`,
      ` * - ${DOC_A}`,
      ` */`,
      `const matched = /検証/.test("検証ケースA", async () => {});`,
      `void matched;`,
      "",
    ].join("\n");
    writeFixture(root, "frontend/e2e/example.spec.ts", regexOnly);
    assert.ok(checkUsecaseE2eCoverage({ root }).some((e) => e.includes(DOC_A)));
  });
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    // 注記は正規でも空テストはカバーにならない
    writeFixture(root, "frontend/e2e/example.spec.ts",
      specWithRefs("検証ケースA", [DOC_A], `test("検証ケースA", async () => {});`));
    assert.ok(checkUsecaseE2eCoverage({ root }).some((e) => e.includes(DOC_A)));
  });
});

test("AC-02: 本体のあるE2Eは従来どおりカバーとして通る", () => {
  withRoot((root) => {
    writeFixture(root, DOC_A, useCaseDoc("stable"));
    writeFixture(root, "frontend/e2e/example.spec.ts", specWithRefs("検証ケースA", [DOC_A]));
    assert.deepEqual(checkUsecaseE2eCoverage({ root }), []);
  });
});

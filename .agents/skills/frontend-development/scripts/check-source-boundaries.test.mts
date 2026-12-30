import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { checkSharedUiLayout, checkSourceFile } from "./check-source-boundaries.mts";

const SCRIPT_PATH = fileURLToPath(new URL("./check-source-boundaries.mts", import.meta.url));
const REPO_ROOT = path.resolve(import.meta.dirname, "../../../../");
const sourceRoot = path.resolve(REPO_ROOT, "frontend/src");

test("エイリアスと相対パスで同じ禁止レイヤーを検出する", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.tsx");
  const code = [
    'import type { TaskItem } from "@/features/tasks/tasksApi";',
    'export * from "../../../app/page";',
    "export const load = () => import(`../../lib/api/apiClient`);",
    'type Status = import("../../components/status-card/StatusCard").StatusCardProps;',
    'const direct = require("../../../features/tasks/tasksApi");',
    'export * from "@//features/tasks/tasksApi";',
    'import { other } from "@/shared/ui/alert/Alert";',
    'const label = "@/features/tasks/tasksApi";',
  ].join("\n");

  const issues = checkSourceFile(sourceRoot, file, code);

  assert.deepEqual(
    issues.map(({ line }) => line),
    [1, 2, 3, 4, 5, 6],
  );
  assert.ok(issues.every(({ message }) => message.includes("依存方向")));
});

test("共有コンポーネントと機能から内部 UI への参照を拒否する", () => {
  const cases: [string, string][] = [
    ["shared/components/card/Card.tsx", "../../ui/internal/mergeDescribedBy"],
    ["features/tasks/module.ts", "../../shared/ui/internal/mergeDescribedBy"],
    ["app/page.tsx", "@/shared/ui/internal/mergeDescribedBy"],
  ];

  for (const [file, target] of cases) {
    const issues = checkSourceFile(
      sourceRoot,
      path.join(sourceRoot, file),
      `export * from ${JSON.stringify(target)};`,
    );
    assert.equal(issues.length, 1, file);
    assert.match(issues[0]?.message ?? "", /依存方向/);
  }
});

test("直接・名前付きの StyleX 定義とトークンの非相対参照を検出する", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.tsx");
  const code = [
    'import * as css from "@stylexjs/stylex";',
    'import { create as defineStyles } from "@stylexjs/stylex";',
    'import { tokens } from "@/shared/styles/tokens.stylex";',
    "const a = css.create({});",
    'const b = css["create"]({});',
    "const c = defineStyles({});",
    "function local(css: { create(): void }) { css.create(); }",
  ].join("\n");

  const issues = checkSourceFile(sourceRoot, file, code);

  assert.deepEqual(
    issues.map(({ line }) => line),
    [3, 4, 5, 6],
  );
  assert.match(issues[0]?.message ?? "", /相対パス/);
  assert.ok(issues.slice(1).every(({ message }) => message.includes("*.styles.ts")));
});

test("正規のスタイルファイルと検証用スタイルを許可する", () => {
  const code = [
    'import * as stylex from "@stylexjs/stylex";',
    'import { tokens } from "../../styles/tokens.stylex";',
    "export const styles = stylex.create({ button: { color: tokens.text } });",
  ].join("\n");

  for (const name of ["Button.styles.ts", "Button.test.tsx", "Button.stories.tsx"]) {
    const file = path.join(sourceRoot, "shared/ui/button", name);
    assert.deepEqual(checkSourceFile(sourceRoot, file, code), []);
  }
});

test("stylex.create() 内の生カラーコード直書きを検出し、tokens.stylex.ts やテストは許可する", () => {
  const stylesCode = [
    'import * as stylex from "@stylexjs/stylex";',
    "export const styles = stylex.create({",
    '  card: { borderColor: "#d9e2ec", color: "rgb(0, 0, 0)", bg: `hsla(0, 0%, 100%, 0.5)` },',
    "});",
    'const themeMeta = { themeColor: "#FFFFFF" };',
    "void themeMeta;",
  ].join("\n");

  const prodFile = path.join(sourceRoot, "features/staff/Panel.tsx");
  const issues = checkSourceFile(sourceRoot, prodFile, stylesCode);
  assert.deepEqual(
    issues.map(({ line }) => line),
    [3, 3, 3],
  );
  assert.ok(issues.every(({ message }) => message.includes("生カラーコード")));

  const tokensFile = path.join(sourceRoot, "shared/styles/tokens.stylex.ts");
  assert.deepEqual(checkSourceFile(sourceRoot, tokensFile, stylesCode), []);

  const testFile = path.join(sourceRoot, "shared/ui/button/Button.test.tsx");
  assert.deepEqual(checkSourceFile(sourceRoot, testFile, stylesCode), []);
});

test("共有 UI の 1 部品 1 ディレクトリ構成規約の違反と正規構成を判定する", () => {
  const validFiles = [
    path.join(sourceRoot, "shared/ui/agent.test-utils.ts"),
    path.join(sourceRoot, "shared/ui/internal/hasRenderableNode.ts"),
    path.join(sourceRoot, "shared/ui/button/Button.tsx"),
    path.join(sourceRoot, "shared/ui/button/Button.styles.ts"),
    path.join(sourceRoot, "shared/ui/button/Button.stories.tsx"),
    path.join(sourceRoot, "shared/ui/button/Button.stories.styles.ts"),
    path.join(sourceRoot, "shared/ui/button/Button.test.tsx"),
    path.join(sourceRoot, "shared/components/status-card/StatusCard.tsx"),
    path.join(sourceRoot, "shared/components/status-card/StatusCard.styles.ts"),
    path.join(sourceRoot, "shared/components/status-card/StatusCard.stories.tsx"),
    path.join(sourceRoot, "shared/components/status-card/StatusCard.test.tsx"),
  ];
  assert.deepEqual(checkSharedUiLayout(sourceRoot, validFiles), []);

  const invalidFiles = [
    path.join(sourceRoot, "shared/ui/Helper.tsx"),
    path.join(sourceRoot, "shared/ui/badge/Badge.tsx"),
    path.join(sourceRoot, "shared/ui/badge/Badge.styles.ts"),
    path.join(sourceRoot, "shared/ui/badge/extra.ts"),
    path.join(sourceRoot, "shared/components/card/nested/Card.tsx"),
  ];
  const issues = checkSharedUiLayout(sourceRoot, invalidFiles);
  assert.equal(issues.length, 5);
  assert.ok(issues.some((i) => i.file === "shared/ui/Helper.tsx"));
  assert.ok(issues.some((i) => i.message.includes("Badge.stories.tsx")));
  assert.ok(issues.some((i) => i.message.includes("Badge.test.tsx")));
  assert.ok(issues.some((i) => i.file === "shared/ui/badge/extra.ts"));
  assert.ok(issues.some((i) => i.file === "shared/components/card/nested/Card.tsx"));
});

test("TC-04: カスタム設定の境界ルールと不正・欠落設定拒否を検証する", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "boundaries-test-"));
  try {
    const customConfig = {
      resolveFrom: "frontend/package.json",
      sourceRoot: "pkg/src",
      tokensFile: "ui/tokens.stylex.ts",
      sharedUiDirs: ["ui/primitives"],
      internalSubdir: "private",
      rules: [{ sources: ["ui/primitives"], forbidden: ["domain"] }],
    };
    const file = path.join(root, "pkg/src/ui/primitives/btn/Btn.tsx");
    const issues = checkSourceFile(
      path.join(root, "pkg/src"),
      file,
      'import { x } from "@/domain/model";\n',
      {
        rules: customConfig.rules,
        sharedUiDirs: customConfig.sharedUiDirs,
        tokensFile: customConfig.tokensFile,
        resolveFromPath: path.join(REPO_ROOT, "frontend/package.json"),
      },
    );
    assert.equal(issues.length, 1);
    assert.match(issues[0]?.message ?? "", /依存方向/);

    // 設定欠落・不正 JSON・パストラバーサルは CLI で非ゼロ終了
    const missing = spawnSync(
      process.execPath,
      [SCRIPT_PATH, "--root", root, "--config", ".agents/project/config/missing.json"],
      { encoding: "utf8" },
    );
    assert.equal(missing.status, 1);
    assert.ok(missing.stderr.length > 0);

    mkdirSync(path.join(root, ".agents/project/config"), { recursive: true });
    writeFileSync(path.join(root, ".agents/project/config/broken.json"), "{ invalid", "utf8");
    const broken = spawnSync(
      process.execPath,
      [SCRIPT_PATH, "--root", root, "--config", ".agents/project/config/broken.json"],
      { encoding: "utf8" },
    );
    assert.equal(broken.status, 1);
    assert.ok(broken.stderr.length > 0);

    writeFileSync(
      path.join(root, ".agents/project/config/escape.json"),
      JSON.stringify({ ...customConfig, sourceRoot: "../escape" }),
      "utf8",
    );
    const escaped = spawnSync(
      process.execPath,
      [SCRIPT_PATH, "--root", root, "--config", ".agents/project/config/escape.json"],
      { encoding: "utf8" },
    );
    assert.equal(escaped.status, 1);
    assert.ok(escaped.stderr.length > 0);

    // 実リポジトリの --root / --config 指定 CLI 正常系が終了コード 0 になること
    const okCli = spawnSync(
      process.execPath,
      [
        SCRIPT_PATH,
        "--root",
        REPO_ROOT,
        "--config",
        ".agents/project/config/boundaries.config.json",
      ],
      { encoding: "utf8" },
    );
    assert.equal(okCli.status, 0, okCli.stderr);

    // internalSubdir の複数階層・途中 ".."・通常ファイル sourceRoot・不在 resolveFrom を拒否する
    writeFileSync(path.join(root, "source-file.ts"), "export const x = 1;\n", "utf8");
    mkdirSync(path.join(root, "pkg/src"), { recursive: true });
    for (const [idx, badCfg] of [
      { ...customConfig, internalSubdir: "internal/sub" },
      { ...customConfig, sourceRoot: "foo/../bar" },
      { ...customConfig, sourceRoot: "source-file.ts" },
      { ...customConfig, resolveFrom: "missing/package.json" },
      { ...customConfig, resolveFrom: "pkg/src" },
    ].entries()) {
      const rel = `.agents/project/config/bad-boundary-${idx}.json`;
      writeFileSync(path.join(root, rel), JSON.stringify(badCfg), "utf8");
      const res = spawnSync(process.execPath, [SCRIPT_PATH, "--root", root, "--config", rel], {
        encoding: "utf8",
      });
      assert.equal(res.status, 1, rel);
      assert.ok(res.stderr.length > 0, rel);
    }
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
});

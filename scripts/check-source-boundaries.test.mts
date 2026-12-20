import assert from "node:assert/strict";
import path from "node:path";
import { test } from "node:test";
import {
  checkSharedUiLayout,
  checkSourceFile,
} from "../frontend/scripts/check-source-boundaries.mts";

const sourceRoot = path.resolve("frontend/src");

test("エイリアスと相対パスで同じ禁止レイヤーを検出する", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.tsx");
  const code = [
    'import type { TaskItem } from "@/features/tasks/tasksApi";',
    'export * from "../../../app/page";',
    'export const load = () => import(`../../lib/api/apiClient`);',
    'type Status = import("../../components/status-card/StatusCard").StatusCardProps;',
    'const direct = require("../../../features/tasks/tasksApi");',
    'export * from "@//features/tasks/tasksApi";',
    'import { other } from "@/shared/ui/alert/Alert";',
    'const label = "@/features/tasks/tasksApi";',
  ].join("\n");

  const issues = checkSourceFile(sourceRoot, file, code);

  assert.deepEqual(issues.map(({ line }) => line), [1, 2, 3, 4, 5, 6]);
  assert.ok(issues.every(({ message }) => message.includes("依存方向")));
});

test("共有コンポーネントと機能から内部 UI への参照を拒否する", () => {
  const cases: [string, string][] = [
    ["shared/components/card/Card.tsx", "../../ui/internal/mergeDescribedBy"],
    ["features/tasks/module.ts", "../../shared/ui/internal/mergeDescribedBy"],
    ["app/page.tsx", "@/shared/ui/internal/mergeDescribedBy"],
  ];

  for (const [file, target] of cases) {
    const issues = checkSourceFile(sourceRoot, path.join(sourceRoot, file), `export * from ${JSON.stringify(target)};`);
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
    'const a = css.create({});',
    'const b = css["create"]({});',
    'const c = defineStyles({});',
    'function local(css: { create(): void }) { css.create(); }',
    'const { create: extractedCreate } = css;',
    'const styleFactory = extractedCreate;',
    'const d = styleFactory({});',
  ].join("\n");

  const issues = checkSourceFile(sourceRoot, file, code);

  assert.deepEqual(issues.map(({ line }) => line), [3, 4, 5, 6, 10]);
  assert.match(issues[0]?.message ?? "", /相対パス/);
  assert.ok(issues.slice(1).every(({ message }) => message.includes("*.styles.ts")));
});

test("式を含む動的importテンプレートも禁止レイヤーを検査する", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.tsx");
  const code =
    "export const load = (name: string) => import(" +
    String.fromCharCode(96) +
    "@/features/" +
    String.fromCharCode(36) +
    "{name}/tasksApi" +
    String.fromCharCode(96) +
    ");";
  const issues = checkSourceFile(sourceRoot, file, code);
  assert.equal(issues.length, 1);
  assert.match(issues[0]?.message ?? "", /依存方向/);
});

test("可変import先は静的解決せず、禁止パスの部分セグメントも検出する", () => {
  const file = path.join(sourceRoot, "features/staff/Panel.tsx");
  const code = [
    'let mutablePath = "@/shared/ui/internal/Panel";',
    'mutablePath = "@/features/staff/Panel";',
    "const loadMutable = () => import(mutablePath);",
    'const loadPrefix = (name: string) => import("@/shared/ui/inte" + name);',
  ].join("\n");
  const issues = checkSourceFile(sourceRoot, file, code);
  assert.equal(issues.length, 2);
  assert.ok(issues.every(({ message }) => message.includes("依存方向")));
});

test("正規のスタイルファイルと検証用スタイルを許可する", () => {
  const code = [
    'import * as stylex from "@stylexjs/stylex";',
    'import { tokens } from "../../styles/tokens.stylex";',
    'export const styles = stylex.create({ button: { color: tokens.text } });',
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

test("AC-01: 動的importのテンプレート・連結・変数とStyleX別名で迂回できない", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.tsx");
  const code = [
    "export const a = () => import(`@/features/tasks/${name}`);",
    'export const b = () => import("../../../features/" + name);',
    'const target = "@/features/tasks/tasksApi";',
    "export const c = () => import(target);",
    "export const d = () => import(unknownTarget);",
    'import * as stylex from "@stylexjs/stylex";',
    "const sx = stylex;",
    'const e = sx.create({ card: { color: "#ffffff" } });',
    "const { create } = stylex;",
    'const f = create({ card: { color: "#000000" } });',
    "const make = stylex.create;",
    'const g = make({ card: { color: "#123456" } });',
    'const h = stylex["cre" + "ate"]({ card: { color: "#654321" } });',
  ].join("\n");
  const issues = checkSourceFile(sourceRoot, file, code);
  const lines = issues.map(({ line }) => line);
  for (const line of [1, 2, 4, 5, 8, 10, 12, 13]) {
    assert.ok(lines.includes(line), `line ${line}: ${JSON.stringify(issues)}`);
  }
});

test("AC-02: 静的な正規参照と相対StyleX参照は従来どおり通る", () => {
  const file = path.join(sourceRoot, "shared/ui/button/Button.styles.ts");
  const code = [
    'import * as stylex from "@stylexjs/stylex";',
    'import { tokens } from "../../styles/tokens.stylex";',
    "export const styles = stylex.create({ button: { color: tokens.text } });",
    'export const load = () => import("../alert/Alert");',
  ].join("\n");
  assert.deepEqual(checkSourceFile(sourceRoot, file, code), []);
});

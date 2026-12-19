import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import {
  checkContractTable,
  checkReferences,
  detectMutations,
  loadFixture,
  runTrial,
  validateFixture,
  type TrialItem,
} from "./tenant-access-pilot-trial.mts";

const root = path.resolve(import.meta.dirname, "..");

const itemA1: TrialItem = {
  id: "A1",
  area: "認可",
  spec: {
    file: "docs/pharmacy/01-organization/tenant-access.md",
    quote: "最後の有効な1名に対する権限剥奪・降格・アカウント停止は拒否する",
  },
  expected: "最後の法人管理者の降格・権限剥奪・アカウント停止を拒否する",
  test: {
    file: "backend/tests/integration/test_tenant_corp_viewer_api.py",
    name: "test_last_corporation_admin_protection_on_demote_revoke_and_deactivate",
  },
  mutation: {
    quote: "最後の有効な1名に対する権限剥奪・降格・アカウント停止は許可する",
    description: "拒否を許可にずらす",
  },
};

const itemS1: TrialItem = {
  id: "S1",
  area: "状態遷移",
  spec: {
    file: "docs/pharmacy/01-organization/tenant-access.md",
    quote: "オプションが無効または未契約の場合、その店舗はログイン後の選択対象から外し、店舗画面・API への直接アクセスも拒否する",
  },
  expected: "閲覧オプション無効の閉店・休止店舗は選択対象外かつ直接アクセス拒否",
  test: {
    file: "backend/tests/integration/test_tenant_store_access_api.py",
    name: "test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards",
  },
  mutation: {
    quote: "オプションが無効または未契約の場合、その店舗はログイン後の選択対象から外し、店舗画面・API への直接アクセスも許可する",
    description: "拒否を許可にずらす",
  },
};

test("AC-01: 契約表の仕様引用が原文と一致する", () => {
  assert.deepEqual(checkContractTable([itemA1, itemS1], root), {
    passed: ["A1", "S1"],
    failed: [],
  });
});

test("AC-02: 仕様ずらし変異を全件検出する", () => {
  assert.deepEqual(detectMutations([itemA1, itemS1], root), {
    detected: ["A1", "S1"],
    missed: [],
  });
});

test("AC-02: テスト参照を全件解決する", () => {
  assert.deepEqual(checkReferences([itemA1, itemS1], root), {
    resolved: ["A1", "S1"],
    missing: [],
  });
});

test("AC-02: 変異が原文と同一の不正フィクスチャを拒否する", () => {
  assert.throws(
    () =>
      detectMutations(
        [{ ...itemA1, mutation: { quote: itemA1.spec.quote, description: "同一" } }],
        root,
      ),
    /不正フィクスチャ/,
  );
});

test("AC-03: 試行結果が決定的で6件を数える", () => {
  const first = runTrial(root);
  assert.equal(first.total, 6);
  assert.deepEqual(runTrial(root), first);
});

test("AC-01: 存在しない仕様引用を欠落として報告する", () => {
  assert.deepEqual(
    checkContractTable(
      [{ ...itemA1, id: "X99", spec: { ...itemA1.spec, quote: "存在しない引用文言xyz" } }],
      root,
    ),
    { passed: [], failed: ["X99"] },
  );
});

test("AC-02: 存在しないテスト参照を欠落として報告する", () => {
  assert.deepEqual(
    checkReferences(
      [
        {
          ...itemA1,
          id: "X99",
          test: { file: "backend/tests/integration/test_nonexistent_api.py", name: "test_nonexistent" },
        },
      ],
      root,
    ),
    { resolved: [], missing: ["X99"] },
  );
});

test("AC-02: 改名・コメントアウトされた参照を欠落として報告する", () => {
  const work = mkdtempSync(path.join(os.tmpdir(), "pilot-"));
  try {
    writeFileSync(path.join(work, "test_renamed.py"), `def ${itemA1.test.name}_v2():\n    pass\n`);
    writeFileSync(path.join(work, "test_commented.py"), `# def ${itemA1.test.name}():\n`);
    assert.deepEqual(
      checkReferences(
        [
          { ...itemA1, id: "R1", test: { file: "test_renamed.py", name: itemA1.test.name } },
          { ...itemA1, id: "R2", test: { file: "test_commented.py", name: itemA1.test.name } },
        ],
        work,
      ),
      { resolved: [], missing: ["R1", "R2"] },
    );
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

test("AC-02: 引用が重複して残る場合は見逃しとして報告する", () => {
  const work = mkdtempSync(path.join(os.tmpdir(), "pilot-"));
  try {
    writeFileSync(path.join(work, "spec.md"), `${itemA1.spec.quote}\n${itemA1.spec.quote}\n`);
    assert.deepEqual(detectMutations([{ ...itemA1, spec: { file: "spec.md", quote: itemA1.spec.quote } }], work), {
      detected: [],
      missed: ["A1"],
    });
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

test("AC-02: ID重複のフィクスチャを拒否する", () => {
  assert.throws(() => validateFixture([itemA1, { ...itemS1, id: "A1" }]), /IDが重複/);
});

test("AC-02: 分類が偏ったフィクスチャを拒否する", () => {
  assert.throws(() => validateFixture([itemA1, { ...itemS1, area: "認可" }]), /分類 状態遷移 が0件/);
});

test("AC-03: 対象0件の試行を異常終了する", () => {
  const work = mkdtempSync(path.join(os.tmpdir(), "pilot-"));
  try {
    mkdirSync(path.join(work, "scripts"), { recursive: true });
    writeFileSync(path.join(work, "scripts", "tenant-access-pilot-fixtures.json"), "[]");
    assert.throws(() => runTrial(work), /試行対象が0件/);
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

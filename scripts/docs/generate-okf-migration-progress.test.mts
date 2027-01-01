import assert from "node:assert/strict";
import { test } from "node:test";
import { resolveSourceTarget } from "./docs-okf.mts";
import {
  computeProgressFrom,
  type E2ECoverage,
  type FileSnapshot,
  isProgressUpToDate,
  type MigrationRegistry,
  renderProgress,
  type SourceResolver,
  validateRegistry,
} from "./generate-okf-migration-progress.mts";

// 正準の解決規則をそのまま使う。fixtures は文書相対パスだけで、
// 非修飾名（外部資料名）以外は fs に触れない。
const resolve: SourceResolver = (fromRel, resource) =>
  resolveSourceTarget("memory-test-root", fromRel, resource);

const files = new Map<string, FileSnapshot>([
  [
    "docs/pharmacy/02-reference/medicine-catalog.md",
    { exists: true, content: "---\ntype: DomainModel\nstatus: stable\nsources: []\n---\n" },
  ],
  ["docs/pharmacy/03-patient-coverage/patient.md", { exists: true, content: "本文のみ" }],
  [
    "docs/pharmacy/04-prescription-dispensing/dispensing.md",
    {
      exists: true,
      content:
        "---\ntype: DomainModel\nstatus: draft\nsources:\n  - just-a-string\n  - resource: 外部資料名\n---\n",
    },
  ],
  [
    "docs/pharmacy/04-prescription-dispensing/prescription.md",
    { exists: true, content: "---\ntype: DomainModel\nstatus: stable\nsources: []\n---\n" },
  ],
  [
    "docs/pharmacy/05-pharmaceutical-care/care-event.md",
    {
      exists: true,
      content:
        "---\ntype: UseCase\nstatus: stable\nsources:\n  resource: ../04-prescription-dispensing/prescription.md\n---\n",
    },
  ],
  [
    "docs/pharmacy/07-reimbursement-billing/reimbursement.md",
    { exists: true, content: "---\ntype: UseCase\nstatus: stable\nsources: []\n---\n" },
  ],
]);

const e2e: E2ECoverage = {
  covered: new Set(["docs/pharmacy/05-pharmaceutical-care/care-event.md"]),
  referencedOnly: new Set(["docs/pharmacy/07-reimbursement-billing/reimbursement.md"]),
};

function registry(): MigrationRegistry {
  return {
    areas: [
      {
        area: "02-reference",
        status: "確定",
        docs: ["docs/pharmacy/02-reference/medicine-catalog.md"],
      },
      {
        area: "03-patient-coverage",
        status: "未確定",
        docs: ["docs/pharmacy/03-patient-coverage/patient.md"],
      },
      {
        area: "04-prescription-dispensing",
        status: "確定",
        docs: ["docs/pharmacy/04-prescription-dispensing/dispensing.md"],
      },
      {
        area: "05-pharmaceutical-care",
        status: "確定",
        docs: ["docs/pharmacy/05-pharmaceutical-care/care-event.md"],
      },
      { area: "06-home-care", status: "確定", docs: [] },
      {
        area: "07-reimbursement-billing",
        status: "確定",
        docs: ["docs/pharmacy/07-reimbursement-billing/reimbursement.md"],
      },
    ],
  };
}

function progress() {
  return computeProgressFrom(registry(), files, e2e, resolve);
}

test("AC-02: 未確定・0件・途中・済みを混同せず表示する", () => {
  const byId = new Map(progress().map((area) => [area.area, area]));
  assert.equal(byId.get("02-reference")?.state, "移行済み");
  assert.equal(byId.get("03-patient-coverage")?.state, "未確定");
  assert.equal(byId.get("04-prescription-dispensing")?.state, "移行途中");
  assert.equal(byId.get("05-pharmaceutical-care")?.state, "移行済み");
  assert.equal(byId.get("06-home-care")?.state, "対象0件");
  assert.equal(byId.get("07-reimbursement-billing")?.state, "移行途中");
  assert.equal(byId.get("02-reference")?.done, 1);
});

test("AC-02: 2回生成して出力が一致する", () => {
  const first = renderProgress(progress());
  assert.ok(first.includes("02-reference"));
  assert.equal(renderProgress(progress()), first);
});

test("AC-01: 文書型ごとの完了条件と除外条件が記載される", () => {
  const output = renderProgress(progress());
  assert.ok(output.includes("UseCase"));
  assert.ok(output.includes("stable"));
  assert.ok(output.includes("resource"));
  assert.ok(output.includes("README"));
});

test("AC-03: 不足要件ごとに未完了理由を区別する", () => {
  const byId = new Map(progress().map((area) => [area.area, area]));
  const reasons03 = byId.get("03-patient-coverage")?.undone[0]?.reasons ?? [];
  assert.ok(reasons03.some((reason) => reason.includes("未確定")));
  const reasons04 = byId.get("04-prescription-dispensing")?.undone[0]?.reasons ?? [];
  assert.ok(reasons04.some((reason) => reason.includes("stable")));
  assert.ok(reasons04.some((reason) => reason.includes("マッピング")));
  assert.ok(!reasons04.some((reason) => reason.includes("外部資料名")));
  const reasons07 = byId.get("07-reimbursement-billing")?.undone[0]?.reasons ?? [];
  assert.ok(reasons07.some((reason) => reason.includes("実行対象外")));
  assert.ok(reasons07.some((reason) => reason.includes("DomainModel")));
});

test("AC-03: 正準形式の単一マッピングと文書相対解決を読む", () => {
  const byId = new Map(progress().map((area) => [area.area, area]));
  assert.equal(byId.get("05-pharmaceutical-care")?.state, "移行済み");
});

test("AC-03: 重複登録のフィクスチャを拒否する", () => {
  assert.throws(
    () =>
      validateRegistry({
        areas: [
          {
            area: "02-reference",
            status: "確定",
            docs: ["docs/pharmacy/02-reference/medicine-catalog.md"],
          },
          {
            area: "03-patient-coverage",
            status: "確定",
            docs: ["docs/pharmacy/02-reference/medicine-catalog.md"],
          },
        ],
      }),
    /重複/,
  );
});

test("CRLF改行で保存された進捗文書でも内容が一致すれば最新と判定し、差分があれば不一致とする", () => {
  const expected = renderProgress(progress());
  const crlfCurrent = expected.replaceAll("\n", "\r\n");
  assert.equal(isProgressUpToDate(crlfCurrent, expected), true);
  assert.equal(isProgressUpToDate(`${crlfCurrent}\r\n余分な行`, expected), false);
});

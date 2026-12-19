import assert from "node:assert/strict";
import { test } from "node:test";
import {
  computeProgressFrom,
  renderProgress,
  validateRegistry,
  type E2ECoverage,
  type FileSnapshot,
  type MigrationRegistry,
} from "./generate-okf-migration-progress.mts";

const files = new Map<string, FileSnapshot>([
  ["docs/pharmacy/02-reference/medicine-catalog.md", { exists: true, content: "---\ntype: DomainModel\nstatus: stable\nsources: []\n---\n" }],
  ["docs/pharmacy/03-patient-coverage/patient.md", { exists: true, content: "本文のみ" }],
  ["docs/pharmacy/04-prescription-dispensing/dispensing.md", { exists: true, content: "---\ntype: DomainModel\nstatus: draft\nsources: []\n---\n" }],
  ["docs/pharmacy/04-prescription-dispensing/prescription.md", { exists: true, content: "---\ntype: DomainModel\nstatus: stable\nsources: []\n---\n" }],
  ["docs/pharmacy/04-prescription-dispensing/note.md", { exists: true, content: "本文のみ" }],
  ["docs/pharmacy/05-pharmaceutical-care/care-event.md", { exists: true, content: "---\ntype: UseCase\nstatus: stable\nsources:\n  - docs/pharmacy/04-prescription-dispensing/prescription.md\n---\n" }],
  ["docs/pharmacy/07-reimbursement-billing/reimbursement.md", { exists: true, content: "---\ntype: UseCase\nstatus: stable\nsources: []\n---\n" }],
]);

const e2e: E2ECoverage = {
  covered: new Set(["docs/pharmacy/05-pharmaceutical-care/care-event.md"]),
  referencedOnly: new Set(["docs/pharmacy/07-reimbursement-billing/reimbursement.md"]),
};

function registry(): MigrationRegistry {
  return {
    areas: [
      { area: "02-reference", status: "確定", docs: ["docs/pharmacy/02-reference/medicine-catalog.md"] },
      { area: "03-patient-coverage", status: "未確定", docs: ["docs/pharmacy/03-patient-coverage/patient.md"] },
      { area: "04-prescription-dispensing", status: "確定", docs: ["docs/pharmacy/04-prescription-dispensing/dispensing.md", "docs/pharmacy/04-prescription-dispensing/note.md"] },
      { area: "05-pharmaceutical-care", status: "確定", docs: ["docs/pharmacy/05-pharmaceutical-care/care-event.md"] },
      { area: "06-home-care", status: "確定", docs: [] },
      { area: "07-reimbursement-billing", status: "確定", docs: ["docs/pharmacy/07-reimbursement-billing/reimbursement.md"] },
    ],
  };
}

test("AC-02: 未確定・0件・途中・済みを混同せず表示する", () => {
  const areas = computeProgressFrom(registry(), files, e2e);
  const byId = new Map(areas.map((area) => [area.area, area]));
  assert.equal(byId.get("02-reference")?.state, "移行済み");
  assert.equal(byId.get("03-patient-coverage")?.state, "未確定");
  assert.equal(byId.get("04-prescription-dispensing")?.state, "移行途中");
  assert.equal(byId.get("05-pharmaceutical-care")?.state, "移行済み");
  assert.equal(byId.get("06-home-care")?.state, "対象0件");
  assert.equal(byId.get("07-reimbursement-billing")?.state, "移行途中");
  assert.equal(byId.get("02-reference")?.done, 1);
});

test("AC-02: 2回生成して出力が一致する", () => {
  const first = renderProgress(computeProgressFrom(registry(), files, e2e));
  assert.ok(first.includes("02-reference"));
  assert.equal(renderProgress(computeProgressFrom(registry(), files, e2e)), first);
});

test("AC-01: 文書型ごとの完了条件と除外条件が記載される", () => {
  const output = renderProgress(computeProgressFrom(registry(), files, e2e));
  assert.ok(output.includes("UseCase"));
  assert.ok(output.includes("stable"));
  assert.ok(output.includes("README"));
});

test("AC-03: 不足要件ごとに未完了理由を区別する", () => {
  const areas = computeProgressFrom(registry(), files, e2e);
  const byId = new Map(areas.map((area) => [area.area, area]));
  const reasons03 = byId.get("03-patient-coverage")?.undone[0]?.reasons ?? [];
  assert.ok(reasons03.some((reason) => reason.includes("未確定")));
  const undone04 = byId.get("04-prescription-dispensing")?.undone ?? [];
  assert.equal(undone04.length, 2);
  assert.ok(undone04[0]?.reasons.some((reason) => reason.includes("stable")));
  assert.ok(undone04[1]?.reasons.some((reason) => reason.includes("frontmatter")));
  const reasons07 = byId.get("07-reimbursement-billing")?.undone[0]?.reasons ?? [];
  assert.ok(reasons07.some((reason) => reason.includes("実行対象外")));
});

test("AC-03: 重複登録のフィクスチャを拒否する", () => {
  assert.throws(
    () =>
      validateRegistry({
        areas: [
          { area: "02-reference", status: "確定", docs: ["docs/pharmacy/02-reference/medicine-catalog.md"] },
          { area: "03-patient-coverage", status: "確定", docs: ["docs/pharmacy/02-reference/medicine-catalog.md"] },
        ],
      }),
    /重複/,
  );
});

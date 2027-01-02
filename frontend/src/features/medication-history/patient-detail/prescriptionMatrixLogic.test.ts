import { describe, expect, it } from "vitest";
import {
  formatPrescriptionCellValue,
  resolvePrescriptionCellDisplay,
  UNSPECIFIED_USAGE_LABEL,
} from "./prescriptionMatrixLogic";

describe("過去処方マトリクス セル表示・変更バッジ判定（Issue #974 AC-05 / AC-06 / AC-09）", () => {
  it("用法未設定の既定ラベルを保持する", () => {
    expect(UNSPECIFIED_USAGE_LABEL).toBe("用法未設定");
  });

  it("1回量のみを返し、dosage とグループ見出しと重複する frequency_per_day / days は含めない", () => {
    expect(
      formatPrescriptionCellValue({
        dosage: "10mg",
        dose_per_time: "1錠",
        frequency_per_day: "1日1回 朝食前",
        days: "30日",
      }),
    ).toBe("1錠");

    expect(
      formatPrescriptionCellValue({
        dosage: "100単位/mL",
        dose_per_time: "2錠",
        frequency_per_day: "",
        days: "7日",
      }),
    ).toBe("2錠");

    expect(formatPrescriptionCellValue(null)).toBe("");
  });

  it("AC-06 / INV-T1: null セルと全項目空のセルは空表示「-」を返す", () => {
    expect(resolvePrescriptionCellDisplay(null)).toEqual({ kind: "empty", text: "-" });
    expect(
      resolvePrescriptionCellDisplay({
        dosage: "",
        dose_per_time: "  ",
        frequency_per_day: "",
        days: "",
        previous: null,
      }),
    ).toEqual({ kind: "empty", text: "-" });
  });

  it("AC-05 / INV-T1: 直前回がないセル（最古の回・新規薬剤）は変更バッジなしの通常表示を返す", () => {
    expect(
      resolvePrescriptionCellDisplay({
        dosage: "10mg",
        dose_per_time: "1錠",
        frequency_per_day: "1日1回 朝食前",
        days: "30日",
        previous: null,
      }),
    ).toEqual({ kind: "unchanged", text: "1錠" });
  });

  it("AC-05 / INV-T1: 直前回と結合値が同一のセルは変更バッジなしの通常表示を返す", () => {
    expect(
      resolvePrescriptionCellDisplay({
        dosage: "10mg",
        dose_per_time: "1錠",
        frequency_per_day: "1日1回 朝食前",
        days: "30日",
        previous: {
          dosage: "10mg",
          dose_per_time: "1錠",
          frequency_per_day: "1日1回 朝食前",
          days: "30日",
        },
      }),
    ).toEqual({ kind: "unchanged", text: "1錠" });
  });

  it("AC-05 / INV-T1: 直前回と結合値が異なるセルは前回値と今回値の変更バッジ判定を返す", () => {
    expect(
      resolvePrescriptionCellDisplay({
        dosage: "10mg",
        dose_per_time: "1錠",
        frequency_per_day: "1日1回 朝食前",
        days: "30日",
        previous: {
          dosage: "10mg",
          dose_per_time: "0.5錠",
          frequency_per_day: "1日1回 朝食前",
          days: "14日",
        },
      }),
    ).toEqual({
      kind: "changed",
      previousText: "0.5錠",
      currentText: "1錠",
    });
  });

  it("AC-05 / INV-T1: 直前回の値がすべて空文字の場合は新規扱いとし変更バッジを出さない", () => {
    expect(
      resolvePrescriptionCellDisplay({
        dosage: "10mg",
        dose_per_time: "1錠",
        frequency_per_day: "1日1回 朝食前",
        days: "14日",
        previous: {
          dosage: "",
          dose_per_time: "",
          frequency_per_day: "",
          days: "",
        },
      }),
    ).toEqual({ kind: "unchanged", text: "1錠" });
  });
});

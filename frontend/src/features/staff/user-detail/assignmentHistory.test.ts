import { describe, expect, it } from "vitest";
import {
  type AssignmentHistoryEntry,
  addDaysToDateString,
  countAssignmentsByStatus,
  exclusiveToLastDay,
  filterAssignments,
  formatAssignmentCategory,
  formatAssignmentDuration,
  getAssignmentStatus,
  lastDayToExclusive,
  sortAssignments,
} from "./assignmentHistory";

function entry(overrides: Partial<AssignmentHistoryEntry> = {}): AssignmentHistoryEntry {
  return {
    id: "rel-1",
    storeId: "store-1",
    storeName: "渋谷本店",
    category: "regular",
    validFrom: "2025-04-01",
    validTo: null,
    effectiveValidTo: null,
    cancelled: false,
    revisionCount: 1,
    ...overrides,
  };
}

describe("Issue #416 TC-07: 配属期間の日付変換と在籍期間表示", () => {
  it("開始2025-04-01・最終在籍日2026-03-31はAPI終了2026-04-01で在籍期間1年0ヶ月になる", () => {
    // Arrange
    const target = entry({ validTo: "2026-04-01" });

    // Act / Assert
    expect(exclusiveToLastDay(target.validTo)).toBe("2026-03-31");
    expect(lastDayToExclusive("2026-03-31")).toBe("2026-04-01");
    expect(formatAssignmentDuration(target)).toBe("1年0ヶ月");
  });

  it("開始日と最終在籍日が同じ単日応援は翌日から配属中でなくなる", () => {
    // Arrange
    const target = entry({ validFrom: "2026-05-10", validTo: "2026-05-11", category: "support" });

    // Act / Assert
    expect(getAssignmentStatus(target, "2026-05-10")).toBe("active");
    expect(getAssignmentStatus(target, "2026-05-11")).toBe("ended");
    expect(formatAssignmentDuration(target)).toBe("1ヶ月");
  });

  it("異動切替では旧配属の最終在籍日が新配属開始日の前日になる", () => {
    // Arrange / Act
    const oldLastDay = exclusiveToLastDay("2026-04-01");

    // Assert
    expect(oldLastDay).toBe("2026-03-31");
    expect(lastDayToExclusive(oldLastDay)).toBe("2026-04-01");
  });

  it("譲渡で切り詰められた実効終了日が状態と在籍期間に反映される", () => {
    // Arrange
    const target = entry({ validFrom: "2025-04-01", effectiveValidTo: "2025-10-01" });

    // Act / Assert
    expect(getAssignmentStatus(target, "2025-09-30")).toBe("active");
    expect(getAssignmentStatus(target, "2025-10-01")).toBe("ended");
    expect(formatAssignmentDuration(target)).toBe("6ヶ月");
  });

  it("終了日なしは配属中で在籍期間は表示しない", () => {
    // Arrange
    const target = entry({ validFrom: "2026-04-01" });

    // Act / Assert
    expect(getAssignmentStatus(target, "2026-04-01")).toBe("active");
    expect(formatAssignmentDuration(target)).toBeNull();
    expect(exclusiveToLastDay(null)).toBeNull();
    expect(lastDayToExclusive(null)).toBeNull();
  });

  it("実効終了が開始日以前の配属は期間を持たず開始日以降は終了扱いになる", () => {
    // Arrange
    const target = entry({ validFrom: "2026-04-01", effectiveValidTo: "2026-04-01" });

    // Act / Assert
    expect(formatAssignmentDuration(target)).toBeNull();
    expect(getAssignmentStatus(target, "2026-04-01")).toBe("ended");
  });

  it("年度をまたがない期間と区分ラベルを表示する", () => {
    // Arrange / Act / Assert
    expect(formatAssignmentDuration(entry({ validTo: "2025-07-01" }))).toBe("3ヶ月");
    expect(formatAssignmentCategory("support")).toBe("応援");
    expect(formatAssignmentCategory("intern")).toBe("実習");
    expect(formatAssignmentCategory("unknown")).toBe("unknown");
  });

  it("月末・うるう年・不正な日付文字列をUTCの日付演算で扱う", () => {
    // Arrange / Act / Assert
    expect(addDaysToDateString("2024-02-28", 1)).toBe("2024-02-29");
    expect(addDaysToDateString("2024-03-01", -1)).toBe("2024-02-29");
    expect(addDaysToDateString("2026-01-01", -1)).toBe("2025-12-31");
    expect(addDaysToDateString("2026-01-31", 1)).toBe("2026-02-01");
    expect(addDaysToDateString("2026-13-01", 1)).toBeNull();
    expect(addDaysToDateString("2025-02-29", 0)).toBeNull();
    expect(addDaysToDateString("2026-02-31", -1)).toBeNull();
    expect(addDaysToDateString("2026-04-31", 1)).toBeNull();
    expect(addDaysToDateString("2026-04-00", 1)).toBeNull();
    expect(exclusiveToLastDay("2025-02-29")).toBeNull();
  });

  it("13か月・24か月の在籍期間を表示する", () => {
    expect(formatAssignmentDuration(entry({ validTo: "2026-05-01" }))).toBe("1年1ヶ月");
    expect(formatAssignmentDuration(entry({ validTo: "2027-04-01" }))).toBe("2年0ヶ月");
  });

  it("取消済みは予定・終了期間でも取消として判定する", () => {
    const future = entry({ validFrom: "2027-01-01", cancelled: true });
    const past = entry({ validFrom: "2020-01-01", validTo: "2021-01-01", cancelled: true });

    expect(getAssignmentStatus(future, "2026-04-15")).toBe("cancelled");
    expect(getAssignmentStatus(past, "2026-04-15")).toBe("cancelled");
  });
});

describe("Issue #416 TC-08（純粋ロジック）: 件数・絞り込み・並び順", () => {
  const today = "2026-04-15";
  const ended = entry({ id: "rel-ended", validFrom: "2024-04-01", validTo: "2025-03-31" });
  const active = entry({ id: "rel-active", validFrom: "2026-04-01" });
  const scheduled = entry({ id: "rel-scheduled", validFrom: "2026-05-01" });
  const cancelled = entry({ id: "rel-cancelled", validFrom: "2026-04-01", cancelled: true });
  const all = [ended, active, scheduled, cancelled];

  it("状態別件数を数え取消済みを他の状態に数えない", () => {
    expect(countAssignmentsByStatus(all, today)).toEqual({
      active: 1,
      scheduled: 1,
      ended: 1,
      cancelled: 1,
    });
  });

  it("取消済み表示が無効なら取消済みを除外し、状態フィルタを適用できる", () => {
    expect(filterAssignments(all, "all", false, today)).toEqual([ended, active, scheduled]);
    expect(filterAssignments(all, "active", false, today)).toEqual([active]);
    expect(filterAssignments(all, "cancelled", true, today)).toEqual([cancelled]);
    expect(filterAssignments(all, "cancelled", false, today)).toEqual([]);
  });

  it("新しい順・古い順に並べ元の配列を変更しない", () => {
    const input = [ended, scheduled, active];

    expect(sortAssignments(input, "desc").map((item) => item.id)).toEqual([
      "rel-scheduled",
      "rel-active",
      "rel-ended",
    ]);
    expect(sortAssignments(input, "asc").map((item) => item.id)).toEqual([
      "rel-ended",
      "rel-active",
      "rel-scheduled",
    ]);
    expect(input.map((item) => item.id)).toEqual(["rel-ended", "rel-scheduled", "rel-active"]);
  });

  it("同開始日ではID順に並べる", () => {
    const a = entry({ id: "rel-a", validFrom: "2026-04-01" });
    const b = entry({ id: "rel-b", validFrom: "2026-04-01" });

    expect(sortAssignments([b, a], "asc").map((item) => item.id)).toEqual(["rel-a", "rel-b"]);
    expect(sortAssignments([b, a], "desc").map((item) => item.id)).toEqual(["rel-b", "rel-a"]);
  });
});

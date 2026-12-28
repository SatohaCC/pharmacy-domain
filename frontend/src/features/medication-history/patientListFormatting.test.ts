import { describe, expect, it } from "vitest";
import {
  formatPatientListEventDateTime,
  formatPreviousPatientListEventDateTime,
} from "./patientListFormatting";

const now = new Date("2026-12-28T15:10:00Z");

describe("患者一覧のイベント日時", () => {
  it("日本時間の午前0時を24時にせず表示する", () => {
    expect(formatPatientListEventDateTime("2026-12-28T15:00:00Z", now)).toBe("2026-12-29 00:00");
  });

  it.each([
    ["2026-12-28T15:00:00Z", "2026-12-29 00:00 (本日)"],
    ["2026-12-28T14:59:59Z", "2026-12-28 23:59 (1日前)"],
    ["2026-12-26T15:00:00Z", "2026-12-27 00:00 (2日前)"],
  ])("%s を日本時間の暦日で数える", (dateTime, expected) => {
    expect(formatPreviousPatientListEventDateTime(dateTime, now)).toBe(expected);
  });

  it.each([null, "2026-12-28T15:10:01Z"])("%s は受付なしとして扱う", (dateTime) => {
    expect(formatPatientListEventDateTime(dateTime, now)).toBe("受付なし");
    expect(formatPreviousPatientListEventDateTime(dateTime, now)).toBe("受付なし");
  });
});

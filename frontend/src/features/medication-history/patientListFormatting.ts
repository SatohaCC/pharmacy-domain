import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";

const EVENT_DATE_TIME_FORMATTER = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Tokyo",
  dateStyle: "short",
  timeStyle: "short",
});
const NO_RECEPTION = "受付なし";
const MILLISECONDS_PER_DAY = 86_400_000;

function eventDateAtOrBefore(value: string | null, now: Date): Date | null {
  if (value === null) return null;
  const eventDate = new Date(value);
  return eventDate.getTime() <= now.getTime() ? eventDate : null;
}

/** 最終イベントを日本時間で表示する。 */
export function formatPatientListEventDateTime(value: string | null, now: Date): string {
  const eventDate = eventDateAtOrBefore(value, now);
  return eventDate ? EVENT_DATE_TIME_FORMATTER.format(eventDate) : NO_RECEPTION;
}

/** 前回イベントと日本時間の暦日で数えた経過日数を表示する。 */
export function formatPreviousPatientListEventDateTime(value: string | null, now: Date): string {
  const eventDate = eventDateAtOrBefore(value, now);
  if (!eventDate) return NO_RECEPTION;

  const days =
    (Date.parse(formatBusinessDateInTokyo(now)) -
      Date.parse(formatBusinessDateInTokyo(eventDate))) /
    MILLISECONDS_PER_DAY;
  const elapsed = days === 0 ? "本日" : `${days}日前`;
  return `${EVENT_DATE_TIME_FORMATTER.format(eventDate)} (${elapsed})`;
}

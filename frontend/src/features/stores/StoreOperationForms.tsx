"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import type {
  DetailMutation,
  ExceptionKind,
  PostingTopic,
  Schedule,
  StoreOperations,
} from "./detail-api";
import { SettingsForm, value } from "./StoreForms";
import { storesStyles as s } from "./Stores.styles";

const topics: Record<PostingTopic, string> = {
  opening_hours: "開局時間",
  night_holiday_surcharge_hours: "夜間休日加算の対象時間帯",
  dispensing_fee_schedule: "調剤報酬点数表",
  notified_facility_standards: "届出施設基準",
  free_itemized_statement_including_zero_payment: "無償の明細書発行（0円患者を含む）",
  itemized_statement_opt_out: "明細書を希望しない場合の申出方法",
  online_eligibility_verification: "オンライン資格確認体制",
  selected_medical_care: "選定療養",
  combined_insurance_medical_expenses: "保険外併用療養費",
};
const exceptionOptions = [
  { value: "special_opening", label: "特別営業" },
  { value: "temporary_closure", label: "臨時休業" },
  { value: "holiday", label: "祝日例外" },
] as const;
const weekdays = ["月曜", "火曜", "水曜", "木曜", "金曜", "土曜", "日曜"];
const timePattern = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
const telephonePattern = /^(?:0[0-9]*|\+81-[1-9][0-9]*)(?:-[0-9]+)+$/;
const emailPattern = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
type Interval = Schedule["weekly"][number]["intervals"][number];
type IntervalRow = Interval & { id: string };
type DateRow = { id: string; on: string; intervals: IntervalRow[] };
type ExceptionRow = DateRow & { kind: ExceptionKind };
type Contact = NonNullable<StoreOperations["contact"]>["data"];
type ContactField = "phone" | "fax" | "email";
type ScheduleDraft = {
  weekly: IntervalRow[][];
  exceptions: ExceptionRow[];
  rotations: DateRow[];
};
type Acknowledged<T> = { previousRevision: string | undefined; data: T };

function telephoneError(raw: string | undefined, label: string): string | undefined {
  if (!raw) return undefined;
  if (!telephonePattern.test(raw)) {
    return `${label}をハイフンで区切って入力してください。`;
  }
  const domestic = raw.replace(/^\+81-/, "0");
  const digits = domestic.replaceAll("-", "");
  const expectedLength = /^0[5-9]0/.test(digits) ? 11 : 10;
  if (digits.length !== expectedLength) {
    return `${label}は国内表記で${expectedLength}桁です。`;
  }
  const groups = digits.startsWith("0800")
    ? /^0800-(?:[0-9]{7}|[0-9]{3}-[0-9]{4})$/
    : expectedLength === 11
      ? /^0[5-9]0-[0-9]{4}-[0-9]{4}$/
      : /^(0120|0570)/.test(digits)
        ? /^(0120|0570)-(?:[0-9]{6}|[0-9]{3}-[0-9]{3})$/
        : /^0[36]/.test(digits)
          ? /^0[36]-[0-9]{4}-[0-9]{4}$/
          : /^0[1-9][0-9]{0,3}-[0-9]{1,4}-[0-9]{4}$/;
  if (!groups.test(domestic)) {
    return `${label}のハイフンの位置を確認してください。`;
  }
  return undefined;
}

function toRows(intervals: Interval[] = []): IntervalRow[] {
  return intervals.map((item, index) => ({ ...item, id: String(index) }));
}

function toIntervals(rows: IntervalRow[]): Interval[] {
  return rows.map(({ start, end }) => ({ start, end }));
}

function validEnd(end: string): boolean {
  return end === "24:00" || timePattern.test(end);
}

function startTimeError(start: string): string | undefined {
  if (!start) return "開始時刻を入力してください。";
  if (!timePattern.test(start)) return "開始時刻は 00:00〜23:59 で入力してください。";
  return undefined;
}

function endTimeError({ start, end }: Interval): string | undefined {
  if (!end) return "終了時刻を入力してください。";
  if (!validEnd(end)) return "終了時刻は 00:00〜24:00 で入力してください。";
  if (timePattern.test(start) && start >= end) {
    return "終了時刻は開始時刻より後にしてください。";
  }
  return undefined;
}

function intervalsOverlap(intervals: IntervalRow[]): boolean {
  const ordered = intervals
    .filter(({ start, end }) => timePattern.test(start) && validEnd(end) && start < end)
    .toSorted((left, right) => left.start.localeCompare(right.start));
  return ordered.some((row, index) => index > 0 && (ordered[index - 1]?.end ?? "") > row.start);
}

function invalidIntervals(rows: IntervalRow[]): boolean {
  return (
    rows.some((row) => startTimeError(row.start) || endTimeError(row)) || intervalsOverlap(rows)
  );
}

function IntervalEditor({
  intervals,
  onChange,
}: {
  intervals: IntervalRow[];
  onChange: (next: IntervalRow[]) => void;
}) {
  return (
    <div {...stylex.props(s.form)}>
      {intervals.map((item) => (
        <div key={item.id} {...stylex.props(s.intervalRow)}>
          <TextField
            label="開始時刻"
            type="time"
            value={item.start}
            errorMessage={startTimeError(item.start)}
            required
            onValueChange={(start) =>
              onChange(intervals.map((row) => (row.id === item.id ? { ...row, start } : row)))
            }
          />
          <div {...stylex.props(s.timeField)}>
            <TextField
              label="終了時刻"
              type={item.end === "24:00" ? "text" : "time"}
              value={item.end}
              readOnly={item.end === "24:00"}
              required
              errorMessage={endTimeError(item)}
              onValueChange={(end) =>
                onChange(intervals.map((row) => (row.id === item.id ? { ...row, end } : row)))
              }
            />
            <Button
              variant="text"
              aria-pressed={item.end === "24:00"}
              onClick={() =>
                onChange(
                  intervals.map((row) =>
                    row.id === item.id ? { ...row, end: row.end === "24:00" ? "" : "24:00" } : row,
                  ),
                )
              }
            >
              終了を24:00にする
            </Button>
          </div>
          <Button
            variant="text"
            onClick={() => onChange(intervals.filter((row) => row.id !== item.id))}
          >
            時間帯を削除
          </Button>
        </div>
      ))}
      {intervalsOverlap(intervals) && <Alert tone="error">時間帯が重複しています。</Alert>}
      <Button
        variant="outlined"
        style={s.button}
        onClick={() =>
          onChange([
            ...intervals,
            {
              id: crypto.randomUUID(),
              start: "",
              end: "",
            },
          ])
        }
      >
        時間帯を追加
      </Button>
    </div>
  );
}

function newDateRow(): DateRow {
  return { id: crypto.randomUUID(), on: "", intervals: [] };
}

function scheduleRows(schedule: Schedule | undefined): ScheduleDraft {
  return {
    weekly: weekdays.map((_, index) =>
      toRows(schedule?.weekly.find((entry) => entry.weekday === index + 1)?.intervals),
    ),
    exceptions: (schedule?.exceptions ?? []).map((item, index) => ({
      ...item,
      id: String(index),
      intervals: toRows(item.intervals),
    })),
    rotations: (schedule?.rotations ?? []).map((item, index) => ({
      ...item,
      id: String(index),
      intervals: toRows(item.intervals),
    })),
  };
}

function scheduleData({ weekly, exceptions, rotations }: ScheduleDraft): Schedule {
  return {
    weekly: weekly.flatMap((items, index) =>
      items.length ? [{ weekday: index + 1, intervals: toIntervals(items) }] : [],
    ),
    exceptions: exceptions.map(({ on, kind, intervals }) => ({
      on,
      kind,
      intervals: kind === "temporary_closure" ? [] : toIntervals(intervals),
    })),
    rotations: rotations.map(({ on, intervals }) => ({
      on,
      intervals: toIntervals(intervals),
    })),
  };
}

type OperationFormsProps = {
  operations: StoreOperations;
  pending: boolean;
  onSave: (action: DetailMutation) => void;
};

export function StoreOperatingHours({
  operations,
  pending,
  onSave,
}: Omit<OperationFormsProps, "onSave"> & {
  onSave: (action: DetailMutation) => Promise<unknown>;
}) {
  const [contactDraft, setContactDraft] = useState<Partial<Record<ContactField, string>>>({});
  const [scheduleDraft, setScheduleDraft] = useState<ScheduleDraft | null>(null);
  const [savedContact, setSavedContact] = useState<Acknowledged<Contact> | null>(null);
  const [savedSchedule, setSavedSchedule] = useState<Acknowledged<Schedule> | null>(null);
  const contactRevision = operations.contact?.revision.recorded_at;
  const scheduleRevision = operations.schedule?.revision.recorded_at;
  const contact =
    savedContact && savedContact.previousRevision === contactRevision
      ? savedContact.data
      : operations.contact?.data;
  const schedule =
    savedSchedule && savedSchedule.previousRevision === scheduleRevision
      ? savedSchedule.data
      : operations.schedule?.data;
  const sourceRows = scheduleRows(schedule);
  const { weekly, exceptions, rotations } = scheduleDraft ?? sourceRows;
  const phoneError = telephoneError(contactDraft.phone, "電話番号");
  const faxError = telephoneError(contactDraft.fax, "FAX番号");
  const emailError =
    contactDraft.email && !emailPattern.test(contactDraft.email)
      ? "メールアドレスの形式を確認してください。"
      : undefined;
  const invalidSchedule =
    weekly.some(invalidIntervals) ||
    exceptions.some(
      ({ kind, intervals }) => kind !== "temporary_closure" && invalidIntervals(intervals),
    ) ||
    rotations.some(({ intervals }) => invalidIntervals(intervals));
  const editContact = (field: ContactField, next: string) => {
    setContactDraft((current) => {
      const changed = { ...current };
      if (next === (contact?.[field] ?? "")) delete changed[field];
      else changed[field] = next;
      return changed;
    });
  };
  const editRows = <K extends keyof ScheduleDraft>(
    field: K,
    change: (rows: ScheduleDraft[K]) => ScheduleDraft[K],
  ) => {
    setScheduleDraft((current) => {
      const rows = current ?? sourceRows;
      const next = { ...rows, [field]: change(rows[field]) };
      return JSON.stringify(scheduleData(next)) === JSON.stringify(scheduleData(sourceRows))
        ? null
        : next;
    });
  };
  return (
    <SettingsForm
      title="連絡先・営業時間"
      button="基本情報を保存"
      disabled={pending}
      submitDisabled={Boolean(phoneError || faxError || emailError || invalidSchedule)}
      onSubmit={async (form) => {
        const nextContact = {
          phone: value(form, "phone") || null,
          fax: value(form, "fax") || null,
          email: value(form, "email") || null,
        };
        const nextSchedule = scheduleData({ weekly, exceptions, rotations });
        const previousSchedule = scheduleData(sourceRows);
        const contactChanged =
          nextContact.phone !== (contact?.phone ?? null) ||
          nextContact.fax !== (contact?.fax ?? null) ||
          nextContact.email !== (contact?.email ?? null);
        const scheduleChanged = JSON.stringify(nextSchedule) !== JSON.stringify(previousSchedule);
        const ev = value(form, "evidence");
        if (contactChanged || scheduleChanged) {
          try {
            await onSave({
              kind: "basic-operations",
              body: {
                valid_from: operations.as_of,
                ...(contactChanged ? { contact: nextContact } : {}),
                ...(scheduleChanged ? { schedule: nextSchedule } : {}),
                ...(ev ? { evidence: ev } : {}),
              },
            });
            if (contactChanged) {
              setSavedContact({ previousRevision: contactRevision, data: nextContact });
              setContactDraft({});
            }
            if (scheduleChanged) {
              setSavedSchedule({ previousRevision: scheduleRevision, data: nextSchedule });
              setScheduleDraft(null);
            }
          } catch {
            // エラーは変更処理の状態で表示し、入力内容は再試行できるように残す。
          }
        }
      }}
    >
      <TextField
        name="phone"
        type="tel"
        label="電話番号"
        style={s.contactNumberField}
        description="半角数字をハイフンで区切って入力してください。"
        placeholder="03-1234-5678"
        maxLength={32}
        errorMessage={phoneError}
        value={contactDraft.phone ?? contact?.phone ?? ""}
        onValueChange={(next) => editContact("phone", next)}
        autoComplete="tel"
      />
      <TextField
        name="fax"
        type="tel"
        label="FAX番号"
        style={s.contactNumberField}
        description="半角数字をハイフンで区切って入力してください。"
        placeholder="03-1234-5678"
        maxLength={32}
        errorMessage={faxError}
        value={contactDraft.fax ?? contact?.fax ?? ""}
        onValueChange={(next) => editContact("fax", next)}
      />
      <TextField
        name="email"
        type="email"
        label="メールアドレス"
        style={s.contactEmailField}
        description="例: pharmacy@example.jp"
        placeholder="pharmacy@example.jp"
        maxLength={254}
        errorMessage={emailError}
        value={contactDraft.email ?? contact?.email ?? ""}
        onValueChange={(next) => editContact("email", next)}
        autoComplete="email"
      />
      <h3 {...stylex.props(s.heading)}>曜日別の通常営業時間</h3>
      {weekdays.map((day, index) => (
        <fieldset key={day} aria-label={day} {...stylex.props(s.fields, s.weekdayRow)}>
          <span>{day}</span>
          <IntervalEditor
            intervals={weekly[index] ?? []}
            onChange={(values) =>
              editRows("weekly", (days) => days.map((items, i) => (i === index ? values : items)))
            }
          />
        </fieldset>
      ))}

      <h3 {...stylex.props(s.heading)}>日別例外</h3>
      {exceptions.map((entry) => {
        const update = (partial: Partial<ExceptionRow>) =>
          editRows("exceptions", (items) =>
            items.map((item) => (item.id === entry.id ? { ...item, ...partial } : item)),
          );
        return (
          <fieldset key={entry.id} {...stylex.props(s.fields, s.form)}>
            <legend>例外日</legend>
            <TextField
              style={formFieldWidths.date}
              label="例外の日付"
              type="date"
              value={entry.on}
              required
              onValueChange={(on) => update({ on })}
            />
            <Select
              style={formFieldWidths.compactSelect}
              label="例外の種類"
              items={exceptionOptions}
              value={entry.kind}
              required
              onValueChange={(kind) => {
                const option = exceptionOptions.find((item) => item.value === kind);
                if (option) update({ kind: option.value });
              }}
            />
            {entry.kind !== "temporary_closure" && (
              <IntervalEditor
                intervals={entry.intervals}
                onChange={(intervals) => update({ intervals })}
              />
            )}
            <Button
              variant="text"
              style={s.button}
              onClick={() =>
                editRows("exceptions", (items) => items.filter((item) => item.id !== entry.id))
              }
            >
              例外日を削除
            </Button>
          </fieldset>
        );
      })}
      <Button
        variant="outlined"
        style={s.button}
        onClick={() =>
          editRows("exceptions", (items) => [
            ...items,
            { ...newDateRow(), kind: "special_opening" },
          ])
        }
      >
        例外日を追加
      </Button>

      <h3 {...stylex.props(s.heading)}>休日輪番</h3>
      {rotations.map((entry) => {
        const update = (partial: Partial<DateRow>) =>
          editRows("rotations", (items) =>
            items.map((item) => (item.id === entry.id ? { ...item, ...partial } : item)),
          );
        return (
          <fieldset key={entry.id} {...stylex.props(s.fields, s.form)}>
            <legend>休日輪番日</legend>
            <TextField
              style={formFieldWidths.date}
              label="輪番の日付"
              type="date"
              value={entry.on}
              required
              onValueChange={(on) => update({ on })}
            />
            <IntervalEditor
              intervals={entry.intervals}
              onChange={(intervals) => update({ intervals })}
            />
            <Button
              variant="text"
              style={s.button}
              onClick={() =>
                editRows("rotations", (items) => items.filter((item) => item.id !== entry.id))
              }
            >
              輪番日を削除
            </Button>
          </fieldset>
        );
      })}
      <Button
        variant="outlined"
        style={s.button}
        onClick={() => editRows("rotations", (items) => [...items, newDateRow()])}
      >
        輪番日を追加
      </Button>
      <TextField
        style={formFieldWidths.longText}
        name="evidence"
        label="根拠メモ（任意）"
        maxLength={500}
      />
    </SettingsForm>
  );
}

export function StorePostingForm({ operations, pending, onSave }: OperationFormsProps) {
  const existing = operations.postings?.data.confirmations ?? [];
  const postingTopics = Object.keys(topics) as PostingTopic[];
  return (
    <SettingsForm
      title="法定掲示・ウェブサイト掲載"
      button="掲示確認を保存"
      disabled={pending}
      key={operations.postings?.revision.recorded_at ?? operations.as_of}
      onSubmit={(data) => {
        const ev = value(data, "evidence");
        onSave({
          kind: "postings",
          body: {
            valid_from: operations.as_of,
            ...(ev ? { evidence: ev } : {}),
            data: {
              confirmations: postingTopics.map((topic) => ({
                topic,
                premises_confirmed: data.has(`${topic}-premises`),
                website_confirmed: data.has(`${topic}-website`),
              })),
            },
          },
        });
      }}
    >
      {postingTopics.map((topic) => {
        const current = existing.find((entry) => entry.topic === topic);
        return (
          <fieldset key={topic} {...stylex.props(s.fields, s.row)}>
            <legend>{topics[topic]}</legend>
            <Checkbox
              name={`${topic}-premises`}
              label="薬局内外の掲示を確認"
              defaultChecked={current?.premises_confirmed}
            />
            <Checkbox
              name={`${topic}-website`}
              label="自局ウェブサイトの掲載を確認"
              defaultChecked={current?.website_confirmed}
            />
          </fieldset>
        );
      })}
      <TextField
        style={formFieldWidths.longText}
        name="evidence"
        label="根拠メモ（任意）"
        maxLength={500}
      />
    </SettingsForm>
  );
}

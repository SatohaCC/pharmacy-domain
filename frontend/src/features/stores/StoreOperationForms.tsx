"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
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
type Interval = Schedule["weekly"][number]["intervals"][number];
type IntervalRow = Interval & { id: string };
type DateRow = { id: string; on: string; intervals: IntervalRow[] };
type ExceptionRow = DateRow & { kind: ExceptionKind };

function toRows(intervals: Interval[] = []): IntervalRow[] {
  return intervals.map((item, index) => ({ ...item, id: String(index) }));
}

function toIntervals(rows: IntervalRow[]): Interval[] {
  return rows.map(({ start, end }) => ({ start, end }));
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
        <div key={item.id} {...stylex.props(s.row)}>
          <TextField
            label="開始時刻"
            description="HH:MM"
            value={item.start}
            maxLength={5}
            required
            onValueChange={(start) =>
              onChange(intervals.map((row) => (row.id === item.id ? { ...row, start } : row)))
            }
          />
          <TextField
            label="終了時刻"
            description="HH:MM（24:00 まで）"
            value={item.end}
            maxLength={5}
            required
            onValueChange={(end) =>
              onChange(intervals.map((row) => (row.id === item.id ? { ...row, end } : row)))
            }
          />
          <Button
            variant="text"
            onClick={() => onChange(intervals.filter((row) => row.id !== item.id))}
          >
            時間帯を削除
          </Button>
        </div>
      ))}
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
  const [{ contact, schedule }, setBaseline] = useState(() => ({
    contact: operations.contact?.data,
    schedule: operations.schedule?.data,
  }));
  const [weekly, setWeekly] = useState(() =>
    weekdays.map((_, index) =>
      toRows(schedule?.weekly.find((entry) => entry.weekday === index + 1)?.intervals),
    ),
  );
  const [exceptions, setExceptions] = useState<ExceptionRow[]>(() =>
    (schedule?.exceptions ?? []).map((item, index) => ({
      ...item,
      id: String(index),
      intervals: toRows(item.intervals),
    })),
  );
  const [rotations, setRotations] = useState<DateRow[]>(() =>
    (schedule?.rotations ?? []).map((item, index) => ({
      ...item,
      id: String(index),
      intervals: toRows(item.intervals),
    })),
  );
  return (
    <SettingsForm
      title="連絡先・営業時間"
      button="基本情報を保存"
      disabled={pending}
      onSubmit={async (form) => {
        const nextContact = {
          phone: value(form, "phone") || null,
          fax: value(form, "fax") || null,
          email: value(form, "email") || null,
        };
        const nextSchedule = {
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
        const previousSchedule = {
          weekly: (schedule?.weekly ?? [])
            .filter((day) => day.intervals.length > 0)
            .toSorted((left, right) => left.weekday - right.weekday),
          exceptions: (schedule?.exceptions ?? []).map(({ on, kind, intervals }) => ({
            on,
            kind,
            intervals: intervals ?? [],
          })),
          rotations: schedule?.rotations ?? [],
        };
        const contactChanged =
          nextContact.phone !== (contact?.phone ?? null) ||
          nextContact.fax !== (contact?.fax ?? null) ||
          nextContact.email !== (contact?.email ?? null);
        const scheduleChanged = JSON.stringify(nextSchedule) !== JSON.stringify(previousSchedule);
        if (contactChanged || scheduleChanged) {
          try {
            await onSave({
              kind: "basic-operations",
              body: {
                valid_from: operations.as_of,
                ...(contactChanged ? { contact: nextContact } : {}),
                ...(scheduleChanged ? { schedule: nextSchedule } : {}),
              },
            });
            setBaseline({
              contact: contactChanged ? nextContact : contact,
              schedule: scheduleChanged ? nextSchedule : schedule,
            });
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
        defaultValue={contact?.phone ?? ""}
        autoComplete="tel"
      />
      <TextField name="fax" type="tel" label="FAX番号" defaultValue={contact?.fax ?? ""} />
      <TextField
        name="email"
        type="email"
        label="メールアドレス"
        defaultValue={contact?.email ?? ""}
        autoComplete="email"
      />
      <h3 {...stylex.props(s.heading)}>曜日別の通常営業時間</h3>
      {weekdays.map((day, index) => (
        <fieldset key={day} {...stylex.props(s.fields, s.form)}>
          <legend>{day}</legend>
          <IntervalEditor
            intervals={weekly[index] ?? []}
            onChange={(values) =>
              setWeekly((days) => days.map((items, i) => (i === index ? values : items)))
            }
          />
        </fieldset>
      ))}

      <h3 {...stylex.props(s.heading)}>日別例外</h3>
      {exceptions.map((entry) => {
        const update = (partial: Partial<ExceptionRow>) =>
          setExceptions((items) =>
            items.map((item) => (item.id === entry.id ? { ...item, ...partial } : item)),
          );
        return (
          <fieldset key={entry.id} {...stylex.props(s.fields, s.form)}>
            <legend>例外日</legend>
            <TextField
              label="例外の日付"
              type="date"
              value={entry.on}
              required
              onValueChange={(on) => update({ on })}
            />
            <Select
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
              onClick={() => setExceptions((items) => items.filter((item) => item.id !== entry.id))}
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
          setExceptions((items) => [...items, { ...newDateRow(), kind: "special_opening" }])
        }
      >
        例外日を追加
      </Button>

      <h3 {...stylex.props(s.heading)}>休日輪番</h3>
      {rotations.map((entry) => {
        const update = (partial: Partial<DateRow>) =>
          setRotations((items) =>
            items.map((item) => (item.id === entry.id ? { ...item, ...partial } : item)),
          );
        return (
          <fieldset key={entry.id} {...stylex.props(s.fields, s.form)}>
            <legend>休日輪番日</legend>
            <TextField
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
              onClick={() => setRotations((items) => items.filter((item) => item.id !== entry.id))}
            >
              輪番日を削除
            </Button>
          </fieldset>
        );
      })}
      <Button
        variant="outlined"
        style={s.button}
        onClick={() => setRotations((items) => [...items, newDateRow()])}
      >
        輪番日を追加
      </Button>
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
      onSubmit={(data) =>
        onSave({
          kind: "postings",
          body: {
            valid_from: operations.as_of,
            data: {
              confirmations: postingTopics.map((topic) => ({
                topic,
                premises_confirmed: data.has(`${topic}-premises`),
                website_confirmed: data.has(`${topic}-website`),
              })),
            },
          },
        })
      }
    >
      {postingTopics.map((topic) => {
        const current = existing.find((value) => value.topic === topic);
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
    </SettingsForm>
  );
}

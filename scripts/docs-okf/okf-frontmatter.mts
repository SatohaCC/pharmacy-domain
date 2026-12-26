import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { parse } from "yaml";
import { isRecord } from "./okf-config.mts";

export interface ConceptMeta {
  type: string;
  title: string;
  description: string;
  status: string;
}

type FrontmatterParse =
  | { ok: true; raw: string; data: Record<string, unknown>; body: string }
  | { ok: false; error: string };

export function normalizeNewlines(text: string): string {
  return text.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
}

/** 末尾改行を LF 正規化した文字列を返す。 */
export function normalizeContent(text: string): string {
  const normalized = normalizeNewlines(text);
  return normalized.endsWith("\n") ? normalized : `${normalized}\n`;
}

/**
 * Markdown 先頭の YAML フロントマターを解析する。
 * フロントマターがない場合と YAML として不正な場合はエラーを返す。
 */
export function parseFrontmatter(content: string): FrontmatterParse {
  const text = normalizeNewlines(content);
  const match = /^---\n([\s\S]*?)\n---(?:\n|$)/.exec(text);
  if (!match) {
    return { ok: false, error: "フロントマターがありません" };
  }
  const raw = match[1] ?? "";
  let data: unknown;
  try {
    data = parse(raw);
  } catch (error) {
    const message = error instanceof Error ? error.message.split("\n")[0] : String(error);
    return { ok: false, error: `YAML を解析できません: ${message}` };
  }
  if (!isRecord(data)) {
    return { ok: false, error: "フロントマターは YAML マッピングである必要があります" };
  }
  return { ok: true, raw, data, body: text.slice(match[0].length) };
}

const RFC3339_DATETIME =
  /^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$/;

/** 時差付き RFC 3339 日時（日付のみ・時差なし・存在しない日付を除く）かどうかを返す。 */
export function isValidRfc3339DateTime(value: unknown): boolean {
  if (typeof value !== "string") return false;
  const match = RFC3339_DATETIME.exec(value.trim());
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6]);
  const offset = match[8];
  if (offset === undefined) return false;
  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59) return false;
  if (offset !== "Z" && offset !== "z") {
    const offsetHour = Number(offset.slice(1, 3));
    const offsetMinute = Number(offset.slice(4, 6));
    if (offsetHour > 23 || offsetMinute > 59) return false;
  }
  const leapYear = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const daysInMonth = [31, leapYear ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
  return day >= 1 && day <= (daysInMonth ?? 0);
}

export function readConceptMeta(root: string, rel: string): ConceptMeta {
  const absolute = path.join(root, rel);
  if (!existsSync(absolute)) {
    throw new Error(`${rel}: 移行対象文書が存在しません`);
  }
  const parsed = parseFrontmatter(readFileSync(absolute, "utf8"));
  if (!parsed.ok) {
    throw new Error(`${rel}: ${parsed.error}`);
  }
  const { type, title, description, status } = parsed.data;
  if (
    typeof type !== "string" ||
    typeof title !== "string" ||
    typeof description !== "string" ||
    typeof status !== "string"
  ) {
    throw new Error(`${rel}: type / title / description / status は文字列である必要があります`);
  }
  return { type, title, description, status };
}

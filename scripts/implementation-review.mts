import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";

import { hasValidTestDeclaration } from "./check-ac-coverage.mts";

import { join } from "node:path";

const heading = "## 実装者の振り返り";
export const topics = ["呼び出し元・横断影響", "境界値と等号", "失敗時・エラー残留", "認可の脇の入口", "evidenceの保存経路", "ACごとの反証テスト"];

function git(root: string, ...args: string[]): string {
  return execFileSync("git", args, { cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
}

function digest(value: string): string {
  return createHash("sha256").update(value).digest("hex");
}

/** 変更ファイルの前後内容。コメントのみ・整形のみ免除を差分と照合する（#628）。 */
export interface ReviewChange {
  path: string;
  before?: string;
  after?: string;
}

/**
 * コメントと空白を除いたトークン列を返す。文字列リテラルの中身は保持し、
 * 引用符の種類だけの違いは整形として同一視する。
 */
export function tokenStream(source: string, path: string): string {
  const hashComments = /\.(?:py|ya?ml|toml|sh|rb)$/.test(path);
  const indentationMatters = /\.(?:py|ya?ml)$/.test(path);
  const slashComments = !hashComments;
  let out = "";
  let i = 0;
  while (i < source.length) {
    const ch = source[i]!;
    const next = source[i + 1] ?? "";
    if (slashComments && ch === "/" && next === "/") {
      while (i < source.length && source[i] !== "\n") i += 1;
      continue;
    }
    if (slashComments && ch === "/" && next === "*") {
      const end = source.indexOf("*/", i + 2);
      i = end < 0 ? source.length : end + 2;
      continue;
    }
    if (hashComments && ch === "#") {
      while (i < source.length && source[i] !== "\n") i += 1;
      continue;
    }
    if (ch === "'" || ch === '"' || ch === "`") {
      let j = i + 1;
      let content = "";
      while (j < source.length && source[j] !== ch) {
        if (source[j] === "\\" && j + 1 < source.length) {
          content += source[j]! + source[j + 1]!;
          j += 2;
          continue;
        }
        content += source[j]!;
        j += 1;
      }
      out += ch === "`" ? `\`${content}\`` : `"${content}"`;
      i = j + 1;
      continue;
    }
    if (!/\s/.test(ch)) out += ch;
    i += 1;
  }
  if (!indentationMatters) return out;

  // Python と YAML では字下げで構造が変わる。空白幅の変更は同じ階層として
  // 扱いつつ、行が別のブロックへ移った場合はトークン列を変える。
  const levels = [0];
  const indentation: number[] = [];
  for (const line of source.split(/\r?\n/)) {
    if (!line.trim() || line.trimStart().startsWith("#")) continue;
    const leading = line.match(/^[ \t]*/)?.[0] ?? "";
    const width = [...leading].reduce((total, character) => total + (character === "\t" ? 8 - (total % 8) : 1), 0);
    while (levels.length > 1 && width < levels.at(-1)!) levels.pop();
    if (width > levels.at(-1)!) levels.push(width);
    indentation.push(levels.length - 1);
  }
  return `${out}\n${indentation.join(",")}`;
}

export function reviewSection(body: string): string {
  const sections = body.replaceAll("\r\n", "\n").replace(/<!--[\s\S]*?-->/g, "").split(/^##\s+/m);
  const matches = sections.slice(1).filter((section) => section.split("\n", 1)[0]?.trim() === heading.slice(3));
  if (matches.length !== 1) throw new Error("振り返り欄を一つ記入してください。");
  return matches[0]!.split("\n").slice(1).map((line) => line.trim()).filter(Boolean).join("\n");
}

export function validateReview(
  section: string,
  paths: Set<string>,
  read: (path: string) => string | undefined,
  light: boolean,
  changes?: readonly ReviewChange[],
): void {
  const exemption = /^- 免除理由: (文書のみ|コメントのみ|整形のみ) — (?!<|TODO\b)(\S[^\n]*)$/i.exec(section.trim());
  if (exemption && section.trim().split("\n").length === 1) {
    const reason = exemption[2]!.trim();
    if (reason.replace(/\s/g, "").length < 4) {
      throw new Error("免除理由が具体的ではありません。全観点を記入してください。");
    }
    if (exemption[1] === "文書のみ") {
      if (light) return;
      throw new Error("免除区分が差分と一致しません。全観点を記入してください。");
    }
    // コメントのみ・整形のみは、コメント・空白を除いたトークン列が
    // 全変更ファイルで不変な場合だけ通す（#628）。差分情報が無ければ通さない。
    if (!changes?.length) {
      throw new Error("免除を差分と照合できません。全観点を記入してください。");
    }
    const invariant = changes.every(
      (change) => tokenStream(change.before ?? "", change.path) === tokenStream(change.after ?? "", change.path),
    );
    if (invariant) return;
    throw new Error("免除区分が差分と一致しません（トークン列が変わっています）。全観点を記入してください。");
  }
  const lines = section.split("\n");
  if (lines.length !== topics.length) throw new Error("振り返りの全観点を一行ずつ記入してください。");
  for (const topic of topics) {
    const prefix = `- ${topic}: `;
    const entries = lines.filter((line) => line.startsWith(prefix));
    const value = entries.length === 1 ? entries[0]!.slice(prefix.length) : "";
    if (/^該当なし（(?!<|TODO\b)[^<>（）\s][^<>（）]*）$/i.test(value)) continue;
    const match = /^([^|]+):(\d+) \| ([^|<>]+) \| ([^|]+) \| ([^|<>]+)$/.exec(value);
    if (!match) throw new Error(`振り返りの形式が不正です（${topic}）。`);
    const [, file, line, scenario, testFile, testName] = match as unknown as [string, string, string, string, string, string];
    const changedSource = paths.has(file) ? read(file) : undefined;
    if (changedSource === undefined || Number(line) < 1 || Number(line) > changedSource.split("\n").length || !scenario.trim() || /^(?:TODO|TBD|記入|未記入)$/i.test(scenario.trim())) {
      throw new Error(`差分内のファイル・行・失敗シナリオを指定してください（${topic}）。`);
    }
    const source = read(testFile);
    if (source === undefined) throw new Error(`対応テストのファイルを読み込めません（${topic}）。`);
    const declared = testFile.endsWith(".py")
      ? /(?:^|\/)test_[^/]+\.py$/.test(testFile) && hasValidTestDeclaration(source, testName)
      : /\.(?:test|spec)\.[cm]?[jt]sx?$/.test(testFile) && hasValidTestDeclaration(source, testName);
    if (!declared) {
      throw new Error(`対応テストの宣言が見つかりません（${topic}）。`);
    }
  }
}

function stagedMergeBase(root: string, base: string): string {
  const mergeHead = git(root, "rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD").trim();
  const incoming = existsSync(mergeHead) ? readFileSync(mergeHead, "utf8").trim().split(/\s+/) : [];
  return git(root, "merge-base", base, "HEAD", ...incoming).trim();
}

function context(root: string, revision?: string, base?: string) {
  const args = revision && base
    ? [`${base}...${revision}`]
    : ["--cached", ...(base ? [stagedMergeBase(root, base)] : [])];
  const paths = new Set(git(root, "diff", ...args, "--no-renames", "--name-only", "-z").split("\0").filter(Boolean));
  const diff = git(root, "diff", ...args, "--raw", "--no-abbrev", "-z", "--no-renames");
  const show = (ref: string, file: string): string | undefined => {
    const result = spawnSync("git", ["show", `${ref}:${file}`], {
      cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024,
    });
    return result.status === 0 ? result.stdout : undefined;
  };
  const read = (file: string) => show(revision ?? "", file);
  // 免除照合用の変更前内容。PR は merge-base、ステージは HEAD（base 指定時はその merge-base）
  const beforeRef = revision && base
    ? git(root, "merge-base", base, revision).trim()
    : base
      ? stagedMergeBase(root, base)
      : "HEAD";
  const changes: ReviewChange[] = [...paths].map((file) => ({
    path: file,
    before: show(beforeRef, file),
    after: read(file),
  }));
  return {
    paths,
    hash: digest(diff),
    light: paths.size > 0 && [...paths].every((file) => file.endsWith(".md")),
    read,
    changes,
  };
}

export function stagedReview(root: string, input?: string, base?: string): string {
  const staged = context(root);
  const record = join(git(root, "rev-parse", "--absolute-git-dir").trim(), "implementation-review.json");
  if (input !== undefined) {
    const section = reviewSection(input);
    const scope = base ? context(root, undefined, base) : staged;
    validateReview(section, scope.paths, scope.read, scope.light, scope.changes);
    writeFileSync(record, JSON.stringify({ hash: staged.hash, scopeHash: scope.hash, base, section }));
    return digest(scope.hash + "\n" + section);
  }
  const saved = JSON.parse(readFileSync(record, "utf8")) as { hash: string; scopeHash: string; base?: string; section: string };
  const scope = saved.base ? context(root, undefined, saved.base) : staged;
  if (saved.hash !== staged.hash || saved.scopeHash !== scope.hash) throw new Error("ステージ済み差分が変わりました。振り返りを更新してください。");
  return digest(scope.hash + "\n" + saved.section);
}

if (import.meta.main) {
  try {
    const [, , command, file, base] = process.argv;
    const root = process.cwd();
    if (command === "record" && file) {
      console.log(stagedReview(root, readFileSync(file, "utf8"), base));
    } else if (command === "ci" && process.env.GITHUB_EVENT_PATH) {
      const { pull_request: pr } = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8")) as {
        pull_request: { body: string | null; head: { sha: string }; base: { sha: string } };
      };
      const changed = context(root, pr.head.sha, pr.base.sha);
      const section = reviewSection(pr.body ?? "");
      validateReview(section, changed.paths, changed.read, changed.light, changed.changes);
      const recorded = git(root, "log", "-1", "--format=%(trailers:key=Implementation-Review,valueonly)", pr.head.sha).trim();
      if (recorded !== digest(changed.hash + "\n" + section)) throw new Error("PR本文の振り返りと先頭コミットの記録が一致しません。");
    } else {
      throw new Error("使い方: node scripts/implementation-review.mts record <PR本文ファイル> [PRベース参照]");
    }
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}

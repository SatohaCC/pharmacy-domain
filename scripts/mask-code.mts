/**
 * コメント・文字列・正規表現リテラル内を空白に置換した写しを返す（位置は元のまま）。
 * これによりコメントアウトや文字列内の `test(` を宣言として誤認しない。
 */
export function maskCode(text: string): string {
  const out = text.split("");
  const blank = (i: number): void => {
    if (out[i] !== "\n") out[i] = " ";
  };
  const isIdent = (ch: string): boolean => /[A-Za-z0-9_$]/.test(ch);
  let i = 0;
  let lastSignificant = "";
  let lastWord = "";
  while (i < text.length) {
    const ch = text[i] ?? ""; // i < text.length のループ内
    const next = text[i + 1] ?? "";
    if (ch === "/" && next === "/") {
      while (i < text.length && text[i] !== "\n") {
        blank(i);
        i += 1;
      }
      continue;
    }
    if (ch === "/" && next === "*") {
      blank(i);
      blank(i + 1);
      i += 2;
      while (i < text.length && !(text[i] === "*" && text[i + 1] === "/")) {
        blank(i);
        i += 1;
      }
      if (i < text.length) {
        blank(i);
        blank(i + 1);
        i += 2;
      }
      continue;
    }
    if (ch === "'" || ch === '"' || ch === "`") {
      blank(i);
      i += 1;
      while (i < text.length && text[i] !== ch) {
        if (text[i] === "\\") {
          blank(i);
          i += 1;
          if (i < text.length) {
            blank(i);
            i += 1;
          }
          continue;
        }
        blank(i);
        i += 1;
      }
      if (i < text.length) {
        blank(i);
        i += 1;
      }
      lastSignificant = ch;
      lastWord = "";
      continue;
    }
    const regexAllowed =
      "(,=:[!&|?{};+-*%<>^~".includes(lastSignificant) ||
      ["return", "typeof", "case", "delete", "void", "in", "of", "new"].includes(lastWord);
    if (ch === "/" && regexAllowed) {
      blank(i);
      i += 1;
      let inClass = false;
      while (i < text.length) {
        const c = text[i];
        if (c === "\\") {
          blank(i);
          i += 1;
          if (i < text.length) {
            blank(i);
            i += 1;
          }
          continue;
        }
        if (c === "[") inClass = true;
        if (c === "]") inClass = false;
        blank(i);
        i += 1;
        if (c === "/" && !inClass) break;
        if (c === "\n") break;
      }
      while (i < text.length && /[a-z]/.test(text[i] ?? "")) {
        blank(i);
        i += 1;
      }
      lastSignificant = "/";
      lastWord = "";
      continue;
    }
    if (!/\s/.test(ch)) {
      lastSignificant = ch;
      lastWord = isIdent(ch) ? lastWord + ch : "";
    }
    i += 1;
  }
  return out.join("");
}

/** マスク済みコードで開き括弧に対応する閉じ括弧の位置を返す。 */
export function matchingDelimiter(masked: string, openIndex: number, open: string, close: string): number {
  let depth = 0;
  for (let i = openIndex; i < masked.length; i += 1) {
    if (masked[i] === open) depth += 1;
    if (masked[i] === close) {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/**
 * 宣言の後ろにあるコールバック本体 `{ ... }` の範囲を返す（#628）。
 * 引数の分割代入 `{ page }` を本体と取り違えないよう `=>` / `function` を先に探す。
 */
export function callbackBodyRange(
  masked: string,
  fromIndex: number,
): { start: number; end: number } | undefined {
  const rest = masked.slice(fromIndex);
  const arrow = rest.search(/=>/);
  const fn = rest.search(/\bfunction\b/);
  let searchFrom: number;
  if (arrow >= 0 && (fn < 0 || arrow < fn)) {
    searchFrom = fromIndex + arrow + 2;
  } else if (fn >= 0) {
    const paren = masked.indexOf("(", fromIndex + fn);
    if (paren < 0) return undefined;
    const closeParen = matchingDelimiter(masked, paren, "(", ")");
    if (closeParen < 0) return undefined;
    searchFrom = closeParen + 1;
  } else {
    return undefined;
  }
  const openBrace = masked.indexOf("{", searchFrom);
  if (openBrace < 0) return undefined;
  // コールバックでない後続コードのブロックを拾わないよう、開き括弧までに
  // 文の区切りや別の宣言が現れたら本体なしとみなす。
  if (/[;\n]\s*(?:test|it|describe|function|const|let|var|export)\b/.test(masked.slice(searchFrom, openBrace))) {
    return undefined;
  }
  const closeBrace = matchingDelimiter(masked, openBrace, "{", "}");
  if (closeBrace < 0) return undefined;
  return { start: openBrace, end: closeBrace };
}

/** 本体に実行される文があるか（空・コメントのみ・セミコロンのみは false）。 */
export function hasExecutableBody(masked: string, range: { start: number; end: number } | undefined): boolean {
  if (!range) return false;
  return masked.slice(range.start + 1, range.end).replace(/[\s;]/g, "") !== "";
}

export interface BlockComment {
  start: number;
  end: number;
  text: string;
}

/**
 * 文字列・行コメント・正規表現の中にある `/*` を除き、実在するブロックコメントだけを返す（#628）。
 * コメントアウトされた注記を有効な注記として拾わないために使う。
 */
export function extractBlockComments(text: string): BlockComment[] {
  const comments: BlockComment[] = [];
  let i = 0;
  let lastSignificant = "";
  let lastWord = "";
  const isIdent = (ch: string): boolean => /[A-Za-z0-9_$]/.test(ch);
  while (i < text.length) {
    const ch = text[i] ?? "";
    const next = text[i + 1] ?? "";
    if (ch === "/" && next === "/") {
      while (i < text.length && text[i] !== "\n") i += 1;
      continue;
    }
    if (ch === "/" && next === "*") {
      const end = text.indexOf("*/", i + 2);
      const stop = end < 0 ? text.length : end + 2;
      comments.push({ start: i, end: stop, text: text.slice(i, stop) });
      i = stop;
      lastSignificant = "/";
      lastWord = "";
      continue;
    }
    if (ch === "'" || ch === '"' || ch === "`") {
      i += 1;
      while (i < text.length && text[i] !== ch) {
        if (text[i] === "\\") i += 1;
        i += 1;
      }
      i += 1;
      lastSignificant = ch;
      lastWord = "";
      continue;
    }
    const regexAllowed =
      "(,=:[!&|?{};+-*%<>^~".includes(lastSignificant) ||
      ["return", "typeof", "case", "delete", "void", "in", "of", "new"].includes(lastWord);
    if (ch === "/" && regexAllowed) {
      i += 1;
      let inClass = false;
      while (i < text.length) {
        const c = text[i];
        if (c === "\\") {
          i += 2;
          continue;
        }
        if (c === "[") inClass = true;
        if (c === "]") inClass = false;
        i += 1;
        if (c === "/" && !inClass) break;
        if (c === "\n") break;
      }
      while (i < text.length && /[a-z]/.test(text[i] ?? "")) i += 1;
      lastSignificant = "/";
      lastWord = "";
      continue;
    }
    if (!/\s/.test(ch)) {
      lastSignificant = ch;
      lastWord = isIdent(ch) ? lastWord + ch : "";
    }
    i += 1;
  }
  return comments;
}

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

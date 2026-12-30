import {
  existsSync,
  lstatSync,
  readdirSync,
  readFileSync,
  readlinkSync,
  realpathSync,
  statSync,
} from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";

// Skill の構造破損（frontmatter の欠落・不一致・重複、相対リンクと見出しアンカーの
// 切れ、廃止した Script 参照、未定義の pnpm スクリプト）を機械検出する。
// 入口（AGENTS.md）から辿れない Skill は警告のみとし、検査は失敗させない。

const PNPM_BUILTINS = new Set([
  "add",
  "approve-builds",
  "audit",
  "bin",
  "cat-file",
  "cat-index",
  "create",
  "dedupe",
  "deploy",
  "dlx",
  "doctor",
  "env",
  "exec",
  "fetch",
  "get",
  "help",
  "ignored-builds",
  "import",
  "init",
  "install",
  "install-test",
  "licenses",
  "link",
  "list",
  "ls",
  "multi",
  "outdated",
  "pack",
  "patch",
  "patch-commit",
  "peer",
  "prune",
  "publish",
  "rebuild",
  "recursive",
  "remove",
  "restart",
  "rm",
  "root",
  "run",
  "self-update",
  "server",
  "setup",
  "start",
  "stop",
  "store",
  "test",
  "tst",
  "unlink",
  "update",
  "up",
  "why",
]);

// 後続の値を取る pnpm のグローバルオプション（サブコマンドの前に置かれる）。
const PNPM_VALUE_FLAGS = new Set(["-C", "--dir", "--filter", "-F"]);

// プレースホルダや文章中の語を pnpm スクリプト名と誤認しないための形。
const PNPM_SCRIPT_NAME = /^[A-Za-z0-9][A-Za-z0-9:_.-]*$/;

function toPosixRelative(root: string, absolute: string): string {
  return path.relative(root, absolute).split(path.sep).join("/");
}

function collectMarkdownFiles(dir: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectMarkdownFiles(fullPath));
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith(".md")) {
      files.push(fullPath);
    }
  }
  return files.sort();
}

function normalizeNewlines(text: string): string {
  return text.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
}

// フェンスコードブロックの内容を空行に置き換える（説明用の例を検査対象から外す）。
function stripFencedCode(text: string): string {
  let fenceChar = "";
  let fenceLength = 0;
  return normalizeNewlines(text)
    .split("\n")
    .map((line) => {
      const marker = /^\s{0,3}(`{3,}|~{3,})/.exec(line)?.[1];
      if (marker) {
        if (fenceChar === "") {
          fenceChar = marker[0]!;
          fenceLength = marker.length;
          return "";
        }
        if (marker[0] === fenceChar && marker.length >= fenceLength) {
          fenceChar = "";
          fenceLength = 0;
        }
        return "";
      }
      return fenceChar === "" ? line : "";
    })
    .join("\n");
}

// インラインコードを空白に置き換える（リンク抽出時にコード内の例を誤検出しない）。
function stripInlineCode(text: string): string {
  return text.replace(/(`+)([\s\S]*?)\1/g, (matched) => matched.replace(/[^\n]/g, " "));
}

function slugifyHeading(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/<[^>]*>/g, "")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[`*_~]/g, "")
    .replace(/[^\p{L}\p{M}\p{N}_\- ]/gu, "")
    .replace(/ /g, "-");
}

function headingAnchors(text: string): Set<string> {
  const anchors = new Set<string>();
  const seen = new Map<string, number>();
  for (const line of text.split("\n")) {
    const match = /^#{1,6}[ \t]+(.+?)[ \t]*$/.exec(line);
    if (!match) continue;
    const headingText = (match[1] ?? "").replace(/[ \t]+#+[ \t]*$/, "");
    const base = slugifyHeading(headingText);
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    anchors.add(count === 0 ? base : `${base}-${count}`);
  }
  return anchors;
}

function normalizeLinkLabel(label: string): string {
  return label.trim().replace(/\s+/g, " ").toLowerCase();
}

function* inlineLinkDestinations(
  text: string,
): Generator<{ destination: string; start: number; end: number }> {
  const bracket = /\\[^\n]|\[|\](?:\(\s*)?|\n[ \t]*\n/g;
  const angleDestination = /<([^<>\n]*)>/y;
  const linkEnd = /(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*\)/y;
  let labels = 0;
  for (let match = bracket.exec(text); match; match = bracket.exec(text)) {
    const token = match[0];
    if (token.startsWith("\n")) {
      labels = 0;
    } else if (token === "[") {
      labels++;
    } else if (labels > 0 && token.startsWith("]")) {
      labels--;
      if (token === "]") continue;
      const start = bracket.lastIndex;
      angleDestination.lastIndex = start;
      const angle = angleDestination.exec(text);
      let end = angle ? angleDestination.lastIndex : start;
      if (!angle) {
        let depth = 0;
        for (; end < text.length; end++) {
          const char = text.charAt(end);
          if (/\s/.test(char) || (char === ")" && depth === 0)) break;
          if (char === "\\" && /[()\\]/.test(text.charAt(end + 1))) {
            end++;
          } else if (char === "(") {
            depth++;
          } else if (char === ")") {
            depth--;
          }
        }
        if (depth !== 0 || end === start || text[start] === "<") continue;
      }
      linkEnd.lastIndex = end;
      if (!linkEnd.test(text)) continue;
      bracket.lastIndex = linkEnd.lastIndex;
      yield { destination: angle?.[1] ?? text.slice(start, end), start, end };
    }
  }
}

function extractLinkDestinations(text: string): string[] {
  const destinations = Array.from(inlineLinkDestinations(text), ({ destination }) => destination);

  // 参照形式リンク（[ガイド][guide] / [guide][]）の定義を集め、実際に参照されているものだけを加える。
  const definitions = new Map<string, string>();
  const definitionRanges: Array<{ start: number; end: number }> = [];
  const definitionPattern =
    /^[ \t]{0,3}\[([^\]\n]+)\]:[ \t]*(?:\n[ \t]*)?(<[^>\n]*>|[^\s<>]+)(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*$/gm;
  for (const match of text.matchAll(definitionPattern)) {
    definitionRanges.push({
      start: match.index ?? 0,
      end: (match.index ?? 0) + match[0].length,
    });
    const label = match[1] ?? "";
    if (label.startsWith("^")) continue;
    let destination = match[2] ?? "";
    if (destination.startsWith("<") && destination.endsWith(">")) {
      destination = destination.slice(1, -1);
    }
    const key = normalizeLinkLabel(label);
    if (key && !definitions.has(key)) definitions.set(key, destination);
  }
  const usagePattern = /!?\[([^\]\n]*)\]\[([^\]\n]*)\]/g;
  for (const match of text.matchAll(usagePattern)) {
    const label = (match[2] ?? "").trim() ? (match[2] ?? "") : (match[1] ?? "");
    const destination = definitions.get(normalizeLinkLabel(label));
    if (destination !== undefined) destinations.push(destination);
  }
  // 短縮参照リンク（[guide]）も、定義があれば宛先として解決する。
  // 直後に `(` / `[` が続く場合はインラインリンク・完全参照なので対象外とする。
  // 定義自体（`[guide]: ...` のラベル部分）は、コロン直後の一律除外ではなく実際の定義位置だけで除外する。
  // 本文中の「[guide]: 詳細」のような有効な短縮参照まで除外すると、欠落の見逃しになるため。
  const shortcutPattern = /!?\[([^\]\n]+)\]/g;
  for (const match of text.matchAll(shortcutPattern)) {
    const index = match.index ?? 0;
    const following = text[index + match[0].length];
    if (following === "(" || following === "[") continue;
    if (definitionRanges.some((range) => index >= range.start && index < range.end)) continue;
    const label = match[1] ?? "";
    if (label.trim().startsWith("^")) continue;
    const destination = definitions.get(normalizeLinkLabel(label));
    if (destination !== undefined) destinations.push(destination);
  }
  return destinations;
}

function isExternalDestination(destination: string): boolean {
  return /^[a-z][a-z0-9+.-]*:/i.test(destination) || destination.startsWith("//");
}

function splitDestination(destination: string): { pathPart: string; fragment: string } {
  const hashIndex = destination.indexOf("#");
  const beforeFragment = hashIndex === -1 ? destination : destination.slice(0, hashIndex);
  const fragment = hashIndex === -1 ? "" : destination.slice(hashIndex + 1);
  const queryIndex = beforeFragment.indexOf("?");
  return {
    pathPart: queryIndex === -1 ? beforeFragment : beforeFragment.slice(0, queryIndex),
    fragment,
  };
}

function decodeSafe(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

function resolveDestination(fromFile: string, pathPart: string, root: string): string {
  const decoded = decodeSafe(pathPart);
  if (decoded.startsWith("/")) {
    return path.join(root, decoded);
  }
  return path.resolve(path.dirname(fromFile), decoded);
}

function rootRealPath(root: string): string {
  const resolved = path.resolve(root);
  try {
    return realpathSync(resolved);
  } catch {
    return resolved;
  }
}

function isWithin(base: string, target: string): boolean {
  const rel = path.relative(base, target);
  return rel === "" || (rel !== ".." && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel));
}

// 存在しない末尾を含むパスも、実在する祖先の実パス経由で解決し、シンボリックリンク越しの脱出も判定する。
// リンク自体は lstatSync で辿るため、実在しない外部ターゲットへの壊れたリンクも宛先を解決できる。
function resolvedRealPath(absolute: string, depth = 0): string {
  let current = path.resolve(absolute);
  const tail: string[] = [];
  for (;;) {
    let stat: ReturnType<typeof lstatSync>;
    try {
      stat = lstatSync(current);
    } catch {
      const parent = path.dirname(current);
      if (parent === current) break;
      tail.unshift(path.basename(current));
      current = parent;
      continue;
    }
    if (stat.isSymbolicLink()) {
      try {
        const real = realpathSync(current);
        return tail.length > 0 ? path.join(real, ...tail) : real;
      } catch {
        // 壊れたリンクは実パス解決できないため、リンク先自体を解決する。
        if (depth >= 40) return path.resolve(absolute);
        let target: string;
        try {
          target = readlinkSync(current);
        } catch {
          return path.resolve(absolute);
        }
        const targetText = target.replace(/^\\\\\?\\UNC\\/i, "\\\\").replace(/^\\\\\?\\/, "");
        const targetAbsolute = path.resolve(path.dirname(current), targetText);
        const joined = tail.length > 0 ? path.join(targetAbsolute, ...tail) : targetAbsolute;
        return resolvedRealPath(joined, depth + 1);
      }
    }
    try {
      const real = realpathSync(current);
      return tail.length > 0 ? path.join(real, ...tail) : real;
    } catch {
      return path.resolve(absolute);
    }
  }
  return path.resolve(absolute);
}

function isInsideRoot(root: string, absolute: string): boolean {
  const rootAbsolute = path.resolve(root);
  // 字面（`..` を正規化済み）で範囲外と分かるパスは、ファイルシステムに触れる前に拒否する。
  if (!isWithin(rootAbsolute, path.resolve(absolute))) return false;
  return isWithin(rootRealPath(rootAbsolute), resolvedRealPath(absolute));
}

// ディレクトリへのリンクは配下の入口文書（SKILL.md / README.md）への導線とみなす。
function markdownCandidates(resolved: string, root: string): string[] {
  if (!isInsideRoot(root, resolved)) return [];
  if (!existsSync(resolved)) return [];
  const stat = statSync(resolved);
  if (stat.isFile()) {
    return resolved.toLowerCase().endsWith(".md") ? [resolved] : [];
  }
  if (stat.isDirectory()) {
    const candidates: string[] = [];
    for (const name of ["SKILL.md", "README.md"]) {
      const candidate = path.join(resolved, name);
      if (existsSync(candidate) && isInsideRoot(root, candidate)) candidates.push(candidate);
    }
    return candidates;
  }
  return [];
}

type FrontmatterResult =
  { ok: true; data: Record<string, unknown>; body: string } | { ok: false; error: string };

function parseSkillFrontmatter(content: string): FrontmatterResult {
  const text = normalizeNewlines(content);
  const match = /^---\n([\s\S]*?)\n---(?:\n|$)/.exec(text);
  if (!match) {
    return { ok: false, error: "frontmatter がありません" };
  }
  let data: unknown;
  try {
    data = parseYaml(match[1] ?? "");
  } catch (error) {
    const message = error instanceof Error ? (error.message.split("\n")[0] ?? "") : String(error);
    return { ok: false, error: `frontmatter の YAML が不正です: ${message}` };
  }
  if (typeof data !== "object" || data === null || Array.isArray(data)) {
    return { ok: false, error: "frontmatter は YAML マッピングである必要があります" };
  }
  return {
    ok: true,
    data: data as Record<string, unknown>,
    body: text.slice(match[0].length),
  };
}

function readDefinedScriptNames(root: string): Set<string> {
  const packageJsonPath = path.join(root, "package.json");
  if (!existsSync(packageJsonPath)) return new Set();
  try {
    const parsed = JSON.parse(readFileSync(packageJsonPath, "utf8")) as {
      scripts?: Record<string, string>;
    };
    return new Set(Object.keys(parsed.scripts ?? {}));
  } catch {
    return new Set();
  }
}

// フェンスを除いた本文から、未定義の pnpm スクリプト参照を重複なく集める。
function findUndefinedPnpmScripts(text: string, defined: Set<string>): string[] {
  const missing: string[] = [];
  for (const match of text.matchAll(/\bpnpm[ \t]+/g)) {
    // 出現ごとにバッククォートまたは行末までで評価する（行末までの貪欲な
    // マッチだと、同じ行の後続の参照を取りこぼすため）。
    const rest = text.slice((match.index ?? 0) + match[0].length);
    const segment = (rest.split("\n", 1)[0] ?? "").split("`")[0] ?? "";
    const tokens = segment.split(/\s+/).filter(Boolean);
    let command: string | undefined;
    let commandIndex = -1;
    for (let index = 0; index < tokens.length; index++) {
      const token = tokens[index]!;
      if (token === "--") break;
      if (token.startsWith("-")) {
        if (PNPM_VALUE_FLAGS.has(token) && !token.includes("=")) index++;
        continue;
      }
      command = token;
      commandIndex = index;
      break;
    }
    if (!command) continue;
    // `pnpm run <script>` の明示実行は、後続のスクリプト名を定義済みかで判定する（組み込み名でも未定義なら欠落）。
    let viaRun = false;
    if (command.replace(/^["'(]+/, "").replace(/[.,;:!?)\]}>"'、。]+$/, "") === "run") {
      viaRun = true;
      let script: string | undefined;
      for (let index = commandIndex + 1; index < tokens.length; index++) {
        const token = tokens[index]!;
        if (token === "--") break;
        if (token.startsWith("-")) {
          if (PNPM_VALUE_FLAGS.has(token) && !token.includes("=")) index++;
          continue;
        }
        script = token;
        break;
      }
      if (!script) continue;
      command = script;
    }
    const cleaned = command.replace(/^["'(]+/, "").replace(/[.,;:!?)\]}>"'、。]+$/, "");
    if (!PNPM_SCRIPT_NAME.test(cleaned)) continue;
    if (!viaRun && PNPM_BUILTINS.has(cleaned)) continue;
    if (!defined.has(cleaned) && !missing.includes(cleaned)) missing.push(cleaned);
  }
  return missing;
}

// 外部 URL（scheme://...）の範囲を空白に置き換える。URL 内の scripts/ をローカル参照と誤認しないため。
// 有効な外部リンクの宛先はリンク宛先の文法で全体をマスクする（裸の宛先に使える `'` を含む場合も途切れない）。
// 角括弧の宛先（<https://...v(1)>）は閉じ括弧まで、裸の URL は丸括弧を含めて全範囲を対象とする。
function maskExternalUrls(text: string): string {
  const mask = (matched: string): string => matched.replace(/[^\n]/g, " ");
  const parts: string[] = [];
  let offset = 0;
  for (const { destination, start, end } of inlineLinkDestinations(text)) {
    if (!isExternalDestination(destination)) continue;
    parts.push(text.slice(offset, start), mask(text.slice(start, end)));
    offset = end;
  }
  parts.push(text.slice(offset));
  return parts
    .join("")
    .replace(
      /(^[ \t]{0,3}\[[^\]\n]+\]:[ \t]*(?:\n[ \t]*)?)(<[a-z][a-z0-9+.-]*:\/\/[^>\n]*>|[a-z][a-z0-9+.-]*:\/\/\S+)/gim,
      (_matched, prefix: string, destination: string) => prefix + mask(destination),
    )
    .replace(/<[a-z][a-z0-9+.-]*:\/\/[^>\n]*>/gi, mask)
    .replace(/[a-z][a-z0-9+.-]*:\/\/[^\s`'"[\]<>|]+/gi, mask);
}

// フェンスを除いた本文から、実在しない scripts/ 参照を重複なく集める。
function findMissingScriptReferences(text: string, root: string, fromFile: string): string[] {
  const missing: string[] = [];
  for (const match of maskExternalUrls(text).matchAll(
    /(?<![\w./-])(scripts\/[^\s`'"()[\]<>|]+)/g,
  )) {
    if (!match[1]) continue;
    const ref = match[1].replace(/[.,;:、。]+$/, "").replace(/:\d+$/, "");
    if (/[*?{]/.test(ref)) continue;
    const fromRoot = path.join(root, ref);
    if (existsSync(fromRoot) && isInsideRoot(root, fromRoot)) continue;
    const fromFileDir = path.resolve(path.dirname(fromFile), ref);
    if (existsSync(fromFileDir) && isInsideRoot(root, fromFileDir)) continue;
    if (!missing.includes(ref)) missing.push(ref);
  }
  return missing;
}

export interface SkillCheckResult {
  errors: string[];
  warnings: string[];
}

export function checkSkills(root: string): SkillCheckResult {
  const errors = new Set<string>();
  const warnings: string[] = [];
  const skillsDir = path.join(root, ".agents", "skills");
  if (!existsSync(skillsDir)) {
    errors.add(".agents/skills: Skill ディレクトリが見つかりません");
    return { errors: [...errors], warnings };
  }

  const markdownFiles = collectMarkdownFiles(skillsDir);
  const definedScripts = readDefinedScriptNames(root);

  // 検査対象本文（SKILL.md は frontmatter を除く）をファイルごとに用意する。
  const scanTextCache = new Map<string, string>();
  const scanTextOf = (absolute: string): string => {
    const cached = scanTextCache.get(absolute);
    if (cached !== undefined) return cached;
    const content = readFileSync(absolute, "utf8");
    let text = normalizeNewlines(content);
    if (path.basename(absolute) === "SKILL.md") {
      const parsed = parseSkillFrontmatter(content);
      if (parsed.ok) text = parsed.body;
    }
    scanTextCache.set(absolute, text);
    return text;
  };

  const anchorCache = new Map<string, Set<string>>();
  const anchorsOf = (absolute: string): Set<string> => {
    const cached = anchorCache.get(absolute);
    if (cached) return cached;
    // 見出し中のインラインコードは GitHub のアンカー生成に含まれるため、ここでは除去しない。
    const anchors = headingAnchors(stripFencedCode(scanTextOf(absolute)));
    anchorCache.set(absolute, anchors);
    return anchors;
  };

  // frontmatter の検査（SKILL.md の name・description・重複・単独利用の宣言）。
  const skillNameByFile = new Map<string, string>();
  const standaloneSkills = new Set<string>();
  for (const file of markdownFiles) {
    if (path.basename(file) !== "SKILL.md") continue;
    const rel = toPosixRelative(root, file);
    const parsed = parseSkillFrontmatter(readFileSync(file, "utf8"));
    if (!parsed.ok) {
      errors.add(`${rel}: ${parsed.error}`);
      continue;
    }
    const name = parsed.data.name;
    const directoryName = path.basename(path.dirname(file));
    if (typeof name !== "string" || name.trim() === "") {
      errors.add(`${rel}: frontmatter の name がありません`);
    } else {
      skillNameByFile.set(file, name);
      if (name !== directoryName) {
        errors.add(
          `${rel}: frontmatter の name "${name}" がディレクトリ名 "${directoryName}" と不一致です`,
        );
      }
    }
    const description = parsed.data.description;
    if (typeof description !== "string" || description.trim() === "") {
      errors.add(`${rel}: frontmatter の description が空です`);
    }
    if (parsed.data.standalone === true) {
      standaloneSkills.add(path.resolve(file));
    }
  }
  const filesByName = new Map<string, string[]>();
  for (const [file, name] of skillNameByFile) {
    const files = filesByName.get(name) ?? [];
    files.push(file);
    filesByName.set(name, files);
  }
  for (const [name, files] of filesByName) {
    if (files.length < 2) continue;
    for (const file of files) {
      errors.add(`${toPosixRelative(root, file)}: Skill 名 "${name}" が重複しています`);
    }
  }

  // 相対リンク・見出しアンカー・Script 参照・pnpm スクリプト参照の検査。
  for (const file of markdownFiles) {
    const rel = toPosixRelative(root, file);
    const withoutFences = stripFencedCode(scanTextOf(file));
    const withoutCode = stripInlineCode(withoutFences);

    const reportedDestinations = new Set<string>();
    for (const destination of extractLinkDestinations(withoutCode)) {
      if (isExternalDestination(destination)) continue;
      if (reportedDestinations.has(destination)) continue;
      reportedDestinations.add(destination);
      const { pathPart, fragment } = splitDestination(destination);
      const resolved = pathPart ? resolveDestination(file, pathPart, root) : file;
      if (!isInsideRoot(root, resolved)) {
        errors.add(`${rel}: リンク先がリポジトリ外を指しています: ${destination}`);
        continue;
      }
      if (!existsSync(resolved)) {
        errors.add(`${rel}: リンク先が存在しません: ${destination}`);
        continue;
      }
      if (fragment && resolved.toLowerCase().endsWith(".md") && statSync(resolved).isFile()) {
        if (!anchorsOf(resolved).has(decodeSafe(fragment))) {
          errors.add(`${rel}: リンクの見出しが存在しません: ${destination}`);
        }
      }
    }

    for (const ref of findMissingScriptReferences(withoutFences, root, file)) {
      errors.add(`${rel}: 存在しない Script 参照です: ${ref}`);
    }
    for (const command of findUndefinedPnpmScripts(withoutFences, definedScripts)) {
      errors.add(`${rel}: package.json に未定義の pnpm スクリプトです: pnpm ${command}`);
    }
  }

  // 到達性: AGENTS.md を起点に相対リンクを辿り、届かない Skill を警告する。
  const visited = new Set<string>();
  const agentsPath = path.join(root, "AGENTS.md");
  if (existsSync(agentsPath)) {
    const start = path.resolve(agentsPath);
    visited.add(start);
    const queue: string[] = [start];
    while (queue.length > 0) {
      const current = queue.shift()!;
      const text = stripInlineCode(stripFencedCode(scanTextOf(current)));
      for (const destination of extractLinkDestinations(text)) {
        if (isExternalDestination(destination)) continue;
        const { pathPart } = splitDestination(destination);
        if (!pathPart) continue;
        const resolved = resolveDestination(current, pathPart, root);
        if (!isInsideRoot(root, resolved)) {
          errors.add(
            `${toPosixRelative(root, current)}: リンク先がリポジトリ外を指しています: ${destination}`,
          );
          continue;
        }
        for (const candidate of markdownCandidates(resolved, root)) {
          const resolvedCandidate = path.resolve(candidate);
          if (!visited.has(resolvedCandidate)) {
            visited.add(resolvedCandidate);
            queue.push(resolvedCandidate);
          }
        }
      }
    }
  }
  for (const file of markdownFiles) {
    if (path.basename(file) !== "SKILL.md") continue;
    if (standaloneSkills.has(path.resolve(file))) continue;
    if (!visited.has(path.resolve(file))) {
      warnings.push(
        `${toPosixRelative(root, file)}: 警告: AGENTS.md から到達できません（入口からの導線がありません）`,
      );
    }
  }

  return { errors: [...errors], warnings };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  let root = path.resolve(import.meta.dirname, "../..");
  const args = process.argv.slice(2);
  for (let index = 0; index < args.length; index++) {
    const arg = args[index]!;
    const nextArg = args[index + 1];
    if (arg === "--root" && nextArg) {
      root = path.resolve(nextArg);
      index++;
    } else if (arg.startsWith("--root=")) {
      root = path.resolve(arg.slice("--root=".length));
    }
  }
  const { errors, warnings } = checkSkills(root);
  for (const warning of warnings) {
    console.error(warning);
  }
  for (const error of errors) {
    console.error(error);
  }
  console.log(`Skill 検査: ${errors.length} 件のエラー、${warnings.length} 件の警告`);
  process.exitCode = errors.length ? 1 : 0;
}

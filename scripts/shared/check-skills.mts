import {
  existsSync,
  globSync,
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

// pnpm 12 のヘルプに掲載されるコマンドと別名。run を明示した場合はスクリプトとして検査する。
const PNPM_BUILTINS = new Set([
  "access",
  "add",
  "adduser",
  "approve",
  "approve-builds",
  "audit",
  "bin",
  "bugs",
  "c",
  "cache",
  "cat-file",
  "cat-index",
  "change",
  "ci",
  "clean",
  "clean-install",
  "completion",
  "config",
  "create",
  "dedupe",
  "deploy",
  "deprecate",
  "dislink",
  "dist-tag",
  "dist-tags",
  "dlx",
  "docs",
  "doctor",
  "edit",
  "env",
  "exec",
  "fetch",
  "find",
  "find-hash",
  "get",
  "help",
  "home",
  "i",
  "ic",
  "ignored-builds",
  "import",
  "info",
  "init",
  "install",
  "install-clean",
  "install-test",
  "issues",
  "it",
  "la",
  "lane",
  "licences",
  "licenses",
  "link",
  "list",
  "ll",
  "ln",
  "login",
  "logout",
  "ls",
  "m",
  "multi",
  "outdated",
  "owner",
  "owners",
  "pack",
  "pack-app",
  "patch",
  "patch-commit",
  "patch-remove",
  "peer",
  "peers",
  "permissions",
  "ping",
  "pipeline",
  "pkg",
  "pm",
  "prefix",
  "profile",
  "prune",
  "publish",
  "purge",
  "rb",
  "rebuild",
  "recursive",
  "remove",
  "repo",
  "restart",
  "rm",
  "root",
  "rt",
  "run",
  "run-script",
  "runtime",
  "s",
  "sbom",
  "se",
  "search",
  "self-update",
  "server",
  "set",
  "set-script",
  "setup",
  "shim",
  "show",
  "ss",
  "stage",
  "star",
  "stars",
  "start",
  "stop",
  "store",
  "t",
  "tasks",
  "team",
  "test",
  "token",
  "tst",
  "un",
  "undeprecate",
  "uni",
  "uninstall",
  "unlink",
  "unpublish",
  "unstar",
  "up",
  "update",
  "upgrade",
  "v",
  "version",
  "view",
  "whoami",
  "why",
  "with",
  "xmas",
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
    .replace(
      /(\x60+)(.*?)\1|(?<![\p{L}\p{N}_])(__?)(?![\s_])(\S(?:.*?\S)?)\3(?![\p{L}\p{N}_])/gu,
      "$2$4",
    )
    .replace(/[\x60*~]/g, "")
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

interface PnpmPackage {
  directory: string;
  name: string;
  scripts: Set<string>;
}

function readPnpmPackage(root: string, directory: string): PnpmPackage {
  const packageJsonPath = path.join(root, directory, "package.json");
  try {
    const parsed = JSON.parse(readFileSync(packageJsonPath, "utf8")) as {
      name?: string;
      scripts?: Record<string, string>;
    };
    return {
      directory,
      name: parsed.name ?? "",
      scripts: new Set(Object.keys(parsed.scripts ?? {})),
    };
  } catch {
    return { directory, name: "", scripts: new Set() };
  }
}

function readPnpmWorkspace(root: string): PnpmPackage[] {
  const workspaceFile = path.join(root, "pnpm-workspace.yaml");
  const packages = [readPnpmPackage(root, ".")];
  if (!existsSync(workspaceFile)) return packages;
  const config = parseYaml(readFileSync(workspaceFile, "utf8")) as { packages?: string[] } | null;
  const patterns = config?.packages ?? ["**"];
  const exclude = [
    "**/node_modules/**",
    "**/.git/**",
    ...patterns
      .filter((pattern) => pattern.startsWith("!"))
      .map((pattern) => path.posix.join(pattern.slice(1), "package.json")),
  ];
  for (const manifest of globSync(
    patterns
      .filter((pattern) => !pattern.startsWith("!"))
      .map((pattern) => path.posix.join(pattern, "package.json")),
    { cwd: root, exclude },
  )) {
    const directory = path.dirname(manifest).split(path.sep).join("/");
    if (directory !== "." && isInsideRoot(root, path.resolve(root, manifest))) {
      packages.push(readPnpmPackage(root, directory));
    }
  }
  return packages;
}

function matchesPnpmFilter(pkg: PnpmPackage, filter: string, packages: PnpmPackage[]): boolean {
  if (filter.startsWith("./")) return path.posix.matchesGlob(pkg.directory, filter.slice(2));
  if (path.posix.matchesGlob(pkg.name, filter)) return true;
  return (
    !filter.includes("/") &&
    !filter.includes("*") &&
    pkg.name.endsWith(`/${filter}`) &&
    packages.filter(
      (candidate) => candidate.name === filter || candidate.name.endsWith(`/${filter}`),
    ).length === 1
  );
}

// フェンスを除いた本文から、未定義の pnpm スクリプト参照を重複なく集める。
function findUndefinedPnpmScripts(text: string, packages: PnpmPackage[], root: string): string[] {
  const missing: string[] = [];
  for (const match of text.matchAll(/\bpnpm[ \t]+/g)) {
    // 出現ごとにバッククォートまたは行末までで評価する（行末までの貪欲な
    // マッチだと、同じ行の後続の参照を取りこぼすため）。
    const rest = text.slice((match.index ?? 0) + match[0].length);
    const segment = (rest.split("\n", 1)[0] ?? "").split("`")[0] ?? "";
    const tokens = segment.match(/"[^"]*"|'[^']*'|\S+/g) ?? [];
    let command = "";
    let viaRun = false;
    const filters: string[] = [];
    let directory = ".";
    for (let index = 0; index < tokens.length; index++) {
      const token = tokens[index]!;
      if (token === "--") break;
      if (token.startsWith("-")) {
        const [flag, inlineValue] = token.split(/=(.*)/s, 2);
        if (flag && PNPM_VALUE_FLAGS.has(flag)) {
          const value = (inlineValue ?? tokens[++index] ?? "").replace(/^["']|["']$/g, "");
          if (flag === "--filter" || flag === "-F") filters.push(value);
          else directory = path.posix.normalize(value.replaceAll("\\", "/")).replace(/\/$/, "");
        }
        continue;
      }
      const name = token.replace(/^["'(]+/, "").replace(/[.,;:!?)\]}>"'、。]+$/, "");
      if (!viaRun && (name === "run" || name === "run-script")) {
        viaRun = true;
      } else {
        command = name;
        break;
      }
    }
    if (!PNPM_SCRIPT_NAME.test(command) || (!viaRun && PNPM_BUILTINS.has(command))) continue;
    const positive = filters.filter((filter) => !filter.startsWith("!"));
    const negative = filters.filter((filter) => filter.startsWith("!"));
    const selected = filters.length
      ? packages.filter(
          (pkg) =>
            (!positive.length ||
              positive.some((filter) => matchesPnpmFilter(pkg, filter, packages))) &&
            !negative.some((filter) => matchesPnpmFilter(pkg, filter.slice(1), packages)),
        )
      : [packages.find((pkg) => pkg.directory === directory) ?? readPnpmPackage(root, directory)];
    if (!selected.some((pkg) => pkg.scripts.has(command)) && !missing.includes(command)) {
      missing.push(command);
    }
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
    /(?<![\w./-])((?:\.\.?\/)*scripts\/[^\s`'"()[\]<>|]+)/g,
  )) {
    if (!match[1]) continue;
    const ref = match[1].replace(/[.,;:、。]+$/, "").replace(/:\d+$/, "");
    if (/[*?{]/.test(ref)) continue;
    const fromRoot = path.join(root, ref);
    if (ref.startsWith("scripts/") && existsSync(fromRoot) && isInsideRoot(root, fromRoot))
      continue;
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

  for (const entry of readdirSync(skillsDir, { withFileTypes: true })) {
    const skillDirectory = path.join(skillsDir, entry.name);
    const expected = toPosixRelative(root, path.join(skillDirectory, "SKILL.md"));
    if (entry.isSymbolicLink()) {
      errors.add(`${expected}: Skill ディレクトリはシンボリックリンクにできません`);
    } else if (entry.isDirectory()) {
      const definition = readdirSync(skillDirectory, { withFileTypes: true }).find(
        (file) => file.name === "SKILL.md",
      );
      if (!definition?.isFile()) errors.add(`${expected}: 実ファイルの SKILL.md が必要です`);
    }
  }
  const markdownFiles = collectMarkdownFiles(skillsDir);
  const packages = readPnpmWorkspace(root);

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
    for (const command of findUndefinedPnpmScripts(withoutFences, packages, root)) {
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

  // #1039 機械検査 1〜5
  const skillsRoot = path.join(root, ".agents/skills");
  const skillDirs = existsSync(skillsRoot)
    ? readdirSync(skillsRoot, { withFileTypes: true })
        .filter((e) => e.isDirectory() || e.isSymbolicLink())
        .map((e) => path.join(skillsRoot, e.name))
    : [];
  const skillNames = skillDirs.map((d) => path.basename(d));
  const skillGraph = new Map<string, Set<string>>();
  for (const name of skillNames) {
    skillGraph.set(name, new Set());
  }

  // 1. Skill 間リンク・パス参照禁止（例外: issue-router -> dev-workflow のみ）
  // 2. Skill 間有向グラフの循環禁止
  for (const file of markdownFiles) {
    const rel = toPosixRelative(root, file);
    if (!rel.startsWith(".agents/skills/")) continue;
    const parts = rel.split("/");
    const currentSkill = parts[2];
    if (!currentSkill) continue;

    const withoutFences = stripFencedCode(scanTextOf(file));
    const text = stripInlineCode(withoutFences);
    for (const destination of extractLinkDestinations(text)) {
      if (isExternalDestination(destination)) continue;
      const { pathPart } = splitDestination(destination);
      if (!pathPart) continue;
      const resolved = resolveDestination(file, pathPart, root);
      const resolvedRel = toPosixRelative(root, resolved);
      if (resolvedRel.startsWith(".agents/skills/")) {
        const targetSkill = resolvedRel.split("/")[2];
        if (targetSkill && targetSkill !== currentSkill) {
          skillGraph.get(currentSkill)?.add(targetSkill);
          if (!(currentSkill === "issue-router" && targetSkill === "dev-workflow")) {
            errors.add(
              `${rel}: 他 Skill (${targetSkill}) へのリンク・パス参照は禁止されています: ${destination}`,
            );
          }
        }
      }
    }

    // コードスパン内・プレーンテキスト内のパス参照も検出する
    for (const match of withoutFences.matchAll(/(?:\.agents\/skills\/|\.\.\/)([a-z0-9-]+)\//g)) {
      const targetSkill = match[1];
      if (targetSkill && targetSkill !== currentSkill && skillNames.includes(targetSkill)) {
        skillGraph.get(currentSkill)?.add(targetSkill);
        if (!(currentSkill === "issue-router" && targetSkill === "dev-workflow")) {
          errors.add(
            `${rel}: 他 Skill (${targetSkill}) へのパス参照は禁止されています: ${match[0]}`,
          );
        }
      }
    }
  }

  // 有向グラフの循環検出（DFS）
  const color = new Map<string, 0 | 1 | 2>();
  const dfsCycle = (node: string, stack: string[]): void => {
    color.set(node, 1);
    stack.push(node);
    for (const next of skillGraph.get(node) ?? []) {
      const c = color.get(next) ?? 0;
      if (c === 1) {
        const idx = stack.indexOf(next);
        const cycle = [...stack.slice(idx), next].join(" -> ");
        errors.add(`.agents/skills: Skill 間の依存グラフに循環があります: ${cycle}`);
      } else if (c === 0) {
        dfsCycle(next, stack);
      }
    }
    stack.pop();
    color.set(node, 2);
  };
  for (const name of skillNames) {
    if ((color.get(name) ?? 0) === 0) {
      dfsCycle(name, []);
    }
  }

  // 3. .agents/skills/*/scripts/ 新規追加および逆依存禁止
  for (const dir of skillDirs) {
    const scriptsDir = path.join(dir, "scripts");
    if (existsSync(scriptsDir)) {
      errors.add(
        `${toPosixRelative(root, scriptsDir)}/: Skill 配下に scripts/ ディレクトリは配置できません`,
      );
    }
  }
  // 逆依存検査の正当な例外（Skill 検査・同期・フックガード・ルーティング照合・テストフィクスチャ・Frontend ガイド）
  const reverseDepExcluded = new Set([
    "scripts/shared/check-skills.mts", // Skill 検査スクリプト本体
    "scripts/shared/check-skills.test.mts", // Skill 検査の単体テスト
    "scripts/shared/sync-skill-references.mts", // 共有 references 同期スクリプト
    "scripts/shared/sync-skill-references.test.mts", // 共有 references 同期の単体テスト
    "scripts/shared/run-git-hook.mts", // .agents/skills/*/scripts の実行を阻止するフックガード
    "scripts/shared/check-layers.test.mts", // レイヤー境界テスト内の Skill パスフィクスチャ
    "scripts/workflow/resolve-routing.mts", // Issue ルーティング設定の解決スクリプト
    "scripts/workflow/resolve-routing.test.mts", // ルーティング解決の単体テスト
    "scripts/workflow/routing.test.mts", // routing.json 整合性テスト
    "scripts/workflow/check-readiness.test.mts", // readiness 検査の単体テスト
    "frontend/AGENTS.md", // Frontend 開発ガイドからの正当な Skill 案内
  ]);
  const reverseDepExts = /\.(?:ts|mts|js|mjs|py|json|yml|yaml|md|sh)$/;
  const reverseDepPatterns = [
    "scripts/**/*",
    ".github/**/*",
    "package.json",
    "backend/**/*",
    "frontend/**/*",
  ];
  for (const pattern of reverseDepPatterns) {
    for (const rawRel of globSync(pattern, { cwd: root })) {
      const rel = rawRel.replaceAll("\\", "/");
      if (
        reverseDepExcluded.has(rel) ||
        rel.includes("/node_modules/") ||
        !reverseDepExts.test(rel)
      ) {
        continue;
      }
      const absFile = path.join(root, rel);
      if (!existsSync(absFile) || !statSync(absFile).isFile()) continue;
      const content = readFileSync(absFile, "utf8");
      if (/\.agents[\\/]+skills(?:[\\/]|["'])|["']\.agents["'],\s*["']skills["']/.test(content)) {
        errors.add(`${rel}: .agents/skills/ への逆依存が禁止されています`);
      }
    }
  }

  // 4. 生成ヘッダ付き references/ 同梱物と .agents/references/shared/ 正本のバイト一致検証
  const sharedRefRoot = path.join(root, ".agents/references/shared");
  for (const rawRel of globSync(".agents/skills/*/references/**/*.md", { cwd: root })) {
    const rel = rawRel.replaceAll("\\", "/");
    const absFile = path.join(root, rel);
    if (!existsSync(absFile) || !statSync(absFile).isFile()) continue;
    const content = readFileSync(absFile, "utf8");
    const match =
      /^<!--\s*GENERATED FROM \.agents\/references\/shared\/([^\s]+)(?:\s+—\s+DO NOT EDIT DIRECTLY)?\s*-->\r?\n(?:\r?\n)?/.exec(
        content,
      );
    if (match) {
      const sharedName = match[1]!;
      const body = content.slice(match[0].length);
      const sharedPath = path.join(sharedRefRoot, sharedName);
      if (!existsSync(sharedPath)) {
        errors.add(`${rel}: 正本 .agents/references/shared/${sharedName} が存在しません`);
      } else {
        const expected = readFileSync(sharedPath, "utf8").replaceAll("\r\n", "\n");
        const normalizedBody = body.replaceAll("\r\n", "\n");
        if (
          Buffer.compare(Buffer.from(normalizedBody, "utf8"), Buffer.from(expected, "utf8")) !== 0
        ) {
          errors.add(`${rel}: 正本 .agents/references/shared/${sharedName} とバイト一致しません`);
        }
      }
    }
  }

  // 5. description 内の他 Skill 名言及禁止、サイズ超過警告、孤立 references/ 検出
  for (const dir of skillDirs) {
    const skillName = path.basename(dir);
    const skillMd = path.join(dir, "SKILL.md");
    if (!existsSync(skillMd) || !statSync(skillMd).isFile()) continue;
    const rel = toPosixRelative(root, skillMd);
    const raw = readFileSync(skillMd, "utf8");
    const fmMatch = /^---\r?\n([\s\S]*?)\r?\n---/.exec(raw);
    if (fmMatch) {
      try {
        const fm = parseYaml(fmMatch[1]!) as { description?: unknown } | null;
        const desc = typeof fm?.description === "string" ? fm.description : "";
        for (const other of skillNames) {
          if (other === skillName) continue;
          if (skillName === "issue-router" && other === "dev-workflow") continue;
          const re = new RegExp(`(^|[^a-zA-Z0-9_-])${other}([^a-zA-Z0-9_-]|$)`);
          if (re.test(desc)) {
            errors.add(
              `${rel}: description 内で他 Skill (${other}) に言及することは禁止されています`,
            );
          }
        }
      } catch {
        // YAML パースエラーは既存の検査で報告済み
      }
    }

    const sizeBytes = Buffer.byteLength(raw, "utf8");
    const isEntry = skillName === "dev-workflow" || skillName === "issue-router";
    const limitBytes = isEntry ? 10240 : 15360;
    if (sizeBytes > limitBytes) {
      const limitLabel = isEntry ? "10KB (10,240 bytes)" : "15KB (15,360 bytes)";
      warnings.push(
        `${rel}: 警告: ファイルサイズ (${sizeBytes} bytes) が上限 ${limitLabel} を超過しています`,
      );
    }

    // 1行長警告（コードブロック外で 400 文字超）
    const withoutFencesForLen = stripFencedCode(raw);
    const linesForLen = withoutFencesForLen.split(/\r?\n/);
    for (let i = 0; i < linesForLen.length; i++) {
      const line = linesForLen[i]!;
      if (line.length > 400) {
        warnings.push(
          `${rel}:${i + 1}: 警告: 1 行が 400 文字を超過しています (${line.length} 文字)`,
        );
      }
    }

    const refsDir = path.join(dir, "references");
    if (existsSync(refsDir)) {
      const linkedFiles = new Set<string>();
      const collectLinks = (sourceFile: string, sourceText: string): void => {
        for (const dest of extractLinkDestinations(stripInlineCode(stripFencedCode(sourceText)))) {
          if (isExternalDestination(dest)) continue;
          const { pathPart } = splitDestination(dest);
          if (pathPart) {
            linkedFiles.add(path.resolve(path.dirname(sourceFile), pathPart));
          }
        }
      };
      collectLinks(skillMd, raw);
      const refFiles = globSync("**/*", { cwd: refsDir });
      for (const refRel of refFiles) {
        const refFile = path.join(refsDir, refRel);
        if (existsSync(refFile) && statSync(refFile).isFile() && refRel.endsWith(".md")) {
          collectLinks(refFile, readFileSync(refFile, "utf8"));
        }
      }
      for (const refRel of refFiles) {
        const refFile = path.join(refsDir, refRel);
        if (!existsSync(refFile) || !statSync(refFile).isFile()) continue;
        if (!linkedFiles.has(path.resolve(refFile))) {
          warnings.push(
            `${toPosixRelative(root, refFile)}: 警告: SKILL.md から参照されていない孤立した references/ ファイルです`,
          );
        }
      }
    }
  }

  for (const docRel of ["AGENTS.md", ".agents/project-context.md"]) {
    const docPath = path.join(root, docRel);
    if (existsSync(docPath)) {
      const sizeBytes = statSync(docPath).size;
      if (sizeBytes > 8192) {
        warnings.push(
          `${docRel}: 警告: ファイルサイズ (${sizeBytes} bytes) が上限 8KB (8,192 bytes) を超過しています`,
        );
      }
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

/**
 * エージェント失敗ログ（.cache/agent-failures/*.jsonl）を集計・分類し、
 * 再発傾向のある失敗パターンを検出するフィードバックループ用 Evals スクリプト。
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

export interface FailureRecord {
	timestamp: string;
	tool: string;
	target: string;
	errorSummary: string;
	cause?: string;
	signature: string;
}

export interface RecurringSignature {
	signature: string;
	count: number;
	category: string;
	sampleTarget: string;
	sampleSummary: string;
}

export interface AgentLoopEvalReport {
	totalFailures: number;
	filesScanned: number;
	byCategory: Record<string, number>;
	byTool: Record<string, number>;
	recurringSignatures: RecurringSignature[];
	threshold: number;
	hasAlert: boolean;
}

const DEFAULT_THRESHOLD = 2;

const CATEGORY_RULES: ReadonlyArray<{ category: string; pattern: RegExp }> = [
	{
		category: "boundary",
		pattern: /boundar|import-linter|source-boundaries|依存方向|layer/i,
	},
	{
		category: "typecheck",
		pattern: /typecheck|tsc|mypy|ts\d{4}|型エラー/i,
	},
	{
		category: "lint",
		pattern: /biome|ruff|lint|format|prettier/i,
	},
	{
		category: "runtime",
		pattern: /runtime|postgres|alembic|migration|lock|55P03|40P01|40001/i,
	},
	{
		category: "test",
		pattern: /pytest|vitest|playwright|storybook|\btest\b|assert/i,
	},
];

/** 失敗レコードの分類カテゴリを判定する。 */
export function classifyFailureCategory(
	record: Pick<FailureRecord, "cause" | "errorSummary" | "target">,
): string {
	const haystack = [record.cause ?? "", record.errorSummary, record.target]
		.join(" ")
		.trim();
	for (const rule of CATEGORY_RULES) {
		if (rule.pattern.test(haystack)) {
			return rule.category;
		}
	}
	return "other";
}

function incrementCount(counter: Record<string, number>, key: string): void {
	counter[key] = (counter[key] ?? 0) + 1;
}

function parseJsonlRecords(filePath: string): FailureRecord[] {
	const raw = fs.readFileSync(filePath, "utf8");
	const records: FailureRecord[] = [];
	for (const line of raw.split(/\r?\n/)) {
		const trimmed = line.trim();
		if (!trimmed) {
			continue;
		}
		try {
			const parsed = JSON.parse(trimmed) as Partial<FailureRecord>;
			if (
				typeof parsed.signature === "string" &&
				typeof parsed.tool === "string" &&
				typeof parsed.target === "string" &&
				typeof parsed.errorSummary === "string"
			) {
				records.push({
					timestamp: typeof parsed.timestamp === "string" ? parsed.timestamp : "",
					tool: parsed.tool,
					target: parsed.target,
					errorSummary: parsed.errorSummary,
					cause: typeof parsed.cause === "string" ? parsed.cause : undefined,
					signature: parsed.signature,
				});
			}
		} catch {
			// 壊れた行は集計を止めずにスキップする。
		}
	}
	return records;
}

/** `.cache/agent-failures/*.jsonl` を走査して失敗傾向レポートを生成する。 */
export function evaluateFailureLogs(
	root: string,
	options: { threshold?: number } = {},
): AgentLoopEvalReport {
	const threshold = Math.max(1, options.threshold ?? DEFAULT_THRESHOLD);
	const failuresDir = path.join(root, ".cache", "agent-failures");
	const byCategory: Record<string, number> = {};
	const byTool: Record<string, number> = {};
	const grouped = new Map<
		string,
		{ count: number; category: string; sampleTarget: string; sampleSummary: string }
	>();

	if (!fs.existsSync(failuresDir)) {
		return {
			totalFailures: 0,
			filesScanned: 0,
			byCategory,
			byTool,
			recurringSignatures: [],
			threshold,
			hasAlert: false,
		};
	}

	const entries = fs
		.readdirSync(failuresDir, { withFileTypes: true })
		.filter((entry) => entry.isFile() && entry.name.endsWith(".jsonl"))
		.sort((a, b) => a.name.localeCompare(b.name));

	let totalFailures = 0;
	for (const entry of entries) {
		const records = parseJsonlRecords(path.join(failuresDir, entry.name));
		for (const record of records) {
			totalFailures += 1;
			const category = classifyFailureCategory(record);
			incrementCount(byCategory, category);
			incrementCount(byTool, record.tool);

			const existing = grouped.get(record.signature);
			if (existing) {
				existing.count += 1;
			} else {
				grouped.set(record.signature, {
					count: 1,
					category,
					sampleTarget: record.target,
					sampleSummary: record.errorSummary,
				});
			}
		}
	}

	const recurringSignatures: RecurringSignature[] = [];
	for (const [signature, info] of grouped.entries()) {
		if (info.count >= threshold) {
			recurringSignatures.push({
				signature,
				count: info.count,
				category: info.category,
				sampleTarget: info.sampleTarget,
				sampleSummary: info.sampleSummary,
			});
		}
	}
	recurringSignatures.sort(
		(a, b) => b.count - a.count || a.signature.localeCompare(b.signature),
	);

	return {
		totalFailures,
		filesScanned: entries.length,
		byCategory,
		byTool,
		recurringSignatures,
		threshold,
		hasAlert: recurringSignatures.length > 0,
	};
}

/** 集計レポートを人間・エージェント向けの Markdown 文字列へ整形する。 */
export function formatEvalReportMarkdown(report: AgentLoopEvalReport): string {
	const lines: string[] = [
		"## エージェント失敗ログ Evals レポート",
		"",
		`- 走査ファイル数: ${report.filesScanned}`,
		`- 総失敗件数: ${report.totalFailures}`,
		`- 再発しきい値: ${report.threshold} 件以上`,
		`- 警告状態: ${report.hasAlert ? "あり" : "なし"}`,
	];

	const categoryEntries = Object.entries(report.byCategory).sort(
		(a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
	);
	if (categoryEntries.length > 0) {
		lines.push("", "### カテゴリ別件数");
		for (const [category, count] of categoryEntries) {
			lines.push(`- ${category}: ${count}`);
		}
	}

	const toolEntries = Object.entries(report.byTool).sort(
		(a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
	);
	if (toolEntries.length > 0) {
		lines.push("", "### ツール別件数");
		for (const [tool, count] of toolEntries) {
			lines.push(`- ${tool}: ${count}`);
		}
	}

	if (report.recurringSignatures.length > 0) {
		lines.push("", "### 再発シグネチャ");
		for (const item of report.recurringSignatures) {
			lines.push(
				`- \`${item.signature}\` (${item.count}回 / ${item.category}): ${item.sampleTarget} — ${item.sampleSummary}`,
			);
		}
	}

	return lines.join("\n");
}

function parseCliArgs(argv: string[]): {
	json: boolean;
	strict: boolean;
	threshold: number;
} {
	let json = false;
	let strict = false;
	let threshold = DEFAULT_THRESHOLD;

	for (let i = 0; i < argv.length; i += 1) {
		const arg = argv[i];
		if (arg === "--json") {
			json = true;
		} else if (arg === "--strict") {
			strict = true;
		} else if (arg === "--threshold") {
			const next = argv[i + 1];
			if (next) {
				const parsed = Number.parseInt(next, 10);
				if (Number.isFinite(parsed) && parsed >= 1) {
					threshold = parsed;
				}
				i += 1;
			}
		}
	}
	return { json, strict, threshold };
}

function main(): void {
	const { json, strict, threshold } = parseCliArgs(process.argv.slice(2));
	const report = evaluateFailureLogs(process.cwd(), { threshold });
	console.log(json ? JSON.stringify(report, null, 2) : formatEvalReportMarkdown(report));
	if (strict && report.hasAlert) {
		process.exitCode = 1;
	}
}

const entryHref = process.argv[1] ? pathToFileURL(path.resolve(process.argv[1])).href : "";
if (import.meta.url === entryHref) {
	main();
}

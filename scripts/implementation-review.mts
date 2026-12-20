import { readFileSync } from "node:fs";

const heading = "## 実装者の振り返り";
export const topics = ["呼び出し元・横断影響", "境界値と等号", "失敗時・エラー残留", "認可の脇の入口", "evidenceの保存経路", "ACごとの反証テスト"];

export function reviewSection(body: string): string {
  const sections = body.replaceAll("\r\n", "\n").replace(/<!--[\s\S]*?-->/g, "").split(/^##\s+/m);
  const matches = sections.slice(1).filter((section) => section.split("\n", 1)[0]?.trim() === heading.slice(3));
  if (matches.length !== 1) throw new Error("振り返り欄を一つ記入してください。");
  return matches[0]!.split("\n").slice(1).map((line) => line.trim()).filter(Boolean).join("\n");
}

export function validateReview(section: string): void {
  const lines = section.split("\n");
  for (const topic of topics) {
    const prefix = `- ${topic}:`;
    const entries = lines.filter((line) => line.startsWith(prefix));
    const value = entries[0]?.slice(prefix.length).trim();
    const placeholder = value && /^(?:[.．…]+|<[^<>]*>|(?:TODO|TBD|FIXME)\b.*|記入|未記入)$/iu.test(value);
    if (entries.length !== 1 || !value || placeholder) {
      throw new Error(`振り返りを一行記入してください（${topic}）。`);
    }
  }
}

if (import.meta.main) {
  try {
    const eventPath = process.env.GITHUB_EVENT_PATH;
    if (!eventPath) throw new Error("GitHub の PR イベントが必要です。");
    const event = JSON.parse(readFileSync(eventPath, "utf8")) as {
      pull_request: { body: string | null };
    };
    validateReview(reviewSection(event.pull_request.body ?? ""));
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}

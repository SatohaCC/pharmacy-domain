import { readFileSync } from "node:fs";
import { extractIssueNumbers, github, hasRecordMarker } from "./check-red-freeze.mts";

interface Candidate {
  number: number;
  body: string | null;
}

export function affectedPullRequests(repository: string, issue: string, candidates: readonly Candidate[]): number[] {
  return candidates.filter(({ body }) => {
    const issues = extractIssueNumbers(body ?? "", repository);
    return issues.length === 1 && issues[0] === issue;
  }).map(({ number }) => number);
}

/** 承認記録の変更で対応 PR が特定できない場合は、素通りさせず失敗させる。 */
export function routeNumbers(
  repository: string,
  issue: string,
  issueComment: boolean,
  approvalComment: boolean,
  candidates: readonly Candidate[],
): number[] {
  if (!issueComment) return [Number(issue)];
  const numbers = affectedPullRequests(repository, issue, candidates);
  if (approvalComment && numbers.length === 0) {
    throw new Error(`Issue #${issue} の承認記録に対応するオープン PR が特定できません`);
  }
  return numbers;
}

if (import.meta.main) {
  const repository = process.env.GITHUB_REPOSITORY ?? "";
  const number = process.env.RED_FREEZE_EVENT_NUMBER ?? "";
  if (!/^[1-9]\d*$/.test(number)) throw new Error("Issue または PR 番号が不正です");

  const issueComment = process.env.RED_FREEZE_ISSUE_COMMENT === "true";
  const candidates = issueComment
    ? JSON.parse(github([
      "api", `repos/${repository}/pulls?state=open&per_page=100`, "--paginate", "--slurp",
    ])).flat()
    : [];
  // 承認記録かどうかはイベント本文から判定する（ワークフロー側の配線に依存しない）。
  let approvalComment = process.env.RED_FREEZE_APPROVAL_COMMENT === "true";
  if (issueComment && !approvalComment && process.env.GITHUB_EVENT_PATH) {
    try {
      const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
      approvalComment = typeof event?.comment?.body === "string" && hasRecordMarker(event.comment.body);
    } catch {
      approvalComment = true;
    }
  }
  const numbers = routeNumbers(repository, number, issueComment, approvalComment, candidates);
  console.log(`numbers=${JSON.stringify(numbers)}`);
}

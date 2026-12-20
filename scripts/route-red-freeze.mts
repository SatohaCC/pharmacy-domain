import { extractIssueNumbers, github } from "./check-red-freeze.mts";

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

if (import.meta.main) {
  const repository = process.env.GITHUB_REPOSITORY ?? "";
  const number = process.env.RED_FREEZE_EVENT_NUMBER ?? "";
  if (!/^[1-9]\d*$/.test(number)) throw new Error("Issue または PR 番号が不正です");

  const numbers = process.env.RED_FREEZE_ISSUE_COMMENT === "true"
    ? affectedPullRequests(repository, number, JSON.parse(github([
      "api", `repos/${repository}/pulls?state=open&per_page=100`, "--paginate", "--slurp",
    ])).flat())
    : [Number(number)];
  console.log(`numbers=${JSON.stringify(numbers)}`);
}

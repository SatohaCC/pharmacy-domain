import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

// 通常修正と再確認の組数を工程履歴から数え、次の委譲を判定する。
// 初回レビューは数えず、通常修正を開始した時点で1組を消費する。

const KINDS = new Set(["initial-review", "fix", "re-review", "escalation", "escalation-review"]);

type RoundEvent = {
  id: string;
  kind: string;
  status: "started" | "completed";
  result?: "passed" | "blocking";
  blocking?: string[];
};

function normalize(history: RoundEvent[]) {
  // 重複通知は1回だけ反映するが、開始と完了は発生順のまま保持し、時系列の矛盾を隠さない。
  // 完了後に開始通知が再生された場合は、完了を巻き戻さずに無視する。
  const seenSignatures = new Set<string>();
  const byId = new Map<string, { kind: string; hasCompleted: boolean }>();
  const events: RoundEvent[] = [];
  for (const event of history) {
    if (!event || typeof event !== "object" || typeof event.id !== "string" || !event.id.trim()) {
      return { error: "履歴の各項目に委譲IDが必要です" };
    }
    if (!KINDS.has(event.kind) || !["started", "completed"].includes(event.status)) {
      return { error: `履歴の種別または状態が不正です: ${event.id}` };
    }
    const signature = JSON.stringify([
      event.id,
      event.kind,
      event.status,
      event.result ?? null,
      event.blocking ?? null,
    ]);
    if (seenSignatures.has(signature)) continue;
    const previous = byId.get(event.id);
    if (previous) {
      if (previous.kind !== event.kind) {
        return { error: `同じ委譲IDで内容が食い違います: ${event.id}` };
      }
      if (event.status === "started" && previous.hasCompleted) {
        seenSignatures.add(signature);
        continue;
      }
      if (event.status === "completed" && previous.hasCompleted) {
        return { error: `同じ委譲IDで内容が食い違います: ${event.id}` };
      }
    }
    seenSignatures.add(signature);
    byId.set(event.id, {
      kind: event.kind,
      hasCompleted: (previous?.hasCompleted ?? false) || event.status === "completed",
    });
    events.push(event);
  }
  return { events };
}

function reviewOutcome(event: RoundEvent) {
  if (event.result !== "passed" && event.result !== "blocking") {
    return { error: `レビュー結果が必要です: ${event.id}` };
  }
  if (
    event.blocking !== undefined &&
    (!Array.isArray(event.blocking) ||
      event.blocking.some((item) => typeof item !== "string" || !item.trim()))
  ) {
    return { error: `Blocking の残件は文字列の配列で指定してください: ${event.id}` };
  }
  if (
    event.result === "blocking" &&
    (!Array.isArray(event.blocking) || event.blocking.length === 0)
  ) {
    return { error: `Blocking の残件が必要です: ${event.id}` };
  }
  if (event.result === "passed" && Array.isArray(event.blocking) && event.blocking.length > 0) {
    return { error: `合格したレビューに残件が残っています: ${event.id}` };
  }
  return {};
}

export function decideReviewRound(rawReviewMaxRounds: unknown, history: unknown) {
  if (!Number.isSafeInteger(rawReviewMaxRounds) || (rawReviewMaxRounds as number) < 0) {
    throw new Error("reviewMaxRounds が未定義または不正です");
  }
  const reviewMaxRounds = rawReviewMaxRounds as number;
  const base = { consumedRounds: 0, reviewMaxRounds, remainingRounds: reviewMaxRounds };
  if (history === null || history === undefined) {
    return {
      ...base,
      action: "stop",
      blocking: ["履歴が不明なため、消費した組数を復元できません"],
      reasonCode: "history-unknown",
      reason: "履歴不明のため残件を示して停止します。上限到達を合格とみなしません。",
    };
  }
  if (!Array.isArray(history)) {
    return {
      ...base,
      action: "stop",
      blocking: ["履歴が配列ではないため、消費した組数を復元できません"],
      reasonCode: "history-inconsistent",
      reason: "履歴の形式が不正なため残件を示して停止します。",
    };
  }

  const { events, error } = normalize(history as RoundEvent[]);
  let lastBlocking: string[] = [];
  const stop = (detail: string) => ({
    ...base,
    consumedRounds,
    remainingRounds: Math.max(reviewMaxRounds - consumedRounds, 0),
    action: "stop",
    blocking: lastBlocking.length > 0 ? lastBlocking : [detail],
    reasonCode: "history-inconsistent",
    reason: `履歴が矛盾するため停止します: ${detail}`,
  });
  if (error || !events) {
    return {
      ...base,
      action: "stop",
      blocking: [error ?? "履歴が不正です"],
      reasonCode: "history-inconsistent",
      reason: `履歴が矛盾するため停止します: ${error ?? "履歴が不正です"}`,
    };
  }

  let consumedRounds = 0;
  let state = "await-initial";
  let pending: { id: string; kind: string } | null = null;

  for (const event of events) {
    if (pending) {
      // 実行中の工程は、同じ委譲IDの完了だけで終えられる。他の工程が先に進んだ履歴は矛盾とする。
      if (event.id !== pending.id || event.kind !== pending.kind || event.status !== "completed") {
        return stop(`実行中の工程より先に別の工程が進んでいます: ${event.id}`);
      }
      const kind = pending.kind;
      pending = null;
      if (kind === "fix") {
        state = "await-re-review";
        continue;
      }
      if (kind === "escalation") {
        state = "await-escalation-review";
        continue;
      }
      const outcome = reviewOutcome(event);
      if (outcome.error) return stop(outcome.error);
      if (kind === "initial-review") {
        if (event.result === "passed") state = "done";
        else {
          lastBlocking = event.blocking ?? [];
          state = consumedRounds < reviewMaxRounds ? "await-fix" : "await-escalation";
        }
      } else if (kind === "re-review") {
        if (event.result === "passed") state = "done";
        else {
          lastBlocking = event.blocking ?? [];
          state = consumedRounds < reviewMaxRounds ? "await-fix" : "await-escalation";
        }
      } else {
        if (event.result === "passed") state = "done";
        else {
          lastBlocking = event.blocking ?? [];
          state = "escalated-failed";
        }
      }
      continue;
    }
    if (state === "done") return stop(`合格後に追加の工程があります: ${event.id}`);
    if (state === "escalated-failed")
      return stop(`上位対応後も未解決なのに追加の工程があります: ${event.id}`);

    if (state === "await-initial") {
      if (event.kind !== "initial-review")
        return stop(`初回レビューより前に工程があります: ${event.id}`);
      if (event.status === "started") {
        pending = { id: event.id, kind: event.kind };
        state = "in-progress";
        continue;
      }
      const outcome = reviewOutcome(event);
      if (outcome.error) return stop(outcome.error);
      if (event.result === "passed") state = "done";
      else {
        lastBlocking = event.blocking ?? [];
        state = consumedRounds < reviewMaxRounds ? "await-fix" : "await-escalation";
      }
      continue;
    }
    if (state === "await-fix") {
      if (event.kind !== "fix") return stop(`修正より前に想定外の工程があります: ${event.id}`);
      consumedRounds += 1;
      if (consumedRounds > reviewMaxRounds)
        return stop(`上限を超えた通常修正があります: ${event.id}`);
      if (event.status === "started") {
        pending = { id: event.id, kind: event.kind };
        state = "in-progress";
      } else state = "await-re-review";
      continue;
    }
    if (state === "await-re-review") {
      if (event.kind !== "re-review")
        return stop(`再確認より前に想定外の工程があります: ${event.id}`);
      if (event.status === "started") {
        pending = { id: event.id, kind: event.kind };
        state = "in-progress";
        continue;
      }
      const outcome = reviewOutcome(event);
      if (outcome.error) return stop(outcome.error);
      if (event.result === "passed") state = "done";
      else {
        lastBlocking = event.blocking ?? [];
        state = consumedRounds < reviewMaxRounds ? "await-fix" : "await-escalation";
      }
      continue;
    }
    if (state === "await-escalation") {
      if (event.kind !== "escalation")
        return stop(`エスカレーションより前に想定外の工程があります: ${event.id}`);
      if (event.status === "started") {
        pending = { id: event.id, kind: event.kind };
        state = "in-progress";
      } else state = "await-escalation-review";
      continue;
    }
    if (state === "await-escalation-review") {
      if (event.kind !== "escalation-review")
        return stop(`上位対応後の再確認より前に想定外の工程があります: ${event.id}`);
      if (event.status === "started") {
        pending = { id: event.id, kind: event.kind };
        state = "in-progress";
        continue;
      }
      const outcome = reviewOutcome(event);
      if (outcome.error) return stop(outcome.error);
      if (event.result === "passed") state = "done";
      else {
        lastBlocking = event.blocking ?? [];
        state = "escalated-failed";
      }
      continue;
    }
    return stop(`想定外の状態です: ${state}`);
  }

  const result = {
    consumedRounds,
    reviewMaxRounds,
    remainingRounds: Math.max(reviewMaxRounds - consumedRounds, 0),
    blocking: state === "done" ? [] : lastBlocking,
  };
  switch (state) {
    case "await-initial":
      return {
        ...result,
        action: "start-initial-review",
        reasonCode: "awaiting-initial-review",
        reason: "初回レビューをまだ実施していません。初回は組数に数えません。",
      };
    case "done":
      return {
        ...result,
        action: "proceed",
        reasonCode: "passed",
        reason: "レビューが合格しました。提出判定へ進めます（最終差分の承認は扱いません）。",
      };
    case "await-fix":
      return {
        ...result,
        action: "start-fix",
        reasonCode: "blocking-below-limit",
        reason: "Blocking が残っており、上限まで通常修正を開始できます。",
      };
    case "await-re-review":
      return {
        ...result,
        action: "start-re-review",
        reasonCode: "awaiting-re-review",
        reason: "修正が完了しました。同じ組の再確認を行います。",
      };
    case "await-escalation":
      return {
        ...result,
        action: "escalate",
        reasonCode: "limit-reached",
        reason:
          "上限の組が終わっても Blocking が残っています。通常修正は続けず、上位担当へ一度だけ引き継ぎます。",
      };
    case "await-escalation-review":
      return {
        ...result,
        action: "start-escalation-review",
        reasonCode: "awaiting-escalation-review",
        reason: "上位担当の対応後に独立再確認を行います。エスカレーションは繰り返しません。",
      };
    case "escalated-failed":
      return {
        ...result,
        action: "stop",
        reasonCode: "escalated-still-blocking",
        reason:
          "上位対応後も Blocking が未解消のため、残件を示して停止します。PR の ready 化へは進みません。",
      };
    default:
      return {
        ...result,
        action: "wait",
        reasonCode: "in-progress",
        reason: "実行中の工程があります。完了まで待機し、新しい委譲を開始しません。",
      };
  }
}

function main() {
  const args = process.argv.slice(2);
  if (args.length !== 1 || !args[0] || !/^\d+$/.test(args[0])) {
    throw new Error(
      "使い方: review-rounds.mts <reviewMaxRounds>（履歴の JSON を標準入力から渡す）",
    );
  }
  const input = readFileSync(0, "utf8");
  const history = JSON.parse(input);
  console.log(JSON.stringify(decideReviewRound(Number(args[0]), history), null, 2));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    main();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

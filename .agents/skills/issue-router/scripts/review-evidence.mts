import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

// 最終差分に対する独立確認の記録を照合し、通常提出・draft 解除の可否を判定する。
// モデル名では独立性を判定せず、担当の識別子と独立コンテキストで判定する。

type ReviewEntry = {
  reviewerId: string;
  recordRef: string;
  result: "passed" | "blocking";
  baseSha: string;
  treeId: string;
  scope: "full" | "incremental";
  readOnly: boolean;
  independentContext: boolean;
  blocking?: string[];
  includesRed?: boolean;
  linkedPreviousTreeId?: string;
  coversImpact?: boolean;
};

type BlockingEntry = {
  treeId: string;
  blocking: string[];
};

type ContributorEntry = {
  actorId?: unknown;
  role?: unknown;
};

type ReviewEvidenceInput = {
  reviewRequired?: unknown;
  exemptionReason?: unknown;
  current?: { baseSha?: unknown; treeId?: unknown } | null;
  contributors?: ContributorEntry[];
  reviews?: ReviewEntry[];
};

function stop(reasonCode: string, reason: string, blocking: string[] = []) {
  return { action: "stop", reasonCode, reason, blocking, approvedTreeId: null };
}

function validBlocking(review: Partial<ReviewEntry>): boolean {
  if (review.blocking === undefined) return review.result === "passed";
  if (!Array.isArray(review.blocking)) return false;
  if (review.blocking.some((item) => typeof item !== "string" || !item.trim())) return false;
  return review.result === "blocking" ? review.blocking.length > 0 : review.blocking.length === 0;
}

function hasInvalidReviewEntry(reviews: ReviewEntry[]): boolean {
  return reviews.some(
    (review) =>
      !review ||
      typeof review.reviewerId !== "string" ||
      !review.reviewerId.trim() ||
      typeof review.recordRef !== "string" ||
      !review.recordRef.trim() ||
      (review.result !== "passed" && review.result !== "blocking") ||
      typeof review.baseSha !== "string" ||
      !review.baseSha.trim() ||
      typeof review.treeId !== "string" ||
      !review.treeId.trim() ||
      (review.scope !== "full" && review.scope !== "incremental") ||
      typeof review.readOnly !== "boolean" ||
      typeof review.independentContext !== "boolean" ||
      !validBlocking(review),
  );
}

function flattenBlockings(entries: BlockingEntry[]): string[] {
  return entries.flatMap((entry) => entry.blocking ?? []);
}

function evaluateReviews(
  reviews: ReviewEntry[],
  contributorIds: Set<string>,
  currentBaseSha: string | null,
) {
  let approvedTreeId: string | null = null;
  let lastReviewedTreeId: string | null = null;
  let fullWithRedSeen = false;
  let unresolvedBlockings: BlockingEntry[] = [];
  const reachableTrees = new Map<string, Set<string>>();
  let sawSelfApproval = false;
  let sawNonIndependent = false;
  let sawRedScopeMissing = false;

  for (const review of reviews) {
    const reviewerId = review.reviewerId.trim();
    const reviewBaseSha = review.baseSha.trim();
    const reviewTreeId = review.treeId.trim();
    const linkedPreviousTreeId =
      typeof review.linkedPreviousTreeId === "string" ? review.linkedPreviousTreeId.trim() : null;
    const previousReviewedTreeId = lastReviewedTreeId;
    const independentActor = !contributorIds.has(reviewerId);
    if (!independentActor) sawSelfApproval = true;
    const independentFlags = review.readOnly && review.independentContext;
    if (!independentFlags) sawNonIndependent = true;

    // 適格性は「合格として数える条件」であり、Blocking は適格性によらず未解消として記録する。
    if (review.result === "blocking") {
      unresolvedBlockings.push({ treeId: reviewTreeId, blocking: review.blocking ?? [] });
      if (!independentActor || !independentFlags) continue;
      if (review.scope === "full" && review.includesRed === true) fullWithRedSeen = true;
      const reachable = new Set([reviewTreeId]);
      if (
        review.scope === "incremental" &&
        previousReviewedTreeId !== null &&
        linkedPreviousTreeId === previousReviewedTreeId &&
        review.coversImpact === true
      ) {
        for (const ancestor of reachableTrees.get(previousReviewedTreeId) ?? [
          previousReviewedTreeId,
        ]) {
          reachable.add(ancestor);
        }
      }
      reachableTrees.set(reviewTreeId, reachable);
      lastReviewedTreeId = reviewTreeId;
      continue;
    }

    // 適格な独立合格だけが、Red を含む初回確認・前回確認ツリー・未解消 Blocking の解消を更新する。
    if (!independentActor || !independentFlags) continue;
    if (review.scope === "full" && review.includesRed === true) fullWithRedSeen = true;

    let chainValid = false;
    let approved = false;
    let reachable: Set<string> | null = null;
    if (review.scope === "full") {
      if (review.includesRed !== true) {
        sawRedScopeMissing = true;
      } else {
        chainValid = true;
        reachable = new Set([reviewTreeId]);
        if (currentBaseSha === null || reviewBaseSha === currentBaseSha) {
          approvedTreeId = reviewTreeId;
          approved = true;
        }
      }
    } else if (
      previousReviewedTreeId !== null &&
      linkedPreviousTreeId === previousReviewedTreeId &&
      review.coversImpact === true &&
      fullWithRedSeen
    ) {
      // 増分再確認は、前回確認した適格なツリー（合格・Blocking・旧分岐点の対象を含む）への連結で成立する。
      chainValid = true;
      reachable = new Set([
        reviewTreeId,
        ...(reachableTrees.get(previousReviewedTreeId) ?? [previousReviewedTreeId]),
      ]);
      if (currentBaseSha === null || reviewBaseSha === currentBaseSha) {
        approvedTreeId = reviewTreeId;
        approved = true;
      }
    }

    if (approved && unresolvedBlockings.length > 0) {
      unresolvedBlockings =
        review.scope === "full"
          ? []
          : unresolvedBlockings.filter((entry) => !reachable?.has(entry.treeId));
    }
    if (chainValid && reachable) {
      reachableTrees.set(reviewTreeId, reachable);
      lastReviewedTreeId = reviewTreeId;
    }
  }

  return {
    approvedTreeId,
    fullWithRedSeen,
    unresolvedBlockings,
    sawSelfApproval,
    sawNonIndependent,
    sawRedScopeMissing,
  };
}

export function decideReviewEvidence(rawInput: unknown) {
  if (!rawInput || typeof rawInput !== "object") {
    return stop("requirement-unknown", "レビュー要否が不明なため停止します。");
  }
  const input = rawInput as ReviewEvidenceInput;
  const roles = new Set(["design", "implementation", "fix", "escalation-fix"]);
  if (input.reviewRequired === false) {
    if (typeof input.exemptionReason === "string" && input.exemptionReason.trim()) {
      if (Array.isArray(input.reviews) && input.reviews.length > 0) {
        if (hasInvalidReviewEntry(input.reviews)) {
          return stop(
            "review-evidence-missing",
            "確認記録の対象・担当・判定のいずれかが欠落しているため停止します。",
          );
        }
        const hasContributors =
          Array.isArray(input.contributors) &&
          input.contributors.length > 0 &&
          input.contributors.every(
            (c) =>
              c &&
              typeof c.actorId === "string" &&
              c.actorId.trim() &&
              typeof c.role === "string" &&
              roles.has(c.role),
          );
        const hasCurrentBase =
          input.current &&
          typeof input.current.baseSha === "string" &&
          input.current.baseSha.trim();
        if (!hasContributors) {
          const rawBlockings = input.reviews.filter((review) => review.result === "blocking");
          if (rawBlockings.length > 0) {
            return stop(
              "unresolved-blocking",
              "適用外であっても未解消の Blocking があるため、通常提出・draft 解除を止めます。",
              flattenBlockings(
                rawBlockings.map((r) => ({ treeId: r.treeId, blocking: r.blocking ?? [] })),
              ),
            );
          }
        } else {
          const contributorIds = new Set(
            (input.contributors ?? []).map((c) => (c.actorId as string).trim()),
          );
          const state = evaluateReviews(
            input.reviews,
            contributorIds,
            hasCurrentBase ? ((input.current?.baseSha ?? "") as string).trim() : null,
          );
          if (state.unresolvedBlockings.length > 0) {
            return stop(
              "unresolved-blocking",
              "適用外であっても未解消の Blocking があるため、通常提出・draft 解除を止めます。",
              flattenBlockings(state.unresolvedBlockings),
            );
          }
        }
      }
      return {
        action: "allow",
        reasonCode: "not-required",
        reason:
          "根拠のある適用外のため、独立確認だけを省略します。最終 head の必須 CI 確認は別に行います。",
        blocking: [],
        approvedTreeId: null,
      };
    }
    return stop("exemption-missing", "適用外の根拠がないため、独立確認を省略できません。");
  }
  if (input.reviewRequired !== true) {
    return stop("requirement-unknown", "レビュー要否が不明なため停止します。");
  }

  const current = input.current;
  if (
    !current ||
    typeof current.baseSha !== "string" ||
    !current.baseSha.trim() ||
    typeof current.treeId !== "string" ||
    !current.treeId.trim()
  ) {
    return stop(
      "diff-identity-missing",
      "対象差分（分岐点SHAとツリーID）が欠落しているため停止します。",
    );
  }
  if (
    !Array.isArray(input.contributors) ||
    input.contributors.length === 0 ||
    input.contributors.some(
      (c) =>
        !c ||
        typeof c.actorId !== "string" ||
        !c.actorId.trim() ||
        typeof c.role !== "string" ||
        !roles.has(c.role),
    )
  ) {
    return stop(
      "actor-history-missing",
      "設計・実装・修正の担当履歴がないため、独立性を判定できません。",
    );
  }
  if (!Array.isArray(input.reviews) || input.reviews.length === 0) {
    return stop("review-missing", "独立確認の記録がないため停止します。");
  }
  if (hasInvalidReviewEntry(input.reviews)) {
    return stop(
      "review-evidence-missing",
      "確認記録の対象・担当・判定のいずれかが欠落しているため停止します。",
    );
  }

  const currentBaseSha = current.baseSha.trim();
  const currentTreeId = current.treeId.trim();
  const contributorIds = new Set(input.contributors.map((c) => (c.actorId as string).trim()));
  const {
    approvedTreeId,
    fullWithRedSeen,
    unresolvedBlockings,
    sawSelfApproval,
    sawNonIndependent,
    sawRedScopeMissing,
  } = evaluateReviews(input.reviews, contributorIds, currentBaseSha);

  if (unresolvedBlockings.length > 0) {
    return {
      ...stop(
        "unresolved-blocking",
        "未解消の Blocking があるため、通常提出・draft 解除を止めます。",
        flattenBlockings(unresolvedBlockings),
      ),
      approvedTreeId,
    };
  }
  if (approvedTreeId === currentTreeId) {
    if (!fullWithRedSeen) {
      return stop(
        "red-scope-missing",
        "初回確認が Red・契約骨格を含む累計差分を対象としていないため停止します。",
      );
    }
    return {
      action: "allow",
      reasonCode: "passed",
      reason: "最終差分に対応する独立確認が合格しています。",
      blocking: [],
      approvedTreeId,
    };
  }
  if (sawSelfApproval) {
    return stop(
      "self-approval",
      "最終修正者本人による確認しかないため停止します。モデル名の相違では独立性を判定しません。",
    );
  }
  if (sawNonIndependent) {
    return stop(
      "independent-review-missing",
      "読み取り専用かつ独立コンテキストの確認記録がないため停止します。",
    );
  }
  if (sawRedScopeMissing || !fullWithRedSeen) {
    return stop(
      "red-scope-missing",
      "初回確認が Red・契約骨格を含む累計差分を対象としていないため停止します。",
    );
  }
  return {
    ...stop(
      "stale-approval",
      "最終差分に対応する合格がありません。追加変更前の合格は流用せず、修正部分と影響範囲の再確認が必要です。",
    ),
    approvedTreeId,
  };
}

function main() {
  const input = readFileSync(0, "utf8");
  const parsed = input.trim() ? JSON.parse(input) : {};
  console.log(JSON.stringify(decideReviewEvidence(parsed), null, 2));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    main();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

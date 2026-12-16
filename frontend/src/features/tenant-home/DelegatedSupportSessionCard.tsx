"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { useInvalidateAppQueries } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  approveDelegatedSupportSession,
  authorizeDelegatedSupportUse,
  type DelegatedSupportOperation,
  type DelegatedSupportSession,
  type DelegatedSupportStatus,
  endDelegatedSupportSession,
  revokeDelegatedSupportSession,
  startDelegatedSupportSession,
} from "./api";
import { tenantHomeStyles as s } from "./TenantHome.styles";

const STATUS_LABELS: Record<DelegatedSupportStatus, string> = {
  requested: "承認待ち",
  approved: "開始待ち",
  active: "実行中",
  ended: "終了済み",
  revoked: "取消済み",
};

const OPERATION_LABELS: Record<DelegatedSupportOperation, string> = {
  read: "閲覧",
  search: "検索",
  maintenance: "保守",
};

function formatJstDatetime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

/** 保守代行セッション1件の状態遷移と利用可否確認を行うカード。 */
export function DelegatedSupportSessionCard({
  session,
  canManage,
  onChanged,
}: {
  session: DelegatedSupportSession;
  canManage: boolean;
  onChanged: () => Promise<void>;
}) {
  const invalidateAppQueries = useInvalidateAppQueries();
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [operation, setOperation] = useState<DelegatedSupportOperation>("read");
  const [authorizeMessage, setAuthorizeMessage] = useState<string | null>(null);

  async function runAction(action: string, task: () => Promise<unknown>, done: string) {
    setBusyAction(action);
    setActionError(null);
    try {
      await task();
      await onChanged();
      await invalidateAppQueries(["tenant", "audit"]);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : `${done}に失敗しました。`);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleAuthorize() {
    setBusyAction("authorize");
    setAuthorizeMessage(null);
    setActionError(null);
    try {
      const result = await authorizeDelegatedSupportUse(session.id, {
        operation,
        store_id: session.store_id,
      });
      setAuthorizeMessage(
        result.allowed ? `利用できます（${STATUS_LABELS[result.status]}）。` : "利用できません。",
      );
    } catch (error) {
      setAuthorizeMessage(
        error instanceof Error ? `利用できません: ${error.message}` : "利用できませんでした。",
      );
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <div {...stylex.props(s.cardInfo)}>
      <div {...stylex.props(s.badgeRow)}>
        <Badge tone={session.status === "active" ? "success" : "neutral"}>
          {STATUS_LABELS[session.status]}
        </Badge>
        <span>
          {formatJstDatetime(session.valid_from)} 〜 {formatJstDatetime(session.valid_to)}
        </span>
      </div>
      <p>{session.reason}</p>
      <p>
        保守代行者: {session.vendor_display_name ?? session.vendor_user_id}
        {` ／ 許可操作: ${session.allowed_operations.map((op) => OPERATION_LABELS[op]).join("・")}`}
        {session.store_name ? ` ／ 対象店舗: ${session.store_name}` : ""}
      </p>
      {actionError && <Alert tone="error">{actionError}</Alert>}
      {canManage && (
        <div {...stylex.props(s.badgeRow)}>
          {session.status === "requested" && (
            <Button
              type="button"
              disabled={busyAction !== null}
              onClick={() =>
                runAction("approve", () => approveDelegatedSupportSession(session.id), "承認")
              }
            >
              {busyAction === "approve" ? "承認中…" : "承認する"}
            </Button>
          )}
          {session.status === "approved" && (
            <Button
              type="button"
              disabled={busyAction !== null}
              onClick={() =>
                runAction("start", () => startDelegatedSupportSession(session.id), "開始")
              }
            >
              {busyAction === "start" ? "開始中…" : "開始する"}
            </Button>
          )}
          {session.status === "active" && (
            <Button
              type="button"
              disabled={busyAction !== null}
              onClick={() => runAction("end", () => endDelegatedSupportSession(session.id), "終了")}
            >
              {busyAction === "end" ? "終了中…" : "終了する"}
            </Button>
          )}
          {(session.status === "requested" ||
            session.status === "approved" ||
            session.status === "active") && (
            <Button
              type="button"
              disabled={busyAction !== null}
              onClick={() =>
                runAction("revoke", () => revokeDelegatedSupportSession(session.id), "取消")
              }
            >
              {busyAction === "revoke" ? "取消中…" : "取消する"}
            </Button>
          )}
        </div>
      )}
      {session.status === "active" && (
        <div {...stylex.props(s.badgeRow)}>
          <TextField
            label="確認する操作"
            value={operation}
            onValueChange={(value) => setOperation(value as DelegatedSupportOperation)}
            placeholder="read / search / maintenance"
            required
          />
          <Button type="button" disabled={busyAction !== null} onClick={handleAuthorize}>
            {busyAction === "authorize" ? "確認中…" : "利用可否を確認する"}
          </Button>
        </div>
      )}
      {authorizeMessage && <p>{authorizeMessage}</p>}
    </div>
  );
}

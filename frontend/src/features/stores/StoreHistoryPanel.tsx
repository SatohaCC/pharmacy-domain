"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { storesStyles as s } from "./Stores.styles";
import {
  businessStatusLabels,
  type StoreBrand,
  type StoreCorporationPeriod,
  type StoreHistoryItem,
} from "./store-model";

const storeChangeKindLabels: Record<string, string> = {
  registration: "新規登録",
  name_change: "店舗名変更",
  status_change: "営業状態変更",
  system_input_status_change: "入力状態変更",
  corporation_change: "所属法人切替",
};

/** 店舗の基本情報・所属法人・屋号の変更履歴一覧パネル。 */
export function StoreHistoryPanel({
  storeHistory,
  corporationsHistory,
  corporationNames,
  brandsHistory,
  onLoadBrandHistory,
  loading,
  error,
  onRetry,
}: {
  storeHistory: readonly StoreHistoryItem[];
  corporationsHistory: readonly StoreCorporationPeriod[];
  corporationNames: ReadonlyMap<string, string>;
  brandsHistory: readonly StoreBrand[];
  onLoadBrandHistory?: (assignmentId: string) => Promise<readonly StoreBrand[]>;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  const [expandedBrandById, setExpandedBrandById] = useState<Record<string, readonly StoreBrand[]>>(
    {},
  );
  const [loadingBrandById, setLoadingBrandById] = useState<Record<string, boolean>>({});
  const [brandErrorById, setBrandErrorById] = useState<Record<string, string>>({});

  async function toggleBrandHistory(assignmentId: string) {
    if (expandedBrandById[assignmentId]) {
      setExpandedBrandById((prev) => {
        const next = { ...prev };
        delete next[assignmentId];
        return next;
      });
      return;
    }
    if (!onLoadBrandHistory) return;
    setLoadingBrandById((prev) => ({ ...prev, [assignmentId]: true }));
    setBrandErrorById((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    try {
      const items = await onLoadBrandHistory(assignmentId);
      setExpandedBrandById((prev) => ({ ...prev, [assignmentId]: items }));
    } catch (err) {
      setBrandErrorById((prev) => ({
        ...prev,
        [assignmentId]: err instanceof Error ? err.message : "屋号履歴を取得できませんでした。",
      }));
    } finally {
      setLoadingBrandById((prev) => ({ ...prev, [assignmentId]: false }));
    }
  }

  if (loading) {
    return <Spinner label="店舗の変更履歴を読み込み中…" showLabel />;
  }

  if (error) {
    return (
      <Alert tone="error" action={<Button onClick={onRetry}>再試行</Button>}>
        {error}
      </Alert>
    );
  }

  return (
    <div {...stylex.props(s.form)}>
      <section aria-labelledby="store-basic-history-heading" {...stylex.props(layout.panel)}>
        <h2 id="store-basic-history-heading" {...stylex.props(s.heading)}>
          基本情報・状態の変更履歴
        </h2>
        {storeHistory.length === 0 ? (
          <p {...stylex.props(s.summary)}>変更履歴はありません。</p>
        ) : (
          <ul {...stylex.props(s.historyList)}>
            {storeHistory.map((item) => (
              <li
                key={`${item.recorded_at}-${item.kind}-${item.valid_from}`}
                {...stylex.props(s.historyCard)}
              >
                <div {...stylex.props(s.metaLine)}>
                  <Badge tone="neutral">{storeChangeKindLabels[item.kind] ?? item.kind}</Badge>
                  <strong>{item.store.name}</strong>
                  <span>{businessStatusLabels[item.store.business_status]}</span>
                </div>
                <p {...stylex.props(s.metaLine)}>
                  <span>
                    有効期間: {item.valid_from} 〜 {item.valid_to ?? "現在"}
                  </span>
                  <span>根拠: {item.evidence || "未記録"}</span>
                  <span>記録日時: {item.recorded_at}</span>
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="store-corp-history-heading" {...stylex.props(layout.panel)}>
        <h2 id="store-corp-history-heading" {...stylex.props(s.heading)}>
          所属法人の履歴
        </h2>
        {corporationsHistory.length === 0 ? (
          <p {...stylex.props(s.summary)}>所属法人の履歴はありません。</p>
        ) : (
          <ul {...stylex.props(s.historyList)}>
            {corporationsHistory.map((item) => (
              <li
                key={`${item.corporation_id}-${item.valid_from}-${item.recorded_at}`}
                {...stylex.props(s.historyCard)}
              >
                <strong>{corporationNames.get(item.corporation_id) ?? item.corporation_id}</strong>
                <p {...stylex.props(s.metaLine)}>
                  <span>
                    有効期間: {item.valid_from} 〜 {item.valid_to ?? "現在"}
                  </span>
                  <span>根拠: {item.evidence || "未記録"}</span>
                  <span>記録日時: {item.recorded_at}</span>
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="store-brand-history-heading" {...stylex.props(layout.panel)}>
        <h2 id="store-brand-history-heading" {...stylex.props(s.heading)}>
          屋号の割当履歴
        </h2>
        {brandsHistory.length === 0 ? (
          <p {...stylex.props(s.summary)}>屋号の履歴はありません。</p>
        ) : (
          <ul {...stylex.props(s.historyList)}>
            {brandsHistory.map((item) => {
              const revisions = expandedBrandById[item.id];
              const revError = brandErrorById[item.id];
              return (
                <li key={item.id} {...stylex.props(s.historyCard)}>
                  <strong>{item.brand_name}</strong>
                  <p {...stylex.props(s.metaLine)}>
                    <span>
                      有効期間: {item.valid_from} 〜 {item.valid_to ?? "現在"}
                    </span>
                    <span>根拠: {item.evidence || "未記録"}</span>
                    <span>記録日時: {item.recorded_at}</span>
                  </p>
                  {onLoadBrandHistory && (
                    <div>
                      <Button
                        type="button"
                        variant="text"
                        size="sm"
                        disabled={Boolean(loadingBrandById[item.id])}
                        onClick={() => void toggleBrandHistory(item.id)}
                      >
                        {loadingBrandById[item.id]
                          ? "屋号詳細履歴を取得中…"
                          : revisions
                            ? "屋号詳細履歴を閉じる"
                            : "屋号詳細履歴を表示"}
                      </Button>
                    </div>
                  )}
                  {revError && <Alert tone="error">{revError}</Alert>}
                  {revisions && (
                    <ul {...stylex.props(s.historyList)}>
                      {revisions.map((rev) => (
                        <li key={`${rev.id}-${rev.recorded_at}`} {...stylex.props(s.metaLine)}>
                          <span>[{rev.recorded_at}]</span>
                          <span>{rev.brand_name}</span>
                          <span>
                            {rev.valid_from} 〜 {rev.valid_to ?? "現在"}
                          </span>
                          <span>根拠: {rev.evidence || "未記録"}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}

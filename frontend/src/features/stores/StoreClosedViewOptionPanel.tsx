"use client";

import * as stylex from "@stylexjs/stylex";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { storesStyles as s } from "./Stores.styles";
import type { Store, StoreClosedViewOption } from "./store-model";

const accessModeLabels: Record<StoreClosedViewOption["access_mode"], string> = {
  full: "通常稼働",
  read_only: "閉店・休止閲覧可（参照のみ）",
  denied: "アクセス不可",
};

/** 閉店・休止店舗閲覧オプションの表示・切替パネル。 */
export function StoreClosedViewOptionPanel({
  store,
  option,
  loading,
  error,
  onRetry,
  saving,
  saveError,
  onToggle,
}: {
  store: Pick<Store, "id" | "business_status">;
  option: StoreClosedViewOption | null | undefined;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  saving: boolean;
  saveError: string | null;
  onToggle: (enabled: boolean) => void;
}) {
  const isPreparationCancelled = store.business_status === "preparation_cancelled";
  const enabled = option?.closed_store_view_enabled ?? false;

  return (
    <section aria-labelledby="closed-view-option-heading" {...stylex.props(layout.panel)}>
      <h2 id="closed-view-option-heading" {...stylex.props(s.heading)}>
        閉店・休止店舗閲覧オプション
      </h2>
      <p {...stylex.props(s.summary)}>
        閉店・休止状態の店舗でも、法令対応記録を法人ユーザーから参照専用で閲覧できるようにします。
      </p>

      {isPreparationCancelled && (
        <Alert tone="warning" title="設定できません">
          準備中止の店舗には閲覧オプションを設定できません。
        </Alert>
      )}

      {saveError && (
        <Alert tone="error" role="alert">
          {saveError}
        </Alert>
      )}

      {loading ? (
        <Spinner label="閲覧オプションを読み込み中…" showLabel />
      ) : error ? (
        <Alert tone="error" action={<Button onClick={onRetry}>再試行</Button>}>
          {error}
        </Alert>
      ) : option ? (
        <div {...stylex.props(s.form)}>
          <div {...stylex.props(s.metaLine)}>
            <Badge tone={enabled ? "success" : "neutral"}>
              {enabled ? "閲覧オプション: 有効" : "閲覧オプション: 無効"}
            </Badge>
            <span>現在のアクセス状態: {accessModeLabels[option.access_mode]}</span>
            {option.updated_at && <span>最終更新: {option.updated_at}</span>}
          </div>
          <div>
            <Button
              type="button"
              variant={enabled ? "outlined" : "filled"}
              disabled={saving || isPreparationCancelled}
              onClick={() => onToggle(!enabled)}
            >
              {saving
                ? "更新中…"
                : enabled
                  ? "閉店・休止店舗閲覧を無効にする"
                  : "閉店・休止店舗閲覧を有効にする"}
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

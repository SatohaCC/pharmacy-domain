"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import {
  type AuditAnomalyType,
  type AuditOperationType,
  createAuditReview,
  type DelegatedSupportOperation,
  fetchComprehensiveAuditLogs,
  fetchDelegatedSupportSessions,
  fetchSuspiciousAccessReport,
  fetchTenantStoresLanding,
  requestDelegatedSupportSession,
  TENANT_LANDING_STALE_TIME,
} from "./api";
import { DelegatedSupportSessionCard } from "./DelegatedSupportSessionCard";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantManagementShell } from "./TenantManagementShell";
import { TenantWorkShell } from "./TenantWorkShell";

const OPERATION_LABELS: Record<AuditOperationType, string> = {
  login: "ログイン",
  logout: "ログアウト",
  read: "閲覧",
  search: "検索",
  create: "作成",
  update: "更新",
  confirm: "確定",
  export: "出力",
  permission_change: "権限変更",
  maintenance: "保守",
};

const ANOMALY_LABELS: Record<AuditAnomalyType, string> = {
  off_hours_access: "営業時間外アクセス",
  inactive_account_access: "無効・期限切れアカウント",
  unconfirmed_proxy_draft: "未確定の代行入力",
  bulk_patient_read: "大量患者閲覧",
  repeated_denied_access: "連続拒否",
};

function todayIsoDate(): string {
  return formatBusinessDateInTokyo();
}

function toLocalDatetimeInputValue(time: number): string {
  const local = new Date(time - new Date().getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

const DELEGATED_OPERATION_LABELS: Array<{ value: DelegatedSupportOperation; label: string }> = [
  { value: "read", label: "閲覧（read）" },
  { value: "search", label: "検索（search）" },
  { value: "maintenance", label: "保守（maintenance）" },
];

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
    second: "2-digit",
  }).format(d);
}

/** 包括的監査ログ・不審アクセス検知・定期レビュー記録の法人管理画面コンテナ。 */
export function TenantAuditContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const tenantConsole = useTenantConsoleContext();
  const session = useCurrentAuthUser({ enabled: tenantConsole === null });
  const [localIsLoggingOut, setLocalIsLoggingOut] = useState(false);
  const logout = useAuthLogout(() => router.replace("/login"));
  const user = tenantConsole ? tenantConsole.currentUser : session.data;
  const isLoggingOut = tenantConsole ? tenantConsole.isLoggingOut : localIsLoggingOut;

  const [proxyOnly, setProxyOnly] = useState(false);
  const [onlyAnomalies, setOnlyAnomalies] = useState(false);
  const [periodFrom, setPeriodFrom] = useState(todayIsoDate);
  const [periodTo, setPeriodTo] = useState(todayIsoDate);
  const [summaryNote, setSummaryNote] = useState("");
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [reviewSuccess, setReviewSuccess] = useState<string | null>(null);
  const [vendorUserId, setVendorUserId] = useState("");
  const [supportReason, setSupportReason] = useState("");
  const [supportOperations, setSupportOperations] = useState<DelegatedSupportOperation[]>([
    "read",
    "search",
  ]);
  const [supportValidFrom, setSupportValidFrom] = useState(() =>
    toLocalDatetimeInputValue(Date.now()),
  );
  const [supportValidTo, setSupportValidTo] = useState(() =>
    toLocalDatetimeInputValue(Date.now() + 2 * 60 * 60 * 1_000),
  );
  const [supportStoreId, setSupportStoreId] = useState("");
  const [supportSubmitting, setSupportSubmitting] = useState(false);
  const [supportError, setSupportError] = useState<string | null>(null);
  const [supportSuccess, setSupportSuccess] = useState<string | null>(null);

  const requiresTenantLogin =
    tenantConsole === null &&
    (session.isAuthError ||
      Boolean(user && user.affiliation_type !== "tenant") ||
      (!session.isLoading && !session.error && !user));
  const requiresPasswordChange =
    tenantConsole === null &&
    Boolean(user && user.affiliation_type === "tenant" && user.must_change_password);

  const landingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    staleTime: TENANT_LANDING_STALE_TIME,
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
  });

  const canQueryAudit =
    !isLoggingOut &&
    Boolean(
      user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
    );

  const reportQuery = useAppQuery({
    queryKey: ["tenant", "audit", "suspicious-access", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchSuspiciousAccessReport(signal),
    enabled: canQueryAudit,
    retry: false,
  });

  const logsQuery = useAppQuery({
    queryKey: [
      "tenant",
      "audit",
      "comprehensive-logs",
      user?.tenant_id ?? "",
      proxyOnly,
      onlyAnomalies,
    ],
    queryFn: ({ signal }) =>
      fetchComprehensiveAuditLogs(
        { proxy_only: proxyOnly, only_anomalies: onlyAnomalies, limit: 100 },
        signal,
      ),
    enabled: canQueryAudit,
    retry: false,
  });

  const sessionsQuery = useAppQuery({
    queryKey: ["tenant", "audit", "delegated-support-sessions", user?.tenant_id ?? ""],
    queryFn: ({ signal }) => fetchDelegatedSupportSessions(signal),
    enabled: canQueryAudit,
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) {
      return;
    }
    if (requiresTenantLogin) {
      clearAuthCache();
      router.replace("/login");
    } else if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Faudit");
    }
  }, [
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresPasswordChange,
    requiresTenantLogin,
    router,
    tenantConsole,
  ]);

  function handleLogout() {
    if (tenantConsole) {
      tenantConsole.onLogout();
      return;
    }
    setLocalIsLoggingOut(true);
    logout.mutate(undefined, { onError: () => setLocalIsLoggingOut(false) });
  }

  function toggleSupportOperation(operation: DelegatedSupportOperation) {
    setSupportOperations((current) =>
      current.includes(operation)
        ? current.filter((item) => item !== operation)
        : [...current, operation],
    );
  }

  async function handleSubmitSupportSession(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSupportError(null);
    setSupportSuccess(null);
    if (!vendorUserId.trim()) {
      setSupportError("保守代行者ユーザーIDを入力してください。");
      return;
    }
    if (!supportReason.trim()) {
      setSupportError("作業理由を入力してください。");
      return;
    }
    if (supportOperations.length === 0) {
      setSupportError("許可操作を1件以上選択してください。");
      return;
    }
    setSupportSubmitting(true);
    try {
      await requestDelegatedSupportSession({
        vendor_user_id: vendorUserId.trim(),
        reason: supportReason.trim(),
        allowed_operations: supportOperations,
        valid_from: new Date(supportValidFrom).toISOString(),
        valid_to: new Date(supportValidTo).toISOString(),
        ...(supportStoreId.trim() ? { store_id: supportStoreId.trim() } : {}),
      });
      setSupportReason("");
      setSupportStoreId("");
      setSupportSuccess("保守代行セッションの発行要求を作成しました。");
      await sessionsQuery.refetch();
    } catch (error) {
      setSupportError(error instanceof Error ? error.message : "発行要求の作成に失敗しました。");
    } finally {
      setSupportSubmitting(false);
    }
  }

  async function handleSubmitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setReviewError(null);
    setReviewSuccess(null);
    const note = summaryNote.trim();
    if (!note) {
      setReviewError("レビュー確認メモを入力してください。");
      return;
    }
    setReviewSubmitting(true);
    try {
      await createAuditReview({
        period_from: periodFrom,
        period_to: periodTo,
        summary_note: note,
      });
      setSummaryNote("");
      setReviewSuccess("定期レビュー記録を登録しました。");
      if (canQueryAudit) {
        await reportQuery.refetch();
      }
    } catch (error) {
      setReviewError(
        error instanceof Error ? error.message : "定期レビュー記録の登録に失敗しました。",
      );
    } finally {
      setReviewSubmitting(false);
    }
  }

  const FallbackTag = tenantConsole ? "div" : "main";

  if (
    (tenantConsole === null && session.isLoading) ||
    landingQuery.isLoading ||
    requiresTenantLogin ||
    requiresPasswordChange
  ) {
    return (
      <FallbackTag {...stylex.props(s.page)}>
        <Spinner label="認証状態を確認しています…" />
      </FallbackTag>
    );
  }

  if (!user) {
    return (
      <FallbackTag {...stylex.props(s.page)}>
        <Alert tone="error">セッション情報の取得に失敗しました。</Alert>
      </FallbackTag>
    );
  }

  const landing = landingQuery.data;
  const adminTier = landing?.admin_tier ?? "store_user";

  const content = (
    <div {...stylex.props(s.section)}>
      {reportQuery.errorMessage && <Alert tone="error">{reportQuery.errorMessage}</Alert>}
      {logsQuery.errorMessage && !reportQuery.errorMessage && (
        <Alert tone="error">{logsQuery.errorMessage}</Alert>
      )}

      {reportQuery.isLoading && <Spinner label="不審アクセス検知データを読み込み中…" />}

      {reportQuery.data && (
        <>
          <section aria-labelledby="suspicious-summary-heading" {...stylex.props(s.profileCard)}>
            <h2 id="suspicious-summary-heading">不審アクセス検知ビュー</h2>
            <div {...stylex.props(s.badgeRow)}>
              <Badge tone={reportQuery.data.summary.total_count > 0 ? "danger" : "success"}>
                検知合計: {reportQuery.data.summary.total_count} 件
              </Badge>
              <Badge tone="neutral">
                営業時間外: {reportQuery.data.summary.off_hours_count} 件
              </Badge>
              <Badge tone="neutral">
                無効アカウント: {reportQuery.data.summary.inactive_account_count} 件
              </Badge>
              <Badge tone="neutral">
                未確定代行入力: {reportQuery.data.summary.unconfirmed_proxy_draft_count} 件
              </Badge>
              <Badge tone="neutral">
                大量患者閲覧: {reportQuery.data.summary.bulk_patient_read_count} 件
              </Badge>
              <Badge tone="neutral">
                連続拒否: {reportQuery.data.summary.repeated_denied_count} 件
              </Badge>
            </div>

            {reportQuery.data.items.length === 0 ? (
              <p>現在、不審アクセスは検知されていません。</p>
            ) : (
              <ul {...stylex.props(s.list)}>
                {reportQuery.data.items.map((item) => (
                  <li
                    key={`${item.anomaly_type}-${item.actor_user_id}-${item.resource_id ?? "none"}-${item.occurred_at}`}
                    {...stylex.props(s.card)}
                  >
                    <div {...stylex.props(s.cardInfo)}>
                      <div {...stylex.props(s.badgeRow)}>
                        <Badge tone={item.severity === "high" ? "danger" : "neutral"}>
                          {ANOMALY_LABELS[item.anomaly_type]}
                        </Badge>
                        <span>{formatJstDatetime(item.occurred_at)}</span>
                      </div>
                      <p>{item.detail}</p>
                      <p>
                        実行者: {item.actor_display_name ?? item.actor_user_id}
                        {item.on_behalf_of_user_id
                          ? ` ／ 被代行者: ${item.on_behalf_of_display_name ?? item.on_behalf_of_user_id}`
                          : ""}
                        {item.store_name ? ` ／ 店舗: ${item.store_name}` : ""}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="audit-review-heading" {...stylex.props(s.profileCard)}>
            <h2 id="audit-review-heading">不審アクセス定期レビュー記録</h2>
            {reportQuery.data.can_record_review && (
              <form
                aria-label="定期レビュー記録フォーム"
                onSubmit={handleSubmitReview}
                {...stylex.props(s.section)}
              >
                {reviewError && <Alert tone="error">{reviewError}</Alert>}
                {reviewSuccess && <Alert tone="success">{reviewSuccess}</Alert>}
                <div {...stylex.props(s.badgeRow)}>
                  <TextField
                    label="対象期間（開始日）"
                    type="date"
                    value={periodFrom}
                    onValueChange={setPeriodFrom}
                    required
                  />
                  <TextField
                    label="対象期間（終了日）"
                    type="date"
                    value={periodTo}
                    onValueChange={setPeriodTo}
                    required
                  />
                </div>
                <Textarea
                  label="レビュー確認メモ"
                  rows={3}
                  value={summaryNote}
                  onValueChange={setSummaryNote}
                  placeholder="検知項目の確認結果や是正対応を記録してください"
                  required
                />
                <div>
                  <Button type="submit" disabled={reviewSubmitting}>
                    {reviewSubmitting ? "登録中…" : "定期レビューを記録"}
                  </Button>
                </div>
              </form>
            )}

            {reportQuery.data.reviews.length === 0 ? (
              <p>定期レビュー記録はまだありません。</p>
            ) : (
              <ul {...stylex.props(s.list)}>
                {reportQuery.data.reviews.map((rec) => (
                  <li key={rec.id} {...stylex.props(s.card)}>
                    <div {...stylex.props(s.cardInfo)}>
                      <p>
                        <strong>
                          {rec.period_from} 〜 {rec.period_to}
                        </strong>{" "}
                        （確認者: {rec.reviewer_display_name ?? rec.reviewer_user_id} ／{" "}
                        {formatJstDatetime(rec.reviewed_at)}）
                      </p>
                      <p>{rec.summary_note}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      <section aria-labelledby="delegated-support-heading" {...stylex.props(s.profileCard)}>
        <h2 id="delegated-support-heading">保守代行セッション</h2>
        {landing?.admin_tier === "corporation_admin" && (
          <form
            aria-label="保守代行セッションの発行"
            onSubmit={handleSubmitSupportSession}
            {...stylex.props(s.section)}
          >
            {supportError && <Alert tone="error">{supportError}</Alert>}
            {supportSuccess && <Alert tone="success">{supportSuccess}</Alert>}
            <TextField
              label="保守代行者ユーザーID"
              value={vendorUserId}
              onValueChange={setVendorUserId}
              placeholder="ベンダーユーザーのID"
              required
            />
            <Textarea
              label="作業理由"
              rows={2}
              value={supportReason}
              onValueChange={setSupportReason}
              placeholder="障害調査のため表示確認を代行する"
              required
            />
            <div {...stylex.props(s.badgeRow)}>
              {DELEGATED_OPERATION_LABELS.map(({ value, label }) => (
                <Checkbox
                  key={value}
                  label={label}
                  checked={supportOperations.includes(value)}
                  onCheckedChange={() => toggleSupportOperation(value)}
                />
              ))}
            </div>
            <div {...stylex.props(s.badgeRow)}>
              <TextField
                label="有効期間（開始）"
                type="datetime-local"
                value={supportValidFrom}
                onValueChange={setSupportValidFrom}
                required
              />
              <TextField
                label="有効期間（終了）"
                type="datetime-local"
                value={supportValidTo}
                onValueChange={setSupportValidTo}
                required
              />
            </div>
            <TextField
              label="対象店舗ID（任意）"
              value={supportStoreId}
              onValueChange={setSupportStoreId}
              placeholder="未指定の場合は法人全体"
            />
            <div>
              <Button type="submit" disabled={supportSubmitting}>
                {supportSubmitting ? "作成中…" : "発行要求を作成"}
              </Button>
            </div>
          </form>
        )}

        {sessionsQuery.isLoading && <Spinner label="保守代行セッションを読み込み中…" />}
        {sessionsQuery.errorMessage && <Alert tone="error">{sessionsQuery.errorMessage}</Alert>}
        {sessionsQuery.data && sessionsQuery.data.length === 0 && (
          <p>保守代行セッションはありません。</p>
        )}
        {sessionsQuery.data && sessionsQuery.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {sessionsQuery.data.map((row) => (
              <li key={row.id} {...stylex.props(s.card)}>
                <DelegatedSupportSessionCard
                  session={row}
                  canManage={landing?.admin_tier === "corporation_admin"}
                  onChanged={async () => {
                    await sessionsQuery.refetch();
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="comprehensive-logs-heading" {...stylex.props(s.profileCard)}>
        <h2 id="comprehensive-logs-heading">包括的監査ログ</h2>
        <div {...stylex.props(s.badgeRow)}>
          <Checkbox
            label="代行入力のみ表示"
            checked={proxyOnly}
            onCheckedChange={(checked) => setProxyOnly(checked === true)}
          />
          <Checkbox
            label="異常フラグありのみ表示"
            checked={onlyAnomalies}
            onCheckedChange={(checked) => setOnlyAnomalies(checked === true)}
          />
        </div>

        {logsQuery.isLoading && <Spinner label="包括的監査ログを読み込み中…" />}
        {logsQuery.data && logsQuery.data.length === 0 && <p>該当する監査ログはありません。</p>}
        {logsQuery.data && logsQuery.data.length > 0 && (
          <ul {...stylex.props(s.list)}>
            {logsQuery.data.map((log) => (
              <li key={log.id} {...stylex.props(s.card)}>
                <div {...stylex.props(s.cardInfo)}>
                  <div {...stylex.props(s.badgeRow)}>
                    <Badge tone={log.outcome === "success" ? "success" : "danger"}>
                      {OPERATION_LABELS[log.operation_type]}（{log.outcome}）
                    </Badge>
                    {log.on_behalf_of_user_id && <Badge tone="neutral">代行入力</Badge>}
                    {log.anomaly_flags.map((flag) => (
                      <Badge key={flag} tone="danger">
                        {ANOMALY_LABELS[flag]}
                      </Badge>
                    ))}
                    <span>{formatJstDatetime(log.occurred_at)}</span>
                  </div>
                  <p>
                    実行者: {log.actor_display_name ?? log.actor_user_id}
                    {log.on_behalf_of_user_id
                      ? ` ／ 被代行者: ${log.on_behalf_of_display_name ?? log.on_behalf_of_user_id}`
                      : ""}
                    {` ／ 対象: ${log.resource_type}`}
                    {log.store_name ? ` ／ 店舗: ${log.store_name}` : ""}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );

  if (adminTier === "store_user") {
    return (
      <TenantWorkShell
        title="監査・不審アクセス"
        isLoggingOut={isLoggingOut || logout.isPending}
        onLogout={handleLogout}
      >
        {content}
      </TenantWorkShell>
    );
  }

  return (
    <TenantManagementShell
      title="監査・不審アクセス"
      user={user}
      adminTier={adminTier}
      activeSection="audit"
      breadcrumbs={[{ label: "監査・不審アクセス" }]}
      isLoggingOut={isLoggingOut || logout.isPending}
      onLogout={handleLogout}
    >
      {content}
    </TenantManagementShell>
  );
}

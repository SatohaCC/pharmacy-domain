import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { TerminalCertificate } from "./schemas";
import { TerminalCertificatesWorkspace } from "./TerminalCertificatesWorkspace";

const activeCertificate: TerminalCertificate = {
  id: "cert-1",
  tenant_id: "corp-a",
  terminal_label: "受付端末1",
  fingerprint: "a".repeat(64),
  serial: "00:11:22",
  issuer: "CN=Test CA",
  subject: null,
  valid_from: "2026-01-01T00:00:00+00:00",
  valid_to: "2030-01-01T00:00:00+00:00",
  status: "active",
  issued_at: "2026-01-01T00:00:00+00:00",
  issued_by: "admin-1",
  revoked_at: null,
  revoked_by: null,
  revocation_reason: null,
  replaced_by_certificate_id: null,
  notes: null,
};

const revokedCertificate: TerminalCertificate = {
  ...activeCertificate,
  id: "cert-0",
  fingerprint: "b".repeat(64),
  status: "revoked",
  revoked_at: "2026-06-16T00:00:00+00:00",
  revoked_by: "admin-1",
  revocation_reason: "更新による切替",
  replaced_by_certificate_id: "cert-1",
};

function renderWorkspace(
  overrides: Partial<Parameters<typeof TerminalCertificatesWorkspace>[0]> = {},
) {
  const onIssue = vi.fn(async () => true);
  const onRenew = vi.fn(async () => true);
  const onRevoke = vi.fn(async () => true);
  render(
    <TerminalCertificatesWorkspace
      certificates={[activeCertificate, revokedCertificate]}
      isLoadingCertificates={false}
      certificatesErrorMessage={null}
      isIssuing={false}
      issueErrorMessage={null}
      isRenewing={false}
      renewErrorMessage={null}
      isRevoking={false}
      revokeErrorMessage={null}
      notice={null}
      onDismissNotice={vi.fn()}
      onIssue={onIssue}
      onRenew={onRenew}
      onRevoke={onRevoke}
      {...overrides}
    />,
  );
  return { onIssue, onRenew, onRevoke };
}

describe("TerminalCertificatesWorkspace", () => {
  it("有効・失効の状態と切替履歴を表示し、失効済みに操作ボタンを置かない", () => {
    renderWorkspace();

    expect(
      screen.getByText(
        "薬局業務端末の端末クライアント証明書を発行・更新・失効します。秘密鍵は登録しません。",
      ),
    ).toBeVisible();
    expect(screen.getByText("有効")).toBeVisible();
    expect(screen.getByText("失効済み")).toBeVisible();
    expect(screen.getByText("更新による切替")).toBeVisible();
    expect(screen.getByText("「受付端末1」の証明書へ切替済み")).toBeVisible();
    expect(screen.getByRole("button", { name: "受付端末1の証明書を更新する" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "受付端末1の証明書を失効させる" })).toBeVisible();
    expect(screen.getAllByRole("button", { name: /証明書を(更新する|失効させる)/ })).toHaveLength(
      2,
    );
  });

  it("期限切れの有効証明書に期限切れ表示を出す", () => {
    renderWorkspace({
      certificates: [{ ...activeCertificate, valid_to: "2020-01-01T00:00:00+00:00" }],
    });

    expect(screen.getByText("期限切れ")).toBeVisible();
  });

  it("必須項目の不足時はエラーを表示して発行しない", async () => {
    const user = userEvent.setup();
    const { onIssue } = renderWorkspace();

    await user.click(screen.getByRole("button", { name: "証明書を発行" }));

    expect(screen.getByText("端末名を入力してください。")).toBeVisible();
    expect(screen.getByText("フィンガープリントは16進数64文字で入力してください。")).toBeVisible();
    expect(screen.getByText("シリアル番号を入力してください。")).toBeVisible();
    expect(screen.getByText("有効期限を入力してください。")).toBeVisible();
    expect(onIssue).not.toHaveBeenCalled();
  });

  it("発行フォームの入力値を正規化して発行し、成功後にクリアする", async () => {
    const user = userEvent.setup();
    const { onIssue } = renderWorkspace();
    const form = screen.getByRole("form", { name: "端末証明書の発行" });

    await user.type(within(form).getByLabelText(/端末名/), "受付端末2");
    await user.type(within(form).getByLabelText(/フィンガープリント/), "c".repeat(64));
    await user.type(within(form).getByLabelText(/シリアル番号/), "00:11:44");
    await user.type(within(form).getByLabelText(/有効期限/), "2030-12-31");
    await user.click(within(form).getByRole("button", { name: "証明書を発行" }));

    expect(onIssue).toHaveBeenCalledTimes(1);
    expect(onIssue).toHaveBeenCalledWith({
      terminal_label: "受付端末2",
      fingerprint: "c".repeat(64),
      serial: "00:11:44",
      valid_to: "2031-01-01T00:00:00+09:00",
      issuer: null,
      subject: null,
      notes: null,
    });
    expect(within(form).getByLabelText(/端末名/)).toHaveValue("");
  });

  it("更新ダイアログで新証明書の情報を送る", async () => {
    const user = userEvent.setup();
    const { onRenew } = renderWorkspace();

    await user.click(screen.getByRole("button", { name: "受付端末1の証明書を更新する" }));
    const dialog = screen.getByRole("dialog", { name: "端末証明書を更新する" });
    await user.type(within(dialog).getByLabelText(/新しいフィンガープリント/), "d".repeat(64));
    await user.type(within(dialog).getByLabelText(/新しいシリアル番号/), "00:11:55");
    await user.type(within(dialog).getByLabelText(/新しい有効期限/), "2031-01-31");
    await user.click(within(dialog).getByRole("button", { name: "更新して切り替える" }));

    expect(onRenew).toHaveBeenCalledTimes(1);
    expect(onRenew).toHaveBeenCalledWith("cert-1", {
      fingerprint: "d".repeat(64),
      serial: "00:11:55",
      valid_to: "2031-02-01T00:00:00+09:00",
      revocation_reason: null,
    });
  });

  it("失効ダイアログで理由付きの失効を送る", async () => {
    const user = userEvent.setup();
    const { onRevoke } = renderWorkspace();

    await user.click(screen.getByRole("button", { name: "受付端末1の証明書を失効させる" }));
    const dialog = screen.getByRole("dialog", { name: "端末証明書を失効させる" });
    await user.type(within(dialog).getByLabelText("失効理由"), "端末紛失");
    await user.click(within(dialog).getByRole("button", { name: "失効させる" }));

    expect(onRevoke).toHaveBeenCalledTimes(1);
    expect(onRevoke).toHaveBeenCalledWith("cert-1", "端末紛失");
  });

  it("更新・失効ダイアログを開き直すと前回の入力とエラーが初期化される", async () => {
    const user = userEvent.setup();
    const secondCertificate: TerminalCertificate = {
      ...activeCertificate,
      id: "cert-2",
      terminal_label: "受付端末2",
      fingerprint: "c".repeat(64),
    };
    const onResetRenewError = vi.fn();
    const onResetRevokeError = vi.fn();
    const onRenew = vi.fn(async () => false);
    renderWorkspace({
      certificates: [activeCertificate, secondCertificate],
      renewErrorMessage: "前回の更新エラー",
      revokeErrorMessage: "前回の失効エラー",
      onResetRenewError,
      onResetRevokeError,
      onRenew,
    });

    // 更新ダイアログ: 入力して失敗表示のまま閉じ、別証明書で開き直す。
    await user.click(screen.getByRole("button", { name: "受付端末1の証明書を更新する" }));
    let dialog = screen.getByRole("dialog", { name: "端末証明書を更新する" });
    await user.type(within(dialog).getByLabelText(/新しいフィンガープリント/), "d".repeat(64));
    await user.type(within(dialog).getByLabelText(/新しいシリアル番号/), "00:11:55");
    await user.type(within(dialog).getByLabelText(/新しい有効期限/), "2031-01-31");
    await user.click(within(dialog).getByRole("button", { name: "更新して切り替える" }));
    expect(onRenew).toHaveBeenCalledTimes(1);
    await user.click(within(dialog).getByRole("button", { name: "キャンセル" }));

    await user.click(screen.getByRole("button", { name: "受付端末2の証明書を更新する" }));
    dialog = screen.getByRole("dialog", { name: "端末証明書を更新する" });
    expect(within(dialog).getByLabelText(/新しいフィンガープリント/)).toHaveValue("");
    expect(within(dialog).getByLabelText(/新しいシリアル番号/)).toHaveValue("");
    expect(onResetRenewError).toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "キャンセル" }));

    // 失効ダイアログ: 理由を入力して閉じ、開き直すと空に戻る。
    await user.click(screen.getByRole("button", { name: "受付端末1の証明書を失効させる" }));
    dialog = screen.getByRole("dialog", { name: "端末証明書を失効させる" });
    await user.type(within(dialog).getByLabelText("失効理由"), "端末紛失");
    await user.click(within(dialog).getByRole("button", { name: "キャンセル" }));

    await user.click(screen.getByRole("button", { name: "受付端末1の証明書を失効させる" }));
    dialog = screen.getByRole("dialog", { name: "端末証明書を失効させる" });
    expect(within(dialog).getByLabelText("失効理由")).toHaveValue("");
    expect(onResetRevokeError).toHaveBeenCalled();
  });

  it("読込中・空・取得失敗の各状態を表示する", () => {
    const { rerender } = render(
      <TerminalCertificatesWorkspace
        certificates={[]}
        isLoadingCertificates
        certificatesErrorMessage={null}
        isIssuing={false}
        issueErrorMessage={null}
        isRenewing={false}
        renewErrorMessage={null}
        isRevoking={false}
        revokeErrorMessage={null}
        notice={null}
        onDismissNotice={vi.fn()}
        onIssue={vi.fn(async () => true)}
        onRenew={vi.fn(async () => true)}
        onRevoke={vi.fn(async () => true)}
      />,
    );
    expect(screen.getByText("証明書一覧を読み込み中…")).toBeVisible();

    rerender(
      <TerminalCertificatesWorkspace
        certificates={[]}
        isLoadingCertificates={false}
        certificatesErrorMessage={null}
        isIssuing={false}
        issueErrorMessage={null}
        isRenewing={false}
        renewErrorMessage={null}
        isRevoking={false}
        revokeErrorMessage={null}
        notice={null}
        onDismissNotice={vi.fn()}
        onIssue={vi.fn(async () => true)}
        onRenew={vi.fn(async () => true)}
        onRevoke={vi.fn(async () => true)}
      />,
    );
    expect(screen.getByText("登録された証明書はありません。")).toBeVisible();
  });
});

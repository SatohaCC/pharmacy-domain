import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { ManagementShell } from "./ManagementShell";

describe("ManagementShell", () => {
  afterEach(() => {
    cleanup();
  });

  it("TC-17: キーボードでサイドメニューを折りたたみでき、aria-label / aria-current が機能する", async () => {
    const user = userEvent.setup();
    render(
      <ManagementShell
        title="法人管理"
        scopeLabel="法人管理"
        userDisplayName="法人 管理者"
        userSubLabel="admin"
        roleBadges={[{ label: "法人管理者", tone: "success" }]}
        navLabel="管理メニュー"
        navItems={[
          { id: "home", label: "管理ホーム", href: "/tenant" },
          { id: "stores", label: "店舗管理", href: "/tenant/manage/stores", active: true },
        ]}
        breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "店舗管理" }]}
      >
        <p>本文</p>
      </ManagementShell>,
    );

    const toggle = screen.getByRole("button", { name: "サイドメニューを折りたたむ" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("navigation", { name: "管理メニュー" })).toBeVisible();
    expect(screen.getByRole("link", { name: "店舗管理" })).toHaveAttribute("aria-current", "page");

    const breadcrumbNav = screen.getByRole("navigation", { name: "パンくずリスト" });
    expect(breadcrumbNav).toBeVisible();
    expect(screen.getByText("店舗管理", { selector: "span" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    toggle.focus();
    expect(toggle).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(screen.getByRole("button", { name: "サイドメニューを開く" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(screen.queryByRole("navigation", { name: "管理メニュー" })).not.toBeInTheDocument();

    await user.keyboard(" ");
    expect(screen.getByRole("navigation", { name: "管理メニュー" })).toBeVisible();
  });
});

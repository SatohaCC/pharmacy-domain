import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { WorkShell } from "./WorkShell";

describe("WorkShell", () => {
  afterEach(() => {
    cleanup();
  });

  it("スリムヘッダーとメイン領域のみを描画し、サイドナビゲーションを持たない", () => {
    render(
      <WorkShell
        title="さくら薬局 鎌倉店"
        roleBadges={[{ label: "法人一般者（閲覧専用）", tone: "neutral" }]}
        headerActions={<a href="/tenant/stores">店舗切替</a>}
      >
        <p>薬歴業務</p>
      </WorkShell>,
    );

    expect(screen.getByRole("heading", { level: 1, name: "さくら薬局 鎌倉店" })).toBeVisible();
    expect(screen.getByText("法人一般者（閲覧専用）")).toBeVisible();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(screen.queryByRole("button", { name: /サイドメニュー/ })).not.toBeInTheDocument();
  });
});

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ActionConfirmation } from "./ActionConfirmation";

describe("ActionConfirmation", () => {
  it("Escape で取り消した場合は対象の操作を実行しない", async () => {
    const user = userEvent.setup();
    const run = vi.fn();
    const onClose = vi.fn();
    render(
      <ActionConfirmation
        action={{ title: "変更を確定", description: "対象を確認してください。", run }}
        onClose={onClose}
      />,
    );

    const dialog = await screen.findByRole("dialog", { name: "変更を確定" });
    within(dialog).getByRole("button", { name: "キャンセル" }).focus();
    await user.keyboard("{Escape}");

    expect(onClose).toHaveBeenCalledOnce();
    expect(run).not.toHaveBeenCalled();
  });
});

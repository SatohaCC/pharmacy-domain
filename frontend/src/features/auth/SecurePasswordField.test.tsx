import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { evaluatePasswordPolicy } from "./passwordGenerator";
import { SecurePasswordField } from "./SecurePasswordField";

function ControlledHarness({ disabled = false }: { disabled?: boolean }) {
  const [value, setValue] = useState("");
  return (
    <SecurePasswordField
      name="password"
      label="初期パスワード"
      value={value}
      onValueChange={setValue}
      disabled={disabled}
    />
  );
}

describe("SecurePasswordField", () => {
  it("自動生成ボタンで要件を満たすパスワードを設定して表示状態にし、コピー補助が動作する", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    render(<ControlledHarness />);

    const input = screen.getByLabelText(/初期パスワード/) as HTMLInputElement;
    expect(input.type).toBe("password");
    const copyButton = screen.getByRole("button", { name: "コピー" });
    expect(copyButton).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "安全なパスワードを自動生成" }));

    expect(input.type).toBe("text");
    expect(evaluatePasswordPolicy(input.value).isValid).toBe(true);
    expect(copyButton).toBeEnabled();

    await user.click(copyButton);
    expect(writeText).toHaveBeenCalledWith(input.value);
    expect(screen.getByRole("button", { name: "コピーしました" })).toBeInTheDocument();
  });
});

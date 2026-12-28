import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PatientRegisterForm, type PatientRegisterFormProps } from "./PatientRegisterForm";

function formProps(): PatientRegisterFormProps {
  return {
    canRegister: true,
    isSubmitting: false,
    errorMessage: null,
    now: new Date("2026-12-28T15:00:00Z"),
    onSubmit: vi.fn(),
    onBack: vi.fn(),
  };
}

afterEach(cleanup);

describe("患者登録", () => {
  it("空白の氏名と未入力のフリガナを拒否し、識別番号の欄は出さない", async () => {
    const props = formProps();
    const user = userEvent.setup();
    const { container } = render(<PatientRegisterForm {...props} />);

    await user.type(screen.getByRole("textbox", { name: "氏名" }), "　 ");
    await user.click(screen.getByRole("button", { name: "登録する" }));

    expect(screen.getByText("氏名を入力してください。")).toBeVisible();
    expect(screen.getByText("フリガナを入力してください。")).toBeVisible();
    expect(props.onSubmit).not.toHaveBeenCalled();
    expect(container.innerHTML).not.toMatch(
      /内部患者ID|レセコン患者番号|頭書き番号|保険記号番号|patient_id|insurance_number/,
    );
  });

  it("日本時間で当日の生年月日は登録でき、翌日は拒否する", async () => {
    const props = formProps();
    const user = userEvent.setup();
    render(<PatientRegisterForm {...props} />);
    await user.type(screen.getByRole("textbox", { name: "氏名" }), " 山田 太郎 ");
    await user.type(screen.getByRole("textbox", { name: "フリガナ" }), "ヤマダ タロウ");
    const birthDate = screen.getByLabelText("生年月日");
    const submit = screen.getByRole("button", { name: "登録する" });

    await user.type(birthDate, "2026-12-30");
    await user.click(submit);
    expect(screen.getByText("生年月日は今日以前の日付を入力してください。")).toBeVisible();
    expect(props.onSubmit).not.toHaveBeenCalled();

    await user.clear(birthDate);
    await user.type(birthDate, "2026-12-29");
    await user.click(screen.getByRole("combobox", { name: "性別" }));
    await user.click(screen.getByRole("option", { name: "男性" }));
    await user.type(screen.getByRole("textbox", { name: "アレルギー" }), " 卵、{Enter} 小麦 ");
    await user.click(submit);

    expect(props.onSubmit).toHaveBeenCalledExactlyOnceWith({
      full_name: "山田 太郎",
      full_name_kana: "ヤマダ タロウ",
      birth_date: "2026-12-29",
      sex: "male",
      allergies: ["卵", "小麦"],
    });
  });

  it("生年月日・性別・アレルギーを入力せず登録できる", async () => {
    const props = formProps();
    const user = userEvent.setup();
    render(<PatientRegisterForm {...props} />);

    await user.type(screen.getByRole("textbox", { name: "氏名" }), "山田 太郎");
    await user.type(screen.getByRole("textbox", { name: "フリガナ" }), "ヤマダ タロウ");
    await user.click(screen.getByRole("button", { name: "登録する" }));

    expect(props.onSubmit).toHaveBeenCalledExactlyOnceWith({
      full_name: "山田 太郎",
      full_name_kana: "ヤマダ タロウ",
      birth_date: null,
      sex: "unknown",
      allergies: [],
    });
  });

  it("権限不足時は登録操作を提供せず一覧へ戻れる", async () => {
    const props = formProps();
    const user = userEvent.setup();
    render(<PatientRegisterForm {...props} canRegister={false} />);

    expect(screen.getByRole("alert")).toHaveTextContent("患者を登録する権限がありません。");
    expect(screen.queryByRole("button", { name: "登録する" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "患者一覧へ戻る" }));

    expect(props.onBack).toHaveBeenCalledOnce();
    expect(props.onSubmit).not.toHaveBeenCalled();
  });

  it("送信中は重複操作を抑止し、失敗時に入力を保ったままエラーを表示する", async () => {
    const props = formProps();
    const user = userEvent.setup();
    const { rerender } = render(<PatientRegisterForm {...props} />);
    const name = screen.getByRole("textbox", { name: "氏名" });
    await user.type(name, "山田 太郎");

    rerender(<PatientRegisterForm {...props} isSubmitting />);

    const form = screen.getByRole("form", { name: "患者登録" });
    expect(within(form).getByRole("status")).toHaveTextContent("登録中…");
    expect(screen.getByRole("button", { name: "登録する" })).toBeDisabled();
    expect(name).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "登録する" }));
    expect(props.onSubmit).not.toHaveBeenCalled();

    rerender(<PatientRegisterForm {...props} errorMessage="患者を登録できませんでした。" />);

    expect(screen.getByRole("alert")).toHaveTextContent("患者を登録できませんでした。");
    expect(screen.getByRole("button", { name: "登録する" })).toBeEnabled();
    expect(name).toHaveValue("山田 太郎");
  });
});

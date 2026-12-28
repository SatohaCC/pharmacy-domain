import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PatientDetailProfile, UpdatePatientProfileInput } from "../schemas";
import { PatientProfilePanel } from "./PatientProfilePanel";

function makeProfile(version: number, heightCm: string): PatientDetailProfile {
  return {
    public_ref: "pat_0123456789ab",
    full_name: "山田 太郎",
    full_name_kana: "ヤマダ タロウ",
    birth_date: "1990-01-15",
    age: 37,
    sex: "male",
    last_visit_date: "2027-01-15",
    height_cm: heightCm,
    weight_kg: "65.2",
    address: "東京都千代田区1-1-1",
    phone: "03-1111-2222",
    allergies: ["ペニシリン"],
    adverse_reactions: [],
    concomitant_medications: [{ brand_name: "併用薬A", generic_name: "", ingredient_name: "" }],
    has_ongoing_precaution: false,
    version,
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("プロフィール編集（PatientProfilePanel）", () => {
  it("INV-S1: 編集開始時の版番号を固定し、再取得後も古い入力と開始時版で送信する", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn<(input: UpdatePatientProfileInput, onSuccess?: () => void) => void>();
    const profileV1 = makeProfile(1, "170.5");
    const { rerender } = render(
      <PatientProfilePanel
        profile={profileV1}
        canWrite
        isReadOnly={false}
        isSaving={false}
        saveError={null}
        onSave={onSave}
      />,
    );

    await user.click(screen.getByRole("button", { name: "プロフィールを編集" }));
    const heightField = screen.getByRole("textbox", { name: /身長/ });
    await user.clear(heightField);
    await user.type(heightField, "171.0");

    // 編集中に再取得され版番号と身長が変わっても、開始時の入力と版が優先される。
    rerender(
      <PatientProfilePanel
        profile={makeProfile(2, "180.0")}
        canWrite
        isReadOnly={false}
        isSaving={false}
        saveError={null}
        onSave={onSave}
      />,
    );
    expect(heightField).toHaveValue("171.0");

    await user.click(screen.getByRole("button", { name: "プロフィールを保存" }));
    expect(onSave).toHaveBeenCalledTimes(1);
    const input = onSave.mock.calls[0]?.[0];
    expect(input?.version).toBe(1);
    expect(input?.height_cm).toBe("171.0");
  });

  it("INV-S1: 保存失敗時はフォームを閉じず入力とエラーを保持し、成功時のみ閉じる", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn<(input: UpdatePatientProfileInput, onSuccess?: () => void) => void>();
    const profile = makeProfile(1, "170.5");
    const { rerender } = render(
      <PatientProfilePanel
        profile={profile}
        canWrite
        isReadOnly={false}
        isSaving={false}
        saveError={null}
        onSave={onSave}
      />,
    );

    await user.click(screen.getByRole("button", { name: "プロフィールを編集" }));
    const heightField = screen.getByRole("textbox", { name: /身長/ });
    await user.clear(heightField);
    await user.type(heightField, "172.0");
    await user.click(screen.getByRole("button", { name: "プロフィールを保存" }));
    expect(onSave).toHaveBeenCalledTimes(1);

    // 成功コールバックが呼ばれない（409等の失敗）場合はフォームと入力、エラーが残る。
    rerender(
      <PatientProfilePanel
        profile={profile}
        canWrite
        isReadOnly={false}
        isSaving={false}
        saveError="患者頭書きが更新されています。再読み込みしてください。"
        onSave={onSave}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/更新されています/);
    expect(screen.getByRole("textbox", { name: /身長/ })).toHaveValue("172.0");
    expect(screen.getByRole("button", { name: "プロフィールを保存" })).toBeVisible();

    // 成功コールバックが呼ばれた場合のみフォームが閉じる。
    const onSuccess = onSave.mock.calls[0]?.[1];
    expect(onSuccess).toBeTypeOf("function");
    act(() => {
      onSuccess?.();
    });
    expect(screen.queryByRole("button", { name: "プロフィールを保存" })).toBeNull();
  });
});

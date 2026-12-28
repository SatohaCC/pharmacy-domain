import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PatientList, type PatientListProps } from "./PatientList";

const patient = {
  patient_id: "patient-secret-01",
  patient: {
    full_name: "山田 太郎",
    full_name_kana: "ヤマダ タロウ",
    birth_date: "1990-05-10",
    external_patient_number: "external-secret-01",
    clinical_profile_number: "profile-secret-01",
    insurance_number: "insurance-secret-01",
  },
  last_event_at: "2026-12-28T15:00:00Z",
  previous_event_at: "2026-12-28T14:59:59Z",
  own_store_record_count: 3,
  has_unfinalized_entry: true,
  has_allergy_info: true,
  has_remaining_medication_note: true,
};

const otherPatient = {
  ...patient,
  patient_id: "patient-secret-02",
  patient: { full_name: "佐藤 花子", full_name_kana: "", birth_date: null },
  last_event_at: null,
  previous_event_at: null,
  own_store_record_count: 0,
  has_unfinalized_entry: false,
  has_allergy_info: false,
  has_remaining_medication_note: false,
};

const data = {
  items: [patient, otherPatient],
  total_count: 2,
  page: 1,
  page_size: 50,
  has_next: false,
  max_limit_reached: false,
};

function listProps(): PatientListProps {
  return {
    filters: {
      patient_query: "",
      drug_query: "",
      history_text_query: "",
      today_only: false,
      unfinalized_only: false,
      sort: "recent_visit_desc",
    },
    data,
    now: new Date("2026-12-28T15:10:00Z"),
    isLoading: false,
    errorMessage: null,
    onFiltersChange: vi.fn(),
    onRegister: vi.fn(),
    onSelectPatient: vi.fn(),
    onPageChange: vi.fn(),
  };
}

function ControlledPatientList() {
  const props = listProps();
  const [filters, setFilters] = useState(props.filters);
  const items = data.items.filter(
    (item) =>
      item.patient.full_name.includes(filters.patient_query) &&
      (!filters.unfinalized_only || item.has_unfinalized_entry),
  );
  return (
    <PatientList
      {...props}
      filters={filters}
      onFiltersChange={setFilters}
      data={{ ...data, items, total_count: items.length }}
    />
  );
}

afterEach(cleanup);

describe("患者一覧", () => {
  it("指定された7列と受付・自店舗件数・バッジを表示し識別番号を露出しない", () => {
    const { container } = render(<PatientList {...listProps()} />);

    expect(screen.getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
      "氏名",
      "フリガナ",
      "生年月日",
      "最終イベント日時",
      "前回イベント日時",
      "過去歴",
      "状態",
    ]);
    const row = screen.getByRole("row", { name: /山田 太郎/ });
    expect(within(row).getByText("ヤマダ タロウ")).toBeVisible();
    expect(within(row).getByText("1990-05-10")).toBeVisible();
    expect(within(row).getByText("2026-12-29 00:00")).toBeVisible();
    expect(within(row).getByText("2026-12-28 23:59 (1日前)")).toBeVisible();
    expect(within(row).getByText("3件")).toBeVisible();
    expect(within(row).getByText("薬歴未確定")).toBeVisible();
    expect(within(row).getByText("アレルギーあり")).toBeVisible();
    expect(within(row).getByText("残薬メモあり")).toBeVisible();

    const noRecordsRow = within(screen.getByRole("row", { name: /佐藤 花子/ }));
    expect(noRecordsRow.getAllByText("受付なし")).toHaveLength(2);
    expect(noRecordsRow.getByText("0件")).toBeVisible();
    expect(noRecordsRow.queryByText("残薬メモあり")).not.toBeInTheDocument();
    expect(container.innerHTML).not.toMatch(/(?:patient|external|profile|insurance)-secret-/);
  });

  it("任意のセルとキーボードの両方で同じ患者を1回ずつ選択できる", async () => {
    const user = userEvent.setup();
    const onSelectPatient = vi.fn();
    render(<PatientList {...listProps()} onSelectPatient={onSelectPatient} />);
    const row = within(screen.getByRole("row", { name: /山田 太郎/ }));

    for (const cell of row.getAllByRole("cell")) {
      await user.click(cell);
    }
    const button = row.getByRole("button", { name: "山田 太郎" });
    button.focus();
    await user.keyboard("{Enter} ");

    expect(onSelectPatient.mock.calls).toEqual(Array.from({ length: 9 }, () => [patient]));
  });

  it("条件を組み合わせた結果を表示し条件を外すと返された患者が再表示される", async () => {
    const user = userEvent.setup();
    render(<ControlledPatientList />);
    const search = screen.getByPlaceholderText("氏名・フリガナ・生年月日");
    const unfinalized = screen.getByRole("checkbox", { name: "薬歴未確定" });
    expect(screen.getByRole("row", { name: /佐藤 花子/ })).toBeVisible();

    await user.type(search, "佐藤");
    expect(screen.queryByRole("row", { name: /山田 太郎/ })).not.toBeInTheDocument();
    await user.click(unfinalized);
    expect(screen.getByText("患者が見つかりません。")).toBeVisible();
    await user.click(unfinalized);
    expect(screen.getByRole("row", { name: /佐藤 花子/ })).toBeVisible();
    await user.clear(search);

    expect(screen.getByRole("row", { name: /山田 太郎/ })).toBeVisible();
    expect(screen.getByRole("row", { name: /佐藤 花子/ })).toBeVisible();
  });

  it("薬剤名・本文・本回来局・並べ替え・登録の操作を通知する", async () => {
    const user = userEvent.setup();
    const props = listProps();
    render(<PatientList {...props} />);

    await user.type(screen.getByRole("textbox", { name: "薬剤名検索" }), "薬");
    await user.type(screen.getByRole("textbox", { name: "過去薬歴テキスト検索" }), "文");
    await user.click(screen.getByRole("checkbox", { name: "本回来局" }));
    await user.click(screen.getByRole("combobox", { name: "並べ替え" }));
    expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
      "最新受付順",
      "氏名あいうえお順",
      "患者ID昇順",
    ]);
    await user.click(screen.getByRole("option", { name: "氏名あいうえお順" }));
    await user.click(screen.getByRole("button", { name: "＋患者登録" }));

    expect(props.onFiltersChange).toHaveBeenNthCalledWith(1, {
      ...props.filters,
      drug_query: "薬",
    });
    expect(props.onFiltersChange).toHaveBeenNthCalledWith(2, {
      ...props.filters,
      history_text_query: "文",
    });
    expect(props.onFiltersChange).toHaveBeenNthCalledWith(3, {
      ...props.filters,
      today_only: true,
    });
    expect(props.onFiltersChange).toHaveBeenNthCalledWith(4, {
      ...props.filters,
      sort: "name_asc",
    });
    expect(props.onRegister).toHaveBeenCalledOnce();
  });

  it("読み込み中とエラー時に古い結果や0件表示を出さない", () => {
    const props = listProps();
    const { rerender } = render(<PatientList {...props} isLoading />);

    const list = screen.getByRole("region", { name: "患者一覧" });
    expect(within(list).getByRole("status")).toHaveTextContent("読み込み中");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    rerender(<PatientList {...props} errorMessage="患者一覧を取得できませんでした。" />);

    expect(screen.getByRole("alert")).toHaveTextContent("患者一覧を取得できませんでした。");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByText("患者が見つかりません。")).not.toBeInTheDocument();
  });

  it("表示範囲と上限を案内し前後のページに進める", async () => {
    const user = userEvent.setup();
    const props = listProps();
    const pageData = { ...data, total_count: 1001, has_next: true, max_limit_reached: true };
    const { rerender } = render(<PatientList {...props} data={{ ...pageData, page: 2 }} />);

    expect(screen.getByText(/1,000件/)).toHaveTextContent("絞り込んでください");
    expect(screen.getByText("1,001件中 51〜52件")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "前へ" }));
    await user.click(screen.getByRole("button", { name: "次へ" }));

    expect(props.onPageChange).toHaveBeenNthCalledWith(1, 1);
    expect(props.onPageChange).toHaveBeenNthCalledWith(2, 3);
    rerender(<PatientList {...props} data={data} />);
    expect(screen.queryByText(/1,000件/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "前へ" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "次へ" })).toBeDisabled();
  });
});

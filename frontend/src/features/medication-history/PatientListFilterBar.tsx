"use client";

import * as stylex from "@stylexjs/stylex";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { patientListStyles as styles } from "./PatientList.styles";
import type { PatientListInput } from "./schemas";

type PatientListSortOrder = NonNullable<PatientListInput["sort"]>;

export interface PatientListFilters {
  patient_query: string;
  drug_query: string;
  history_text_query: string;
  today_only: boolean;
  unfinalized_only: boolean;
  sort: PatientListSortOrder;
}

const SORT_OPTIONS = [
  { value: "recent_visit_desc", label: "最新受付順" },
  { value: "name_asc", label: "氏名あいうえお順" },
  { value: "patient_id_asc", label: "患者ID昇順" },
] as const satisfies readonly { value: PatientListSortOrder; label: string }[];

interface PatientListFilterBarProps {
  filters: PatientListFilters;
  onFiltersChange: (filters: PatientListFilters) => void;
  onRegister: () => void;
}

/** 一覧の絞り込み・並べ替えと患者登録の入口を表示する。 */
export function PatientListFilterBar({
  filters,
  onFiltersChange,
  onRegister,
}: PatientListFilterBarProps) {
  return (
    <fieldset {...stylex.props(styles.filters)} aria-label="患者一覧の絞り込み">
      <TextField
        label="患者検索"
        placeholder="氏名・フリガナ・生年月日"
        maxLength={200}
        value={filters.patient_query}
        onValueChange={(patient_query) => onFiltersChange({ ...filters, patient_query })}
        style={styles.searchField}
      />
      <TextField
        label="薬剤名検索"
        placeholder="処方薬名"
        maxLength={200}
        value={filters.drug_query}
        onValueChange={(drug_query) => onFiltersChange({ ...filters, drug_query })}
        style={styles.searchField}
      />
      <TextField
        label="過去薬歴テキスト検索"
        maxLength={200}
        value={filters.history_text_query}
        onValueChange={(history_text_query) => onFiltersChange({ ...filters, history_text_query })}
        style={styles.searchField}
      />
      <div {...stylex.props(styles.checkboxes)}>
        <Checkbox
          label="本回来局"
          checked={filters.today_only}
          onCheckedChange={(checked) =>
            onFiltersChange({ ...filters, today_only: checked === true })
          }
        />
        <Checkbox
          label="薬歴未確定"
          checked={filters.unfinalized_only}
          onCheckedChange={(checked) =>
            onFiltersChange({ ...filters, unfinalized_only: checked === true })
          }
        />
      </div>
      <Select
        label="並べ替え"
        items={SORT_OPTIONS}
        value={filters.sort}
        onValueChange={(value) => {
          const option = SORT_OPTIONS.find(({ value: sort }) => sort === value);
          if (option) onFiltersChange({ ...filters, sort: option.value });
        }}
      />
      <Button onClick={onRegister}>＋患者登録</Button>
    </fieldset>
  );
}

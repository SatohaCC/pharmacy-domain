import * as stylex from "@stylexjs/stylex";
import { Badge } from "@/shared/ui/badge/Badge";
import type { PatientListItem } from "./PatientList";
import { patientListStyles as styles } from "./PatientList.styles";

type PatientListStatusBadgesProps = Pick<
  PatientListItem,
  | "has_unfinalized_entry"
  | "has_allergy_info"
  | "has_remaining_medication_note"
  | "has_ongoing_precaution"
>;

/** 該当する患者状態を表示する。 */
export function PatientListStatusBadges({
  has_unfinalized_entry,
  has_allergy_info,
  has_remaining_medication_note,
  has_ongoing_precaution,
}: PatientListStatusBadgesProps) {
  return (
    <div {...stylex.props(styles.badges)}>
      {has_unfinalized_entry && <Badge>薬歴未確定</Badge>}
      {has_allergy_info && <Badge tone="danger">アレルギーあり</Badge>}
      {has_remaining_medication_note && <Badge>残薬メモあり</Badge>}
      {has_ongoing_precaution && <Badge tone="danger">継続的留意点あり</Badge>}
    </div>
  );
}

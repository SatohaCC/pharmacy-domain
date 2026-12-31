"use client";

import * as stylex from "@stylexjs/stylex";
import {
  usePatientPrescriptionAudits,
  useRecordPatientPrescriptionInquiry,
  useRegisterPatientPrescriptionAudit,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

/** 処方監査パネルの契約骨格（Green 工程で一覧・監査登録・疑義照会連動・上限なしページングを本実装する）。 */
export function PatientPrescriptionAuditsPanel({
  storeId,
  patientRef,
  userId,
  sessionRevision,
}: {
  storeId: string;
  patientRef: string;
  userId: string;
  sessionRevision: string;
  canWrite: boolean;
  isReadOnly: boolean;
  selectedReceptionRef: string | null;
  selectedReceptionStoreId: string | null;
  enabled: boolean;
}) {
  // 契約骨格の型・フック配線を保持する（本実装まではクエリ未有効）。
  usePatientPrescriptionAudits(storeId, patientRef, 1, 50, false, userId, sessionRevision);
  useRegisterPatientPrescriptionAudit();
  useRecordPatientPrescriptionInquiry();
  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>処方監査</h2>
      <p {...stylex.props(styles.mutedText)}>処方監査機能は未実装です。</p>
    </>
  );
}

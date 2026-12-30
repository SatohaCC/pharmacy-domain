"use client";

import * as stylex from "@stylexjs/stylex";
import type { StoreMasters } from "@/features/tenant-home/store-settings-api";
import {
  useCorrectPatientLabResult,
  usePatientLabResults,
  useRegisterPatientLabResult,
} from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

/** 検査値パネルの契約骨格（Green 工程で一覧・登録・追記型訂正・ページングを本実装する）。 */
export function PatientLabResultsPanel({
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
  labItems: StoreMasters["lab_items"];
  enabled: boolean;
}) {
  // 契約骨格の型・フック配線を保持する（本実装まではクエリ未有効）。
  usePatientLabResults(storeId, patientRef, 1, false, userId, sessionRevision);
  useRegisterPatientLabResult();
  useCorrectPatientLabResult();
  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>検査値</h2>
      <p {...stylex.props(styles.mutedText)}>検査値機能は未実装です。</p>
    </>
  );
}

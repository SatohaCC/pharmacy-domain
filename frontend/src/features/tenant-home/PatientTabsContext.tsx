"use client";

import { createContext, useContext } from "react";
import type { OpenPatientTabResult, PatientDetailTabSession, PatientTabDraft } from "./patientTabs";

export interface PatientTabsContextValue {
  tabs: readonly PatientDetailTabSession[];
  hasAnyUnsavedDraft: boolean;
  isSavingTabs: boolean;
  tabLimitError: string | null;
  clearTabLimitError: () => void;
  tabActionError: string | null;
  clearTabActionError: () => void;
  openTab: (input: { patientRef: string; storeId: string; label: string }) => OpenPatientTabResult;
  registerOrSyncTab: (input: {
    patientRef: string;
    storeId: string;
    label: string;
    receptionId: string | null;
  }) => OpenPatientTabResult;
  /** 既に開いているタブの表示情報（店舗・氏名・受付参照）のみを更新し、閉じたタブを再登録しない。 */
  syncTabMeta: (input: {
    patientRef: string;
    storeId: string;
    label: string;
    receptionId: string | null;
  }) => void;
  setTabDraft: (patientRef: string, draft: PatientTabDraft | null) => void;
  markTabDraftSaved: (
    patientRef: string,
    eventId: string,
    nextVersion: number,
    savedEntries: Record<string, string>,
  ) => void;
  setTabActiveDetailTab: (patientRef: string, activeDetailTab: string) => void;
  setTabReceptionId: (patientRef: string, receptionId: string | null) => void;
  requestCloseTab: (patientRef: string) => void;
  hasTab: (patientRef: string) => boolean;
  getTab: (patientRef: string) => PatientDetailTabSession | undefined;
  /** クライアント遷移開始時に対象パスを記録し、進行中の遅延 replaceState による上書きを防ぐ。 */
  markNavigatingTo: (pathname: string) => void;
  /** 進行中のクライアント遷移先パス（なければ null）を返す。 */
  getIntendedPathname: () => string | null;
}

/** テナント永続レイアウトで患者詳細タブセッションを共有するコンテキスト（ストレージ非永続）。 */
export const PatientTabsContext = createContext<PatientTabsContextValue | null>(null);

/** 永続レイアウト配下であれば患者詳細タブ操作を返し、未マウント時は null を返す。 */
export function usePatientTabsContext(): PatientTabsContextValue | null {
  return useContext(PatientTabsContext);
}

"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { Badge } from "@/shared/ui/badge/Badge";
import { patientTabBarStyles as s } from "./PatientTabBar.styles";
import {
  buildPatientDetailTabHref,
  extractPathnameFromHref,
  hasDraftChanges,
  isPlainPrimaryClick,
  MAX_PATIENT_DETAIL_TABS,
  type PatientDetailTabSession,
} from "./patientTabs";

export interface PatientTabBarProps {
  tabs: readonly PatientDetailTabSession[];
  activePatientRef: string | null;
  listStoreId: string | null;
  isSavingTabs: boolean;
  onCloseTab: (patientRef: string) => void;
  onNavigate?: (pathname: string) => void;
}

/**
 * 開いている患者詳細タブのナビゲーションバー。
 * 患者詳細フッターの role="tablist" と競合しないよう nav 要素で描画する。
 */
export function PatientTabBar({
  tabs,
  activePatientRef,
  listStoreId,
  isSavingTabs,
  onCloseTab,
  onNavigate,
}: PatientTabBarProps) {
  if (tabs.length === 0) {
    return null;
  }
  const fallbackStoreId = listStoreId ?? tabs[0]?.storeId ?? null;
  const listHref = fallbackStoreId
    ? `/tenant/patients?storeId=${encodeURIComponent(fallbackStoreId)}`
    : "/tenant/patients";

  return (
    <nav aria-label="患者詳細タブ" {...stylex.props(s.nav)}>
      <Link
        href={listHref}
        onClick={(event) => {
          if (isPlainPrimaryClick(event)) {
            onNavigate?.(extractPathnameFromHref(listHref));
          }
        }}
        {...stylex.props(s.listLink)}
      >
        患者一覧
      </Link>
      <ul {...stylex.props(s.tabsList)}>
        {tabs.map((tab) => {
          const isActive = tab.patientRef === activePatientRef;
          const isDirty = hasDraftChanges(tab.draft);
          const tabHref = buildPatientDetailTabHref(tab);
          return (
            <li key={tab.patientRef} {...stylex.props(s.tabItem, isActive && s.tabItemActive)}>
              <Link
                href={tabHref}
                aria-current={isActive ? "page" : undefined}
                onClick={(event) => {
                  if (isPlainPrimaryClick(event)) {
                    onNavigate?.(extractPathnameFromHref(tabHref));
                  }
                }}
                {...stylex.props(s.tabLink)}
              >
                <span>{tab.label}</span>
                {tab.saveError ? (
                  <Badge tone="danger">保存失敗</Badge>
                ) : isDirty ? (
                  <Badge tone="neutral">未保存</Badge>
                ) : null}
              </Link>
              <button
                type="button"
                aria-label={`${tab.label}のタブを閉じる`}
                disabled={isSavingTabs}
                onClick={() => onCloseTab(tab.patientRef)}
                {...stylex.props(s.closeButton)}
              >
                ×
              </button>
            </li>
          );
        })}
      </ul>
      <span {...stylex.props(s.counter)}>
        開いている患者: {tabs.length}/{MAX_PATIENT_DETAIL_TABS}
      </span>
    </nav>
  );
}

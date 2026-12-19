"use client";

import * as stylex from "@stylexjs/stylex";
import type { ReactNode } from "react";
import { Badge, type BadgeProps } from "@/shared/ui/badge/Badge";
import { workShellStyles as s } from "./WorkShell.styles";

export interface WorkShellBadge {
  label: string;
  tone?: NonNullable<BadgeProps["tone"]>;
}

export interface WorkShellProps {
  title: string;
  roleBadges?: readonly WorkShellBadge[];
  headerActions?: ReactNode;
  asMain?: boolean;
  children: ReactNode;
}

const EMPTY_ROLE_BADGES: readonly WorkShellBadge[] = [];

/** 業務画面（店舗選択・薬歴TOP）用のスリムヘッダーシェル。サイドメニューは置かず作業領域を最大化する。 */
export function WorkShell({
  title,
  roleBadges = EMPTY_ROLE_BADGES,
  headerActions,
  asMain = true,
  children,
}: WorkShellProps) {
  const MainTag = asMain ? "main" : "div";

  return (
    <div {...stylex.props(s.shell)}>
      <header {...stylex.props(s.header)}>
        <div {...stylex.props(s.titleGroup)}>
          <h1 {...stylex.props(s.title)}>{title}</h1>
          {roleBadges.map((badge) => (
            <Badge key={badge.label} tone={badge.tone ?? "neutral"}>
              {badge.label}
            </Badge>
          ))}
        </div>
        {headerActions && <div {...stylex.props(s.actions)}>{headerActions}</div>}
      </header>
      <MainTag {...(asMain ? { id: "main-content", tabIndex: -1 } : {})} {...stylex.props(s.main)}>
        {children}
      </MainTag>
    </div>
  );
}

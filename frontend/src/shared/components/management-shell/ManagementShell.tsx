"use client";

import * as stylex from "@stylexjs/stylex";
import { type ReactNode, useId, useState } from "react";
import { Badge, type BadgeProps } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { managementShellStyles as s } from "./ManagementShell.styles";

export interface ManagementShellNavItem {
  id: string;
  label: string;
  href: string;
  active?: boolean;
}

export interface ManagementShellBreadcrumb {
  label: string;
  href?: string;
}

export interface ManagementShellBadge {
  label: string;
  tone?: NonNullable<BadgeProps["tone"]>;
}

export interface ManagementShellLinkProps {
  href: string;
  className?: string;
  "aria-current"?: "page";
  children: ReactNode;
}

export interface ManagementShellProps {
  title: string;
  scopeLabel?: string;
  userDisplayName: string;
  userSubLabel?: string;
  roleBadges?: readonly ManagementShellBadge[];
  headerActions?: ReactNode;
  navLabel: string;
  navItems: readonly ManagementShellNavItem[];
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
  defaultCollapsed?: boolean;
  asMain?: boolean;
  renderLink?: (props: ManagementShellLinkProps) => ReactNode;
  children: ReactNode;
}

function defaultRenderLink({
  href,
  className,
  "aria-current": ariaCurrent,
  children,
}: ManagementShellLinkProps) {
  return (
    <a href={href} className={className} aria-current={ariaCurrent}>
      {children}
    </a>
  );
}

const EMPTY_ROLE_BADGES: readonly ManagementShellBadge[] = [];
const EMPTY_BREADCRUMBS: readonly ManagementShellBreadcrumb[] = [];

/** 管理コンソール共通シェル（上部ヘッダー＋折りたたみ可能左サイドメニュー＋メイン上部パンくず）。 */
export function ManagementShell({
  title,
  scopeLabel,
  userDisplayName,
  userSubLabel,
  roleBadges = EMPTY_ROLE_BADGES,
  headerActions,
  navLabel,
  navItems,
  breadcrumbs = EMPTY_BREADCRUMBS,
  defaultCollapsed = false,
  asMain = false,
  renderLink = defaultRenderLink,
  children,
}: ManagementShellProps) {
  const [collapsed, setCollapsed] = useState(defaultCollapsed);
  const navId = useId();
  const MainTag = asMain ? "main" : "div";

  return (
    <div {...stylex.props(s.shell)}>
      <header {...stylex.props(s.header)}>
        <div {...stylex.props(s.headerLeft)}>
          <Button
            type="button"
            variant="outlined"
            size="sm"
            aria-expanded={!collapsed}
            aria-controls={navId}
            aria-label={collapsed ? "サイドメニューを開く" : "サイドメニューを折りたたむ"}
            onClick={() => setCollapsed((prev) => !prev)}
          >
            {collapsed ? "メニューを開く" : "メニューを閉じる"}
          </Button>
          <div {...stylex.props(s.titleGroup)}>
            <div {...stylex.props(s.scopeRow)}>
              {scopeLabel && <span {...stylex.props(s.scopeLabel)}>{scopeLabel}</span>}
              <h1 {...stylex.props(s.title)}>{title}</h1>
              {roleBadges.map((badge) => (
                <Badge key={badge.label} tone={badge.tone ?? "neutral"}>
                  {badge.label}
                </Badge>
              ))}
            </div>
            <p {...stylex.props(s.userMeta)}>
              ログイン中: {userDisplayName}
              {userSubLabel ? `（${userSubLabel}）` : ""}
            </p>
          </div>
        </div>
        {headerActions && <div {...stylex.props(s.headerActions)}>{headerActions}</div>}
      </header>

      <div {...stylex.props(s.body)}>
        {!collapsed && (
          <aside {...stylex.props(s.sidebar)}>
            <nav id={navId} aria-label={navLabel}>
              <ul {...stylex.props(s.navList)}>
                {navItems.map((item) => {
                  const linkStyle = stylex.props(s.navLink, item.active && s.navLinkActive);
                  return (
                    <li key={item.id}>
                      {renderLink({
                        href: item.href,
                        className: linkStyle.className,
                        "aria-current": item.active ? "page" : undefined,
                        children: item.label,
                      })}
                    </li>
                  );
                })}
              </ul>
            </nav>
          </aside>
        )}

        <MainTag
          {...(asMain ? { id: "main-content", tabIndex: -1 } : {})}
          {...stylex.props(s.mainArea)}
        >
          {breadcrumbs.length > 0 && (
            <nav aria-label="パンくずリスト" {...stylex.props(s.breadcrumbNav)}>
              <ol {...stylex.props(s.breadcrumbList)}>
                {breadcrumbs.map((crumb, index) => {
                  const isLast = index === breadcrumbs.length - 1;
                  return (
                    <li
                      key={`${crumb.href ?? "current"}:${crumb.label}`}
                      {...stylex.props(s.breadcrumbItem)}
                    >
                      {index > 0 && (
                        <span aria-hidden="true" {...stylex.props(s.breadcrumbSeparator)}>
                          /
                        </span>
                      )}
                      {crumb.href && !isLast ? (
                        renderLink({
                          href: crumb.href,
                          className: stylex.props(s.breadcrumbLink).className,
                          children: crumb.label,
                        })
                      ) : (
                        <span
                          aria-current={isLast ? "page" : undefined}
                          {...stylex.props(s.breadcrumbCurrent)}
                        >
                          {crumb.label}
                        </span>
                      )}
                    </li>
                  );
                })}
              </ol>
            </nav>
          )}
          <div {...stylex.props(s.content)}>{children}</div>
        </MainTag>
      </div>
    </div>
  );
}

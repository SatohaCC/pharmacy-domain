"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import type { ReactNode } from "react";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { tenantPageFrameStyles as s } from "./TenantPageFrame.styles";

export interface TenantPageFrameProps {
  title: string;
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
  children: ReactNode;
}

const EMPTY_BREADCRUMBS: readonly ManagementShellBreadcrumb[] = [];

/** 永続テナントレイアウトのメイン領域内で、パンくずリスト・ページ見出し（h1）・本体を描画するフレーム。 */
export function TenantPageFrame({
  title,
  breadcrumbs = EMPTY_BREADCRUMBS,
  children,
}: TenantPageFrameProps) {
  return (
    <div {...stylex.props(s.frame)}>
      <div {...stylex.props(s.header)}>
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
                      <Link href={crumb.href} {...stylex.props(s.breadcrumbLink)}>
                        {crumb.label}
                      </Link>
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
        <h1 {...stylex.props(s.title)}>{title}</h1>
      </div>
      <div {...stylex.props(s.content)}>{children}</div>
    </div>
  );
}

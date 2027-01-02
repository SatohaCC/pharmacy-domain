import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const tenantConsoleShellStyles = stylex.create({
  shell: {
    minHeight: "100dvh",
    backgroundColor: tokens.surface,
    color: tokens.onSurface,
    display: "flex",
    flexDirection: "column",
    overflowX: "clip",
  },
  body: {
    display: "flex",
    flex: 1,
    minHeight: 0,
    "@media (max-width: 820px)": {
      flexDirection: "column",
    },
  },
  sidebar: {
    width: "13rem",
    flexShrink: 0,
    borderRightWidth: "1px",
    borderRightStyle: "solid",
    borderRightColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLowest,
    paddingBlock: "0.75rem",
    paddingInline: "0.5rem",
    "@media (max-width: 820px)": {
      width: "100%",
      borderRightWidth: 0,
      borderBottomWidth: "1px",
      borderBottomStyle: "solid",
      borderBottomColor: tokens.outlineVariant,
    },
  },
  sidebarCollapsed: {
    width: "fit-content",
    "@media (max-width: 820px)": {
      width: "100%",
    },
  },
  navList: {
    listStyle: "none",
    margin: 0,
    padding: 0,
    display: "flex",
    flexDirection: "column",
    gap: "0.25rem",
  },
  navLink: {
    display: "block",
    paddingBlock: "0.45rem",
    paddingInline: "0.75rem",
    borderRadius: tokens.cornerSmall,
    textDecoration: "none",
    fontSize: "0.875rem",
    fontWeight: 500,
    color: tokens.onSurface,
    ":hover": {
      backgroundColor: tokens.surfaceContainerHigh,
    },
    ":focus-visible": {
      outline: `2px solid ${tokens.primary}`,
      outlineOffset: "2px",
    },
  },
  navLinkActive: {
    backgroundColor: tokens.primaryContainer,
    color: tokens.onPrimaryContainer,
    fontWeight: 600,
  },
  mainArea: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    scrollMarginTop: "4rem",
    paddingBlock: "0.75rem",
    paddingInline: { default: "1rem", "@media (max-width: 820px)": "0.75rem" },
    display: "flex",
    flexDirection: "column",
    gap: "0.75rem",
  },
  mainAreaWide: {
    paddingBlock: 0,
    paddingInline: { default: "0.75rem", "@media (max-width: 820px)": "0.5rem" },
    gap: "0.5rem",
  },
  guardMain: {
    minHeight: "100dvh",
    backgroundColor: tokens.pageBackground,
    color: tokens.onSurface,
    paddingBlock: "2rem",
    paddingInline: "1.5rem",
    display: "flex",
    justifyContent: "center",
    alignItems: "flex-start",
  },
  guardInner: {
    width: "100%",
    maxWidth: "48rem",
  },
});

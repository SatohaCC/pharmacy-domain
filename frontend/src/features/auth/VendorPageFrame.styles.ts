import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const vendorPageFrameStyles = stylex.create({
  frame: {
    display: "flex",
    flexDirection: "column",
    gap: "1rem",
    minWidth: 0,
  },
  header: {
    display: "flex",
    flexDirection: "column",
    gap: "0.375rem",
    minWidth: 0,
  },
  breadcrumbNav: {
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
  breadcrumbList: {
    listStyle: "none",
    margin: 0,
    padding: 0,
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "0.375rem",
  },
  breadcrumbItem: {
    display: "inline-flex",
    alignItems: "center",
    gap: "0.375rem",
  },
  breadcrumbSeparator: {
    color: tokens.outline,
  },
  breadcrumbLink: {
    color: tokens.primary,
    textDecoration: "none",
    ":hover": {
      textDecoration: "underline",
    },
    ":focus-visible": {
      outline: `2px solid ${tokens.primary}`,
      outlineOffset: "2px",
    },
  },
  breadcrumbCurrent: {
    color: tokens.onSurface,
    fontWeight: 600,
  },
  title: {
    margin: 0,
    fontSize: "1.375rem",
    fontWeight: 600,
    lineHeight: 1.3,
    color: tokens.onSurface,
  },
  content: {
    display: "flex",
    flexDirection: "column",
    gap: "1rem",
    minWidth: 0,
  },
});

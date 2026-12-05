import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../styles/tokens.stylex";

export const workShellStyles = stylex.create({
  shell: {
    minHeight: "100dvh",
    backgroundColor: tokens.surface,
    color: tokens.onSurface,
    display: "flex",
    flexDirection: "column",
  },
  header: {
    borderBottomWidth: "1px",
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLowest,
    paddingBlock: "0.625rem",
    paddingInline: "1.25rem",
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "0.75rem",
  },
  titleGroup: {
    display: "flex",
    alignItems: "center",
    gap: "0.625rem",
    flexWrap: "wrap",
    minWidth: 0,
  },
  title: {
    margin: 0,
    fontSize: "1.125rem",
    fontWeight: 600,
    lineHeight: 1.3,
    color: tokens.onSurface,
  },
  actions: {
    display: "flex",
    alignItems: "center",
    gap: "0.625rem",
    flexWrap: "wrap",
  },
  main: {
    flex: 1,
    width: "100%",
    maxWidth: "78rem",
    marginInline: "auto",
    paddingBlock: "1.25rem",
    paddingInline: "1.25rem",
    display: "flex",
    flexDirection: "column",
    gap: "1rem",
    boxSizing: "border-box",
  },
});

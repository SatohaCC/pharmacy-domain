import * as stylex from "@stylexjs/stylex";
import { tokens } from "../shared/styles/tokens.stylex";

const mobile = "@media (max-width: 37.5em)";

export const pageStyles = stylex.create({
  page: {
    maxWidth: "72rem",
    marginInline: "auto",
    paddingInline: { default: "2.5rem", [mobile]: "1.25rem" },
    paddingBlock: { default: "4rem", [mobile]: "2rem" },
    display: "grid",
    gap: "2.5rem",
  },
  hero: {
    display: "grid",
    gap: "2rem",
  },
  intro: {
    display: "grid",
    gap: "0.75rem",
  },
  title: {
    margin: 0,
    color: tokens.onSurface,
    fontSize: "clamp(1.875rem, 5vw, 3.25rem)",
    lineHeight: 1.2,
    overflowWrap: "anywhere",
  },
  description: {
    margin: 0,
    color: tokens.onSurfaceVariant,
    lineHeight: 1.7,
  },
  entrances: {
    display: "grid",
    gridTemplateColumns: { default: "repeat(2, minmax(0, 1fr))", [mobile]: "minmax(0, 1fr)" },
    gap: "1rem",
  },
  entrance: {
    display: "grid",
    gap: "0.75rem",
    justifyItems: "start",
    gridTemplateRows: "auto 1fr auto",
    backgroundColor: tokens.surfaceContainerLow,
    border: `1px solid ${tokens.outlineVariant}`,
    borderRadius: tokens.cornerLarge,
    padding: { default: "1.5rem", [mobile]: "1.25rem" },
  },
  tenant: {
    backgroundColor: tokens.surfaceContainerHigh,
  },
  sectionTitle: {
    margin: 0,
    color: tokens.onSurface,
    fontSize: "1.25rem",
  },
  login: {
    display: "inline-flex",
    alignItems: "center",
    minHeight: "2.75rem",
    marginTop: "0.5rem",
    paddingInline: "1rem",
    borderRadius: tokens.cornerFull,
    fontWeight: 600,
    textDecoration: "none",
    outlineOffset: "3px",
    outline: { default: "none", ":focus-visible": `3px solid ${tokens.primary}` },
  },
  loginPrimary: {
    color: tokens.onPrimary,
    backgroundColor: tokens.primary,
  },
  loginSecondary: {
    color: tokens.primary,
    backgroundColor: { default: "transparent", ":hover": tokens.surfaceContainerHighest },
    border: `1px solid ${tokens.outline}`,
  },
  status: {
    display: "grid",
    gap: "0.75rem",
  },
});

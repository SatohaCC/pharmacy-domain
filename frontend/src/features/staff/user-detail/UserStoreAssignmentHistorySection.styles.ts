import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../../shared/styles/tokens.stylex";

export const assignmentHistoryStyles = stylex.create({
  sectionCard: {
    border: `1px solid ${tokens.outlineVariant}`,
    borderRadius: tokens.cornerSmall,
    backgroundColor: tokens.surfaceContainerLow,
    padding: "12px 14px",
    display: "flex",
    flexDirection: "column",
    gap: "10px",
  },
  sectionHeading: {
    margin: 0,
    fontSize: "0.9375rem",
    fontWeight: 600,
    color: tokens.onSurface,
  },
  subHeading: {
    margin: 0,
    fontSize: "0.875rem",
    fontWeight: 600,
    color: tokens.onSurface,
  },
  headerRow: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
  },
  countsText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
  formRow: {
    display: "flex",
    flexWrap: "wrap",
    gap: "12px",
    alignItems: "flex-end",
  },
  tableWrap: {
    overflowX: "auto",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: "0.875rem",
  },
  th: {
    textAlign: "left",
    padding: "8px",
    borderBottom: `1px solid ${tokens.outlineVariant}`,
    color: tokens.onSurfaceVariant,
    fontWeight: 600,
  },
  td: {
    padding: "8px",
    borderBottom: `1px solid ${tokens.outlineVariant}`,
    color: tokens.onSurface,
    verticalAlign: "top",
  },
  mutedText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
  revisionList: {
    margin: "4px 0 0",
    paddingLeft: "18px",
    display: "flex",
    flexDirection: "column",
    gap: "4px",
    fontSize: "0.8125rem",
    color: tokens.onSurfaceVariant,
  },
});

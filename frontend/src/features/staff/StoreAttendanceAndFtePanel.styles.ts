import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const storeAttendanceStyles = stylex.create({
  root: {
    display: "grid",
    gap: "1.25rem",
  },
  sectionCard: {
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: tokens.cornerMedium,
    padding: "1rem",
    display: "grid",
    gap: "0.75rem",
  },
  sectionHeader: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "0.75rem",
  },
  sectionHeading: {
    margin: 0,
    fontSize: "1.05rem",
    fontWeight: 600,
  },
  subHeading: {
    margin: 0,
    fontSize: "0.95rem",
    fontWeight: 600,
  },
  formRow: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: "0.75rem",
  },
  checkboxRow: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "0.75rem",
  },
  badgeRow: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "0.4rem",
  },
  tableWrapper: {
    overflowX: "auto",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: "0.875rem",
  },
  th: {
    textAlign: "left",
    padding: "0.5rem 0.6rem",
    borderBottomWidth: "1px",
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    color: tokens.onSurfaceVariant,
    fontWeight: 600,
  },
  td: {
    padding: "0.5rem 0.6rem",
    borderBottomWidth: "1px",
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    verticalAlign: "top",
  },
  summaryBox: {
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: tokens.cornerSmall,
    padding: "0.75rem 1rem",
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "1rem",
  },
  mutedText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
});

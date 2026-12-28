import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const patientListStyles = stylex.create({
  section: {
    display: "grid",
    gap: 16,
    minWidth: 0,
    color: tokens.onSurface,
  },
  filters: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "end",
    gap: 12,
    borderWidth: 0,
    padding: 0,
    margin: 0,
    minWidth: 0,
  },
  searchField: {
    flex: "1 1 180px",
    minWidth: 0,
  },
  checkboxes: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
  },
  tableWrap: {
    overflowX: "auto",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: 14,
  },
  cell: {
    padding: "8px 12px",
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    textAlign: "start",
    whiteSpace: "nowrap",
  },
  columnHeader: {
    backgroundColor: tokens.surfaceContainer,
    color: tokens.onSurfaceVariant,
  },
  row: {
    cursor: "pointer",
    backgroundColor: {
      default: tokens.surface,
      ":hover": tokens.surfaceContainerLow,
      ":focus-within": tokens.surfaceContainerHigh,
    },
  },
  name: {
    paddingInline: 0,
  },
  badges: {
    display: "flex",
    flexWrap: "wrap",
    gap: 4,
  },
  pagination: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 12,
  },
});

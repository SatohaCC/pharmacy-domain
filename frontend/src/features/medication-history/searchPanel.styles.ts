import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const searchPanelStyles = stylex.create({
  section: {
    marginTop: 16,
    marginBottom: 24,
    display: "grid",
    gap: 12,
  },
  heading: {
    margin: 0,
    fontSize: 18,
    color: tokens.onSurface,
  },
  form: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: 12,
  },
  nameField: {
    minWidth: 220,
    flexGrow: 1,
    maxWidth: 320,
  },
  dateField: {
    width: 170,
  },
  selectField: {
    width: 180,
  },
  tableWrap: {
    overflowX: "auto",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: 14,
  },
  th: {
    textAlign: "left",
    padding: "8px 10px",
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    color: tokens.onSurfaceVariant,
    whiteSpace: "nowrap",
  },
  td: {
    padding: "8px 10px",
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    color: tokens.onSurface,
    verticalAlign: "middle",
  },
  nameBlock: {
    display: "grid",
    gap: 2,
  },
  subText: {
    fontSize: 12,
    color: tokens.onSurfaceVariant,
  },
  badges: {
    display: "flex",
    flexWrap: "wrap",
    gap: 4,
  },
  pagination: {
    display: "flex",
    alignItems: "center",
    gap: 12,
  },
});

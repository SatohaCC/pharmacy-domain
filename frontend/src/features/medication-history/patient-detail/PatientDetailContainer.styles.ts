import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../../shared/styles/tokens.stylex";

export const patientDetailStyles = stylex.create({
  root: {
    display: "grid",
    gap: 16,
    color: tokens.onSurface,
  },
  columns: {
    display: "grid",
    gap: 16,
    gridTemplateColumns: "minmax(220px, 280px) minmax(0, 1fr) minmax(260px, 340px)",
    alignItems: "start",
  },
  panel: {
    display: "grid",
    gap: 12,
    alignContent: "start",
    backgroundColor: tokens.surfaceContainerLowest,
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: 12,
    padding: 16,
    minWidth: 0,
  },
  panelTitle: {
    margin: 0,
    fontSize: 16,
    fontWeight: 700,
  },
  profileName: {
    margin: 0,
    fontSize: 18,
    fontWeight: 700,
  },
  profileKana: {
    margin: 0,
    color: tokens.onSurfaceVariant,
  },
  definitionList: {
    display: "grid",
    gap: 8,
    margin: 0,
  },
  definitionRow: {
    display: "grid",
    gap: 2,
  },
  term: {
    color: tokens.onSurfaceVariant,
    fontSize: 12,
    fontWeight: 700,
  },
  detail: {
    margin: 0,
    overflowWrap: "anywhere",
  },
  list: {
    display: "grid",
    gap: 8,
    margin: 0,
    paddingLeft: 18,
  },
  plainText: {
    margin: 0,
    overflowWrap: "anywhere",
    whiteSpace: "pre-wrap",
  },
  mutedText: {
    margin: 0,
    color: tokens.onSurfaceVariant,
  },
  eventList: {
    display: "grid",
    gap: 8,
  },
  eventButton: {
    textAlign: "left",
    overflowWrap: "anywhere",
  },
  actions: {
    display: "flex",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  footerBar: {
    display: "flex",
    gap: 8,
    flexWrap: "wrap",
    justifyContent: "center",
    backgroundColor: tokens.surfaceContainerLow,
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: 999,
    padding: 8,
  },
  tab: {
    borderRadius: 999,
  },
  form: {
    display: "grid",
    gap: 12,
  },
  dialogBody: {
    display: "grid",
    gap: 12,
    minWidth: 280,
  },
  matrixScroller: {
    overflowX: "auto",
  },
  matrixTable: {
    borderCollapse: "collapse",
    width: "100%",
  },
  matrixHeaderCell: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLow,
    padding: 8,
    textAlign: "left",
    verticalAlign: "top",
    minWidth: 120,
    overflowWrap: "anywhere",
  },
  matrixRowHeader: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLowest,
    padding: 8,
    textAlign: "left",
    verticalAlign: "top",
    minWidth: 140,
    overflowWrap: "anywhere",
  },
  matrixCell: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    padding: 8,
    verticalAlign: "top",
    minWidth: 120,
    overflowWrap: "anywhere",
  },
  matrixHeaderLine: {
    display: "block",
  },
  matrixHeaderCellLatest: {
    backgroundColor: tokens.primaryContainer,
    color: tokens.onPrimaryContainer,
    fontWeight: 700,
  },
  matrixCellLatest: {
    backgroundColor: tokens.secondaryContainer,
    color: tokens.onSecondaryContainer,
  },
  matrixRowStriped: {
    backgroundColor: tokens.surfaceContainerLow,
  },
  matrixGroupHeaderCell: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerHigh,
    padding: 8,
    textAlign: "left",
    fontWeight: 700,
  },
  matrixChangeBadge: {
    display: "inline-block",
    backgroundColor: tokens.tertiaryContainer,
    color: tokens.onTertiaryContainer,
    borderRadius: 999,
    paddingInline: 8,
    paddingBlock: 2,
    fontWeight: 700,
  },
});

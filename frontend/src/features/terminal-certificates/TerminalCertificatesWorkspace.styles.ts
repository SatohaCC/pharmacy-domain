import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const terminalCertificatesWorkspaceStyles = stylex.create({
  page: {
    display: "grid",
    gap: "24px",
  },
  description: {
    margin: 0,
    fontSize: "0.875rem",
    lineHeight: 1.6,
    color: tokens.onSurfaceVariant,
  },
  panel: {
    display: "grid",
    gap: "16px",
    padding: "20px 24px",
    borderRadius: tokens.cornerLarge,
    backgroundColor: tokens.surfaceContainerLow,
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
  },
  panelHeading: {
    margin: 0,
    fontSize: "1.125rem",
    fontWeight: 700,
    color: tokens.onSurface,
  },
  formGrid: {
    display: "grid",
    gap: "12px",
  },
  formActions: {
    display: "flex",
    flexWrap: "wrap",
    gap: "12px",
    alignItems: "center",
  },
  cardList: {
    display: "grid",
    gap: "12px",
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
  card: {
    display: "grid",
    gap: "12px",
    padding: "16px 20px",
    borderRadius: tokens.cornerMedium,
    backgroundColor: tokens.surfaceContainer,
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
  },
  cardHeader: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "10px",
  },
  cardTitle: {
    margin: 0,
    fontSize: "1rem",
    fontWeight: 700,
    color: tokens.onSurface,
  },
  detailList: {
    display: "grid",
    gap: "6px",
    margin: 0,
  },
  detailRow: {
    display: "grid",
    gridTemplateColumns: "minmax(7rem, 10rem) 1fr",
    gap: "8px",
    fontSize: "0.875rem",
  },
  detailTerm: {
    margin: 0,
    color: tokens.onSurfaceVariant,
  },
  detailValue: {
    margin: 0,
    color: tokens.onSurface,
    overflowWrap: "anywhere",
  },
  fingerprint: {
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
    fontSize: "0.8125rem",
    overflowWrap: "anywhere",
  },
  cardActions: {
    display: "flex",
    flexWrap: "wrap",
    gap: "10px",
  },
  emptyText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
});

import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const publicProgramDesignationsWorkspaceStyles = stylex.create({
  root: {
    display: "flex",
    flexDirection: "column",
    gap: 24,
  },
  section: {
    display: "flex",
    flexDirection: "column",
    gap: 16,
    padding: 20,
    borderRadius: tokens.cornerMedium,
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLowest,
  },
  sectionTitle: {
    margin: 0,
    fontSize: "1.125rem",
    fontWeight: 600,
    color: tokens.onSurface,
  },
  subTitle: {
    margin: 0,
    fontSize: "1rem",
    fontWeight: 600,
    color: tokens.onSurface,
  },
  form: {
    display: "flex",
    flexDirection: "column",
    gap: 12,
  },
  fieldGrid: {
    display: "flex",
    flexWrap: "wrap",
    gap: 12,
    alignItems: "flex-start",
  },
  fieldCompact: {
    width: "100%",
    maxWidth: 220,
  },
  fieldMedium: {
    width: "100%",
    maxWidth: 360,
  },
  fieldWide: {
    width: "100%",
    maxWidth: 480,
  },
  group: {
    display: "flex",
    flexDirection: "column",
    gap: 10,
  },
  actions: {
    display: "flex",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  list: {
    listStyle: "none",
    padding: 0,
    margin: 0,
    display: "flex",
    flexDirection: "column",
    gap: 12,
  },
  card: {
    display: "flex",
    flexDirection: "column",
    gap: 8,
    padding: 16,
    borderRadius: tokens.cornerSmall,
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLow,
    color: tokens.onSurface,
  },
  cardHeader: {
    display: "flex",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  metaText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
  emptyText: {
    margin: 0,
    fontSize: "0.875rem",
    color: tokens.onSurfaceVariant,
  },
});

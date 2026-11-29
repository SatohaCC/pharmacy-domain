import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const storesStyles = stylex.create({
  row: { display: "flex", flexWrap: "wrap", gap: "0.75rem", alignItems: "end" },
  field: { flexGrow: 1, minWidth: "min(100%, 16rem)" },
  tableRegion: { overflowX: "auto" },
  table: { width: "100%", borderCollapse: "collapse", textAlign: "start" },
  cell: {
    paddingBlock: "0.875rem",
    paddingInline: { default: "0.75rem", "@media (max-width: 35rem)": "0.25rem" },
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    verticalAlign: "top",
    textAlign: "start",
    overflowWrap: "anywhere",
  },
  link: { color: tokens.primary, textUnderlineOffset: "0.2em", fontWeight: 600 },
  form: { display: "grid", gap: "1rem", alignContent: "start", minWidth: 0 },
  weekdayRow: {
    display: "grid",
    gridTemplateColumns: "3rem minmax(0, 1fr)",
    gap: "0.5rem",
    alignItems: "start",
  },
  intervalRow: {
    display: "grid",
    gridTemplateColumns: {
      default: "minmax(0, 9rem) minmax(0, 9rem) max-content",
      "@media (max-width: 36rem)": "repeat(2, minmax(0, 9rem))",
    },
    gap: "0.5rem",
    alignItems: "start",
  },
  timeField: { minWidth: 0, gap: "0.25rem", display: "grid" },
  contactNumberField: { width: "min(100%, 16rem)", justifySelf: "start" },
  contactEmailField: { width: "min(100%, 26rem)", justifySelf: "start" },
  settings: {
    display: "grid",
    gap: "1rem",
    alignItems: "start",
    gridTemplateColumns: {
      default: "minmax(0, 1fr)",
      "@media (min-width: 64rem)": "repeat(2, minmax(0, 1fr))",
    },
  },
  fields: { borderWidth: 0, margin: 0, padding: 0, minWidth: 0 },
  heading: { margin: 0, fontSize: "1.125rem", color: tokens.onSurface },
  summary: { margin: 0, color: tokens.onSurfaceVariant },
  button: { justifySelf: "start" },
});

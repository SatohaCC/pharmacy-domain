import * as stylex from "@stylexjs/stylex";

export const staffStyles = stylex.create({
  page: {
    width: "min(100%, 56rem)",
    marginInline: "auto",
    padding: "1.5rem",
  },
  header: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "1rem",
  },
  form: {
    display: "grid",
    gap: "1rem",
    maxWidth: "32rem",
    marginBlock: "1rem",
  },
  actions: {
    display: "flex",
    flexWrap: "wrap",
    gap: "0.5rem",
  },
  list: {
    display: "grid",
    gap: "0.75rem",
    paddingInlineStart: "1.25rem",
  },
  summary: {
    cursor: "pointer",
  },
});

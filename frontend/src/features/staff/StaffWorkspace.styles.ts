import * as stylex from "@stylexjs/stylex";

export const staffStyles = stylex.create({
  page: {
    width: "min(100%, 56rem)",
    marginInline: "auto",
    padding: "1.5rem",
    display: "grid",
    gap: "2rem",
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
    maxWidth: "36rem",
    marginBlock: "1rem",
  },
  fieldset: {
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: "currentColor",
    borderRadius: "0.5rem",
    padding: "0.75rem 1rem",
    display: "grid",
    gap: "0.5rem",
  },
  checkboxRow: {
    display: "flex",
    flexWrap: "wrap",
    gap: "0.75rem 1.25rem",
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
  cardList: {
    display: "grid",
    gap: "0.75rem",
    listStyleType: "none",
    paddingInlineStart: 0,
  },
  summary: {
    cursor: "pointer",
    fontWeight: 600,
  },
  note: {
    fontSize: "0.875rem",
    margin: 0,
  },
});

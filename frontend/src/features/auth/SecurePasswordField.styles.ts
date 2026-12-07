import * as stylex from "@stylexjs/stylex";

export const securePasswordFieldStyles = stylex.create({
  root: {
    display: "grid",
    gap: "8px",
  },
  actions: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "8px",
  },
});

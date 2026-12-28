import * as stylex from "@stylexjs/stylex";
import { tokens } from "../../shared/styles/tokens.stylex";

export const patientRegisterFormStyles = stylex.create({
  section: {
    display: "grid",
    gap: 16,
    width: "100%",
    maxWidth: 560,
    color: tokens.onSurface,
  },
  form: {
    display: "grid",
    gap: 16,
  },
  fields: {
    display: "flex",
    flexWrap: "wrap",
    gap: 12,
  },
  shortField: {
    width: 180,
    maxWidth: "100%",
  },
  actions: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 12,
  },
  back: {
    justifySelf: "start",
  },
});

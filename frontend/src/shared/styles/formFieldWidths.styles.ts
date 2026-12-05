import * as stylex from "@stylexjs/stylex";

export const formFieldWidths = stylex.create({
  inlineCode: { width: "auto", maxWidth: "100%" },
  oneDigit: { width: "calc(1ch + 2.25rem)", maxWidth: "100%" },
  twoDigits: { width: "calc(2ch + 2.25rem)", maxWidth: "100%" },
  twoDigitsNumber: { width: "calc(2ch + 3.75rem)", maxWidth: "100%" },
  sevenDigits: { width: "calc(9ch + 2.25rem)", maxWidth: "100%" },
  date: { width: "100%", maxWidth: "12rem" },
  dateTime: { width: "100%", maxWidth: "17rem" },
  compactSelect: { width: "100%", maxWidth: "15rem" },
  referenceCode: { width: "100%", maxWidth: "16rem" },
  name: { width: "100%", maxWidth: "24rem" },
  email: { width: "100%", maxWidth: "26rem" },
  longText: { width: "100%", maxWidth: "36rem" },
});

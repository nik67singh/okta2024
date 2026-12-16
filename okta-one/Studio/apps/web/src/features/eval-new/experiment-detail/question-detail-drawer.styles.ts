import {
  BorderColorDisplay,
  BorderRadiusMain,
  HueNeutralWhite,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  TypographyColorDanger,
  TypographyColorSubordinate,
  TypographyColorSuccess,
} from "@okta/odyssey-design-tokens";

// The question detail drawer (BTGAI-3309).
export const questionDrawerStyles = {
  titleRow: {
    display: "inline-flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: Spacing2,
  },
  checklistGroup: { display: "grid", gap: Spacing3 },
  checklist: {
    display: "grid",
    gap: Spacing3,
    listStyle: "none",
    margin: 0,
    padding: 0,
  },
  checkItem: {
    alignItems: "flex-start",
    display: "grid",
    gap: Spacing2,
    gridTemplateColumns: "auto minmax(0, 1fr)",
    // The icon carries colour as a second cue; the word beside it says the verdict.
    '&[data-status="pass"] svg': { color: TypographyColorSuccess },
    '&[data-status="fail"] svg': { color: TypographyColorDanger },
    '&[data-status="info"] svg': { color: TypographyColorSubordinate },
  },
  checkIcon: { display: "inline-flex", paddingTop: "2px" },
  checkText: {
    display: "grid",
    gap: Spacing1,
    minWidth: 0,
    overflowWrap: "anywhere",
  },
  checkNote: { color: TypographyColorSubordinate },
  // The message a failed or timed-out question ended with, kept as written.
  errorText: {
    color: TypographyColorDanger,
    overflowWrap: "anywhere",
    whiteSpace: "pre-wrap",
  },
  contextGroups: { display: "grid", gap: Spacing4 },
  linkList: {
    display: "grid",
    gap: Spacing1,
    listStyle: "none",
    margin: 0,
    marginTop: Spacing1,
    padding: 0,
  },
  content: {
    // The answer cards switch to one column by the drawer's own width (a container query), not the
    // window's: the drawer is portaled out of the table, so no ancestor provides a size container.
    containerType: "inline-size",
    display: "grid",
    gap: Spacing4,
    minWidth: 0,
    "& p": { margin: 0 },
    "& section > p": { marginTop: Spacing1 },
  },
  // Small uppercase labels, as in the design ("EVALUATION SUMMARY", "USER QUESTION").
  sectionLabel: {
    color: TypographyColorSubordinate,
    display: "block",
    fontSize: "0.75rem",
    fontWeight: 600,
    letterSpacing: "0.04em",
    textTransform: "uppercase",
  },
  // Two columns of label and value, as in the design.
  facts: {
    display: "grid",
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
    gap: `${Spacing3} ${Spacing4}`,
    margin: 0,
    "& dt": {
      color: TypographyColorSubordinate,
      fontSize: "0.75rem",
      fontWeight: 600,
      letterSpacing: "0.04em",
      textTransform: "uppercase",
    },
    "& dd": { margin: 0, marginTop: Spacing1, overflowWrap: "anywhere" },
  },
  fact: { minWidth: 0 },
  threadId: { display: "inline-flex", alignItems: "center", gap: Spacing1 },
  cards: {
    display: "grid",
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
    gap: Spacing3,
    marginTop: Spacing1,
    "@container (max-width: 34rem)": { gridTemplateColumns: "minmax(0, 1fr)" },
  },
  card: {
    backgroundColor: HueNeutralWhite,
    border: `1px solid ${BorderColorDisplay}`,
    borderRadius: BorderRadiusMain,
    alignContent: "start",
    display: "grid",
    gap: Spacing3,
    minWidth: 0,
    padding: Spacing4,
  },
  cardHeader: {
    alignItems: "center",
    display: "flex",
    justifyContent: "space-between",
    gap: Spacing2,
  },
  // "View More" under a long reason: the same link look, on its own line.
  viewMore: {
    background: "none",
    border: 0,
    color: "primary.main",
    cursor: "pointer",
    display: "block",
    font: "inherit",
    marginTop: Spacing2,
    padding: 0,
    "&:hover, &:focus-visible": { textDecoration: "underline" },
  },
  // Reads as a link, as in the design, but is a button because it changes the page in place.
  viewToggle: {
    background: "none",
    border: 0,
    color: "primary.main",
    cursor: "pointer",
    font: "inherit",
    padding: 0,
    "&:hover, &:focus-visible": { textDecoration: "underline" },
  },
  cardBody: { overflowWrap: "anywhere", whiteSpace: "pre-wrap" },
  accordions: { display: "grid", gap: Spacing2 },
  // The evaluator's reasoning keeps its own line breaks.
  reason: { overflowWrap: "anywhere", whiteSpace: "pre-wrap" },
  documents: {
    display: "grid",
    gap: Spacing3,
    listStyle: "none",
    margin: 0,
    padding: 0,
    "& li": { display: "grid", gap: Spacing1, minWidth: 0 },
  },
  excerpt: {
    color: TypographyColorSubordinate,
    overflowWrap: "anywhere",
    paddingInlineStart: Spacing3,
    borderInlineStart: `2px solid ${BorderColorDisplay}`,
    whiteSpace: "pre-wrap",
  },
} as const;

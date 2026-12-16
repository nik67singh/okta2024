import {
  BorderColorDisplay,
  BorderRadiusMain,
  HueNeutral50,
  HueNeutralWhite,
  Spacing2,
  Spacing3,
  Spacing4,
  Spacing5,
  TypographyColorAction,
  TypographyColorSubordinate,
  TypographyColorDanger,
  TypographyColorSuccess,
} from "@okta/odyssey-design-tokens";

const surface = {
  backgroundColor: HueNeutralWhite,
  border: `1px solid ${BorderColorDisplay}`,
  borderRadius: BorderRadiusMain,
  minWidth: 0,
};

export const sessionStyles = {
  content: { display: "grid", gap: Spacing4, minWidth: 0 },
  toolbarBlock: { marginBlock: Spacing4 },
  questionCriteria: {
    color: TypographyColorSubordinate,
    marginTop: Spacing4,
    marginBottom: Spacing4,
    "& p": { margin: 0, color: "inherit" },
  },
  diagnostics: {
    backgroundColor: HueNeutralWhite,
    minWidth: 0,
    "& > .MuiTabs-root": {
      margin: 0,
      borderBottom: `1px solid ${BorderColorDisplay}`,
      paddingInline: Spacing3,
    },
  },
  linkButton: {
    display: "inline-block",
    "& button": { color: TypographyColorAction },
    "& button:hover": { textDecoration: "underline" },
  },
  diagnosticBody: {
    padding: Spacing4,
    display: "grid",
    gap: Spacing4,
    minWidth: 0,
  },
  diagnosticHint: { color: TypographyColorSubordinate, "& p": { margin: 0 } },
  scoringNote: {
    display: "flex",
    alignItems: "flex-start",
    gap: Spacing2,
    color: "var(--muted-foreground)",
    "& p": { margin: 0, color: "inherit" },
    "& > svg": { flexShrink: 0, marginTop: "2px" },
  },
  scorePass: { color: TypographyColorSuccess },
  scoreFail: { color: TypographyColorDanger },
  // The question label stays in view while the other columns scroll past it (BTGAI-3538). Opaque
  // backgrounds, so the columns passing under it do not show through; the doubled hover rule
  // keeps the row highlight on the pinned cell too. Same mechanism as the pinned actions column.
  pinnedQuestionHead: {
    position: "sticky",
    insetInlineStart: 0,
    zIndex: 2,
    backgroundColor: `${HueNeutral50} !important`,
  },
  pinnedQuestionCell: {
    position: "sticky",
    insetInlineStart: 0,
    zIndex: 1,
    backgroundColor: HueNeutralWhite,
    "tr:hover &": { backgroundColor: `${HueNeutral50} !important` },
    "tr:focus-within &": { backgroundColor: `${HueNeutral50} !important` },
  },
  loading: {
    minHeight: "100dvh",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing2,
  },
  root: {
    "& .MuiTabs-scroller": { borderBottom: "none" },
  },
  notice: { "&& .MuiAlert-root": { marginBottom: 0 } },
  sampleLabel: { color: TypographyColorSubordinate, margin: 0 },
  metrics: {
    display: "grid",
    gridTemplateColumns: {
      xs: "repeat(2, minmax(0, 1fr))",
      md: "repeat(3, minmax(0, 1fr))",
      lg: "repeat(5, minmax(0, 1fr))",
    },
    gap: Spacing3,
  },
  metric: {
    ...surface,
    padding: Spacing4,
    "& p": { margin: 0 },
    "& > p:first-of-type": {
      color: TypographyColorSubordinate,
      textTransform: "uppercase",
      fontSize: "0.75rem",
      fontWeight: 600,
    },
    "& p + p": { marginTop: Spacing2 },
    "& strong": { fontSize: "1.25rem" },
  },
  metricHint: { color: TypographyColorSubordinate },
  metricHintWithInfo: {
    display: "inline-flex",
    alignItems: "center",
    gap: Spacing2,
    "& > span": {
      display: "inline-flex",
      color: "inherit",
      "&:focus-visible": {
        outline: "2px solid currentColor",
        outlineOffset: "2px",
      },
    },
  },
  metricValue: {
    minHeight: "28px",
    marginBlock: Spacing2,
    display: "flex",
    alignItems: "center",
    "& > *": { width: "100%" },
  },
  panel: {
    ...surface,
    padding: Spacing5,
    "& .MuiTabs-root": { marginBottom: Spacing4 },
  },
  toolbar: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: Spacing3,
    marginBlock: Spacing4,
  },
  search: { flex: "0 1 22rem", minWidth: "14rem", "& form": { width: "100%" } },
  // One line, cut off with an ellipsis. It fills its cell, so widening the column shows more of the
  // question; the whole text is in the row's expanded area (BTGAI-3912).
  questionLink: {
    background: "none",
    border: 0,
    color: "primary.main",
    cursor: "pointer",
    display: "block",
    font: "inherit",
    maxWidth: "100%",
    overflow: "hidden",
    padding: 0,
    textAlign: "left",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
    width: "100%",
    "&:hover, &:focus-visible": { textDecoration: "underline" },
  },
  // Contents of a question's expanded row: every value the table shortens, in full.
  expandedRow: {
    // The row spans every column, and the table scrolls sideways when the columns are wider than
    // the page. Pin the panel to the left edge at the visible width (100cqw is the width of the
    // table's container, see tableScroller) so the text wraps in view instead of running off.
    position: "sticky",
    left: 0,
    boxSizing: "border-box",
    width: "100cqw",
    display: "grid",
    gap: Spacing2,
    margin: 0,
    paddingBlock: Spacing2,
    paddingInline: Spacing4,
    "& > div": {
      display: "grid",
      gridTemplateColumns: "minmax(9rem, 12rem) minmax(0, 1fr)",
      gap: Spacing2,
    },
    "& dt": { fontWeight: 600 },
    "& dd": { margin: 0, overflowWrap: "anywhere", whiteSpace: "pre-wrap" },
  },
  // Makes the table's visible width available to its expanded rows as 100cqw. It must not scroll
  // itself: the table already scrolls sideways inside it, and an overflow here gave the results a
  // second scrollbar (BTGAI-3658).
  tableScroller: { containerType: "inline-size", minWidth: 0 },
  table: {
    overflowX: "auto",
    "& table": { width: "100%", borderCollapse: "collapse", minWidth: "48rem" },
    "& th, & td": {
      textAlign: "left",
      padding: Spacing3,
      borderBottom: `1px solid ${BorderColorDisplay}`,
      verticalAlign: "top",
    },
  },
  footer: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    gap: Spacing3,
    flexWrap: "wrap",
    marginTop: Spacing4,
  },
  detail: {
    display: "grid",
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: Spacing2,
    overflowWrap: "anywhere",
  },
};

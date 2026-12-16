import {
  Spacing2,
  Spacing3,
  Spacing4,
  BorderColorControl,
  BorderRadiusMain,
  BorderRadiusOuter,
  BorderStyleMain,
  BorderWidthMain,
  BorderColorDangerControl,
  TypographyColorDanger,
  TypographyColorAction,
  TypographyColorBody,
  TypographySizeBody,
  HueNeutralWhite,
  HueNeutral50,
} from "@okta/odyssey-design-tokens";

export const uploadStyles = {
  fileHeading: {
    display: "flex",
    alignItems: "center",
    gap: Spacing2,
    fontWeight: 600,
  },
  invalidCard: { borderColor: BorderColorDangerControl },
  fileError: { color: TypographyColorDanger, marginTop: Spacing2 },
  uploader: {
    paddingTop: Spacing2,
    '& [id$="-hint"]': { marginTop: Spacing2 },
  },
  selectedFileHeading: {
    "& label": { fontWeight: 600 },
    "& p": { marginTop: Spacing2, marginBottom: Spacing2 },
  },
  fileCard: {
    border: `1px solid ${BorderColorControl}`,
    borderRadius: BorderRadiusMain,
    padding: Spacing4,
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing4,
    "& > div:first-of-type": { minWidth: 0, overflowWrap: "anywhere" },
    "& p": { margin: 0 },
    "& p + p": { marginTop: Spacing2 },
  },
  fileActions: {
    display: "flex",
    flexShrink: 0,
    gap: Spacing2,
  },
  template: {
    marginTop: Spacing2,
    "& a": {
      display: "inline-flex",
      alignItems: "center",
      gap: Spacing2,
      color: "primary.main",
    },
  },
};

// Keeps a table's actions column in view while the other columns scroll sideways. Only the
// position is set: Odyssey already paints these cells (and their hover state), so the pinned cell
// covers whatever scrolls behind it without a background of our own.
export const stickyActionsCell = {
  position: "sticky",
  right: 0,
  zIndex: 1,
} as const;

// A pinned header cell needs a surface of its own. ListingDataViewTable makes header cells
// transparent and Odyssey's `.MuiTableHead-root` rule currently paints them over that purely by
// specificity, so without this a library change could let the headings that scroll behind the
// pinned one show through. Header cells have no hover state, so this does not touch Odyssey's.
export const stickyActionsHeadCell = {
  ...stickyActionsCell,
  backgroundColor: HueNeutral50,
} as const;

// Odyssey sizes its row-actions column to its content ("width: unset"), and the header cell only
// holds an invisible placeholder, so it comes out narrower than the cells under it and every
// column to its left is shifted away from its header. Giving the header and body cells the same
// width (and the same grow factor) keeps the columns lined up; the width fits "New experiment".
const actionsColumnWidth = "11rem";

export const datasetStyles = {
  runNoticeToggle: {
    marginTop: Spacing2,
    display: "flex",
    justifyContent: "flex-start",
    "& button": { paddingInline: 0, minWidth: "auto" },
  },
  page: {
    "& > div > div:first-of-type > div:first-of-type": {
      maxWidth: "none",
      minWidth: 0,
      flex: "1 1 auto",
      "& p": { color: "var(--muted-foreground)" },
      // The template caps the description's own container at 55ch, which is what wraps this
      // subtitle onto two lines. The rule above reaches the wrapper around it, not that
      // container, so lift the cap one level down. It still wraps when the screen is narrow.
      "& > div": { maxWidth: "none" },
    },
    // The datasets table's New experiment action is Odyssey's row-actions column, which is
    // rendered by the library, so it is pinned by the class the library puts on those cells.
    "& td.ods-actions-cell, & th.ods-actions-cell": {
      ...stickyActionsCell,
      flex: `1 0 ${actionsColumnWidth}`,
      minWidth: actionsColumnWidth,
      width: actionsColumnWidth,
    },
    "& th.ods-actions-cell": { backgroundColor: HueNeutral50 },
    // An expanded row's preview table lives inside this table's scroll area, so it would be as
    // wide as the whole table and scroll with it, taking its own actions column off screen.
    // Making the outer scroll area a size container lets the preview (see `preview`) stay
    // as wide as what is visible.
    "& .MuiTableContainer-root:not(.MuiTableContainer-root .MuiTableContainer-root)":
      { containerType: "inline-size" },
  },
  runTable: {
    overflowX: "auto",
    "& table": { width: "100%", borderCollapse: "collapse" },
    "& th, & td": {
      padding: Spacing2,
      textAlign: "left",
      overflowWrap: "anywhere",
      borderBottom: `1px solid ${BorderColorControl}`,
    },
  },
  notice: { "&& .MuiAlert-root": { marginBottom: 0 } },
  root: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing4,
    minWidth: 0,
    '.MuiTabs-root:has(~ [role="tabpanel"] > &)': { marginBottom: Spacing4 },
  },
  emptyDescription: { width: "100%", textAlign: "center" },
  toolbar: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: Spacing2,
    justifyContent: "flex-end",
  },
  cell: {
    minWidth: 0,
    "& a": {
      color: "primary.main",
      textDecoration: "underline",
      overflowWrap: "anywhere",
    },
    "& p": {
      margin: 0,
      overflow: "hidden",
      textOverflow: "ellipsis",
      whiteSpace: "nowrap",
    },
  },
  description: {
    color: "var(--muted-foreground)",
    minWidth: 0,
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
  },
  inline: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing2,
    minWidth: 0,
  },
  preview: {
    display: "grid",
    // minmax(0, 1fr), not a bare 1fr: the nested table is wider than a narrow screen, and a
    // bare track grows to fit it instead of letting the table scroll inside its container.
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: Spacing2,
    minWidth: 0,
    paddingInline: Spacing2,
    width: "100%",
    boxSizing: "border-box",
    // Pinned to the left edge and as wide as the visible part of the table it is expanded in,
    // so its own actions column is reachable without scrolling the outer table sideways.
    "@supports (width: 1cqw)": { position: "sticky", left: 0, width: "100cqw" },
  },
  previewFooter: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: Spacing2,
    "& p": { margin: 0 },
  },
  previewEmpty: {
    width: "100%",
    textAlign: "center",
    "& > div": { marginBlock: Spacing2, padding: Spacing2 },
  },
  previewName: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: Spacing2,
    minWidth: 0,
    "& a": { overflowWrap: "anywhere" },
  },
};

// Default widths for the experiment table. Every column used to be the same 180px, which left
// the experiment name too narrow and let the evaluation metrics wrap. Cells stay on one line and
// truncate with an ellipsis, and every column can still be resized.
export const experimentColumnSizes = {
  name: { size: 320, minSize: 200, grow: true },
  metrics: { size: 260, minSize: 160 },
} as const;

export const experimentStyles = {
  metricsDescription: {
    paddingBlock: Spacing2,
    "& p": { margin: 0 },
  },
  // Contents of an experiment's expanded row: every value the table shortens, in full.
  expandedRow: {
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
    "& dd": { margin: 0, overflowWrap: "anywhere" },
  },
  agentList: {
    listStyle: "none",
    margin: 0,
    marginBottom: Spacing2,
    padding: 0,
    maxHeight: "12rem",
    overflowY: "auto",
    overflowWrap: "anywhere",
    "& li": { paddingBlock: "2px" },
  },
  missingValue: { display: "block", textAlign: "center" },
  emptyState: {
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    minHeight: "16rem",
    textAlign: "center",
  },
  loading: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    minHeight: "12rem",
  },
  details: {
    backgroundColor: "background.paper",
    padding: Spacing4,
    "& > * + *": { marginTop: Spacing4 },
    "& > a": { color: "primary.main", textDecoration: "underline" },
    "& dl": {
      display: "grid",
      gridTemplateColumns: "max-content minmax(0, 1fr)",
      gap: Spacing2,
    },
    "& dt": { fontWeight: 600 },
    "& dd": { margin: 0, overflowWrap: "anywhere" },
  },
  root: {
    backgroundColor: HueNeutralWhite,
    borderColor: HueNeutralWhite,
    borderRadius: BorderRadiusOuter,
    borderStyle: BorderStyleMain,
    borderWidth: BorderWidthMain,
    overflow: "hidden",
    width: "100%",
    boxSizing: "border-box",
    padding: Spacing4,
    "& > * + *": { marginTop: Spacing2 },
  },
  actions: {
    display: "flex",
    justifyContent: "flex-end",
    gap: Spacing2,
  },
  table: {
    overflowX: "auto",
    "& table": { width: "100%", borderCollapse: "collapse" },
    "& th, & td": {
      padding: Spacing2,
      textAlign: "left",
      borderBottom: `1px solid ${BorderColorControl}`,
      overflowWrap: "anywhere",
      maxWidth: 300,
    },
  },
  pagination: {
    display: "flex",
    alignItems: "center",
    justifyContent: "flex-end",
    gap: Spacing2,
  },
};

export const datasetDetailStyles = {
  tabs: {
    "& header": { paddingBottom: Spacing3 },
    "& .MuiTabs-scroller": { borderBottom: "none" },
  },
  description: {
    display: "inline-block",
    width: "95%",
    color: TypographyColorBody,
    fontSize: TypographySizeBody,
    overflowWrap: "anywhere",
  },
  descriptionToggle: {
    display: "inline",
    marginLeft: Spacing2,
    verticalAlign: "baseline",
    "& button": {
      padding: 0,
      border: 0,
      background: "none",
      color: TypographyColorAction,
      cursor: "pointer",
      font: "inherit",
      textDecoration: "none",
      verticalAlign: "baseline",
    },
  },
  pageLoading: {
    minHeight: "100dvh",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing2,
  },
  metadata: {
    display: "flex",
    flexWrap: "wrap",
    columnGap: Spacing2,
    margin: 0,
    "& > span + span::before": { content: '"|"', marginRight: Spacing2 },
  },
};

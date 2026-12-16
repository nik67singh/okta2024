import {
  BorderRadiusOuter,
  BorderStyleMain,
  BorderWidthMain,
  HueNeutralWhite,
  Spacing1,
  Spacing2,
  Spacing4,
  Spacing5,
} from "@okta/odyssey-design-tokens";

export const newExperimentStyles = {
  card: {
    backgroundColor: HueNeutralWhite,
    borderColor: HueNeutralWhite,
    borderRadius: BorderRadiusOuter,
    borderStyle: BorderStyleMain,
    borderWidth: BorderWidthMain,
    boxSizing: "border-box",
    padding: Spacing4,
    width: "100%",
  },
  starting: {
    position: "fixed",
    inset: 0,
    zIndex: 1300,
    backgroundColor: HueNeutralWhite,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing2,
  },
  runDetails: { display: "grid", justifyItems: "start", gap: Spacing4 },
  runNotice: {
    width: "100%",
    display: "grid",
    justifyItems: "start",
    gap: Spacing2,
    "& .MuiAlert-root": { width: "100%", boxSizing: "border-box" },
  },
  selectionRow: {
    display: "flex",
    alignItems: "flex-end",
    flexWrap: "wrap",
    gap: Spacing4,
    marginTop: Spacing2,
  },
  selectionValue: { flex: "1 1 16rem", minWidth: "min(100%, 16rem)" },
  form: {
    display: "grid",
    gap: Spacing4,
    "& .MuiFormControl-root": { marginBottom: 0 },
    '& [id="experiment-evaluation-method-hint"]': {
      color: "var(--muted-foreground)",
      marginTop: Spacing1,
    },
  },
  // "Select dataset and coworker skills": the dataset and the agents it names read as one step,
  // with the two fields indented beneath their shared heading.
  group: {
    display: "grid",
    gap: Spacing4,
    "& p": { margin: 0 },
    "& p + p": { marginTop: Spacing1 },
  },
  groupBody: { display: "grid", gap: Spacing5, paddingLeft: Spacing5 },
  selection: {
    "& p": { margin: 0 },
    "& p + p": { marginTop: Spacing1 },
  },
};

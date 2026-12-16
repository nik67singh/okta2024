import {
  BorderColorDisplay,
  BorderRadiusMain,
  Spacing2,
  Spacing4,
  Spacing5,
} from "@okta/odyssey-design-tokens";

export const agentPickerStyles = {
  content: { display: "flex", flexDirection: "column", gap: Spacing5 },
  loading: {
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing2,
    minHeight: "12rem",
  },
  loadingFill: { height: "100%", "& p": { margin: 0 } },
  routing: {
    border: `1px solid ${BorderColorDisplay}`,
    borderRadius: BorderRadiusMain,
    padding: Spacing4,
  },
  selected: {
    display: "grid",
    gap: Spacing2,
    "& p": { margin: 0 },
  },
  tags: {
    display: "flex",
    flexWrap: "wrap",
    gap: Spacing2,
    "& .MuiChip-root": { maxWidth: "100%" },
  },
  selectionCell: {
    alignItems: "center",
    display: "flex",
    justifyContent: "center",
    "& .MuiFormControlLabel-root": { margin: 0 },
    "& .MuiFormControlLabel-label": {
      clipPath: "inset(50%)",
      height: 1,
      overflow: "hidden",
      position: "absolute",
      whiteSpace: "nowrap",
      width: 1,
    },
  },
} as const;

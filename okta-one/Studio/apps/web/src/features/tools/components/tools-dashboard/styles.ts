import type { SxProps, Theme } from "@mui/material";

export const toolsDashboardStyles = {
  toolList: {
    alignItems: "flex-start",
    display: "flex",
    flexDirection: "column",
    flexWrap: "nowrap",
    gap: 1,
    listStyle: "none",
    m: 0,
    p: 0,
  },
  toolListItem: {
    backgroundColor: "grey.100",
    borderRadius: 1,
    display: "block",
    maxInlineSize: "100%",
    overflowWrap: "anywhere",
    px: 1,
    py: 1,
  },
} satisfies Record<string, SxProps<Theme>>;

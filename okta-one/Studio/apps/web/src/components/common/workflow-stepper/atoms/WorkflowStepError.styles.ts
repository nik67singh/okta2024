import { Spacing5 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const workflowStepErrorStyles: Record<string, SxProps<Theme>> = {
  // Centres the step error between the step description and the first field.
  // Odyssey's Alert sets margin-bottom on any alert that is not the last child
  // (MuiAlert-root:not(:last-child)). The override targets the same property and
  // selector so the gap below equals the gap above.
  root: {
    marginBlockStart: Spacing5,
    "& [role='alert']:not(:last-child)": {
      marginBottom: 0,
    },
  },
};

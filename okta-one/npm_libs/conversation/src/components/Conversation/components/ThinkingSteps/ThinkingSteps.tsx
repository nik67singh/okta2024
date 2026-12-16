"use client";

import { FC, useState } from "react";
import { Box } from "@okta/odyssey-react-mui";
import { Collapse } from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { styles } from "./ThinkingSteps.styles";
import type { ThinkingStep } from "../../../../types";

export namespace ThinkingSteps {
  export interface Props {
    steps: ThinkingStep[];
    fallbackText?: string;
    defaultOpen?: boolean;
  }
}

export const ThinkingSteps: FC<ThinkingSteps.Props> = ({
  steps,
  fallbackText,
  defaultOpen = false,
}) => {
  const [open, setOpen] = useState(defaultOpen);
  let displaySteps: Array<Pick<ThinkingStep, "text">> = [];

  if (steps?.length > 0) {
    displaySteps = steps;
  } else if (fallbackText) {
    displaySteps = [{ text: fallbackText }];
  }

  if (displaySteps.length === 0) return null;

  return (
    <Box sx={[styles.root, open && styles.rootExpanded]}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="thinking-toggle"
        data-open={open || undefined}
      >
        <span className="thinking-toggle__label">Thinking</span>
        <ExpandMoreIcon className="thinking-toggle__chevron" />
      </button>
      <Collapse in={open} unmountOnExit>
        <Box sx={styles.timeline}>
          {displaySteps.map((step, i) => (
            <div key={i} className="thinking-step">
              <span className="thinking-step__marker" aria-hidden="true" />
              <p className="thinking-step__title">{step.text}</p>
            </div>
          ))}
        </Box>
      </Collapse>
    </Box>
  );
};

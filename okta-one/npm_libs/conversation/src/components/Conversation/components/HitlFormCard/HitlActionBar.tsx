"use client";

import { FC } from "react";
import { Box, Button } from "@okta/odyssey-react-mui";
import { Stack } from "@mui/material";
import { MarkdownRenderer } from "../Response/MarkdownRenderer";
import { styles } from "./HitlFormCard.styles";

export interface HitlActionButtonConfig {
  key: string;
  label: string;
  variant?: "primary" | "secondary" | "tertiary" | "floating";
  onClick: () => void;
}

export interface HitlActionBarProps {
  /** Generic action triggers supplied by the form contract. */
  buttons: HitlActionButtonConfig[];
  /** Static helper text shown opposite the buttons. */
  captionText?: string;
  disabled?: boolean;
}

export const HitlActionBar: FC<HitlActionBarProps> = ({
  buttons,
  captionText,
  disabled,
}) => {
  return (
    <Stack spacing={1} sx={styles.actionBar}>
      {captionText && (
        <Box sx={styles.actionBarCaption} data-testid="action-bar-caption">
          <MarkdownRenderer>{captionText}</MarkdownRenderer>
        </Box>
      )}
      <Box sx={styles.actionBarActions}>
        {buttons.map((button) => {
          const actionStyle =
            button.variant === "primary"
              ? styles.primaryAction
              : button.variant === "floating"
                ? styles.borderlessAction
                : undefined;

          return (
            <Box key={button.key} sx={actionStyle}>
              <Button
                label={button.label}
                variant={button.variant ?? "secondary"}
                onClick={button.onClick}
                isDisabled={disabled}
              />
            </Box>
          );
        })}
      </Box>
    </Stack>
  );
};

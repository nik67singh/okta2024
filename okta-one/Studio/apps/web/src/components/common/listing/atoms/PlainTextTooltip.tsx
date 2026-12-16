"use client";

import type { ReactNode } from "react";
import MuiTooltip, { type TooltipProps } from "@mui/material/Tooltip";

import styles from "./PlainTextTooltip.module.css";

type PlainTextTooltipProps = {
  children: ReactNode;
  placement?: TooltipProps["placement"];
  text: string;
};

export function PlainTextTooltip({
  children,
  placement = "bottom",
  text,
}: PlainTextTooltipProps) {
  return (
    <MuiTooltip
      placement={placement}
      title={text}
    >
      <div
        className={styles.trigger}
        tabIndex={0}
      >
        {children}
      </div>
    </MuiTooltip>
  );
}

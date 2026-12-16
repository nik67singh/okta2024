"use client";
import type { ReactNode } from "react";
import { Box } from "@okta/odyssey-react-mui";
import { SkeletonShimmer } from "../atoms/SkeletonShimmer";
import { loadingSkeletonStyles as styles } from "../LoadingSkeleton.styles";

export function LoadingSkeleton({
  label,
  children,
  rows = 1,
  height = 24,
  width = "100%",
  announce = true,
}: {
  label: string;
  children?: ReactNode;
  rows?: number;
  height?: number;
  width?: number | string;
  announce?: boolean;
}) {
  // The installed Odyssey Box does not forward aria-label or aria-hidden.
  return (
    <div
      role={announce ? "status" : undefined}
      aria-label={announce ? label : undefined}
      aria-hidden={announce ? undefined : true}
    >
      <Box sx={styles.root}>
        {children ??
          Array.from(
            { length: Math.max(1, Math.min(rows, 20)) },
            (_, index) => (
              <SkeletonShimmer
                key={index}
                width={width}
                height={height}
              />
            ),
          )}
      </Box>
    </div>
  );
}

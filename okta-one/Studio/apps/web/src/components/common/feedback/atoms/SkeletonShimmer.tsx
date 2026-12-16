"use client";
import Skeleton from "@mui/material/Skeleton";
import { loadingSkeletonStyles as styles } from "../LoadingSkeleton.styles";

export function SkeletonShimmer({
  height = 24,
  width = "100%",
}: {
  height?: number;
  width?: number | string;
}) {
  return (
    <Skeleton
      aria-hidden="true"
      variant="rectangular"
      animation="wave"
      width={width}
      height={height}
      sx={styles.bone}
    />
  );
}

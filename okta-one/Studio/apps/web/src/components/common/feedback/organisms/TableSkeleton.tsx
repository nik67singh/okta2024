"use client";
import { Box } from "@okta/odyssey-react-mui";
import { LoadingSkeleton } from "../molecules/LoadingSkeleton";
import { SkeletonShimmer } from "../atoms/SkeletonShimmer";
import { loadingSkeletonStyles as styles } from "../LoadingSkeleton.styles";

export function TableSkeleton({
  label,
  rows = 5,
  columns = 6,
}: {
  label: string;
  rows?: number;
  columns?: number;
}) {
  const columnCount = Math.max(1, Math.min(columns, 12));
  return (
    <LoadingSkeleton label={label}>
      <Box sx={styles.table}>
        <SkeletonShimmer
          width="35%"
          height={28}
        />
        {Array.from(
          { length: Math.max(1, Math.min(rows, 20)) + 1 },
          (_, row) => (
            <Box
              key={row}
              sx={{
                ...styles.tableRow,
                gridTemplateColumns: `repeat(${columnCount}, minmax(0, 1fr))`,
              }}
            >
              {Array.from({ length: columnCount }, (_, column) => (
                <SkeletonShimmer
                  key={column}
                  height={20}
                  width={row === 0 ? "65%" : "85%"}
                />
              ))}
            </Box>
          ),
        )}
      </Box>
    </LoadingSkeleton>
  );
}

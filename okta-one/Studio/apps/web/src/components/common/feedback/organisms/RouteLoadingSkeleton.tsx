"use client";

import { Box } from "@okta/odyssey-react-mui";
import { Spacing3, Spacing4, Spacing6 } from "@okta/odyssey-design-tokens";

import { LoadingSkeleton } from "../molecules/LoadingSkeleton";
import { SkeletonShimmer } from "../atoms/SkeletonShimmer";

export function RouteLoadingSkeleton({ label }: { label: string }) {
  return (
    <LoadingSkeleton label={label}>
      <Box
        sx={{
          display: "flex",
          flexDirection: "column",
          gap: Spacing4,
          padding: { xs: Spacing4, md: Spacing6 },
          width: "100%",
        }}
      >
        <SkeletonShimmer
          height={28}
          width="12rem"
        />
        <Box
          sx={{
            display: "grid",
            gap: Spacing4,
            gridTemplateColumns: {
              xs: "1fr",
              sm: "repeat(2, minmax(0, 1fr))",
              lg: "repeat(4, minmax(0, 1fr))",
            },
          }}
        >
          {Array.from({ length: 4 }, (_, index) => (
            <SkeletonShimmer
              key={index}
              height={132}
            />
          ))}
        </Box>
        <Box sx={{ display: "flex", flexDirection: "column", gap: Spacing3 }}>
          <SkeletonShimmer height={22} />
          <SkeletonShimmer height={72} />
          <SkeletonShimmer height={72} />
        </Box>
      </Box>
    </LoadingSkeleton>
  );
}

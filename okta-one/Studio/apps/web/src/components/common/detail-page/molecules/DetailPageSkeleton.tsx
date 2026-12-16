"use client";

import type { ReactNode } from "react";
import { Box } from "@okta/odyssey-react-mui";
import { SkeletonShimmer } from "@/components/common/feedback";
import { detailPageStyles as styles } from "../DetailPageTemplate.styles";

export function DetailPageSkeleton({
  tabCount,
  contentVariant,
  children,
}: {
  tabCount: number;
  contentVariant: "framed" | "unframed";
  children?: ReactNode;
}) {
  return (
    <div
      aria-hidden="true"
      style={{ display: "contents" }}
    >
      {tabCount > 0 && (
        <Box sx={styles.skeletonTabs}>
          {Array.from({ length: tabCount }, (_, index) => (
            <SkeletonShimmer
              key={index}
              width={140}
              height={24}
            />
          ))}
        </Box>
      )}
      <Box
        sx={{
          ...styles.scrollContent,
          ...(tabCount > 0 && styles.skeletonPanel),
        }}
      >
        <Box sx={contentVariant === "framed" ? styles.content : undefined}>
          {children ?? (
            <Box sx={styles.skeletonBody}>
              <SkeletonShimmer
                width="min(280px, 70%)"
                height={32}
              />
              <SkeletonShimmer
                width="85%"
                height={20}
              />
              <Box sx={styles.skeletonToolbar}>
                <SkeletonShimmer
                  width="min(320px, 50%)"
                  height={40}
                />
                <SkeletonShimmer
                  width={160}
                  height={40}
                />
              </Box>
              {Array.from({ length: 6 }, (_, row) => (
                <Box
                  key={row}
                  sx={styles.skeletonRow}
                >
                  {["85%", "65%", "75%", "55%"].map((width) => (
                    <SkeletonShimmer
                      key={width}
                      width={width}
                      height={20}
                    />
                  ))}
                </Box>
              ))}
            </Box>
          )}
        </Box>
      </Box>
    </div>
  );
}

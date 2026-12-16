"use client";

import { Box, Link, Stack } from "@okta/odyssey-react-mui";
import { ArrowLeftIcon } from "@okta/odyssey-react-mui/icons";
import { LoadingSkeleton, SkeletonShimmer } from "@/components/common/feedback";
import { workflowStepperStyles as styles } from "../WorkflowStepper.styles";

export function WorkflowStepperSkeleton({
  label,
  backLink,
  stepCount = 6,
}: {
  label: string;
  backLink: { href: string; label: string };
  stepCount?: number;
}) {
  return (
    <LoadingSkeleton label={label}>
      <Box sx={styles.page}>
        <Box
          component="header"
          sx={styles.header}
        >
          <Box sx={styles.headerBackLink}>
            <Link href={backLink.href}>
              <ArrowLeftIcon aria-hidden="true" /> {backLink.label}
            </Link>
          </Box>
          <Stack spacing={3}>
            <SkeletonShimmer
              width="min(420px, 85%)"
              height={48}
            />
            <SkeletonShimmer
              width="min(360px, 75%)"
              height={20}
            />
          </Stack>
        </Box>
        <Box sx={styles.root}>
          <Box sx={{ ...styles.sidebar, overflow: "hidden" }}>
            <Box
              sx={{
                display: "grid",
                gap: 4,
                "@media (max-width: 56rem)": {
                  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
                },
              }}
            >
              {Array.from(
                { length: Math.max(1, Math.min(stepCount, 12)) },
                (_, index) => (
                  <Box
                    key={index}
                    sx={{
                      display: "flex",
                      gap: 2,
                      alignItems: "center",
                      minWidth: 0,
                    }}
                  >
                    <SkeletonShimmer
                      width={32}
                      height={32}
                    />
                    <SkeletonShimmer
                      width="65%"
                      height={20}
                    />
                  </Box>
                ),
              )}
            </Box>
          </Box>
          <Box sx={styles.content}>
            <Box sx={styles.body}>
              <Stack spacing={4}>
                <SkeletonShimmer
                  width="65%"
                  height={32}
                />
                <SkeletonShimmer
                  width="45%"
                  height={20}
                />
                {[40, 100, 40, 120].map((height, index) => (
                  <Stack
                    key={index}
                    spacing={2}
                  >
                    <SkeletonShimmer
                      width="30%"
                      height={16}
                    />
                    <SkeletonShimmer height={height} />
                  </Stack>
                ))}
              </Stack>
            </Box>
          </Box>
          <Box sx={styles.footer}>
            <Box sx={{ display: "flex", gap: 2, width: "min(360px, 100%)" }}>
              {[0, 1, 2].map((index) => (
                <SkeletonShimmer
                  key={index}
                  width="33%"
                  height={40}
                />
              ))}
            </Box>
          </Box>
        </Box>
      </Box>
    </LoadingSkeleton>
  );
}

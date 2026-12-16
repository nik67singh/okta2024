"use client";

import { Fragment, type ReactNode } from "react";
import { Banner, Box } from "@okta/odyssey-react-mui";
import { Spacing0, Spacing3 } from "@okta/odyssey-design-tokens";

import type { ListingNoticeConfig, ListingNoticeContent } from "../types";

export function ListingNoticeStack({
  notice,
}: {
  notice?: ListingNoticeContent;
}) {
  if (!notice) return null;

  const notices = Array.isArray(notice) ? notice : [notice];

  return (
    <Box
      sx={{
        display: "grid",
        gap: Spacing3,
        "& .MuiAlert-root:not(:last-child)": { marginBlockEnd: Spacing0 },
      }}
    >
      {notices.map((item, index) => (
        <Fragment key={getNoticeKey(item, index)}>
          {renderListingNotice(item)}
        </Fragment>
      ))}
    </Box>
  );
}

function renderListingNotice(notice: ReactNode | ListingNoticeConfig) {
  if (isListingNoticeConfig(notice)) {
    return (
      <Banner
        onClose={notice.isDismissible ? notice.onClose : undefined}
        role={notice.role ?? (notice.severity === "error" ? "alert" : "status")}
        severity={notice.severity}
        testId={notice.testId}
        text={notice.text}
      />
    );
  }

  return notice;
}

function isListingNoticeConfig(value: unknown): value is ListingNoticeConfig {
  return (
    value != null &&
    typeof value === "object" &&
    !Array.isArray(value) &&
    "severity" in value &&
    "text" in value
  );
}

function getNoticeKey(notice: ReactNode | ListingNoticeConfig, index: number) {
  if (isListingNoticeConfig(notice)) {
    return `${notice.severity}-${notice.text}-${index}`;
  }

  return index;
}

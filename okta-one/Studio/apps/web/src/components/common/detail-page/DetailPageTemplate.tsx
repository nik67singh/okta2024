"use client";

import { useId } from "react";
import Link from "next/link";
import { Box, Heading4, Paragraph } from "@okta/odyssey-react-mui";
import { ArrowLeftIcon } from "@okta/odyssey-react-mui/icons";
import { SkeletonShimmer } from "@/components/common/feedback";
import { DetailPageSkeleton } from "./molecules/DetailPageSkeleton";
import { detailPageStyles as styles } from "./DetailPageTemplate.styles";
import type { DetailPageTemplateProps } from "./types";
import { DetailPageTabs, PathDetailPageTabs } from "./molecules/DetailPageTabs";
export type { DetailPageTemplateProps } from "./types";

export function DetailPageTemplate({
  title,
  titleHeadingLevel = 1,
  description,
  descriptionBeforeMetadata = false,
  backLink,
  headerActions,
  notice,
  children,
  footer,
  metadata,
  primaryAction,
  secondaryAction,
  contentVariant = "framed",
  transparentHeader = false,
  isLoading = false,
  loadingLabel = title,
  loadingContent,
  ...selection
}: DetailPageTemplateProps) {
  const titleId = useId();
  const actions =
    headerActions ??
    (primaryAction || secondaryAction ? (
      <>
        {secondaryAction}
        {primaryAction}
      </>
    ) : null);
  const tabProps = selection.tabs
    ? {
        tabs: selection.tabs,
        label: selection.tabsLabel,
        notice,
        contentVariant,
        transparentHeader,
      }
    : undefined;
  return (
    <section
      aria-labelledby={isLoading ? undefined : titleId}
      aria-label={isLoading ? loadingLabel : undefined}
      aria-busy={isLoading}
    >
      {isLoading && (
        <div
          role="status"
          aria-label={loadingLabel}
        />
      )}
      <Box
        sx={
          selection.tabs
            ? { ...styles.root, ...styles.tabbedRoot }
            : styles.root
        }
      >
        <Box
          component="header"
          sx={
            selection.tabs
              ? {
                  ...styles.header,
                  ...styles.tabbedHeader,
                  ...(transparentHeader && { backgroundColor: "transparent" }),
                }
              : styles.header
          }
        >
          {backLink && (
            <Box sx={styles.backLink}>
              <Link href={backLink.href}>
                <ArrowLeftIcon aria-hidden="true" />
                {backLink.label}
              </Link>
            </Box>
          )}
          {isLoading ? (
            <div aria-hidden="true">
              <Box sx={styles.skeletonHeader}>
                <SkeletonShimmer
                  width="min(420px, 80%)"
                  height={40}
                />
                <SkeletonShimmer
                  width="min(640px, 95%)"
                  height={20}
                />
                <SkeletonShimmer
                  width="min(480px, 75%)"
                  height={20}
                />
              </Box>
            </div>
          ) : (
            <>
              <Box sx={styles.titleRow}>
                <div id={titleId}>
                  {/* Same typography as Odyssey PageTemplate's title; the element keeps the page's heading level. */}
                  <Heading4 component={titleHeadingLevel === 3 ? "h3" : "h1"}>
                    {title}
                  </Heading4>
                </div>
                {actions && <Box sx={styles.actions}>{actions}</Box>}
              </Box>
              {descriptionBeforeMetadata && description && (
                <Paragraph>{description}</Paragraph>
              )}
              {metadata && <Box sx={styles.metadata}>{metadata}</Box>}
              {!descriptionBeforeMetadata && description && (
                <Paragraph>{description}</Paragraph>
              )}
            </>
          )}
        </Box>
        {isLoading ? (
          <DetailPageSkeleton
            tabCount={selection.tabs?.length ?? 0}
            contentVariant={contentVariant}
          >
            {loadingContent}
          </DetailPageSkeleton>
        ) : tabProps ? (
          selection.tabBasePath !== undefined ? (
            <PathDetailPageTabs
              {...tabProps}
              basePath={selection.tabBasePath}
            />
          ) : (
            <DetailPageTabs
              {...tabProps}
              activeTabId={selection.activeTabId}
              onTabChange={selection.onTabChange!}
            />
          )
        ) : (
          <>
            {notice}
            <Box
              sx={
                contentVariant === "framed"
                  ? styles.content
                  : styles.scrollContent
              }
            >
              {children}
            </Box>
          </>
        )}
        {!isLoading && footer && (
          <Box
            component="footer"
            sx={
              selection.tabs
                ? { ...styles.actions, ...styles.tabbedFooter }
                : styles.actions
            }
          >
            {footer}
          </Box>
        )}
      </Box>
    </section>
  );
}

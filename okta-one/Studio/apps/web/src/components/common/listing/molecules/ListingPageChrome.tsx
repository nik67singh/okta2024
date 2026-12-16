"use client";

import type { ReactNode } from "react";
import { Box } from "@okta/odyssey-react-mui";
import { Layout, PageTemplate } from "@okta/odyssey-react-mui/labs";

import { ListingActionButton } from "../atoms/ListingActionButton";
import { ListingNoticeStack } from "../atoms/ListingNotice";
import type { ListingNoticeContent, ListingPageTemplateProps } from "../types";
import { listingPageChromeStyles } from "./ListingPageChrome.styles";

type ListingPageChromeProps<TRow, TApiData> = {
  children: ReactNode;
  notice?: ListingNoticeContent;
  props: ListingPageTemplateProps<TRow, TApiData>;
  title: string;
};

export function ListingPageChrome<TRow, TApiData>({
  children,
  notice,
  props,
  title,
}: ListingPageChromeProps<TRow, TApiData>) {
  const secondaryAction = props.secondaryActions?.find(
    (action) => !action.isHidden,
  );

  return (
    <>
      {props.breadcrumbs ? (
        <Box sx={listingPageChromeStyles.breadcrumb}>{props.breadcrumbs}</Box>
      ) : null}
      <Box
        sx={{
          ...listingPageChromeStyles.pageTemplate,
          ...(props.breadcrumbs
            ? listingPageChromeStyles.pageTemplateWithBreadcrumb
            : {}),
          ...(props.isDescriptionNoWrap
            ? listingPageChromeStyles.pageTemplateDescriptionNoWrap
            : {}),
        }}
      >
        <PageTemplate
          description={props.description}
          documentationLink={props.documentationLink}
          documentationText={props.documentationText}
          isFullWidth={props.isFullWidth ?? true}
          primaryCallToActionComponent={
            props.headerAction ??
            (props.primaryAction && !props.primaryAction.isHidden ? (
              <ListingActionButton
                action={props.primaryAction}
                fallbackVariant="primary"
              />
            ) : undefined)
          }
          secondaryCallToActionComponent={
            secondaryAction && !secondaryAction.isHidden ? (
              <ListingActionButton
                action={secondaryAction}
                fallbackVariant="secondary"
              />
            ) : undefined
          }
          tertiaryCallToActionComponent={
            props.tertiaryAction && !props.tertiaryAction.isHidden ? (
              <ListingActionButton
                action={props.tertiaryAction}
                fallbackVariant="floating"
              />
            ) : undefined
          }
          title={title}
        >
          <Layout regions={[1]}>
            <Box sx={listingPageChromeStyles.content}>
              <ListingNoticeStack notice={notice} />
              <Box sx={{ width: "100%" }}>{children}</Box>
            </Box>
          </Layout>
        </PageTemplate>
      </Box>
    </>
  );
}

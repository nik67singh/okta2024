"use client";

import { ListingPageChrome } from "./molecules/ListingPageChrome";
import {
  ListingTabs,
  UrlListingTabs,
  PathListingTabs,
} from "./molecules/ListingTabs";
import { ResolvedListingTableSection } from "./organisms/ListingTableSection";
import { useListingRowsState } from "./utils/listing-source";
import type {
  ListingPageTemplateProps,
  ListingResolvedState,
  ListingTableConfig,
} from "./types";

const EMPTY_LISTING_STATE: ListingResolvedState<never> = {
  isError: false,
  isLoading: false,
  rows: [],
};

export function ListingPageTemplate<TRow, TApiData = TRow[]>(
  props: ListingPageTemplateProps<TRow, TApiData>,
) {
  if ("content" in props) {
    return (
      <ListingPageChrome
        notice={resolveNotice(props.notice, EMPTY_LISTING_STATE)}
        props={props}
        title={resolveTitle(props.title, [])}
      >
        {props.content}
      </ListingPageChrome>
    );
  }

  if (!Array.isArray(props.tabs)) {
    return (
      <SingleListingPageTemplate
        props={
          props as ListingPageTemplateProps<TRow, TApiData> &
            ListingTableConfig<TRow, TApiData>
        }
      />
    );
  }

  return (
    <ListingPageChrome
      notice={resolveNotice(props.notice, EMPTY_LISTING_STATE)}
      props={props}
      title={resolveTitle(props.title, [])}
    >
      {props.tabBasePath ? (
        <PathListingTabs
          tabs={props.tabs}
          basePath={props.tabBasePath}
        />
      ) : props.tabQueryParam ? (
        <UrlListingTabs
          tabs={props.tabs}
          queryParam={props.tabQueryParam}
        />
      ) : (
        <ListingTabs<TRow, TApiData>
          tabs={props.tabs}
          activeTabId={props.activeTabId}
          onTabChange={props.onTabChange}
        />
      )}
    </ListingPageChrome>
  );
}

function SingleListingPageTemplate<TRow, TApiData>({
  props,
}: {
  props: ListingPageTemplateProps<TRow, TApiData> &
    ListingTableConfig<TRow, TApiData>;
}) {
  const config = props as ListingTableConfig<TRow, TApiData>;
  const state = useListingRowsState(config);

  return (
    <ListingPageChrome
      notice={resolveNotice(props.notice, state)}
      props={props}
      title={resolveTitle(props.title, state.rows)}
    >
      <ResolvedListingTableSection
        config={config}
        state={state}
      />
    </ListingPageChrome>
  );
}

function resolveTitle<TRow>(
  title: ListingPageTemplateProps<TRow>["title"],
  rows: TRow[],
) {
  return typeof title === "function" ? title(rows) : title;
}

function resolveNotice<TRow>(
  notice: ListingPageTemplateProps<TRow>["notice"],
  state: ListingResolvedState<TRow>,
) {
  return typeof notice === "function" ? notice(state) : notice;
}

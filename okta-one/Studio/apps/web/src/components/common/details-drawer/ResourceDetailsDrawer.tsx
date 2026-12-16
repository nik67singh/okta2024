"use client";

import { Drawer } from "@okta/odyssey-react-mui";
import { SubtitleDrawer } from "./SubtitleDrawer";

import { DetailsDrawerActionButton } from "./atoms/DetailsDrawerActionButton";
import {
  DEFAULT_DETAILS_DRAWER_TEST_ID,
  DETAILS_DRAWER_WIDTH_BY_SIZE,
} from "./constants";
import { DetailsDrawerContent } from "./molecules/DetailsDrawerContent";
import { detailsDrawerTranslations } from "./translations";
import type {
  DetailsDrawerSourceData,
  DetailsDrawerSourceQuery,
  DetailsDrawerState,
  ResourceDetailsDrawerProps,
} from "./types";

export function ResourceDetailsDrawer<
  TParams = unknown,
  TApiData = unknown,
  TData = TApiData,
>(props: ResourceDetailsDrawerProps<TParams, TApiData, TData>) {
  if (props.source.type === "query") {
    return (
      <QueryResourceDetailsDrawer
        {...props}
        source={props.source}
      />
    );
  }

  return (
    <DataResourceDetailsDrawer
      {...props}
      source={props.source}
    />
  );
}

function QueryResourceDetailsDrawer<TParams, TApiData, TData>({
  source,
  ...props
}: ResourceDetailsDrawerProps<TParams, TApiData, TData> & {
  source: DetailsDrawerSourceQuery<TParams, TApiData, TData>;
}) {
  const result = source.useGet(source.params, source.options);
  const selectedData = result.data
    ? (source.selectData?.(result.data) ?? (result.data as unknown as TData))
    : undefined;

  return (
    <ResolvedResourceDetailsDrawer
      {...props}
      state={{
        data: selectedData,
        error: result.error,
        isError: Boolean(result.isError),
        isLoading: Boolean(result.isLoading || result.isFetching),
        refetch: result.refetch,
      }}
    />
  );
}

function DataResourceDetailsDrawer<TParams, TApiData, TData>({
  source,
  ...props
}: ResourceDetailsDrawerProps<TParams, TApiData, TData> & {
  source: DetailsDrawerSourceData<TData>;
}) {
  return (
    <ResolvedResourceDetailsDrawer
      {...props}
      state={{
        data: source.data,
        error: source.error,
        isError: Boolean(source.isError ?? source.error),
        isLoading: Boolean(source.isLoading || source.isFetching),
        refetch: source.refetch,
      }}
    />
  );
}

function ResolvedResourceDetailsDrawer<TData>({
  ariaLabel = detailsDrawerTranslations.actions.close(),
  emptyState,
  errorState,
  hasDividers = true,
  isOpen,
  loadingState,
  onClose,
  primaryAction,
  primaryActionComponent,
  renderDetails,
  secondaryAction,
  secondaryActionComponent,
  size = "md",
  state,
  tertiaryAction,
  tertiaryActionComponent,
  testId = DEFAULT_DETAILS_DRAWER_TEST_ID,
  title,
  subtitle,
  variant = "temporary",
  width,
}: Omit<ResourceDetailsDrawerProps<unknown, unknown, TData>, "source"> & {
  state: DetailsDrawerState<TData>;
}) {
  const resolvedTitle = typeof title === "function" ? title(state) : title;
  const resolvedSubtitle =
    typeof subtitle === "function" ? subtitle(state) : subtitle;
  const DrawerComponent = subtitle !== undefined ? SubtitleDrawer : Drawer;
  const resolvedWidth = width ?? DETAILS_DRAWER_WIDTH_BY_SIZE[size];

  return (
    <>
      <style>
        {`[data-se="${testId}"] .MuiDrawer-paper { inline-size: min(${resolvedWidth}, 100vw); width: min(${resolvedWidth}, 100vw); max-inline-size: 100vw; overflow: hidden; } [data-se="${testId}"] .MuiDrawer-paper > div { block-size: 100%; min-block-size: 100%; }`}
      </style>
      <DrawerComponent
        subtitle={resolvedSubtitle}
        ariaLabel={ariaLabel}
        hasDividers={hasDividers}
        isOpen={isOpen}
        onClose={() => onClose()}
        primaryCallToActionComponent={
          primaryActionComponent ??
          (primaryAction && !primaryAction.isHidden ? (
            <DetailsDrawerActionButton
              action={primaryAction}
              fallbackVariant="primary"
            />
          ) : undefined)
        }
        secondaryCallToActionComponent={
          secondaryActionComponent ??
          (secondaryAction && !secondaryAction.isHidden ? (
            <DetailsDrawerActionButton
              action={secondaryAction}
              fallbackVariant="secondary"
            />
          ) : undefined)
        }
        tertiaryCallToActionComponent={
          tertiaryActionComponent ??
          (tertiaryAction && !tertiaryAction.isHidden ? (
            <DetailsDrawerActionButton
              action={tertiaryAction}
              fallbackVariant="floating"
            />
          ) : undefined)
        }
        testId={testId}
        title={resolvedTitle}
        variant={variant}
      >
        <DetailsDrawerContent
          emptyState={emptyState}
          errorState={errorState}
          loadingState={loadingState}
          renderDetails={renderDetails}
          state={state}
        />
      </DrawerComponent>
    </>
  );
}

import { Callout, EmptyState } from "@okta/odyssey-react-mui";

import { listingTranslations } from "../translations";
import type { ListingAction, ListingStateConfig } from "../types";
import { ListingActionButton } from "./ListingActionButton";

type ListingStateFallback = Pick<ListingStateConfig, "description" | "title">;

export function ListingEmptyState({
  fallback,
  state,
}: {
  fallback: ListingStateFallback;
  state?: ListingStateConfig;
}) {
  return (
    <EmptyState
      PrimaryCallToActionComponent={
        state?.primaryAction && !state.primaryAction.isHidden ? (
          <ListingActionButton
            action={state.primaryAction}
            fallbackVariant="primary"
          />
        ) : undefined
      }
      SecondaryCallToActionComponent={
        state?.secondaryAction && !state.secondaryAction.isHidden ? (
          <ListingActionButton
            action={state.secondaryAction}
            fallbackVariant="secondary"
          />
        ) : undefined
      }
      description={state?.description ?? fallback.description}
      heading={state?.title ?? fallback.title}
    />
  );
}

export function ListingErrorState({
  error,
  refresh,
  state,
}: {
  error: unknown;
  refresh?: () => Promise<unknown> | unknown;
  state?: ListingStateConfig;
}) {
  const message = getErrorMessage(error);

  if (state) {
    const retryAction: ListingAction | undefined = refresh
      ? {
          label: listingTranslations.error.retry(),
          onClick: () => {
            void refresh();
          },
        }
      : undefined;

    return (
      <ListingEmptyState
        fallback={state}
        state={{
          ...state,
          primaryAction: state.primaryAction ?? retryAction,
        }}
      />
    );
  }

  return (
    <Callout
      role="alert"
      severity="error"
      text={message}
      title={listingTranslations.error.defaultTitle()}
    />
  );
}

function getErrorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") {
    return error || listingTranslations.error.defaultText();
  }

  return listingTranslations.error.defaultText();
}

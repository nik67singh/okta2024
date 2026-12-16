import type { ReactNode } from "react";

import { DetailsDrawerEmptyState } from "../atoms/DetailsDrawerEmptyState";
import { DetailsDrawerErrorState } from "../atoms/DetailsDrawerErrorState";
import { DetailsDrawerLoadingState } from "../atoms/DetailsDrawerLoadingState";
import type { DetailsDrawerState } from "../types";

export function DetailsDrawerContent<TData>({
  emptyState,
  errorState,
  loadingState,
  renderDetails,
  state,
}: {
  emptyState?: ReactNode;
  errorState?: (state: DetailsDrawerState<TData>) => ReactNode;
  loadingState?: ReactNode;
  renderDetails: (data: TData, state: DetailsDrawerState<TData>) => ReactNode;
  state: DetailsDrawerState<TData>;
}) {
  if (state.isLoading && !state.data) {
    return loadingState ?? <DetailsDrawerLoadingState />;
  }

  if (state.isError) {
    return errorState ? (
      errorState(state)
    ) : (
      <DetailsDrawerErrorState state={state} />
    );
  }

  if (!state.data) {
    return emptyState ?? <DetailsDrawerEmptyState />;
  }

  return renderDetails(state.data, state);
}

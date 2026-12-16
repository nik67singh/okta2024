import type { ReactElement, ReactNode } from "react";
import type { Button } from "@okta/odyssey-react-mui";

export type DetailsDrawerQueryResult<TData> = {
  data?: TData;
  error?: unknown;
  isError?: boolean;
  isFetching?: boolean;
  isLoading?: boolean;
  refetch?: () => Promise<unknown> | unknown;
};

export type DetailsDrawerSourceData<TData> = {
  data?: TData;
  error?: unknown;
  isError?: boolean;
  isFetching?: boolean;
  isLoading?: boolean;
  refetch?: () => Promise<unknown> | unknown;
  type: "data";
};

export type DetailsDrawerSourceQuery<TParams, TApiData, TData = TApiData> = {
  options?: unknown;
  params: TParams;
  selectData?: (data: TApiData) => TData;
  type: "query";
  useGet: (
    params: TParams,
    options?: unknown,
  ) => DetailsDrawerQueryResult<TApiData>;
};

export type DetailsDrawerSource<TParams, TApiData, TData = TApiData> =
  | DetailsDrawerSourceData<TData>
  | DetailsDrawerSourceQuery<TParams, TApiData, TData>;

export type DetailsDrawerAction = {
  isDisabled?: boolean;
  isHidden?: boolean;
  label: string;
  onClick?: () => void;
  startIcon?: ReactElement;
  variant?:
    | "primary"
    | "secondary"
    | "danger"
    | "dangerSecondary"
    | "floating"
    | "floatingAction"
    | "tertiary";
};

export type DetailsDrawerState<TData> = {
  data?: TData;
  error?: unknown;
  isError: boolean;
  isLoading: boolean;
  refetch?: () => Promise<unknown> | unknown;
};

export type DetailsDrawerSize = "md" | "lg";

export type ResourceDetailsDrawerProps<
  TParams = unknown,
  TApiData = unknown,
  TData = TApiData,
> = {
  ariaLabel?: string;
  children?: never;
  emptyState?: ReactNode;
  errorState?: (state: DetailsDrawerState<TData>) => ReactNode;
  hasDividers?: boolean;
  isOpen: boolean;
  loadingState?: ReactNode;
  onClose: () => void;
  primaryAction?: DetailsDrawerAction;
  primaryActionComponent?: ReactElement<typeof Button>;
  renderDetails: (data: TData, state: DetailsDrawerState<TData>) => ReactNode;
  secondaryAction?: DetailsDrawerAction;
  secondaryActionComponent?: ReactElement<typeof Button>;
  size?: DetailsDrawerSize;
  source: DetailsDrawerSource<TParams, TApiData, TData>;
  tertiaryAction?: DetailsDrawerAction;
  tertiaryActionComponent?: ReactElement<typeof Button>;
  testId?: string;
  title: string | ((state: DetailsDrawerState<TData>) => string);
  subtitle?: ReactNode | ((state: DetailsDrawerState<TData>) => ReactNode);
  variant?: "persistent" | "temporary";
  width?: string;
};
